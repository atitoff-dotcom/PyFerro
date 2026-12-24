"""
Плагин журнала аудита RPC-вызовов (`pyferro2/plugins/audit_log.py`).

- Пишет события в `pf_audit_log` и/или в structured JSON-логгер `pyferro.audit`.
- Автоматически маскирует чувствительные поля (`password`, `token`, `secret`, `cvv`, `pin`, `card_number` и др.).
- По умолчанию записывает мутации, auth/admin-методы и любые отказы доступа (`Unauthorized`/`Forbidden`/`RateLimit`).
- Предоставляет read-only `table_view` с поиском и пагинацией внутри карточки плагина.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
import logging
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Integer, String, Text, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from pyferro2.core.json import json_dumps_str
from pyferro2.core.plugin import PluginTableView, PyFerroPlugin, SettingField
from pyferro2.db.base import Base, _utc_now
from pyferro2.rpc.errors import ForbiddenError, RateLimitError, RpcError, UnauthorizedError
from pyferro2.rpc.router import RpcContext

if TYPE_CHECKING:
    from pyferro2.server.app import PyFerroApp

audit_logger = logging.getLogger("pyferro.audit")

DEFAULT_REDACT_FIELDS: tuple[str, ...] = (
    "password",
    "token",
    "refresh_token",
    "secret",
    "cvv",
    "pin",
    "card_number",
    "api_key",
    "client_secret",
    "bot_token",
)
DEFAULT_EXCLUDE_METHODS: tuple[str, ...] = (
    "system.ping",
    "auth.me",
    "plugins.table_query",
)
_READ_HINTS = (".get", ".list", ".read", ".status", ".schemas", ".sessions", ".search", ".find", ".fetch")


def _redact_obj(obj: Any, needles: tuple[str, ...]) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if any(n in kl for n in needles):
                out[str(k)] = "***"
            else:
                out[str(k)] = _redact_obj(v, needles)
        return out
    if isinstance(obj, (list, tuple)):
        return [_redact_obj(item, needles) for item in obj]
    return obj


def redact_params(params: Any, redact_fields: Iterable[str], max_len: int = 2000) -> str:
    """Маскирует секретные ключи в параметрах и сериализует компактный JSON."""
    if params is None:
        return ""
    needles = tuple(f.lower().strip() for f in redact_fields if f and f.strip())
    redacted = _redact_obj(params, needles) if needles else params
    try:
        text = json_dumps_str(redacted)
    except Exception:
        text = str(redacted)
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def _looks_like_read(method_name: str) -> bool:
    ml = method_name.lower()
    return any(ml.endswith(h) or (h + "_") in ml for h in _READ_HINTS)


class AuditLogRecord(Base):
    """Запись журнала аудита (`pf_audit_log`)."""

    __tablename__ = "pf_audit_log"

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        index=True,
        nullable=False,
    )
    user_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    username: Mapped[str] = mapped_column(String(100), default="", server_default="", nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), default="", server_default="", nullable=False)
    client_ip: Mapped[str] = mapped_column(String(64), default="", server_default="", nullable=False)
    transport: Mapped[str] = mapped_column(String(16), default="", server_default="", nullable=False)
    method_name: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    error_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    params_summary: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)


class AuditLogPlugin(PyFerroPlugin):
    """Официальный плагин аудита действий пользователей и отказов доступа."""

    name = "audit_log"
    title = "Журнал аудита"
    description = "Логирование мутаций, auth/admin-методов и отказов доступа с маскированием секретов."
    settings_schema = (
        SettingField(name="store_in_db", type="bool", label="Писать в pf_audit_log", default=True, mode="live"),
        SettingField(name="log_to_logger", type="bool", label="Писать в логгер pyferro.audit", default=True, mode="live"),
        SettingField(name="log_reads", type="bool", label="Логировать операции чтения", default=False, mode="live"),
        SettingField(name="include_methods", type="list[str]", label="Только методы (include)", default=[], mode="live"),
        SettingField(
            name="exclude_methods",
            type="list[str]",
            label="Исключить методы (exclude)",
            default=list(DEFAULT_EXCLUDE_METHODS),
            mode="live",
        ),
        SettingField(
            name="redact_fields",
            type="list[str]",
            label="Маскируемые поля",
            default=list(DEFAULT_REDACT_FIELDS),
            mode="live",
        ),
    )
    table_view = PluginTableView(
        title="Журнал аудита (pf_audit_log)",
        columns=(
            {"key": "created_at", "label": "Время"},
            {"key": "username", "label": "Пользователь"},
            {"key": "client_ip", "label": "IP"},
            {"key": "transport", "label": "Транспорт"},
            {"key": "method_name", "label": "Метод"},
            {"key": "status", "label": "Статус"},
            {"key": "error_code", "label": "Код"},
            {"key": "duration_ms", "label": "мс"},
            {"key": "params_summary", "label": "Параметры"},
        ),
    )

    def __init__(
        self,
        *,
        store_in_db: bool = True,
        log_to_logger: bool = True,
        log_reads: bool = False,
        include_methods: list[str] | None = None,
        exclude_methods: list[str] | None = None,
        redact_fields: list[str] | None = None,
        locked_fields: Iterable[str] | None = None,
    ) -> None:
        super().__init__(
            locked_fields=locked_fields,
            store_in_db=store_in_db,
            log_to_logger=log_to_logger,
            log_reads=log_reads,
            include_methods=list(include_methods or []),
            exclude_methods=list(DEFAULT_EXCLUDE_METHODS if exclude_methods is None else exclude_methods),
            redact_fields=list(DEFAULT_REDACT_FIELDS if redact_fields is None else redact_fields),
        )
        self._app: PyFerroApp | None = None

    def _should_log(self, method_name: str, is_denied: bool) -> bool:
        if is_denied:
            return True
        excludes = set(self._settings.get("exclude_methods") or ())
        if method_name in excludes:
            return False
        includes = set(self._settings.get("include_methods") or ())
        if includes:
            return method_name in includes
        if not self._settings.get("log_reads", False):
            if _looks_like_read(method_name) and not method_name.startswith(("auth.", "admin.", "oauth.")):
                return False
        return True

    async def _after_rpc(
        self,
        ctx: RpcContext,
        result: Any,
        error: BaseException | None,
        duration_ms: float,
    ) -> None:
        is_denied = isinstance(error, (UnauthorizedError, ForbiddenError, RateLimitError))
        if not self._should_log(ctx.method_name, is_denied):
            return

        if error is None:
            status = "ok"
            error_code: int | None = None
        elif is_denied:
            status = "denied"
            error_code = error.code
        elif isinstance(error, RpcError):
            status = "error"
            error_code = error.code
        else:
            status = "error"
            error_code = -32603

        summary = redact_params(ctx.params, self._settings.get("redact_fields") or DEFAULT_REDACT_FIELDS)
        sd = ctx.session_data
        dur_int = max(0, int(round(duration_ms)))

        if self._settings.get("log_to_logger", True):
            audit_logger.info(
                json_dumps_str({
                    "user_id": sd.user_id,
                    "username": sd.username,
                    "session_id": ctx.session.session_id,
                    "client_ip": ctx.client_ip,
                    "transport": ctx.transport,
                    "method": ctx.method_name,
                    "status": status,
                    "error_code": error_code,
                    "duration_ms": dur_int,
                    "params": summary,
                })
            )

        if self._app is not None and self._settings.get("store_in_db", True):
            async with self._app.db.session() as db:
                db.add(
                    AuditLogRecord(
                        user_id=sd.user_id,
                        username=sd.username,
                        session_id=ctx.session.session_id[:64],
                        client_ip=(ctx.client_ip or "")[:64],
                        transport=(ctx.transport or "")[:16],
                        method_name=ctx.method_name[:150],
                        status=status,
                        error_code=error_code,
                        duration_ms=dur_int,
                        params_summary=summary,
                    )
                )
                await db.commit()

    def setup(self, app: PyFerroApp) -> None:
        self._app = app
        app.router.add_after_hook(self._after_rpc)

    async def query_table(
        self,
        app: PyFerroApp,
        db: AsyncSession,
        *,
        search: str = "",
        page: int = 1,
        limit: int = 50,
    ) -> dict[str, Any]:
        stmt = select(AuditLogRecord)
        if search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                AuditLogRecord.method_name.ilike(term)
                | AuditLogRecord.username.ilike(term)
                | AuditLogRecord.client_ip.ilike(term)
                | AuditLogRecord.status.ilike(term)
                | AuditLogRecord.params_summary.ilike(term)
            )
        total = int((await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
        offset = (max(1, page) - 1) * limit
        rows = (
            await db.execute(stmt.order_by(AuditLogRecord.id.desc()).offset(offset).limit(limit))
        ).scalars().all()
        return {
            "total": total,
            "page": page,
            "items": [
                {
                    "id": r.id,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "user_id": r.user_id,
                    "username": r.username,
                    "session_id": r.session_id,
                    "client_ip": r.client_ip,
                    "transport": r.transport,
                    "method_name": r.method_name,
                    "status": r.status,
                    "error_code": r.error_code,
                    "duration_ms": r.duration_ms,
                    "params_summary": r.params_summary,
                }
                for r in rows
            ],
        }

    async def get_status(self, app: PyFerroApp) -> dict[str, Any]:
        total = 0
        denied = 0
        if self._settings.get("store_in_db", True):
            async with app.db.session() as db:
                total = int((await db.execute(select(func.count()).select_from(AuditLogRecord))).scalar() or 0)
                denied = int(
                    (
                        await db.execute(
                            select(func.count())
                            .select_from(AuditLogRecord)
                            .where(AuditLogRecord.status == "denied")
                        )
                    ).scalar()
                    or 0
                )
        return {
            "total_entries": total,
            "denied_entries": denied,
            "store_in_db": bool(self._settings.get("store_in_db", True)),
            "log_reads": bool(self._settings.get("log_reads", False)),
        }
