"""
Протокол распределённой шины событий `ClusterBus` и встроенный `LocalBus` (`pyferro2/core/bus.py`).

Обеспечивает единый интерфейс межворкерной синхронизации (PostgreSQL LISTEN/NOTIFY в
`PostgresClusterPlugin` или будущий RedisBus) с нулевым оверхедом на `workers=1` / SQLite / тестах.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Final, Protocol

from pyferro2.core.json import json_dumps

# Лимит сериализованного payload под ограничение PostgreSQL NOTIFY (8 КБ) с запасом под заголовок.
MAX_BUS_PAYLOAD_BYTES: Final[int] = 7500

# Стандартные типы системных событий на шине ClusterBus
EVENT_USER_NOTIFY: Final[str] = "user.notify"
EVENT_USER_DISCONNECT: Final[str] = "user.disconnect"
EVENT_BROADCAST: Final[str] = "ws.broadcast"
EVENT_GUEST_PERMS_UPDATED: Final[str] = "guest.permissions_updated"
EVENT_CACHE_INVALIDATE: Final[str] = "cache.invalidate"
EVENT_PLUGIN_SETTINGS_UPDATED: Final[str] = "plugin.settings_updated"

BusHandler = Callable[[str, dict[str, Any]], Awaitable[None]]


def check_bus_payload_size(payload: Any) -> bytes:
    """
    Сериализует `payload` через `json_dumps` и проверяет лимит `MAX_BUS_PAYLOAD_BYTES` (7500 байт).
    """
    raw = json_dumps(payload)
    if len(raw) > MAX_BUS_PAYLOAD_BYTES:
        raise ValueError(
            f"Размер payload ({len(raw)} байт) превышает лимит шины ClusterBus ({MAX_BUS_PAYLOAD_BYTES} байт)"
        )
    return raw


class ClusterBus(Protocol):
    """Асинхронный контракт межворкерной шины событий."""

    is_distributed: bool

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None: ...
    def subscribe(self, handler: BusHandler) -> None: ...
    async def start(self) -> None: ...
    async def stop(self) -> None: ...


class LocalBus:
    """
    Встроенная однопроцессная шина событий (`is_distributed=False`).
    Нулевой оверхед для `workers=1`, SQLite и тестов.
    """

    is_distributed: bool = False
    __slots__ = ("_handlers", "_started")

    def __init__(self) -> None:
        self._handlers: list[BusHandler] = []
        self._started: bool = False

    def subscribe(self, handler: BusHandler) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        check_bus_payload_size(payload)
        for handler in list(self._handlers):
            await handler(event_type, payload)

    async def start(self) -> None:
        self._started = True

    async def stop(self) -> None:
        self._started = False
