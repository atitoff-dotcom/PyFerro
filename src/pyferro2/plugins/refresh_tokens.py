"""
Плагин refresh-токенов с ротацией, grace window и reuse detection (`pyferro2/plugins/refresh_tokens.py`).

Обеспечивает комфортную долгую работу без «выкидывания» посреди формы:
- Короткий access JWT (по умолчанию 15 мин).
- Refresh-токен в куке `ferro_refresh` (`HttpOnly; SameSite=Strict; Path=/rpc[; Secure]`, JS её не видит).
- Ротация при каждом `auth.refresh` + grace window (`grace_window_sec`, защита от гонки вкладок).
- Reuse detection: повторное использование прокрученного токена после grace window
  отзывает ВСЮ цепочку `family_id`, инкрементирует `User.token_version` и отключает пользователя.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
import hashlib
from http.cookies import SimpleCookie
import logging
import secrets
import time
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Integer, String, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from pyferro2.auth.models import User
from pyferro2.core.bus import EVENT_USER_DISCONNECT
from pyferro2.core.constants import USER_ROLE, admRole
from pyferro2.core.plugin import PluginAction, PluginTableView, PyFerroPlugin, SettingField
from pyferro2.core.session import Session
from pyferro2.core.session_data import SessionData
from pyferro2.db.base import Base, _utc_now
from pyferro2.rpc.errors import ForbiddenError, NotFoundError, UnauthorizedError
from pyferro2.rpc.router import RpcContext, current_rpc_scope
from pyferro2.server.auth_rpc import serialize_session_data

if TYPE_CHECKING:
    from pyferro2.server.app import PyFerroApp

logger = logging.getLogger("pyferro.plugins.refresh_tokens")

REFRESH_COOKIE_NAME = "ferro_refresh"
_LOGIN_METHODS = frozenset({"auth.login", "auth.register", "auth.verify_email_code", "oauth.login"})
_AUTH_ROLES = (USER_ROLE, admRole.admin.value)


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _extract_header(scope: Any, name: str) -> str:
    headers = getattr(scope, "headers", None)
    if headers is None and isinstance(scope, dict):
        headers = scope.get("headers")
    if headers is None:
        return ""
    target = name.lower()
    if hasattr(headers, "get"):
        val = headers.get(target)
        if val is None:
            val = headers.get(name)
        return str(val or "")
    if isinstance(headers, list):
        for k, v in headers:
            ks = k.decode("latin-1").lower() if isinstance(k, bytes) else str(k).lower()
            if ks == target:
                return v.decode("latin-1") if isinstance(v, bytes) else str(v)
    return ""


def _extract_refresh_cookie(scope: Any) -> str | None:
    if scope is None:
        return None
    raw_cookie = _extract_header(scope, "cookie")
    if not raw_cookie:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(raw_cookie)
        if REFRESH_COOKIE_NAME in cookie:
            val = cookie[REFRESH_COOKIE_NAME].value.strip()
            return val or None
    except Exception:
        pass
    return None


def _set_scope_directive(scope: Any, directive: tuple[str, str, int]) -> None:
    if scope is None:
        return
    if isinstance(scope, dict):
        scope["_pf_refresh_cookie"] = directive
    else:
        try:
            setattr(scope, "_pf_refresh_cookie", directive)
        except Exception:
            pass
        if hasattr(scope, "__setitem__"):
            try:
                scope["_pf_refresh_cookie"] = directive
            except Exception:
                pass


def _pop_scope_directive(scope: Any) -> tuple[str, str, int] | None:
    if scope is None:
        return None
    if isinstance(scope, dict):
        return scope.pop("_pf_refresh_cookie", None)
    val = getattr(scope, "_pf_refresh_cookie", None)
    if val is not None:
        try:
            delattr(scope, "_pf_refresh_cookie")
        except Exception:
            pass
        return val
    if hasattr(scope, "get"):
        return scope.get("_pf_refresh_cookie")
    return None


class RefreshTokenRecord(Base):
    """Запись refresh-токена и цепочки сессии (`pf_refresh_tokens`)."""

    __tablename__ = "pf_refresh_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    family_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    expires_at: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    idle_expires_at: Mapped[int] = mapped_column(Integer, nullable=False)
    rotated_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revoked_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ip: Mapped[str] = mapped_column(String(64), default="", server_default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), default="", server_default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        nullable=False,
    )


class RefreshTokenPlugin(PyFerroPlugin):
    """Официальный плагин refresh-токенов с ротацией и reuse detection."""

    name = "refresh_tokens"
    title = "Refresh-токены и сессии"
    description = "Короткий access JWT + HttpOnly refresh-cookie с ротацией, grace window и reuse detection."
    settings_schema = (
        SettingField(
            name="access_ttl",
            type="int",
            label="TTL access-токена (сек)",
            default=900,
            mode="live",
            min=60,
            max=86400,
        ),
        SettingField(
            name="idle_ttl",
            type="int",
            label="Idle TTL сессии (сек)",
            default=3600,
            mode="live",
            min=60,
            max=2_592_000,
        ),
        SettingField(
            name="absolute_ttl",
            type="int",
            label="Абсолютный TTL сессии (сек)",
            default=43200,
            mode="live",
            min=300,
            max=31_536_000,
        ),
        SettingField(
            name="grace_window_sec",
            type="int",
            label="Grace window при гонке вкладок (сек)",
            default=10,
            mode="live",
            min=0,
            max=120,
        ),
    )
    table_view = PluginTableView(
        title="Активные сессии",
        columns=(
            {"key": "id", "label": "ID"},
            {"key": "user_id", "label": "User ID"},
            {"key": "family_id", "label": "Семейство"},
            {"key": "ip", "label": "IP"},
            {"key": "user_agent", "label": "User-Agent"},
            {"key": "expires_at", "label": "Истекает"},
        ),
    )

    def __init__(
        self,
        *,
        access_ttl: int = 900,
        idle_ttl: int = 3600,
        absolute_ttl: int = 43200,
        grace_window_sec: int = 10,
        locked_fields: Iterable[str] | None = None,
    ) -> None:
        super().__init__(
            locked_fields=locked_fields,
            access_ttl=access_ttl,
            idle_ttl=idle_ttl,
            absolute_ttl=absolute_ttl,
            grace_window_sec=grace_window_sec,
        )
        self._app: PyFerroApp | None = None
        self.reuse_detections: int = 0
        self.actions = (
            PluginAction(
                name="purge_expired",
                label="Очистить истёкшие сессии",
                handler=self._action_purge_expired,
            ),
            PluginAction(
                name="revoke_family",
                label="Отозвать сессию по family_id",
                confirm="Завершить выбранную цепочку сессий?",
                danger=True,
                handler=self._action_revoke_family,
            ),
        )

    def apply_settings(self, cfg: dict[str, Any]) -> None:
        super().apply_settings(cfg)
        if self._app is not None and "access_ttl" in cfg:
            self._app.token_manager.default_ttl = int(cfg["access_ttl"])

    async def _issue_refresh_record(
        self,
        db: AsyncSession,
        user_id: int,
        *,
        ip: str = "",
        user_agent: str = "",
        family_id: str | None = None,
        abs_expires_at: int | None = None,
    ) -> tuple[str, RefreshTokenRecord]:
        now = int(time.time())
        raw = secrets.token_urlsafe(32)
        abs_exp = abs_expires_at if abs_expires_at is not None else (now + int(self._settings["absolute_ttl"]))
        idle_exp = min(abs_exp, now + int(self._settings["idle_ttl"]))
        rec = RefreshTokenRecord(
            token_hash=_hash_token(raw),
            user_id=int(user_id),
            family_id=family_id or secrets.token_hex(16),
            expires_at=abs_exp,
            idle_expires_at=idle_exp,
            ip=(ip or "")[:64],
            user_agent=(user_agent or "")[:255],
        )
        db.add(rec)
        await db.commit()
        return raw, rec

    async def _revoke_family(self, db: AsyncSession, family_id: str, now: int | None = None) -> int:
        ts = int(time.time()) if now is None else int(now)
        res = await db.execute(
            update(RefreshTokenRecord)
            .where(RefreshTokenRecord.family_id == family_id, RefreshTokenRecord.revoked_at.is_(None))
            .values(revoked_at=ts)
        )
        await db.commit()
        return int(res.rowcount or 0)

    async def _revoke_user_families(self, db: AsyncSession, user_id: int) -> int:
        ts = int(time.time())
        res = await db.execute(
            update(RefreshTokenRecord)
            .where(RefreshTokenRecord.user_id == int(user_id), RefreshTokenRecord.revoked_at.is_(None))
            .values(revoked_at=ts)
        )
        await db.commit()
        return int(res.rowcount or 0)

    def _public_config(self) -> dict[str, Any]:
        return {
            "refresh_tokens_enabled": True,
            "access_ttl": int(self._settings["access_ttl"]),
        }

    def _cookie_hook(
        self,
        scope: Any,
        req_method: str,
        result: dict[str, Any] | None,
        headers: list[tuple[str, str]],
        is_secure: bool,
        samesite: str,
    ) -> None:
        directive = _pop_scope_directive(scope)
        if directive is None:
            return
        action, raw_token, max_age = directive
        sec_attr = "; Secure" if is_secure else ""
        if action == "set" and raw_token and "\r" not in raw_token and "\n" not in raw_token:
            headers.append((
                "set-cookie",
                f"{REFRESH_COOKIE_NAME}={raw_token}; Path=/rpc; HttpOnly; SameSite=Strict; Max-Age={int(max_age)}{sec_attr}",
            ))
        elif action == "clear":
            headers.append((
                "set-cookie",
                f"{REFRESH_COOKIE_NAME}=; Path=/rpc; HttpOnly; SameSite=Strict; Max-Age=0{sec_attr}",
            ))

    async def _after_rpc_hook(
        self,
        ctx: RpcContext,
        result: Any,
        error: BaseException | None,
        duration_ms: float,
    ) -> None:
        if self._app is None or error is not None:
            return
        if ctx.method_name in _LOGIN_METHODS and isinstance(result, dict) and isinstance(result.get("user"), dict):
            uid = result["user"].get("user_id")
            if isinstance(uid, int) and uid > 0:
                ua = _extract_header(ctx.scope, "user-agent")
                async with self._app.db.session() as db:
                    raw, rec = await self._issue_refresh_record(
                        db, uid, ip=ctx.client_ip, user_agent=ua
                    )
                max_age = max(1, rec.expires_at - int(time.time()))
                _set_scope_directive(ctx.scope, ("set", raw, max_age))
            return

        if ctx.method_name == "auth.logout":
            raw_cookie = _extract_refresh_cookie(ctx.scope)
            if raw_cookie:
                t_hash = _hash_token(raw_cookie)
                async with self._app.db.session() as db:
                    row = (
                        await db.execute(
                            select(RefreshTokenRecord.family_id).where(RefreshTokenRecord.token_hash == t_hash)
                        )
                    ).scalar_one_or_none()
                    if row:
                        await self._revoke_family(db, row)
            _set_scope_directive(ctx.scope, ("clear", "", 0))

    async def _on_bus_event(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._app is None or event_type != EVENT_USER_DISCONNECT:
            return
        uid = payload.get("user_id")
        if isinstance(uid, int) and uid > 0:
            try:
                async with self._app.db.session() as db:
                    await self._revoke_user_families(db, uid)
            except Exception:
                logger.exception("Failed revoking refresh families on disconnect for user_id=%s", uid)

    def setup(self, app: PyFerroApp) -> None:
        self._app = app
        app.token_manager.default_ttl = int(self._settings["access_ttl"])
        app.auth_cookie_methods.add("auth.refresh")
        app.auth_cookie_methods.add("auth.logout_all")
        app.register_public_config_provider(self._public_config)
        app.register_auth_cookie_hook(self._cookie_hook)
        app.router.add_after_hook(self._after_rpc_hook)

        plugin = self

        class auth:
            @app.router.rpc_method(public=True)
            async def refresh(
                session: Session,
                db: AsyncSession,
                refresh_token: str | None = None,
            ) -> dict[str, Any]:
                scope = current_rpc_scope.get()
                raw = _extract_refresh_cookie(scope) or (refresh_token.strip() if refresh_token else None)
                if not raw:
                    raise UnauthorizedError("Отсутствует refresh-токен")

                now = int(time.time())
                t_hash = _hash_token(raw)
                rec = (
                    await db.execute(
                        select(RefreshTokenRecord).where(RefreshTokenRecord.token_hash == t_hash)
                    )
                ).scalar_one_or_none()
                if rec is None:
                    _set_scope_directive(scope, ("clear", "", 0))
                    raise UnauthorizedError("Недействительный refresh-токен")

                if rec.revoked_at is not None or now >= rec.expires_at or now >= rec.idle_expires_at:
                    _set_scope_directive(scope, ("clear", "", 0))
                    raise UnauthorizedError("Сессия истекла или была отозвана")

                user = (await db.execute(select(User).where(User.id == rec.user_id))).scalar_one_or_none()
                if user is None or not user.is_active:
                    await plugin._revoke_family(db, rec.family_id, now=now)
                    _set_scope_directive(scope, ("clear", "", 0))
                    raise UnauthorizedError("Учетная запись заблокирована или удалена")

                grace = int(plugin._settings["grace_window_sec"])
                access_ttl = int(plugin._settings["access_ttl"])

                if rec.rotated_at is not None:
                    if now - rec.rotated_at <= grace:
                        # Безопасный повтор в пределах grace window (гонка вкладок)
                        sd = user.to_session_data()
                        session.authenticate(sd)
                        new_access = app.token_manager.issue_token(
                            sd, ttl_seconds=access_ttl, token_version=user.token_version
                        )
                        return {
                            "token": new_access,
                            "user": serialize_session_data(sd),
                            "expires_in": access_ttl,
                            "grace": True,
                        }
                    # Reuse detection! Отзываем всю цепочку family_id и отключаем пользователя
                    plugin.reuse_detections += 1
                    await plugin._revoke_family(db, rec.family_id, now=now)
                    user.token_version = int(user.token_version or 1) + 1
                    await db.commit()
                    await app.disconnect_user(user.id)
                    _set_scope_directive(scope, ("clear", "", 0))
                    raise UnauthorizedError("Обнаружено повторное использование refresh-токена; сессия отозвана")

                # Штатная ротация
                rec.rotated_at = now
                ua = _extract_header(scope, "user-agent") or rec.user_agent
                new_raw, new_rec = await plugin._issue_refresh_record(
                    db,
                    user.id,
                    ip=rec.ip,
                    user_agent=ua,
                    family_id=rec.family_id,
                    abs_expires_at=rec.expires_at,
                )
                sd = user.to_session_data()
                session.authenticate(sd)
                new_access = app.token_manager.issue_token(
                    sd, ttl_seconds=access_ttl, token_version=user.token_version
                )
                max_age = max(1, new_rec.expires_at - now)
                _set_scope_directive(scope, ("set", new_raw, max_age))
                return {
                    "token": new_access,
                    "user": serialize_session_data(sd),
                    "expires_in": access_ttl,
                }

            @app.router.rpc_method(role=_AUTH_ROLES)
            async def sessions(session_data: SessionData, db: AsyncSession) -> list[dict[str, Any]]:
                now = int(time.time())
                rows = (
                    await db.execute(
                        select(RefreshTokenRecord)
                        .where(
                            RefreshTokenRecord.user_id == session_data.user_id,
                            RefreshTokenRecord.revoked_at.is_(None),
                            RefreshTokenRecord.rotated_at.is_(None),
                            RefreshTokenRecord.expires_at > now,
                            RefreshTokenRecord.idle_expires_at > now,
                        )
                        .order_by(RefreshTokenRecord.id.desc())
                    )
                ).scalars().all()
                return [
                    {
                        "id": r.id,
                        "family_id": r.family_id,
                        "ip": r.ip,
                        "user_agent": r.user_agent,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                        "expires_at": r.expires_at,
                        "idle_expires_at": r.idle_expires_at,
                    }
                    for r in rows
                ]

            @app.router.rpc_method(role=_AUTH_ROLES)
            async def revoke_session(
                session_data: SessionData,
                db: AsyncSession,
                family_id: str,
            ) -> dict[str, Any]:
                row = (
                    await db.execute(
                        select(RefreshTokenRecord).where(RefreshTokenRecord.family_id == family_id).limit(1)
                    )
                ).scalar_one_or_none()
                if row is None:
                    raise NotFoundError("Сессия не найдена")
                if not session_data.is_admin and row.user_id != session_data.user_id:
                    raise ForbiddenError("Нельзя отозвать чужую сессию")
                revoked = await plugin._revoke_family(db, family_id)
                return {"status": "revoked", "family_id": family_id, "count": revoked}

            @app.router.rpc_method(role=_AUTH_ROLES)
            async def logout_all(session: Session, db: AsyncSession) -> dict[str, Any]:
                uid = session.data.user_id
                if uid is not None:
                    await plugin._revoke_user_families(db, uid)
                    await db.execute(
                        update(User).where(User.id == uid).values(token_version=User.token_version + 1)
                    )
                    await db.commit()
                    await app.disconnect_user(uid)
                scope = current_rpc_scope.get()
                _set_scope_directive(scope, ("clear", "", 0))
                session.reset_to_guest()
                return {"status": "logged_out", "user": serialize_session_data(session.data)}

    async def on_startup(self, app: PyFerroApp) -> None:
        app.bus.subscribe(self._on_bus_event)

    async def _action_purge_expired(self, app: PyFerroApp, params: dict[str, Any]) -> dict[str, Any]:
        now = int(time.time())
        async with app.db.session() as db:
            res = await db.execute(
                delete(RefreshTokenRecord).where(
                    (RefreshTokenRecord.expires_at <= now) | (RefreshTokenRecord.revoked_at.is_not(None))
                )
            )
            await db.commit()
            return {"removed": int(res.rowcount or 0)}

    async def _action_revoke_family(self, app: PyFerroApp, params: dict[str, Any]) -> dict[str, Any]:
        family_id = str(params.get("family_id") or "").strip()
        if not family_id:
            return {"revoked": 0}
        async with app.db.session() as db:
            return {"revoked": await self._revoke_family(db, family_id)}

    async def query_table(
        self,
        app: PyFerroApp,
        db: AsyncSession,
        *,
        search: str = "",
        page: int = 1,
        limit: int = 50,
    ) -> dict[str, Any]:
        now = int(time.time())
        stmt = select(RefreshTokenRecord).where(
            RefreshTokenRecord.revoked_at.is_(None),
            RefreshTokenRecord.rotated_at.is_(None),
            RefreshTokenRecord.expires_at > now,
        )
        if search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                RefreshTokenRecord.ip.ilike(term)
                | RefreshTokenRecord.user_agent.ilike(term)
                | RefreshTokenRecord.family_id.ilike(term)
            )
        total = int((await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
        offset = (max(1, page) - 1) * limit
        rows = (await db.execute(stmt.order_by(RefreshTokenRecord.id.desc()).offset(offset).limit(limit))).scalars().all()
        return {
            "total": total,
            "page": page,
            "items": [
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "family_id": r.family_id,
                    "ip": r.ip,
                    "user_agent": r.user_agent,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "expires_at": r.expires_at,
                }
                for r in rows
            ],
        }

    async def get_status(self, app: PyFerroApp) -> dict[str, Any]:
        now = int(time.time())
        async with app.db.session() as db:
            active = int(
                (
                    await db.execute(
                        select(func.count())
                        .select_from(RefreshTokenRecord)
                        .where(
                            RefreshTokenRecord.revoked_at.is_(None),
                            RefreshTokenRecord.rotated_at.is_(None),
                            RefreshTokenRecord.expires_at > now,
                            RefreshTokenRecord.idle_expires_at > now,
                        )
                    )
                ).scalar()
                or 0
            )
        return {
            "active_sessions": active,
            "reuse_detections": self.reuse_detections,
            "access_ttl": int(self._settings["access_ttl"]),
            "idle_ttl": int(self._settings["idle_ttl"]),
            "absolute_ttl": int(self._settings["absolute_ttl"]),
            "grace_window_sec": int(self._settings["grace_window_sec"]),
        }
