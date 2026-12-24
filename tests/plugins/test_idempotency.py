"""Тесты PersistentIdempotencyPlugin (pf_idempotency, атомарный захват, conflict, mismatch, purge)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import orjson
import pytest

from pyferro2.core import USER_ROLE, JsonRpcErrorCode, Session, SessionData, admRole
from pyferro2.db import Database
from pyferro2.files import FileStorage
from pyferro2.plugins import PersistentIdempotencyPlugin
from pyferro2.server import PyFerroApp

SECRET = "persistent-idempotency-test-secret-key-48bytes!!"


class TestPersistentIdempotencyPlugin:
    @pytest.mark.asyncio
    async def test_persistence_across_restart_conflict_mismatch_and_purge(self, tmp_path: Path) -> None:
        db_url = f"sqlite+aiosqlite:///{tmp_path / 'idem.db'}"
        calls = 0
        gate = asyncio.Event()

        def build_app() -> tuple[PyFerroApp, PersistentIdempotencyPlugin]:
            plugin = PersistentIdempotencyPlugin(ttl=3600, sweep_interval_sec=3600)
            app = PyFerroApp(
                db=Database(db_url),
                file_storage=FileStorage(storage_dir=tmp_path / "s", tmp_root=tmp_path / "t"),
                secret_key=SECRET,
            )

            class Orders:
                @app.router.rpc_method(public=True)
                async def create(item: str) -> dict[str, Any]:
                    nonlocal calls
                    calls += 1
                    await gate.wait()
                    return {"seq": calls, "item": item}

            app.use(plugin)
            return app, plugin

        u1 = SessionData(1, "alice", frozenset({USER_ROLE}))
        u2 = SessionData(2, "bob", frozenset({USER_ROLE}))
        adm_s = Session("adm", SessionData(99, "adm", frozenset({admRole.adm_settings.value})))

        app1, plugin1 = build_app()
        await app1.startup()
        try:
            # Запускаем in-flight запрос
            t1 = asyncio.create_task(
                app1.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "Orders.create",
                        "params": {"item": "book"},
                        "$idempotency_key": "tx-1",
                    },
                    Session("s1", u1),
                )
            )
            await asyncio.sleep(0.02)

            # Параллельный запрос того же пользователя -> ConflictError (-32009)
            r_conf = orjson.loads(
                await app1.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "Orders.create",
                        "params": {"item": "book"},
                        "$idempotency_key": "tx-1",
                    },
                    Session("s1b", u1),
                )
            )
            assert r_conf["error"]["code"] == JsonRpcErrorCode.CONFLICT

            gate.set()
            r1 = orjson.loads(await t1)
            assert r1["result"] == {"seq": 1, "item": "book"}

            # Повтор с другими параметрами -> InvalidParamsError (-32602)
            r_mis = orjson.loads(
                await app1.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "Orders.create",
                        "params": {"item": "pen"},
                        "$idempotency_key": "tx-1",
                    },
                    Session("s1c", u1),
                )
            )
            assert r_mis["error"]["code"] == JsonRpcErrorCode.INVALID_PARAMS

            # Изоляция между пользователями
            r2 = orjson.loads(
                await app1.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "Orders.create",
                        "params": {"item": "book"},
                        "$idempotency_key": "tx-1",
                    },
                    Session("s2", u2),
                )
            )
            assert r2["result"] == {"seq": 2, "item": "book"}

            status = await plugin1.get_status(app1)
            assert status["completed_keys"] == 2
        finally:
            await app1.shutdown()

        # После "рестарта" результат возвращается из БД без повторного вызова хендлера!
        app2, plugin2 = build_app()
        await app2.startup()
        try:
            r_replay = orjson.loads(
                await app2.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "Orders.create",
                        "params": {"item": "book"},
                        "$idempotency_key": "tx-1",
                    },
                    Session("s1r", u1),
                )
            )
            assert r_replay["result"] == {"seq": 1, "item": "book"}
            assert calls == 2

            # Action purge_expired работает
            assert plugin2.store is not None
            removed = await plugin2.store.purge_expired(now=9_999_999_999)
            assert removed == 2
            act = await app2.router.call(
                "plugins.run_action", adm_s, {"plugin_name": "idempotency", "action_name": "purge_expired"}, db=app2.db
            )
            assert act["result"] == {"removed": 0}
        finally:
            await app2.shutdown()
