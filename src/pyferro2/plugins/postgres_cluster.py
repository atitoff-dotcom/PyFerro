"""
Плагин мультиворкерного кластера поверх PostgreSQL LISTEN/NOTIFY (`pyferro2/plugins/postgres_cluster.py`).

Без Redis и новых обязательных зависимостей:
- `PostgresBus` — распределённая шина `ClusterBus` поверх выделенного LISTEN-соединения PG и `pg_notify`.
- Авто-переподключение с экспоненциальным backoff; при каждом реконнекте сбрасывает L1-кэши и
  перечитывает права гостя (защита от пропущенных во время обрыва `revoke_user`).
- `PostgresUploadTxStore` (`pf_upload_tx`) — общая видимость двухфазных загрузок между воркерами.
- Защита сидинга на старте через `pg_advisory_lock`.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from pathlib import Path
import re
import secrets
import time
from typing import TYPE_CHECKING, Any

import orjson
from sqlalchemy import DateTime, Integer, String, Text, delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from pyferro2.auth.seeder import load_guest_session_data
from pyferro2.cache.manager import cache_manager
from pyferro2.core.bus import BusHandler, check_bus_payload_size
from pyferro2.core.json import json_dumps
from pyferro2.core.plugin import PyFerroPlugin, SettingField
from pyferro2.db.base import Base, _utc_now
from pyferro2.files.storage import UploadTransaction

if TYPE_CHECKING:
    from pyferro2.db.engine import Database
    from pyferro2.server.app import PyFerroApp

logger = logging.getLogger("pyferro.plugins.postgres_cluster")

_CHANNEL_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")
DEFAULT_CHANNEL = "pf_cluster_events"
DEFAULT_ADVISORY_LOCK_ID = 2_050_001


class UploadTxRecord(Base):
    """Общая таблица транзакций двухфазной загрузки файлов (`pf_upload_tx`)."""

    __tablename__ = "pf_upload_tx"

    id = None  # type: ignore[assignment]
    folder_hash: Mapped[str] = mapped_column(String(64), primary_key=True, nullable=False)
    creator_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    files_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        server_default=func.now(),
        nullable=False,
    )
    expires_at: Mapped[int] = mapped_column(Integer, index=True, nullable=False)


class PostgresUploadTxStore:
    """Персистентное SQL-хранилище транзакций загрузки для мультиворкерной работы."""

    def __init__(self, db: Database, tmp_root: Path, default_ttl: int = 1800) -> None:
        self.db = db
        self.tmp_root = Path(tmp_root)
        self.default_ttl = int(default_ttl)

    def _to_tx(self, row: UploadTxRecord) -> UploadTransaction:
        try:
            files = orjson.loads(row.files_json) if row.files_json else {}
        except Exception:
            files = {}
        if row.created_at is not None:
            dt = row.created_at if row.created_at.tzinfo is not None else row.created_at.replace(tzinfo=timezone.utc)
            created_ts = dt.timestamp()
        else:
            created_ts = time.time()
        return UploadTransaction(
            folder_hash=row.folder_hash,
            creator_id=row.creator_id,
            tmp_dir=self.tmp_root / row.folder_hash,
            files=files if isinstance(files, dict) else {},
            created_at=created_ts,
        )

    async def put_async(self, tx: UploadTransaction) -> None:
        encoded = json_dumps(tx.files).decode("utf-8")
        expires_at = int(tx.created_at + self.default_ttl)
        async with self.db.session() as sess:
            row = (
                await sess.execute(
                    select(UploadTxRecord).where(UploadTxRecord.folder_hash == tx.folder_hash)
                )
            ).scalar_one_or_none()
            if row is None:
                sess.add(
                    UploadTxRecord(
                        folder_hash=tx.folder_hash,
                        creator_id=tx.creator_id,
                        files_json=encoded,
                        expires_at=expires_at,
                    )
                )
            else:
                row.creator_id = tx.creator_id
                row.files_json = encoded
                row.expires_at = expires_at
            await sess.commit()

    async def get_async(self, folder_hash: str) -> UploadTransaction | None:
        async with self.db.session() as sess:
            row = (
                await sess.execute(
                    select(UploadTxRecord).where(UploadTxRecord.folder_hash == folder_hash)
                )
            ).scalar_one_or_none()
            return self._to_tx(row) if row is not None else None

    async def pop_async(self, folder_hash: str) -> UploadTransaction | None:
        async with self.db.session() as sess:
            row = (
                await sess.execute(
                    select(UploadTxRecord).where(UploadTxRecord.folder_hash == folder_hash)
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            tx = self._to_tx(row)
            await sess.delete(row)
            await sess.commit()
            return tx

    async def count_for_user_async(self, creator_id: int | None) -> int:
        async with self.db.session() as sess:
            stmt = select(func.count()).select_from(UploadTxRecord)
            if creator_id is None:
                stmt = stmt.where(UploadTxRecord.creator_id.is_(None))
            else:
                stmt = stmt.where(UploadTxRecord.creator_id == creator_id)
            return int((await sess.execute(stmt)).scalar() or 0)

    async def sweep_expired_async(
        self, ttl_seconds: float, now: float | None = None
    ) -> list[UploadTransaction]:
        ts = int(time.time() if now is None else now)
        async with self.db.session() as sess:
            rows = (
                await sess.execute(select(UploadTxRecord).where(UploadTxRecord.expires_at <= ts))
            ).scalars().all()
            if not rows:
                return []
            expired = [self._to_tx(r) for r in rows]
            await sess.execute(delete(UploadTxRecord).where(UploadTxRecord.expires_at <= ts))
            await sess.commit()
            return expired

    # Синхронные заглушки для совместимости с протоколом UploadTransactionStore
    def put(self, tx: UploadTransaction) -> None:
        raise RuntimeError("Используйте async-методы FileStorage (init_upload_async / commit_upload)")

    def get(self, folder_hash: str) -> UploadTransaction | None:
        raise RuntimeError("Используйте get_transaction_async")

    def pop(self, folder_hash: str) -> UploadTransaction | None:
        raise RuntimeError("Используйте commit_upload / rollback_upload_async")

    def count_for_user(self, creator_id: int | None) -> int:
        return 0

    def sweep_expired(self, ttl_seconds: float, now: float | None = None) -> list[UploadTransaction]:
        return []


class PostgresBus:
    """
    Распределённая шина `ClusterBus` поверх PostgreSQL `LISTEN` / `NOTIFY`.
    Поддерживает инъекцию `connect_fn` и `notify_fn` для детерминированного тестирования.
    """

    is_distributed: bool = True

    def __init__(
        self,
        db: Database,
        *,
        channel: str = DEFAULT_CHANNEL,
        reconnect_max_delay: float = 30.0,
        on_reconnect: Callable[[], Awaitable[None]] | None = None,
        notify_fn: Callable[[str, str], Awaitable[None]] | None = None,
        connect_fn: Callable[[str, Callable[[str], None]], Awaitable[Any]] | None = None,
    ) -> None:
        if not _CHANNEL_RE.fullmatch(channel):
            raise ValueError(f"Некорректное имя канала LISTEN/NOTIFY: {channel!r}")
        self.db = db
        self.channel = channel
        self.reconnect_max_delay = float(reconnect_max_delay)
        self.worker_id = secrets.token_hex(8)
        self._handlers: list[BusHandler] = []
        self._on_reconnect = on_reconnect
        self._notify_fn = notify_fn
        self._connect_fn = connect_fn
        self._listen_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.connected: bool = False
        self.reconnect_count: int = 0
        self.published_count: int = 0
        self.received_count: int = 0

    def subscribe(self, handler: BusHandler) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    async def _dispatch_local(self, event_type: str, payload: dict[str, Any]) -> None:
        for handler in list(self._handlers):
            await handler(event_type, payload)

    async def _on_raw_notification(self, raw_message: str) -> None:
        try:
            envelope = orjson.loads(raw_message)
        except Exception:
            logger.warning("Ignoring malformed PG NOTIFY message on channel '%s'", self.channel)
            return
        if not isinstance(envelope, dict):
            return
        if envelope.get("origin") == self.worker_id:
            return
        event_type = envelope.get("type")
        payload = envelope.get("payload")
        if isinstance(event_type, str) and isinstance(payload, dict):
            self.received_count += 1
            await self._dispatch_local(event_type, payload)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        envelope = {"origin": self.worker_id, "type": event_type, "payload": payload}
        raw = check_bus_payload_size(envelope).decode("utf-8")
        self.published_count += 1

        if self._notify_fn is not None:
            await self._notify_fn(self.channel, raw)
        elif self.db.url.startswith("postgres"):
            async with self.db.session() as sess:
                await sess.execute(
                    text("SELECT pg_notify(:ch, :msg)"),
                    {"ch": self.channel, "msg": raw},
                )
                await sess.commit()

        # Локальный воркер применяет событие сразу (свое сообщение по LISTEN игнорируется по origin)
        await self._dispatch_local(event_type, payload)

    async def _default_listen_once(self, on_message: Callable[[str], None]) -> None:
        if not self.db.url.startswith("postgres"):
            # На SQLite (dev/тесты) не пытаемся открывать PG LISTEN
            self.connected = False
            await self._stop_event.wait()
            return

        async with self.db.engine.connect() as conn:
            raw_sa_conn = await conn.get_raw_connection()
            driver_conn = getattr(raw_sa_conn, "driver_connection", None)
            if driver_conn is None or not hasattr(driver_conn, "add_listener"):
                raise RuntimeError("Для PostgresBus требуется драйвер asyncpg")

            def _pg_cb(_c: Any, _pid: int, _ch: str, msg: str) -> None:
                on_message(msg)

            await driver_conn.add_listener(self.channel, _pg_cb)
            try:
                while not self._stop_event.is_set():
                    await asyncio.sleep(5.0)
                    await conn.execute(text("SELECT 1"))
            finally:
                try:
                    await driver_conn.remove_listener(self.channel, _pg_cb)
                except Exception:
                    pass

    async def _listen_loop(self) -> None:
        loop = asyncio.get_running_loop()
        was_connected = False
        backoff = 0.5

        def _on_msg(msg: str) -> None:
            loop.create_task(self._on_raw_notification(msg))

        while not self._stop_event.is_set():
            try:
                if was_connected:
                    self.reconnect_count += 1
                    if self._on_reconnect is not None:
                        await self._on_reconnect()
                if self._connect_fn is not None:
                    self.connected = True
                    was_connected = True
                    backoff = 0.5
                    handle = await self._connect_fn(self.channel, _on_msg)
                    if asyncio.iscoroutine(handle):
                        await handle
                    else:
                        await self._stop_event.wait()
                else:
                    self.connected = True
                    was_connected = True
                    backoff = 0.5
                    await self._default_listen_once(_on_msg)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.connected = False
                logger.warning("PostgresBus disconnected (%s); reconnecting in %.1fs", exc, backoff)
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(self.reconnect_max_delay, backoff * 2.0)

    async def start(self) -> None:
        self._stop_event.clear()
        if self._listen_task is None or self._listen_task.done():
            self._listen_task = asyncio.create_task(self._listen_loop())
            await asyncio.sleep(0)

    async def stop(self) -> None:
        self._stop_event.set()
        self.connected = False
        if self._listen_task is not None:
            self._listen_task.cancel()
            try:
                await self._listen_task
            except (asyncio.CancelledError, Exception):
                pass
            self._listen_task = None


class PostgresClusterPlugin(PyFerroPlugin):
    """Официальный плагин мультиворкерного кластера на чистом PostgreSQL (без Redis)."""

    name = "postgres_cluster"
    title = "PostgreSQL Кластер"
    description = "Межворкерная шина LISTEN/NOTIFY, общая таблица загрузок pf_upload_tx и advisory lock старта."
    settings_schema = (
        SettingField(
            name="channel",
            type="str",
            label="Канал LISTEN/NOTIFY",
            default=DEFAULT_CHANNEL,
            mode="restart",
        ),
        SettingField(
            name="advisory_lock_id",
            type="int",
            label="ID pg_advisory_lock",
            default=DEFAULT_ADVISORY_LOCK_ID,
            mode="readonly",
        ),
        SettingField(
            name="reconnect_max_delay",
            type="float",
            label="Макс. задержка переподключения (с)",
            default=30.0,
            mode="live",
            min=1.0,
            max=300.0,
        ),
    )

    def __init__(
        self,
        *,
        channel: str = DEFAULT_CHANNEL,
        advisory_lock_id: int = DEFAULT_ADVISORY_LOCK_ID,
        reconnect_max_delay: float = 30.0,
        locked_fields: Iterable[str] | None = None,
        notify_fn: Callable[[str, str], Awaitable[None]] | None = None,
        connect_fn: Callable[[str, Callable[[str], None]], Awaitable[Any]] | None = None,
    ) -> None:
        super().__init__(
            locked_fields=locked_fields,
            channel=channel,
            advisory_lock_id=advisory_lock_id,
            reconnect_max_delay=reconnect_max_delay,
        )
        self._notify_fn = notify_fn
        self._connect_fn = connect_fn
        self.bus: PostgresBus | None = None
        self.upload_tx_store: PostgresUploadTxStore | None = None

    def apply_settings(self, cfg: dict[str, Any]) -> None:
        super().apply_settings(cfg)
        if self.bus is not None and "reconnect_max_delay" in cfg:
            self.bus.reconnect_max_delay = float(cfg["reconnect_max_delay"])

    async def _handle_reconnect(self, app: PyFerroApp) -> None:
        """Сбрасывает локальные кэши при реконнекте LISTEN (против пропущенных revoke_user)."""
        app.token_manager._cache.clear()
        cache_manager.clear_l1()
        try:
            async with app.db.session() as sess:
                app.guest_session_data = await load_guest_session_data(sess)
        except Exception:
            logger.exception("Failed reloading guest permissions after PostgresBus reconnect")

    @asynccontextmanager
    async def _advisory_lock(self, session: AsyncSession) -> AsyncIterator[None]:
        bind = session.get_bind()
        is_pg = bind is not None and bind.dialect.name == "postgresql"
        lock_id = int(self._settings["advisory_lock_id"])
        if is_pg:
            await session.execute(text("SELECT pg_advisory_lock(:id)"), {"id": lock_id})
        try:
            yield
        finally:
            if is_pg:
                try:
                    await session.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": lock_id})
                except Exception:
                    pass

    def setup(self, app: PyFerroApp) -> None:
        self.bus = PostgresBus(
            app.db,
            channel=str(self._settings["channel"]),
            reconnect_max_delay=float(self._settings["reconnect_max_delay"]),
            on_reconnect=lambda: self._handle_reconnect(app),
            notify_fn=self._notify_fn,
            connect_fn=self._connect_fn,
        )
        self.upload_tx_store = PostgresUploadTxStore(
            app.db,
            app.file_storage.tmp_root,
            default_ttl=app.file_storage.tx_ttl_seconds,
        )
        app.bus = self.bus
        app.upload_tx_store = self.upload_tx_store
        app.register_startup_lock_provider(self._advisory_lock)

    async def get_status(self, app: PyFerroApp) -> dict[str, Any]:
        if self.bus is None:
            return {"active": False}
        return {
            "active": True,
            "is_distributed": self.bus.is_distributed,
            "connected": self.bus.connected,
            "channel": self.bus.channel,
            "reconnect_count": self.bus.reconnect_count,
            "published_count": self.bus.published_count,
            "received_count": self.bus.received_count,
        }
