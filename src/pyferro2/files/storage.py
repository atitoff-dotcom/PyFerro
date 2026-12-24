"""
Двухфазный координатор потоковой загрузки и хранения файлов (`FileStorage`).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import time
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pyferro2.core.session_data import SessionData
from pyferro2.files.models import StoredFile

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._\-А-Яа-яЁё]")
DEFAULT_MAX_FILE_SIZE = 250 * 1024 * 1024  # 250 МБ
DEFAULT_CHUNK_TIMEOUT = 15.0  # 15 секунд между чанками (защита от Slowloris)
DEFAULT_TX_TTL_SECONDS = 1800  # 30 минут
DEFAULT_MAX_ACTIVE_TX_PER_USER = 16


class FileMaxSizeExceededError(ValueError):
    """Исключение при превышении максимально допустимого размера загружаемого файла."""


def sanitize_filename(raw_name: str | None) -> str:
    """Очищает имя файла от опасных символов и попыток выхода из директории (`..`)."""
    if not raw_name:
        return f"file_{secrets.token_hex(4)}"
    base = os.path.basename(raw_name).strip()
    safe = _SAFE_FILENAME_RE.sub("_", base)
    if not safe or safe in (".", ".."):
        return f"file_{secrets.token_hex(4)}"
    return safe[:200]


@dataclass(slots=True)
class UploadTransaction:
    """Активная транзакция двухфазной загрузки файлов."""

    folder_hash: str
    creator_id: int | None
    tmp_dir: Path
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


class UploadTransactionStore(Protocol):
    """Контракт хранилища активных транзакций загрузки файлов."""

    def put(self, tx: UploadTransaction) -> None: ...
    def get(self, folder_hash: str) -> UploadTransaction | None: ...
    def pop(self, folder_hash: str) -> UploadTransaction | None: ...
    def count_for_user(self, creator_id: int | None) -> int: ...
    def sweep_expired(self, ttl_seconds: float, now: float | None = None) -> list[UploadTransaction]: ...


class InMemoryUploadTransactionStore:
    """In-memory хранилище транзакций загрузки (для `workers=1` / SQLite / тестов)."""

    __slots__ = ("_transactions",)

    def __init__(self) -> None:
        self._transactions: dict[str, UploadTransaction] = {}

    def put(self, tx: UploadTransaction) -> None:
        self._transactions[tx.folder_hash] = tx

    def get(self, folder_hash: str) -> UploadTransaction | None:
        return self._transactions.get(folder_hash)

    def pop(self, folder_hash: str) -> UploadTransaction | None:
        return self._transactions.pop(folder_hash, None)

    def count_for_user(self, creator_id: int | None) -> int:
        return sum(1 for tx in self._transactions.values() if tx.creator_id == creator_id)

    def sweep_expired(self, ttl_seconds: float, now: float | None = None) -> list[UploadTransaction]:
        if ttl_seconds <= 0:
            return []
        ts = time.time() if now is None else now
        expired_hashes = [
            fh for fh, tx in self._transactions.items() if ts - tx.created_at >= ttl_seconds
        ]
        removed: list[UploadTransaction] = []
        for fh in expired_hashes:
            tx = self._transactions.pop(fh, None)
            if tx is not None:
                removed.append(tx)
        return removed


class FileStorage:
    """
    Сервис управления физическими файлами и транзакциями загрузки.
    Поддерживает прямую отдачу файлов и заголовок `X-Accel-Redirect` для Nginx.
    """

    __slots__ = (
        "storage_dir",
        "tmp_root",
        "max_file_size",
        "chunk_timeout",
        "nginx_internal_prefix",
        "tx_ttl_seconds",
        "max_active_tx_per_user",
        "default_file_public",
        "max_file_token_ttl",
        "tx_store",
        "_transactions",
    )

    def __init__(
        self,
        storage_dir: str | Path = "./data/pyferro2_files",
        tmp_root: str | Path = "/tmp/pyferro2_uploads",
        max_file_size: int = DEFAULT_MAX_FILE_SIZE,
        nginx_internal_prefix: str | None = None,
        chunk_timeout: float = DEFAULT_CHUNK_TIMEOUT,
        *,
        tx_store: UploadTransactionStore | None = None,
        tx_ttl_seconds: int = DEFAULT_TX_TTL_SECONDS,
        max_active_tx_per_user: int = DEFAULT_MAX_ACTIVE_TX_PER_USER,
        default_file_public: bool = True,
        max_file_token_ttl: int = 3600,
    ) -> None:
        self.storage_dir: Path = Path(storage_dir)
        self.tmp_root: Path = Path(tmp_root)
        self.max_file_size: int = max_file_size
        self.chunk_timeout: float = chunk_timeout
        self.nginx_internal_prefix: str | None = (
            nginx_internal_prefix.rstrip("/") if nginx_internal_prefix else None
        )
        self.tx_ttl_seconds: int = int(tx_ttl_seconds)
        self.max_active_tx_per_user: int = int(max_active_tx_per_user)
        self.default_file_public: bool = bool(default_file_public)
        self.max_file_token_ttl: int = int(max_file_token_ttl)

        if tx_store is None:
            default_store = InMemoryUploadTransactionStore()
            self.tx_store: UploadTransactionStore = default_store
            self._transactions: dict[str, UploadTransaction] = default_store._transactions
        else:
            self.tx_store = tx_store
            self._transactions = getattr(tx_store, "_transactions", {})

        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_root.mkdir(parents=True, exist_ok=True)

    def sweep_expired_transactions(self, now: float | None = None) -> int:
        """Удаляет просроченные транзакции загрузки и их временные каталоги."""
        expired = self.tx_store.sweep_expired(self.tx_ttl_seconds, now=now)
        for tx in expired:
            self._cleanup_dir(tx.tmp_dir)
        return len(expired)

    async def sweep_expired_transactions_async(self, now: float | None = None) -> int:
        """Асинхронная очистка просроченных транзакций (поддерживает PostgresUploadTxStore)."""
        sweep_async = getattr(self.tx_store, "sweep_expired_async", None)
        if sweep_async is not None:
            expired = await sweep_async(self.tx_ttl_seconds, now=now)
            for tx in expired:
                self._cleanup_dir(tx.tmp_dir)
            return len(expired)
        return self.sweep_expired_transactions(now=now)

    def init_upload(self, creator_id: int | None) -> UploadTransaction:
        """Создает новую транзакцию загрузки и выделяет временную папку."""
        self.sweep_expired_transactions()
        if (
            self.max_active_tx_per_user > 0
            and self.tx_store.count_for_user(creator_id) >= self.max_active_tx_per_user
        ):
            raise ValueError(
                f"Превышен лимит активных транзакций загрузки ({self.max_active_tx_per_user})"
            )

        folder_hash = secrets.token_hex(16)
        tmp_dir = self.tmp_root / folder_hash
        tmp_dir.mkdir(parents=True, exist_ok=True)

        tx = UploadTransaction(
            folder_hash=folder_hash,
            creator_id=creator_id,
            tmp_dir=tmp_dir,
        )
        self.tx_store.put(tx)
        return tx

    async def init_upload_async(self, creator_id: int | None) -> UploadTransaction:
        """Асинхронно создает транзакцию загрузки (поддерживает PostgresUploadTxStore)."""
        await self.sweep_expired_transactions_async()
        count_async = getattr(self.tx_store, "count_for_user_async", None)
        active = await count_async(creator_id) if count_async is not None else self.tx_store.count_for_user(creator_id)
        if self.max_active_tx_per_user > 0 and active >= self.max_active_tx_per_user:
            raise ValueError(
                f"Превышен лимит активных транзакций загрузки ({self.max_active_tx_per_user})"
            )

        folder_hash = secrets.token_hex(16)
        tmp_dir = self.tmp_root / folder_hash
        tmp_dir.mkdir(parents=True, exist_ok=True)

        tx = UploadTransaction(
            folder_hash=folder_hash,
            creator_id=creator_id,
            tmp_dir=tmp_dir,
        )
        put_async = getattr(self.tx_store, "put_async", None)
        if put_async is not None:
            await put_async(tx)
        else:
            self.tx_store.put(tx)
        return tx

    def get_transaction(self, folder_hash: str) -> UploadTransaction | None:
        """Возвращает активную транзакцию по `folder_hash`."""
        tx = self.tx_store.get(folder_hash)
        if tx is not None and self.tx_ttl_seconds > 0:
            if time.time() - tx.created_at >= self.tx_ttl_seconds:
                self.tx_store.pop(folder_hash)
                self._cleanup_dir(tx.tmp_dir)
                return None
        return tx

    async def get_transaction_async(self, folder_hash: str) -> UploadTransaction | None:
        """Асинхронно возвращает активную транзакцию (поддерживает PostgresUploadTxStore)."""
        get_async = getattr(self.tx_store, "get_async", None)
        tx = await get_async(folder_hash) if get_async is not None else self.tx_store.get(folder_hash)
        if tx is not None and self.tx_ttl_seconds > 0:
            if time.time() - tx.created_at >= self.tx_ttl_seconds:
                pop_async = getattr(self.tx_store, "pop_async", None)
                if pop_async is not None:
                    await pop_async(folder_hash)
                else:
                    self.tx_store.pop(folder_hash)
                self._cleanup_dir(tx.tmp_dir)
                return None
        return tx

    async def receive_stream(
        self,
        folder_hash: str,
        raw_filename: str,
        mime_type: str,
        chunks: AsyncIterator[bytes],
    ) -> dict[str, Any]:
        """
        Принимает поток чанков файла, записывает на диск в O(1) RAM и считает SHA-256.
        Контролирует таймаут чтения между чанками (`chunk_timeout`) и лимит размера (`max_file_size`).
        """
        tx = await self.get_transaction_async(folder_hash)
        if tx is None:
            raise ValueError(f"Транзакция загрузки '{folder_hash}' не найдена или уже закрыта")

        tx.tmp_dir.mkdir(parents=True, exist_ok=True)
        safe_name = sanitize_filename(raw_filename)
        dest_path = tx.tmp_dir / safe_name

        hasher = hashlib.sha256()
        total_bytes = 0

        try:
            with open(dest_path, "wb") as f:
                it = aiter(chunks)
                while True:
                    try:
                        if self.chunk_timeout and self.chunk_timeout > 0:
                            chunk = await asyncio.wait_for(anext(it), timeout=self.chunk_timeout)
                        else:
                            chunk = await anext(it)
                    except StopAsyncIteration:
                        break
                    except TimeoutError as exc:
                        raise TimeoutError(
                            f"Превышен таймаут ожидания данных ({self.chunk_timeout} с)"
                        ) from exc

                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > self.max_file_size:
                        raise FileMaxSizeExceededError(
                            f"Превышен максимальный размер файла ({self.max_file_size} байт)"
                        )
                    hasher.update(chunk)
                    f.write(chunk)
        except Exception:
            if dest_path.exists():
                dest_path.unlink(missing_ok=True)
            raise

        file_info = {
            "filename": safe_name,
            "original_name": raw_filename or safe_name,
            "size": total_bytes,
            "mime_type": mime_type or "application/octet-stream",
            "sha256": hasher.hexdigest(),
        }
        tx.files[safe_name] = file_info
        put_async = getattr(self.tx_store, "put_async", None)
        if put_async is not None:
            await put_async(tx)
        else:
            self.tx_store.put(tx)
        return file_info

    async def commit_upload(
        self,
        db: AsyncSession,
        folder_hash: str,
        creator_id: int | None,
        is_public: bool | None = None,
    ) -> list[StoredFile]:
        """
        Фиксирует транзакцию: сначала проверяет владельца (НЕ удаляя чужую транзакцию),
        затем переносит файлы в постоянное хранилище и сохраняет записи в БД.
        """
        tx = await self.get_transaction_async(folder_hash)
        if tx is None:
            raise ValueError(f"Транзакция загрузки '{folder_hash}' не найдена")

        if tx.creator_id is not None and creator_id != tx.creator_id:
            raise PermissionError("Только инициатор транзакции может подтвердить загрузку")

        pop_async = getattr(self.tx_store, "pop_async", None)
        popped = await pop_async(folder_hash) if pop_async is not None else self.tx_store.pop(folder_hash)
        if popped is None:
            raise ValueError(f"Транзакция загрузки '{folder_hash}' не найдена")
        tx = popped

        effective_public = self.default_file_public if is_public is None else bool(is_public)
        final_dir = self.storage_dir / folder_hash
        final_dir.mkdir(parents=True, exist_ok=True)

        saved_records: list[StoredFile] = []
        for fname, info in tx.files.items():
            src_file = tx.tmp_dir / fname
            dst_file = final_dir / fname
            if src_file.exists():
                try:
                    os.replace(src_file, dst_file)
                except OSError:
                    shutil.move(str(src_file), str(dst_file))

            record = StoredFile(
                creator_id=creator_id if creator_id is not None else tx.creator_id,
                folder_hash=folder_hash,
                filename=fname,
                original_name=info["original_name"],
                size=info["size"],
                mime_type=info["mime_type"],
                sha256=info["sha256"],
                is_public=effective_public,
            )
            db.add(record)
            saved_records.append(record)

        self._cleanup_dir(tx.tmp_dir)
        await db.commit()
        return saved_records

    def rollback_upload(self, folder_hash: str) -> bool:
        """Отменяет транзакцию загрузки и удаляет временные файлы."""
        tx = self.tx_store.pop(folder_hash)
        if tx is None:
            return False
        self._cleanup_dir(tx.tmp_dir)
        return True

    async def rollback_upload_async(self, folder_hash: str) -> bool:
        """Асинхронно отменяет транзакцию загрузки (поддерживает PostgresUploadTxStore)."""
        pop_async = getattr(self.tx_store, "pop_async", None)
        tx = await pop_async(folder_hash) if pop_async is not None else self.tx_store.pop(folder_hash)
        if tx is None:
            return False
        self._cleanup_dir(tx.tmp_dir)
        return True

    async def delete_file(
        self,
        db: AsyncSession,
        file_id: int,
        session_data: SessionData,
    ) -> bool:
        """Удаляет файл с диска и из БД (доступно владельцу файла или администратору)."""
        result = await db.execute(select(StoredFile).where(StoredFile.id == file_id))
        record = result.scalar_one_or_none()
        if record is None:
            return False

        if not session_data.is_admin and record.creator_id != session_data.user_id:
            raise PermissionError("Недостаточно прав для удаления чужого файла")

        file_path = self.storage_dir / record.folder_hash / record.filename
        if file_path.exists():
            file_path.unlink(missing_ok=True)
        folder_dir = file_path.parent
        if folder_dir.exists() and not any(folder_dir.iterdir()):
            folder_dir.rmdir()

        await db.delete(record)
        await db.commit()
        return True

    def resolve_file_path(self, folder_hash: str, filename: str) -> Path | None:
        """Безопасно вычисляет путь к физическому файлу в хранилище."""
        safe_folder = sanitize_filename(folder_hash)
        safe_file = sanitize_filename(filename)
        candidate = (self.storage_dir / safe_folder / safe_file).resolve()
        if not str(candidate).startswith(str(self.storage_dir.resolve())):
            return None
        return candidate if candidate.is_file() else None

    @staticmethod
    def _cleanup_dir(path: Path) -> None:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
