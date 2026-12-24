"""
Плагин персистентной идемпотентности RPC-мутаций (`pyferro2/plugins/idempotency.py`).

Хранит ключи `$idempotency_key` в таблице `pf_idempotency` с атомарным захватом слота
до выполнения обработчика, защитой от параллельного дублирования (`ConflictError -32009`),
проверкой совпадения `params_hash` и периодической очисткой истёкших записей.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import datetime
import logging
import time
from typing import TYPE_CHECKING, Any

import orjson
from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from pyferro2.core.idempotency import IdempotencyAcquireResult
from pyferro2.core.json import json_dumps
from pyferro2.core.plugin import PluginAction, PyFerroPlugin, SettingField
from pyferro2.db.base import Base, _utc_now

if TYPE_CHECKING:
    from pyferro2.db.engine import Database
    from pyferro2.server.app import PyFerroApp

logger = logging.getLogger("pyferro.plugins.idempotency")


class IdempotencyRecord(Base):
    """Запись ключа идемпотентности (`pf_idempotency`)."""

    __tablename__ = "pf_idempotency"
    __table_args__ = (
        UniqueConstraint("user_id", "method_name", "idempotency_key", name="uq_pf_idempotency_scope"),
    )

    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    method_name: Mapped[str] = mapped_column(String(150), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    params_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        nullable=False,
    )
    expires_at: Mapped[int] = mapped_column(Integer, index=True, nullable=False)


class SqlIdempotencyStore:
    """SQL-хранилище идемпотентности (PostgreSQL + SQLite)."""

    def __init__(self, db: Database, *, ttl: int = 86400) -> None:
        self.db = db
        self.ttl: int = int(ttl)
        self.purged_total: int = 0

    @staticmethod
    def _norm_uid(user_id: int | None) -> int:
        # 0 — sentinel для гостей, чтобы UNIQUE-индекс работал атомарно и в SQLite, и в PostgreSQL
        return 0 if user_id is None else int(user_id)

    async def acquire(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
        params_hash: str,
    ) -> IdempotencyAcquireResult:
        uid = self._norm_uid(user_id)
        now = int(time.time())
        expires_at = now + self.ttl

        for _attempt in range(2):
            async with self.db.session() as sess:
                rec = IdempotencyRecord(
                    user_id=uid,
                    method_name=method_name,
                    idempotency_key=key,
                    params_hash=params_hash,
                    status="pending",
                    result_json=None,
                    expires_at=expires_at,
                )
                sess.add(rec)
                try:
                    await sess.commit()
                    return IdempotencyAcquireResult(status="acquired")
                except IntegrityError:
                    await sess.rollback()

                existing = (
                    await sess.execute(
                        select(IdempotencyRecord).where(
                            IdempotencyRecord.user_id == uid,
                            IdempotencyRecord.method_name == method_name,
                            IdempotencyRecord.idempotency_key == key,
                        )
                    )
                ).scalar_one_or_none()
                if existing is None:
                    continue
                if existing.expires_at <= now or existing.status == "failed":
                    await sess.delete(existing)
                    await sess.commit()
                    continue
                if existing.params_hash != params_hash:
                    return IdempotencyAcquireResult(status="mismatch")
                if existing.status == "pending":
                    return IdempotencyAcquireResult(status="pending")
                saved_result = (
                    orjson.loads(existing.result_json) if existing.result_json is not None else None
                )
                return IdempotencyAcquireResult(status="completed", result=saved_result)

        return IdempotencyAcquireResult(status="pending")

    async def complete(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
        result: Any,
    ) -> None:
        uid = self._norm_uid(user_id)
        encoded = json_dumps(result).decode("utf-8")
        expires_at = int(time.time()) + self.ttl
        async with self.db.session() as sess:
            row = (
                await sess.execute(
                    select(IdempotencyRecord).where(
                        IdempotencyRecord.user_id == uid,
                        IdempotencyRecord.method_name == method_name,
                        IdempotencyRecord.idempotency_key == key,
                    )
                )
            ).scalar_one_or_none()
            if row is not None:
                row.status = "completed"
                row.result_json = encoded
                row.expires_at = expires_at
                await sess.commit()

    async def fail(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
    ) -> None:
        uid = self._norm_uid(user_id)
        async with self.db.session() as sess:
            await sess.execute(
                delete(IdempotencyRecord).where(
                    IdempotencyRecord.user_id == uid,
                    IdempotencyRecord.method_name == method_name,
                    IdempotencyRecord.idempotency_key == key,
                )
            )
            await sess.commit()

    async def purge_expired(self, now: int | None = None) -> int:
        ts = int(time.time()) if now is None else int(now)
        async with self.db.session() as sess:
            res = await sess.execute(
                delete(IdempotencyRecord).where(IdempotencyRecord.expires_at <= ts)
            )
            await sess.commit()
            removed = int(res.rowcount or 0)
            self.purged_total += removed
            return removed


PostgresIdempotencyStore = SqlIdempotencyStore


class PersistentIdempotencyPlugin(PyFerroPlugin):
    """Официальный плагин персистентной идемпотентности поверх `pf_idempotency`."""

    name = "idempotency"
    title = "Персистентная идемпотентность"
    description = "Хранение ключей $idempotency_key в БД с защитой от дублей между воркерами и рестартами."
    settings_schema = (
        SettingField(
            name="ttl",
            type="int",
            label="TTL ключа (сек)",
            default=86400,
            mode="live",
            min=60,
            max=2_592_000,
        ),
        SettingField(
            name="sweep_interval_sec",
            type="int",
            label="Интервал автоочистки (сек)",
            default=300,
            mode="live",
            min=10,
            max=86400,
        ),
    )

    def __init__(
        self,
        *,
        ttl: int = 86400,
        sweep_interval_sec: int = 300,
        locked_fields: Iterable[str] | None = None,
    ) -> None:
        super().__init__(
            locked_fields=locked_fields,
            ttl=ttl,
            sweep_interval_sec=sweep_interval_sec,
        )
        self.store: SqlIdempotencyStore | None = None
        self._sweep_task: asyncio.Task[None] | None = None
        self.actions = (
            PluginAction(
                name="purge_expired",
                label="Очистить истёкшие ключи",
                description="Удалить записи с истёкшим сроком жизни из pf_idempotency.",
                handler=self._action_purge_expired,
            ),
        )

    def apply_settings(self, cfg: dict[str, Any]) -> None:
        super().apply_settings(cfg)
        if self.store is not None and "ttl" in cfg:
            self.store.ttl = int(cfg["ttl"])

    def setup(self, app: PyFerroApp) -> None:
        self.store = SqlIdempotencyStore(app.db, ttl=int(self._settings["ttl"]))
        app.idempotency_store = self.store

    async def _sweep_loop(self) -> None:
        while True:
            interval = max(10, int(self._settings["sweep_interval_sec"]))
            await asyncio.sleep(interval)
            if self.store is not None:
                try:
                    await self.store.purge_expired()
                except Exception:
                    logger.exception("Error sweeping expired idempotency keys")

    async def on_startup(self, app: PyFerroApp) -> None:
        if self._sweep_task is None or self._sweep_task.done():
            self._sweep_task = asyncio.create_task(self._sweep_loop())

    async def on_shutdown(self, app: PyFerroApp) -> None:
        if self._sweep_task is not None:
            self._sweep_task.cancel()
            try:
                await self._sweep_task
            except (asyncio.CancelledError, Exception):
                pass
            self._sweep_task = None

    async def _action_purge_expired(self, app: PyFerroApp, params: dict[str, Any]) -> dict[str, Any]:
        if self.store is None:
            return {"removed": 0}
        removed = await self.store.purge_expired()
        return {"removed": removed}

    async def get_status(self, app: PyFerroApp) -> dict[str, Any]:
        now = int(time.time())
        async with app.db.session() as sess:
            total = int(
                (
                    await sess.execute(
                        select(func.count()).select_from(IdempotencyRecord).where(IdempotencyRecord.expires_at > now)
                    )
                ).scalar()
                or 0
            )
            pending = int(
                (
                    await sess.execute(
                        select(func.count())
                        .select_from(IdempotencyRecord)
                        .where(IdempotencyRecord.expires_at > now, IdempotencyRecord.status == "pending")
                    )
                ).scalar()
                or 0
            )
        return {
            "active_keys": total,
            "pending_keys": pending,
            "completed_keys": max(0, total - pending),
            "ttl": int(self._settings["ttl"]),
            "purged_total": self.store.purged_total if self.store else 0,
        }
