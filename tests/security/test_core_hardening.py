"""
Комплексные тесты усиления безопасности и надёжности ядра PyFerro2 v2.5.0 (Этап 1: 1.1–1.8).
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import orjson
import pytest
from sqlalchemy import Numeric, String, select
from sqlalchemy.orm import Mapped, mapped_column

from pyferro2.auth import (
    RevokedToken,
    Role,
    User,
    hash_password,
    hash_password_async,
    seed_system_roles,
    verify_password_async,
)
from pyferro2.cache import cache_manager
from pyferro2.core import (
    SESSION_COOKIE_NAME,
    USER_ROLE,
    JsonRpcErrorCode,
    Session,
    SessionData,
    WsCloseCode,
    admRole,
    json_dumps,
)
from pyferro2.crud.spec import compile_model_spec
from pyferro2.db import Base, Database
from pyferro2.db.pagination import paginate_tabular
from pyferro2.files import FileStorage
from pyferro2.oauth.mailer import EmailVerificationStore
from pyferro2.oauth.manager import DEFAULT_CONFIGS, oauth_state_store, seed_auth_configs
from pyferro2.oauth.models import AuthConfig, OAuthAccount
from pyferro2.oauth.providers import ExternalUserProfile, PROVIDERS
from pyferro2.rpc import (
    ConflictError,
    ForbiddenError,
    InvalidParamsError,
    RpcRouter,
    UnauthorizedError,
)
from pyferro2.server import (
    MockRSGIScope,
    MockRSGIWebsocketProtocol,
    PyFerroApp,
    TokenManager,
    call_rsgi_http,
    make_ws_close,
    make_ws_message,
)
from pyferro2.server.tokens import DEFAULT_DEV_SECRET_KEY

STRONG_SECRET = "ultra-strong-production-secret-key-at-least-48-bytes!"


class LedgerItem(Base):
    __tablename__ = "test_hardening_ledger"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)


async def _make_app(tmp_path: Path, **kwargs: Any) -> PyFerroApp:
    db = Database("sqlite+aiosqlite:///:memory:")
    storage = FileStorage(storage_dir=tmp_path / "storage", tmp_root=tmp_path / "tmp")
    kwargs.setdefault("secret_key", STRONG_SECRET)
    app = PyFerroApp(db=db, file_storage=storage, **kwargs)
    await app.startup()
    return app


async def _create_user(
    app: PyFerroApp,
    username: str,
    password: str = "Secret123!",
    roles: list[str] | None = None,
    email: str | None = None,
    is_active: bool = True,
) -> User:
    role_names = roles if roles is not None else [USER_ROLE]
    async with app.db.session() as db:
        role_objs = list(
            (await db.execute(select(Role).where(Role.name.in_(role_names)))).scalars().all()
        )
        u = User(
            username=username,
            password_hash=hash_password(password),
            email=email,
            is_active=is_active,
            roles=role_objs,
        )
        db.add(u)
        await db.commit()
        await db.refresh(u)
        return u


# ──────────────────────────────────────────────────────────────────────────────
# 1.1 TokenManager & Revocation
# ──────────────────────────────────────────────────────────────────────────────

class TestTokenManagerHardening:
    def test_old_jwt_stays_dead_after_revoke_and_relogin(self) -> None:
        tm = TokenManager(secret_key=STRONG_SECRET)
        sd = SessionData(user_id=10, username="alice", roles=frozenset({USER_ROLE}))
        old_tok = tm.issue_token(sd)

        tm.revoke_user(10)
        new_tok = tm.issue_token(sd)

        # Горячий путь
        assert tm.resolve_token(old_tok) is None
        assert tm.resolve_token(new_tok) == sd

        # Холодный путь (имитируем рестарт воркера / другой воркер, где _cache пуст)
        tm._cache.clear()
        assert tm.resolve_token(old_tok) is None
        assert tm.resolve_token(new_tok) == sd

    def test_strict_security_rejects_weak_secret(self) -> None:
        with pytest.raises(RuntimeError):
            TokenManager(secret_key=DEFAULT_DEV_SECRET_KEY, strict_security=True)
        with pytest.raises(RuntimeError):
            TokenManager(secret_key="too-short", strict_security=True)

    @pytest.mark.asyncio
    async def test_resolve_token_async_checks_revoked_table_tv_and_active(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path)
        try:
            user = await _create_user(app, "bob")
            sd = user.to_session_data()
            tok = app.token_manager.issue_token(sd, token_version=user.token_version)

            # 1. Свежий TokenManager (пустой RAM) принимает валидный токен
            fresh_tm = TokenManager(secret_key=STRONG_SECRET)
            assert await fresh_tm.resolve_token_async(tok, db=app.db) == sd

            # 2. Отзыв через revoke_token_async сохраняет jti в pf_revoked_tokens
            await app.token_manager.revoke_token_async(tok, db=app.db)
            fresh_tm2 = TokenManager(secret_key=STRONG_SECRET)
            assert await fresh_tm2.resolve_token_async(tok, db=app.db) is None

            # 3. Несовпадение token_version блокирует старый JWT
            tok2 = app.token_manager.issue_token(sd, token_version=1)
            async with app.db.session() as db:
                db_u = (await db.execute(select(User).where(User.id == user.id))).scalar_one()
                db_u.token_version = 2
                await db.commit()
            fresh_tm3 = TokenManager(secret_key=STRONG_SECRET)
            assert await fresh_tm3.resolve_token_async(tok2, db=app.db) is None

            # 4. Деактивированный пользователь мгновенно теряет доступ на холодном пути
            tok3 = app.token_manager.issue_token(sd, token_version=2)
            async with app.db.session() as db:
                db_u = (await db.execute(select(User).where(User.id == user.id))).scalar_one()
                db_u.is_active = False
                await db.commit()
            fresh_tm4 = TokenManager(secret_key=STRONG_SECRET)
            assert await fresh_tm4.resolve_token_async(tok3, db=app.db) is None
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_auth_logout_prevents_revoking_foreign_or_invalid_tokens(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path)
        try:
            u1 = await _create_user(app, "u1")
            u2 = await _create_user(app, "u2")
            t1 = app.token_manager.issue_token(u1.to_session_data(), token_version=u1.token_version)
            t2 = app.token_manager.issue_token(u2.to_session_data(), token_version=u2.token_version)

            # Пользователь u1 не может отозвать токен пользователя u2
            s1 = Session(session_id="s1", data=u1.to_session_data())
            with pytest.raises(ForbiddenError):
                await app.router.call("auth.logout", s1, {"token": t2}, db=app.db)
            assert app.token_manager.resolve_token(t2) is not None

            # Гость с мусорным токеном ничего не ломает и не добавляет записи в _revoked_jtis
            sg = Session(session_id="sg", data=app.guest_session_data)
            before = len(app.token_manager._revoked_jtis)
            await app.router.call("auth.logout", sg, {"token": "garbage.invalid.token"}, db=app.db)
            assert len(app.token_manager._revoked_jtis) == before
            assert app.token_manager.resolve_token(t1) is not None
        finally:
            await app.shutdown()


# ──────────────────────────────────────────────────────────────────────────────
# 1.2 HTTP / WS Transport Hardening
# ──────────────────────────────────────────────────────────────────────────────

class TestTransportHardening:
    @pytest.mark.asyncio
    async def test_cookie_whitelist_secure_and_samesite(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path, cookie_samesite="Strict")
        try:
            user = await _create_user(app, "cookiew", "Pass123!")
            tok = app.token_manager.issue_token(user.to_session_data(), token_version=user.token_version)

            # Загрузка файла и get_download_token НЕ должны выставлять ferro_session cookie
            tx = app.file_storage.init_upload(user.id)

            async def _chunks():
                yield b"hello"

            await app.file_storage.receive_stream(tx.folder_hash, "a.txt", "text/plain", _chunks())
            async with app.db.session() as db:
                recs = await app.file_storage.commit_upload(db, tx.folder_hash, user.id, is_public=False)
            fid = recs[0].id

            dl_req = orjson.dumps({
                "jsonrpc": "2.0",
                "method": "files.get_download_token",
                "params": {"file_id": fid},
                "id": 1,
            })
            status, headers, body, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"authorization": f"Bearer {tok}"},
                body_chunks=[dl_req],
            )
            assert status == 200
            assert "token" in orjson.loads(body)["result"]
            assert "set-cookie" not in headers
            assert headers["x-content-type-options"] == "nosniff"
            assert headers["x-frame-options"] == "DENY"
            assert headers["referrer-policy"] == "strict-origin-when-cross-origin"

            # auth.login через X-Forwarded-Proto: https выставляет Secure + SameSite=Strict
            login_req = orjson.dumps({
                "jsonrpc": "2.0",
                "method": "auth.login",
                "params": {"username": "cookiew", "password": "Pass123!"},
                "id": 2,
            })
            status2, headers2, _, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"x-forwarded-proto": "https"},
                body_chunks=[login_req],
            )
            assert status2 == 200
            sc = headers2["set-cookie"]
            assert f"{SESSION_COOKIE_NAME}=" in sc
            assert "; Secure" in sc
            assert "; SameSite=Strict" in sc
            assert "; HttpOnly" in sc
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_allow_query_token_false_blocks_rpc_but_allows_file_download(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path, allow_query_token=False)
        try:
            user = await _create_user(app, "qtok", "Pass123!")
            tok = app.token_manager.issue_token(user.to_session_data(), token_version=user.token_version)

            me_req = orjson.dumps({"jsonrpc": "2.0", "method": "auth.me", "id": 1})
            _, _, body, _ = await call_rsgi_http(
                app, "POST", "/rpc", query_string=f"token={tok}", body_chunks=[me_req]
            )
            assert orjson.loads(body)["result"]["is_guest"] is True

            # При этом скачивание файла по capability ?token=<file_jwt> продолжает работать
            tx = app.file_storage.init_upload(user.id)

            async def _chunks():
                yield b"secret-bytes"

            await app.file_storage.receive_stream(tx.folder_hash, "s.txt", "text/plain", _chunks())
            async with app.db.session() as db:
                recs = await app.file_storage.commit_upload(db, tx.folder_hash, user.id, is_public=False)
            ftok = app.token_manager.issue_file_token(recs[0].id, ttl_seconds=60)
            st, _, fbody, _ = await call_rsgi_http(
                app, "GET", recs[0].url, query_string=f"token={ftok}"
            )
            assert st == 200
            assert fbody == b"secret-bytes"
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_ws_origin_limits_and_admin_ui_toggle(self, tmp_path: Path) -> None:
        app = await _make_app(
            tmp_path,
            allowed_ws_origins={"https://trusted.example"},
            max_rpc_body_bytes=64,
            max_ws_frame_bytes=64,
            max_concurrent_streams_per_session=1,
            enable_admin_ui=False,
            security_hsts="max-age=31536000",
        )
        try:
            # Чужой Origin отклоняется 1008 до accept()
            proto_bad = MockRSGIWebsocketProtocol([])
            await app(MockRSGIScope(proto="websocket", path="/ws", headers={"origin": "https://evil.example"}), proto_bad)
            assert proto_bad.accepted is False
            assert proto_bad.close_code == WsCloseCode.POLICY_VIOLATION

            # Отсутствующий Origin отклоняется 1008
            proto_miss = MockRSGIWebsocketProtocol([])
            await app(MockRSGIScope(proto="websocket", path="/ws"), proto_miss)
            assert proto_miss.accepted is False
            assert proto_miss.close_code == WsCloseCode.POLICY_VIOLATION

            # Слишком большой WS фрейм закрывается 1009
            proto_big = MockRSGIWebsocketProtocol([make_ws_message("x" * 100), make_ws_close()])
            await app(
                MockRSGIScope(proto="websocket", path="/ws", headers={"origin": "https://trusted.example"}),
                proto_big,
            )
            assert proto_big.accepted is True
            assert proto_big.close_code == WsCloseCode.MESSAGE_TOO_BIG

            # Превышение max_rpc_body_bytes -> 413 (через Content-Length и через поток чанков)
            st1, h1, _, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                headers={"content-length": "999"},
                body_chunks=[b"{}"],
            )
            assert st1 == 413
            assert h1["strict-transport-security"] == "max-age=31536000"

            st2, _, _, _ = await call_rsgi_http(
                app, "POST", "/rpc",
                body_chunks=[b"a" * 40, b"b" * 40],
            )
            assert st2 == 413

            # enable_admin_ui=False -> 404 на /pyferro_admin
            st_adm, _, _, _ = await call_rsgi_http(app, "GET", "/pyferro_admin")
            assert st_adm == 404

            # Лимит параллельных потоков
            class Streams:
                @app.router.rpc_method(public=True)
                async def slow():
                    await asyncio.sleep(0.2)
                    yield 1

            p_stream = MockRSGIWebsocketProtocol([
                make_ws_message(orjson.dumps({"jsonrpc": "2.0", "id": 1, "method": "Streams.slow"}).decode()),
                make_ws_message(orjson.dumps({"jsonrpc": "2.0", "id": 2, "method": "Streams.slow"}).decode()),
                make_ws_close(),
            ])
            await app(
                MockRSGIScope(proto="websocket", path="/ws", headers={"origin": "https://trusted.example"}),
                p_stream,
            )
            # Второй стрим обязан получить -32009
            frames = [orjson.loads(m) for m in p_stream.transport.sent_messages]
            assert any(f.get("id") == 2 and f.get("error", {}).get("code") == JsonRpcErrorCode.CONFLICT for f in frames)
        finally:
            await app.shutdown()


# ──────────────────────────────────────────────────────────────────────────────
# 1.3 Async Passwords & Timing Shield
# ──────────────────────────────────────────────────────────────────────────────

class TestAsyncPasswordsAndTiming:
    @pytest.mark.asyncio
    async def test_async_password_roundtrip_and_dummy_verify(self, tmp_path: Path) -> None:
        h = await hash_password_async("MyStr0ngP@ss!")
        assert await verify_password_async("MyStr0ngP@ss!", h) is True
        assert await verify_password_async("WrongPass", h) is False

        app = await _make_app(tmp_path)
        try:
            with patch(
                "pyferro2.server.auth_rpc.verify_password_async",
                new=AsyncMock(return_value=False),
            ) as mock_verify:
                s = Session(session_id="s-timing", data=app.guest_session_data)
                with pytest.raises(UnauthorizedError):
                    await app.router.call(
                        "auth.login", s, {"username": "does_not_exist", "password": "pw"}, db=app.db
                    )
                assert mock_verify.await_count == 1
        finally:
            await app.shutdown()


# ──────────────────────────────────────────────────────────────────────────────
# 1.4 IdempotencyStore
# ──────────────────────────────────────────────────────────────────────────────

class TestIdempotencyHardening:
    @pytest.mark.asyncio
    async def test_user_isolation_mismatch_inflight_and_cache_independent(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path, enable_cache=False)
        try:
            calls = 0
            gate = asyncio.Event()

            class Pay:
                @app.router.rpc_method(public=True)
                async def charge(amount: int) -> dict[str, Any]:
                    nonlocal calls
                    calls += 1
                    await gate.wait()
                    return {"seq": calls, "amount": amount}

            u1 = SessionData(user_id=1, username="u1", roles=frozenset({USER_ROLE}))
            u2 = SessionData(user_id=2, username="u2", roles=frozenset({USER_ROLE}))

            # Запускаем первый вызов u1 (in-flight)
            t1 = asyncio.create_task(
                app.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "Pay.charge",
                        "params": {"amount": 100},
                        "$idempotency_key": "k-1",
                    },
                    Session(session_id="s1", data=u1),
                )
            )
            await asyncio.sleep(0.01)

            # Параллельный запрос от u1 с тем же ключом -> ConflictError (-32009)
            r_conflict = orjson.loads(
                await app.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "Pay.charge",
                        "params": {"amount": 100},
                        "$idempotency_key": "k-1",
                    },
                    Session(session_id="s1b", data=u1),
                )
            )
            assert r_conflict["error"]["code"] == JsonRpcErrorCode.CONFLICT

            # Завершаем первый вызов
            gate.set()
            r1 = orjson.loads(await t1)
            assert r1["result"] == {"seq": 1, "amount": 100}

            # Повтор u1 с другими параметрами -> InvalidParamsError (-32602)
            r_mismatch = orjson.loads(
                await app.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "Pay.charge",
                        "params": {"amount": 999},
                        "$idempotency_key": "k-1",
                    },
                    Session(session_id="s1c", data=u1),
                )
            )
            assert r_mismatch["error"]["code"] == JsonRpcErrorCode.INVALID_PARAMS

            # Тот же ключ от u2 -> изолирован и выполняется заново!
            r2 = orjson.loads(
                await app.router.handle_packet(
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "Pay.charge",
                        "params": {"amount": 100},
                        "$idempotency_key": "k-1",
                    },
                    Session(session_id="s2", data=u2),
                )
            )
            assert r2["result"] == {"seq": 2, "amount": 100}
            assert calls == 2
        finally:
            await app.shutdown()


# ──────────────────────────────────────────────────────────────────────────────
# 1.5 Decimal & validate_types
# ──────────────────────────────────────────────────────────────────────────────

class TestDecimalAndTypeValidation:
    @pytest.mark.asyncio
    async def test_decimal_precision_and_spec_and_pagination(self, tmp_path: Path) -> None:
        spec = compile_model_spec(LedgerItem)
        amount_field = next(f for f in spec.fields if f.name == "amount")
        assert amount_field.type_name == "decimal"

        val = Decimal("123456789012345.67")
        assert orjson.loads(json_dumps({"amount": val}))["amount"] == "123456789012345.67"

        app = await _make_app(tmp_path)
        try:
            async with app.db.session() as db:
                db.add_all([
                    LedgerItem(code="A", amount=Decimal("100000.10")),
                    LedgerItem(code="B", amount=Decimal("200000.20")),
                    LedgerItem(code="C", amount=Decimal("300000.30")),
                ])
                await db.commit()

                p1 = await paginate_tabular(
                    db, LedgerItem, page=1, limit=2, sort_by="amount", order="desc"
                )
                amt_idx = p1["fields"].index("amount")
                assert p1["rows"][0][amt_idx] == "300000.30"
                assert isinstance(p1["rows"][0][amt_idx], str)
                assert p1["next_cursor"] is not None

                p2 = await paginate_tabular(
                    db, LedgerItem, cursor=p1["next_cursor"], limit=2, sort_by="amount", order="desc"
                )
                assert len(p2["rows"]) == 1
                assert p2["rows"][0][amt_idx] == "100000.10"
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_precompiled_validate_types(self) -> None:
        router = RpcRouter(validate_types=True)

        class Math:
            @router.rpc_method(public=True)
            async def check(
                flag: bool,
                count: int,
                ratio: float,
                amount: Decimal,
                uid: UUID,
                day: date,
                ts: datetime,
            ) -> dict[str, Any]:
                return {
                    "flag": flag,
                    "count": count,
                    "ratio": ratio,
                    "amount": amount,
                    "uid": uid,
                    "day": day,
                    "ts": ts,
                }

        s = Session(session_id="vt", data=SessionData.guest())
        valid = {
            "flag": True,
            "count": 5,
            "ratio": 1.5,
            "amount": "123456789012345.67",
            "uid": "550e8400-e29b-41d4-a716-446655440000",
            "day": "2026-12-21",
            "ts": "2026-12-21T10:30:00",
        }
        raw_ok = await router.handle_packet(
            {"jsonrpc": "2.0", "id": 1, "method": "Math.check", "params": valid}, s
        )
        res = orjson.loads(raw_ok)["result"]
        assert res["amount"] == "123456789012345.67"
        assert res["uid"] == "550e8400-e29b-41d4-a716-446655440000"

        for bad_patch in (
            {"flag": "false"},
            {"count": "123"},
            {"count": True},
            {"ratio": float("nan")},
            {"amount": 12.34},
            {"amount": True},
            {"amount": "NaN"},
        ):
            with pytest.raises(InvalidParamsError):
                await router.call("Math.check", s, {**valid, **bad_patch})


# ──────────────────────────────────────────────────────────────────────────────
# 1.6 RBAC, Error Sanitization & Cache Invalidation
# ──────────────────────────────────────────────────────────────────────────────

class TestRbacAndErrorSanitization:
    @pytest.mark.asyncio
    async def test_adm_users_and_adm_roles_cannot_escalate_to_admin(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path)
        try:
            super_admin = await _create_user(app, "root", roles=[admRole.admin.value])
            hr = await _create_user(app, "hr", roles=[admRole.adm_users.value])
            roles_mgr = await _create_user(app, "rm", roles=[admRole.adm_roles.value])
            regular = await _create_user(app, "emp", roles=[USER_ROLE])

            hr_s = Session(session_id="hr", data=hr.to_session_data())
            rm_s = Session(session_id="rm", data=roles_mgr.to_session_data())

            # adm_users не может создать admin или adm_*
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "admin.create_user", hr_s, {"username": "evil", "password": "pw", "roles": ["admin"]}, db=app.db
                )
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "admin.create_user", hr_s, {"username": "evil2", "password": "pw", "roles": ["adm_roles"]}, db=app.db
                )

            # adm_users не может назначить admin или изменить супер-админа
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "admin.set_user_roles", hr_s, {"user_id": regular.id, "roles": ["admin"]}, db=app.db
                )
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "admin.set_user_roles", hr_s, {"user_id": super_admin.id, "roles": ["user"]}, db=app.db
                )

            # adm_roles не может менять права системной роли admin
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "admin.set_role_permissions", rm_s, {"role_name": "admin", "permissions": []}, db=app.db
                )

            # Дубликат username не должен утечь как сырой traceback SQLAlchemy
            with pytest.raises(InvalidParamsError) as exc_info:
                await app.router.call(
                    "admin.create_user", hr_s, {"username": "emp", "password": "pw", "roles": ["user"]}, db=app.db
                )
            assert "UNIQUE constraint" not in str(exc_info.value)
            assert "SQL" not in str(exc_info.value)

            # disconnect_user сбрасывает L1-кэш пользователя
            cache_manager.put_entry("user:42:Foo.bar:{}", "Foo.bar", "user", 42, {"ok": 1}, set(), ttl_sec=60)
            await app.disconnect_user(42)
            assert "user:42:Foo.bar:{}" not in cache_manager._l1
        finally:
            await app.shutdown()


# ──────────────────────────────────────────────────────────────────────────────
# 1.7 Files, OAuth & Master Switches
# ──────────────────────────────────────────────────────────────────────────────

class TestFilesOAuthAndMasterSwitches:
    @pytest.mark.asyncio
    async def test_commit_upload_wrong_user_preserves_initiator_files(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path)
        try:
            owner = await _create_user(app, "owner")
            attacker = await _create_user(app, "attacker")
            tx = app.file_storage.init_upload(owner.id)

            async def _chunks():
                yield b"important-document"

            await app.file_storage.receive_stream(tx.folder_hash, "doc.txt", "text/plain", _chunks())

            async with app.db.session() as db:
                with pytest.raises(PermissionError):
                    await app.file_storage.commit_upload(db, tx.folder_hash, attacker.id)

                # Транзакция и файл владельца ДОЛЖНЫ остаться целыми!
                assert app.file_storage.get_transaction(tx.folder_hash) is not None
                records = await app.file_storage.commit_upload(db, tx.folder_hash, owner.id)
                assert len(records) == 1
                assert records[0].filename == "doc.txt"
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_strict_security_file_defaults_and_tx_limit(self, tmp_path: Path) -> None:
        from pyferro2.migrations.runner import run_migrations

        db_file = Database(f"sqlite+aiosqlite:///{tmp_path / 'sec_files.db'}")
        await run_migrations(db_file)
        storage = FileStorage(storage_dir=tmp_path / "storage", tmp_root=tmp_path / "tmp")
        app = PyFerroApp(db=db_file, file_storage=storage, secret_key=STRONG_SECRET, strict_security=True)
        await app.startup()
        try:
            user = await _create_user(app, "fuser")
            assert app.file_storage.default_file_public is False
            assert app.file_storage.max_file_token_ttl == 300

            s = Session(session_id="fu", data=user.to_session_data())
            tx = app.file_storage.init_upload(user.id)

            async def _chunks():
                yield b"priv"

            await app.file_storage.receive_stream(tx.folder_hash, "p.txt", "text/plain", _chunks())
            res = await app.router.call("files.commit", s, {"folder_hash": tx.folder_hash}, db=app.db)
            assert res["files"][0]["is_public"] is False

            # TTL ограничен сверху значением 300
            fid = res["files"][0]["id"]
            dl = await app.router.call(
                "files.get_download_token", s, {"file_id": fid, "ttl_seconds": 99999}, db=app.db
            )
            payload = app.token_manager.decode_token_payload(dl["token"])
            assert payload is not None
            assert payload["exp"] - payload["iat"] <= 300

            # Лимит активных транзакций на пользователя
            app.file_storage.max_active_tx_per_user = 1
            app.file_storage.init_upload(user.id)
            with pytest.raises(ValueError):
                app.file_storage.init_upload(user.id)
        finally:
            await app.shutdown()

    def test_oauth_defaults_and_verification_store_security(self) -> None:
        raw_defaults = str(DEFAULT_CONFIGS)
        assert "54878944" not in raw_defaults
        assert "agrita.ru" not in raw_defaults
        assert DEFAULT_CONFIGS["vk"]["is_enabled"] is False
        assert DEFAULT_CONFIGS["registration"]["config"]["allow_registration"] is False

        store = EmailVerificationStore(code_ttl_seconds=60)
        code = store.set_pending_registration("x@example.com", password="PlainTextPassword!", username="x")
        rec = store._pending["x@example.com"]
        assert "password" not in rec
        assert rec["password_hash"].startswith("scrypt$")
        verified = store.verify_code("x@example.com", code)
        assert verified is not None
        assert verified["password_hash"] == rec["password_hash"]

    @pytest.mark.asyncio
    async def test_oauth_unverified_email_csrf_and_secret_masking(self, tmp_path: Path) -> None:
        app = await _make_app(tmp_path)
        try:
            async with app.db.session() as db:
                await seed_auth_configs(db)
                y_cfg = (await db.execute(select(AuthConfig).where(AuthConfig.key == "yandex"))).scalar_one()
                y_cfg.is_enabled = True
                y_cfg.config = {"client_id": "cid", "client_secret": "TOP_SECRET", "redirect_uri": "https://app.test/cb"}
                await db.commit()

            await _create_user(app, "victim", email="victim@example.com")
            admin_u = await _create_user(app, "adm", roles=[admRole.admin.value])
            adm_s = Session(session_id="adm", data=admin_u.to_session_data())
            guest_s = Session(session_id="g", data=app.guest_session_data)

            # Маскирование секретов и сохранение при передаче "***"
            cfgs = await app.router.call("oauth.admin_get_all_configs", adm_s, {}, db=app.db)
            assert cfgs["yandex"]["config"]["client_secret"] == "***"
            await app.router.call(
                "oauth.admin_update_config", adm_s,
                {"key": "yandex", "is_enabled": True, "config": {"client_id": "cid2", "client_secret": "***", "redirect_uri": "https://app.test/cb"}},
                db=app.db,
            )
            async with app.db.session() as db:
                y_after = (await db.execute(select(AuthConfig).where(AuthConfig.key == "yandex"))).scalar_one()
                assert y_after.config["client_secret"] == "TOP_SECRET"
                assert y_after.config["client_id"] == "cid2"

            # Без state -> UnauthorizedError (CSRF)
            with pytest.raises(UnauthorizedError):
                await app.router.call("oauth.login", guest_s, {"provider": "yandex", "code": "abc"}, db=app.db)

            # Неподтверждённый email НЕ должен привязываться к существующему пользователю
            url_res = await app.router.call("oauth.get_auth_url", guest_s, {"provider": "yandex"}, db=app.db)
            unverified_profile = ExternalUserProfile(
                provider="yandex",
                provider_user_id="ext-1",
                email="victim@example.com",
                username="attacker_ya",
                display_name="Attacker",
                avatar_url="",
                raw_data={},
                email_verified=False,
            )
            with patch.object(PROVIDERS["yandex"], "authenticate", new=AsyncMock(return_value=unverified_profile)):
                with pytest.raises(ForbiddenError):  # регистрация выключена -> не привязан к victim!
                    await app.router.call(
                        "oauth.login", guest_s,
                        {"provider": "yandex", "code": "abc", "state": url_res["state"]},
                        db=app.db,
                    )
                # Повторное использование того же state отклоняется!
                with pytest.raises(UnauthorizedError):
                    await app.router.call(
                        "oauth.login", guest_s,
                        {"provider": "yandex", "code": "abc", "state": url_res["state"]},
                        db=app.db,
                    )
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_master_switches_and_policy_lock(self, tmp_path: Path) -> None:
        app = await _make_app(
            tmp_path,
            enable_oauth=False,
            enable_registration=False,
            enable_cache=False,
        )
        try:
            admin_u = await _create_user(app, "adm", roles=[admRole.admin.value])
            adm_s = Session(session_id="adm", data=admin_u.to_session_data())
            guest_s = Session(session_id="g", data=app.guest_session_data)

            pub = await app.router.call("system.get_public_config", guest_s, {}, db=app.db)
            assert pub["providers"] == []
            assert pub["oauth_enabled"] is False
            assert pub["oauth_locked"] is True
            assert pub["allow_registration"] is False
            assert pub["registration_locked"] is True
            assert pub["cache_enabled"] is False
            assert pub["cache_locked"] is True

            with pytest.raises(ForbiddenError):
                await app.router.call("oauth.get_auth_url", guest_s, {"provider": "yandex"}, db=app.db)
            with pytest.raises(ForbiddenError):
                await app.router.call("oauth.login", guest_s, {"provider": "yandex", "code": "x"}, db=app.db)
            with pytest.raises(ForbiddenError):
                await app.router.call("auth.register", guest_s, {"email": "a@b.c", "password": "password123"}, db=app.db)
            with pytest.raises(ForbiddenError):
                await app.router.call("auth.verify_email_code", guest_s, {"email": "a@b.c", "code": "123456"}, db=app.db)

            st_cb, _, _, _ = await call_rsgi_http(app, "GET", "/auth/callback")
            assert st_cb == 403

            # Нельзя включить из админ-RPC, когда заблокировано политикой приложения
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "oauth.admin_update_config", adm_s, {"key": "oauth", "is_enabled": True, "config": {}}, db=app.db
                )
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "oauth.admin_update_config", adm_s,
                    {"key": "registration", "is_enabled": True, "config": {"allow_registration": True}},
                    db=app.db,
                )
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "cache.save_settings", adm_s, {"config": {"enabled": True}, "rules": []}, db=app.db
                )

            c_settings = await app.router.call("cache.get_settings", adm_s, {}, db=app.db)
            assert c_settings["policy_locked"] is True
            assert c_settings["config"]["enabled"] is False
        finally:
            await app.shutdown()


# ──────────────────────────────────────────────────────────────────────────────
# 1.8 PG Pool Defaults & Strict Migrations Startup
# ──────────────────────────────────────────────────────────────────────────────

class TestDatabaseDefaultsAndStrictStartup:
    def test_postgres_pool_defaults(self) -> None:
        fake_engine = MagicMock()
        fake_engine.sync_engine = MagicMock()
        with patch("pyferro2.db.engine.create_async_engine", return_value=fake_engine) as mock_create:
            Database("postgresql+asyncpg://user:pass@localhost/db")
            _, kwargs = mock_create.call_args
            assert kwargs["pool_pre_ping"] is True
            assert kwargs["pool_recycle"] == 1800
            assert kwargs["pool_size"] == 20
            assert kwargs["max_overflow"] == 10
            assert kwargs["pool_timeout"] == 30

    @pytest.mark.asyncio
    async def test_strict_startup_fails_on_pending_migrations(self, tmp_path: Path) -> None:
        db = Database(f"sqlite+aiosqlite:///{tmp_path / 'strict.db'}")
        app = PyFerroApp(
            db=db,
            secret_key=STRONG_SECRET,
            auto_create_tables=False,
            fail_on_pending_migrations=True,
        )
        try:
            with pytest.raises(RuntimeError, match="неприменённые миграции"):
                await app.startup()
        finally:
            await db.close()
