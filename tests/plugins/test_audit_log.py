"""Тесты AuditLogPlugin (pf_audit_log, pyferro.audit, redaction, filters, table_view, locked_fields)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from pyferro2.core import Session, SessionData, admRole
from pyferro2.db import Database
from pyferro2.files import FileStorage
from pyferro2.plugins import AuditLogPlugin, AuditLogRecord, redact_params
from pyferro2.rpc import ForbiddenError
from pyferro2.server import PyFerroApp

SECRET = "audit-log-plugin-test-secret-key-48bytes!!"


class TestAuditLogPlugin:
    def test_redact_params_recursive(self) -> None:
        raw = {
            "username": "alice",
            "password": "my-secret-password",
            "nested": {"card_number": "4111-1111-1111-1111", "cvv": "999", "ok": 42},
        }
        out = redact_params(raw, ("password", "card_number", "cvv"))
        assert "my-secret-password" not in out
        assert "4111-1111-1111-1111" not in out
        assert "999" not in out
        assert '"alice"' in out
        assert '"ok":42' in out

    @pytest.mark.asyncio
    async def test_audit_records_mutations_denials_and_table_view(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        plugin = AuditLogPlugin(store_in_db=True, log_to_logger=True, log_reads=False, locked_fields={"store_in_db"})
        app = PyFerroApp(
            db=Database("sqlite+aiosqlite:///:memory:"),
            file_storage=FileStorage(storage_dir=tmp_path / "s", tmp_root=tmp_path / "t"),
            secret_key=SECRET,
        )

        class Bank:
            @app.router.rpc_method(public=True)
            async def get_balance() -> str:
                return "100.00"

            @app.router.rpc_method(public=True)
            async def transfer(amount: str, pin: str) -> dict[str, Any]:
                return {"sent": amount}

        app.use(plugin)
        await app.startup()
        try:
            guest_s = Session("g", app.guest_session_data)
            adm_s = Session("adm", SessionData(1, "auditor", frozenset({admRole.adm_settings.value})))

            with caplog.at_level(logging.INFO, logger="pyferro.audit"):
                # Чтение игнорируется при log_reads=False
                await app.router.call("Bank.get_balance", guest_s, {}, transport="http", client_ip="10.1.1.1")
                # Мутация записывается с замаскированным pin
                await app.router.call(
                    "Bank.transfer", guest_s, {"amount": "50.00", "pin": "1234"},
                    transport="ws", client_ip="10.1.1.2",
                )
                # Отказ доступа записывается всегда со status="denied"
                with pytest.raises(ForbiddenError):
                    await app.router.call(
                        "plugins.save_settings", adm_s,
                        {"plugin_name": "audit_log", "values": {"store_in_db": False}},
                        db=app.db,
                    )

            async with app.db.session() as db:
                rows = (await db.execute(select(AuditLogRecord).order_by(AuditLogRecord.id))).scalars().all()

            methods = [r.method_name for r in rows]
            assert "Bank.get_balance" not in methods
            assert "Bank.transfer" in methods
            assert "plugins.save_settings" in methods

            tr = next(r for r in rows if r.method_name == "Bank.transfer")
            assert tr.status == "ok"
            assert tr.transport == "ws"
            assert tr.client_ip == "10.1.1.2"
            assert "1234" not in tr.params_summary
            assert "***" in tr.params_summary

            den = next(r for r in rows if r.method_name == "plugins.save_settings")
            assert den.status == "denied"
            assert den.error_code == -32003

            assert any("Bank.transfer" in rec.message for rec in caplog.records)

            tbl = await app.router.call(
                "plugins.table_query", adm_s, {"plugin_name": "audit_log", "search": "transfer"}, db=app.db
            )
            assert tbl["total"] == 1
            assert tbl["items"][0]["method_name"] == "Bank.transfer"

            st = await plugin.get_status(app)
            assert st["total_entries"] >= 2
            assert st["denied_entries"] >= 1
        finally:
            await app.shutdown()
