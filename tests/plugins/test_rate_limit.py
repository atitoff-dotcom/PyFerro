"""Тесты LoginRateLimitPlugin (sliding window, lockout -32029, XFF trusted_proxies, reset_lockouts)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select

from pyferro2.auth import Role, User, hash_password
from pyferro2.core import USER_ROLE, JsonRpcErrorCode, Session, SessionData, admRole
from pyferro2.db import Database
from pyferro2.files import FileStorage
from pyferro2.plugins import LoginRateLimitPlugin
from pyferro2.rpc import RateLimitError, UnauthorizedError
from pyferro2.server import MockRSGIScope, PyFerroApp

SECRET = "login-rate-limit-plugin-test-secret-key-48bytes!!"


class TestLoginRateLimitPlugin:
    @pytest.mark.asyncio
    async def test_lockout_reset_and_trusted_proxy_xff(self, tmp_path: Path) -> None:
        plugin = LoginRateLimitPlugin(
            max_attempts=3,
            ip_max_attempts=5,
            window_sec=60,
            lockout_sec=60,
            trusted_proxies=["10.0.0.1"],
        )
        app = PyFerroApp(
            db=Database("sqlite+aiosqlite:///:memory:"),
            file_storage=FileStorage(storage_dir=tmp_path / "s", tmp_root=tmp_path / "t"),
            secret_key=SECRET,
        )
        app.use(plugin)
        await app.startup()
        try:
            async with app.db.session() as db:
                ur = (await db.execute(select(Role).where(Role.name == USER_ROLE))).scalar_one()
                db.add(User(username="alice", password_hash=hash_password("RightPass!"), is_active=True, roles=[ur]))
                await db.commit()

            # 3 неверных попытки с 1.2.3.4 (недоверенный прокси -> XFF игнорируется!)
            untrusted_scope = MockRSGIScope("http", "/rpc", headers={"x-forwarded-for": "9.9.9.9"})
            for _ in range(3):
                with pytest.raises(UnauthorizedError):
                    await app.router.call(
                        "auth.login",
                        Session("s", app.guest_session_data),
                        {"username": "alice", "password": "wrong"},
                        db=app.db,
                        client_ip="1.2.3.4",
                        scope=untrusted_scope,
                    )

            # 4-я попытка даже с другим поддельным XFF -> RateLimitError (-32029)!
            untrusted_scope2 = MockRSGIScope("http", "/rpc", headers={"x-forwarded-for": "8.8.8.8"})
            with pytest.raises(RateLimitError) as exc_info:
                await app.router.call(
                    "auth.login",
                    Session("s", app.guest_session_data),
                    {"username": "alice", "password": "RightPass!"},
                    db=app.db,
                    client_ip="1.2.3.4",
                    scope=untrusted_scope2,
                )
            assert exc_info.value.code == JsonRpcErrorCode.RATE_LIMITED

            # А вот через доверенный прокси 10.0.0.1 с XFF=5.5.5.5 — отдельный клиент, вход успешен!
            trusted_scope = MockRSGIScope("http", "/rpc", headers={"x-forwarded-for": "5.5.5.5"})
            res = await app.router.call(
                "auth.login",
                Session("s2", app.guest_session_data),
                {"username": "alice", "password": "RightPass!"},
                db=app.db,
                client_ip="10.0.0.1",
                scope=trusted_scope,
            )
            assert res["user"]["username"] == "alice"

            # Action reset_lockouts снимает все блокировки
            status = await plugin.get_status(app)
            assert status["active_lockouts"] == 1
            adm_s = Session("adm", SessionData(1, "adm", frozenset({admRole.adm_settings.value})))
            act = await app.router.call(
                "plugins.run_action", adm_s, {"plugin_name": "login_rate_limit", "action_name": "reset_lockouts"}, db=app.db
            )
            assert act["result"]["cleared_buckets"] >= 1
            assert (await plugin.get_status(app))["active_lockouts"] == 0
        finally:
            await app.shutdown()
