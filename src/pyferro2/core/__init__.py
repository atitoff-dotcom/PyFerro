"""
Ядро PyFerro 2.0: системные константы, паспорт сессии (`SessionData`), контекст связи (`Session`),
шина событий (`ClusterBus`/`LocalBus`), Plugin API (`PyFerroPlugin`/`SettingField`),
сериализация JSON (`json_dumps`), идемпотентность (`IdempotencyStore`) и табличное сжатие (`pack_tabular`, `unpack_tabular`).
"""

from pyferro2.core.bus import (
    EVENT_BROADCAST,
    EVENT_CACHE_INVALIDATE,
    EVENT_GUEST_PERMS_UPDATED,
    EVENT_PLUGIN_SETTINGS_UPDATED,
    EVENT_USER_DISCONNECT,
    EVENT_USER_NOTIFY,
    MAX_BUS_PAYLOAD_BYTES,
    BusHandler,
    ClusterBus,
    LocalBus,
    check_bus_payload_size,
)
from pyferro2.core.constants import (
    ADM_SECTION_ROLES,
    GUEST_ROLE,
    SESSION_COOKIE_NAME,
    SYSTEM_ROLES,
    USER_ROLE,
    JsonRpcErrorCode,
    WsCloseCode,
    admRole,
)
from pyferro2.core.idempotency import (
    IdempotencyAcquireResult,
    IdempotencyStore,
    InMemoryIdempotencyStore,
    compute_params_hash,
)
from pyferro2.core.json import json_dumps, json_dumps_str
from pyferro2.core.plugin import (
    PluginAction,
    PluginConfigRecord,
    PluginTableView,
    PyFerroPlugin,
    SettingField,
    load_plugin_configs_from_db,
)
from pyferro2.core.session import CloseCallback, NotifyCallback, Session
from pyferro2.core.session_data import GUEST_SESSION_DATA, SessionData
from pyferro2.core.tabular import is_tabular, pack_tabular, unpack_tabular

__all__ = [
    "admRole",
    "GUEST_ROLE",
    "USER_ROLE",
    "ADM_SECTION_ROLES",
    "SYSTEM_ROLES",
    "SESSION_COOKIE_NAME",
    "JsonRpcErrorCode",
    "WsCloseCode",
    "SessionData",
    "GUEST_SESSION_DATA",
    "Session",
    "NotifyCallback",
    "CloseCallback",
    "json_dumps",
    "json_dumps_str",
    "IdempotencyAcquireResult",
    "IdempotencyStore",
    "InMemoryIdempotencyStore",
    "compute_params_hash",
    "ClusterBus",
    "LocalBus",
    "BusHandler",
    "MAX_BUS_PAYLOAD_BYTES",
    "check_bus_payload_size",
    "EVENT_USER_NOTIFY",
    "EVENT_USER_DISCONNECT",
    "EVENT_BROADCAST",
    "EVENT_GUEST_PERMS_UPDATED",
    "EVENT_CACHE_INVALIDATE",
    "EVENT_PLUGIN_SETTINGS_UPDATED",
    "SettingField",
    "PluginAction",
    "PluginTableView",
    "PluginConfigRecord",
    "PyFerroPlugin",
    "load_plugin_configs_from_db",
    "pack_tabular",
    "unpack_tabular",
    "is_tabular",
]
