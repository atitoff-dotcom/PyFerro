"""
Протокол и базовое in-memory хранилище идемпотентности RPC-мутаций (`pyferro2/core/idempotency.py`).

Гарантирует:
1. Изоляцию по составному ключу `(user_id, method_name, idempotency_key)` (нет IDOR между пользователями).
2. Контроль совпадения параметров по SHA-256 (`params_hash`) от канонического JSON.
3. Защиту от параллельного двойного выполнения (статус `pending` -> `ConflictError -32009`).
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import time
from typing import Any, Literal, Protocol

from pyferro2.core.json import json_dumps

IdempotencyStatus = Literal["acquired", "completed", "pending", "mismatch"]


def compute_params_hash(params: Any) -> str:
    """Вычисляет детерминированный SHA-256 хэш от канонического JSON параметров."""
    canonical = json_dumps(params if params is not None else {}, sort_keys=True)
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True, slots=True)
class IdempotencyAcquireResult:
    """Результат попытки захвата ключа идемпотентности."""

    status: IdempotencyStatus
    result: Any = None


class IdempotencyStore(Protocol):
    """Асинхронный контракт хранилища ключей идемпотентности."""

    async def acquire(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
        params_hash: str,
    ) -> IdempotencyAcquireResult: ...

    async def complete(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
        result: Any,
    ) -> None: ...

    async def fail(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
    ) -> None: ...


@dataclass(slots=True)
class _InMemoryIdempotencyEntry:
    status: Literal["pending", "completed"]
    params_hash: str
    result: Any
    expires_at: float


class InMemoryIdempotencyStore:
    """
    Потокобезопасное в рамках asyncio event-loop in-memory хранилище идемпотентности.
    Предназначено для `workers=1` / SQLite / тестов; для мультиворкерного кластера
    подменяется распределённой реализацией (например, `PersistentIdempotencyPlugin`).
    """

    __slots__ = ("ttl_seconds", "max_entries", "_entries")

    def __init__(self, ttl_seconds: float = 900.0, max_entries: int = 2048) -> None:
        self.ttl_seconds: float = float(ttl_seconds)
        self.max_entries: int = int(max_entries)
        self._entries: OrderedDict[tuple[int | None, str, str], _InMemoryIdempotencyEntry] = OrderedDict()

    async def acquire(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
        params_hash: str,
    ) -> IdempotencyAcquireResult:
        now = time.monotonic()
        scope_key = (user_id, method_name, key)
        entry = self._entries.get(scope_key)
        if entry is not None:
            if now > entry.expires_at:
                self._entries.pop(scope_key, None)
            else:
                if entry.params_hash != params_hash:
                    return IdempotencyAcquireResult(status="mismatch")
                if entry.status == "pending":
                    return IdempotencyAcquireResult(status="pending")
                self._entries.move_to_end(scope_key)
                return IdempotencyAcquireResult(status="completed", result=entry.result)

        self._entries[scope_key] = _InMemoryIdempotencyEntry(
            status="pending",
            params_hash=params_hash,
            result=None,
            expires_at=now + self.ttl_seconds,
        )
        self._entries.move_to_end(scope_key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
        return IdempotencyAcquireResult(status="acquired")

    async def complete(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
        result: Any,
    ) -> None:
        scope_key = (user_id, method_name, key)
        entry = self._entries.get(scope_key)
        now = time.monotonic()
        if entry is None:
            self._entries[scope_key] = _InMemoryIdempotencyEntry(
                status="completed",
                params_hash="",
                result=result,
                expires_at=now + self.ttl_seconds,
            )
        else:
            entry.status = "completed"
            entry.result = result
            entry.expires_at = now + self.ttl_seconds
            self._entries.move_to_end(scope_key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)

    async def fail(
        self,
        user_id: int | None,
        method_name: str,
        key: str,
    ) -> None:
        self._entries.pop((user_id, method_name, key), None)

    def clear(self) -> None:
        self._entries.clear()
