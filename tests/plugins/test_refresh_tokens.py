"""Тесты RefreshTokenPlugin (HttpOnly cookie, ротация, grace window, reuse detection, sessions)."""

from __future__ import annotations

from http.cookies import SimpleCookie
from pathlib import Path
import time

import orjson
import pytest
from sqlalchemy import select

from pyferro2.auth import Role, User, hash_password
from pyferro2.core import USER_ROLE, Session, admRole
from pyferro2.db import Database
from pyferro2.files import FileStorage
from pyferro2.plugins import REFRESH_COOKIE_NAME, RefreshTokenPlugin, RefreshTokenRecord
from pyferro2.rpc import ForbiddenError, UnauthorizedError
from pyferro2.server import PyFerroApp, call_rsgi_http

SECRET = "refresh-token-plugin-test-secret-key-48bytes!!"


def _extract_refresh_from_set_cookie(headers: dict[str, str] | list[tuple[str, str]]) -> str:
    items = headers.items() if isinstance(headers, dict) else headers
    for k, v in items:
        if k.lower() == "set-cookie" and f"{REFRESH_COOKIE_NAME}=" in v:
            c = SimpleCookie()
            c.load(v)
            return c[REFRESH_COOKIE_NAME].value
    return ""


class TestRefreshTokenPlugin:
    @pytest.mark.asyncio
    async def test_rotation_grace_window_and_reuse_detection(self, tmp_path: Path) -> None:
        plugin = RefreshTokenPlugin(access_ttl=600, idle_ttl=3600, absolute_ttl=7200, grace_window_sec=10)
        app = PyFerroApp(
            db=Database("sqlite+aiosqlite:///:memory:"),
            file_storage=FileStorage(storage_dir=tmp_path / "s", tmp_root=tmp_path / "t"),
            secret_key=SECRET,
        )
        app.use(plugin)
        await app.startup()
        try:
            async with app.db.session() as db:
                user_role = (await db.execute(select(Role).where(Role.name == USER_ROLE))).scalar_one()
                u = User(username="op1", password_hash=hash_password("Pass123!"), is_active=True, roles=[user_role])
                db.add(u)
                await db.commit()
                await db.refresh(u)
                uid = u.id

            # public config рекламирует refresh_tokens_enabled
            pub = await app.router.call("system.get_public_config", Session("g", app.guest_session_data), {}, db=app.db)
            assert pub["refresh_tokens_enabled"] is True
            assert pub["access_ttl"] == 600

            # 1. Логин по HTTP -> получаем HttpOnly cookie ferro_refresh
            login_req = orjson.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "auth.login",
                "params": {"username": "op1", "password": "Pass123!"},
            })
            st, headers, body, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"x-forwarded-proto": "https", "user-agent": "PyTestBrowser/1.0"},
                body_chunks=[login_req],
            )
            assert st == 200
            assert "refresh_token" not in orjson.loads(body)["result"]
            rt1 = _extract_refresh_from_set_cookie(headers)
            assert rt1

            # 2. Штатная ротация auth.refresh -> получаем rt2
            ref_req = orjson.dumps({"jsonrpc": "2.0", "id": 2, "method": "auth.refresh"})
            st2, h2, b2, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"cookie": f"{REFRESH_COOKIE_NAME}={rt1}"},
                body_chunks=[ref_req],
            )
            assert st2 == 200
            assert "token" in orjson.loads(b2)["result"]
            rt2 = _extract_refresh_from_set_cookie(h2)
            assert rt2 and rt2 != rt1

            # 3. Повтор rt1 внутри grace window -> безопасно (сессия НЕ отозвана)
            st_g, _, b_g, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"cookie": f"{REFRESH_COOKIE_NAME}={rt1}"},
                body_chunks=[ref_req],
            )
            assert st_g == 200
            assert orjson.loads(b_g)["result"].get("grace") is True

            # 4. Искусственно старим rotated_at за пределы grace window -> REUSE DETECTION!
            async with app.db.session() as db:
                rows = (await db.execute(select(RefreshTokenRecord).order_by(RefreshTokenRecord.id))).scalars().all()
                rows[0].rotated_at = int(time.time()) - 120
                await db.commit()

            st_reuse, _, b_reuse, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"cookie": f"{REFRESH_COOKIE_NAME}={rt1}"},
                body_chunks=[ref_req],
            )
            assert st_reuse == 200
            assert "error" in orjson.loads(b_reuse)
            assert plugin.reuse_detections == 1

            # Вся цепочка family_id (включая свежий rt2!) теперь отозвана!
            st_rt2, _, b_rt2, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"cookie": f"{REFRESH_COOKIE_NAME}={rt2}"},
                body_chunks=[ref_req],
            )
            assert "error" in orjson.loads(b_rt2)

            # auth.sessions / table_view / status
            status = await plugin.get_status(app)
            assert status["active_sessions"] == 0
            assert status["reuse_detections"] == 1

            # Новый логин + logout_all + disconnect_user
            _, h3, _, _ = await call_rsgi_http(app, "POST", "/rpc", body_chunks=[login_req])
            rt3 = _extract_refresh_from_set_cookie(h3)
            assert rt3
            async with app.db.session() as db:
                u = (await db.execute(select(User).where(User.id == uid))).scalar_one()
                u_s = Session("us", u.to_session_data())
            sessions = await app.router.call("auth.sessions", u_s, {}, db=app.db)
            assert len(sessions) == 1

            adm_s = Session("adm", u.to_session_data())
            with pytest.raises(ForbiddenError):
                await app.router.call("plugins.table_query", adm_s, {"plugin_name": "refresh_tokens"}, db=app.db)

            await app.disconnect_user(uid)
            status_after = await plugin.get_status(app)
            assert status_after["active_sessions"] == 0
        finally:
            await app.shutdown()
