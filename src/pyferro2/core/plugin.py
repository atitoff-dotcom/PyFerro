"""
Минимальный Plugin API, декларативные онлайн-настройки (`SettingField`) и хранение конфигов
в `pf_plugin_config` (`pyferro2/core/plugin.py`).

Жизненный цикл плагина не зависит от порядка `app.use(...)`:
1. `setup(app)` — синхронная регистрация провайдеров, RPC-методов и хуков.
2. `await on_startup(app)` — вызывается после `setup` ВСЕХ плагинов и загрузки `pf_plugin_config`.
3. `await on_shutdown(app)` — корректная остановка в обратном порядке регистрации.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
import logging
import math
from typing import TYPE_CHECKING, Any, Literal

import orjson
from sqlalchemy import DateTime, String, Text, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from pyferro2.core.bus import EVENT_PLUGIN_SETTINGS_UPDATED
from pyferro2.core.constants import admRole
from pyferro2.core.json import json_dumps
from pyferro2.db.base import Base, _utc_now

if TYPE_CHECKING:
    from pyferro2.migrations.runner import Migration
    from pyferro2.rpc.router import RpcRouter
    from pyferro2.server.app import PyFerroApp

logger = logging.getLogger(__name__)

SECRET_MASK = "***"
SettingType = Literal["bool", "int", "float", "str", "secret", "select", "list[str]"]
SettingMode = Literal["live", "restart", "readonly"]


@dataclass(frozen=True, slots=True)
class SettingField:
    """Декларативное описание одного поля настроек плагина."""

    name: str
    type: SettingType
    label: str
    description: str = ""
    default: Any = None
    mode: SettingMode = "live"
    min: int | float | None = None
    max: int | float | None = None
    options: tuple[Any, ...] = ()

    def validate(self, value: Any) -> Any:
        """Строго валидирует значение по типу, границам и списку допустимых вариантов."""
        from pyferro2.rpc.errors import InvalidParamsError

        t = self.type
        if t == "bool":
            if type(value) is not bool:
                raise InvalidParamsError(f"Поле '{self.name}' должно иметь тип bool")
            return value
        if t == "int":
            if type(value) is not int:
                raise InvalidParamsError(f"Поле '{self.name}' должно иметь тип int")
            if self.min is not None and value < self.min:
                raise InvalidParamsError(f"Поле '{self.name}' должно быть >= {self.min}")
            if self.max is not None and value > self.max:
                raise InvalidParamsError(f"Поле '{self.name}' должно быть <= {self.max}")
            return value
        if t == "float":
            if type(value) not in (int, float):
                raise InvalidParamsError(f"Поле '{self.name}' должно иметь тип float")
            fval = float(value)
            if not math.isfinite(fval):
                raise InvalidParamsError(f"Поле '{self.name}' должно быть конечным числом")
            if self.min is not None and fval < self.min:
                raise InvalidParamsError(f"Поле '{self.name}' должно быть >= {self.min}")
            if self.max is not None and fval > self.max:
                raise InvalidParamsError(f"Поле '{self.name}' должно быть <= {self.max}")
            return fval
        if t in ("str", "secret"):
            if type(value) is not str:
                raise InvalidParamsError(f"Поле '{self.name}' должно быть строкой")
            return value
        if t == "select":
            allowed = {
                opt[0] if isinstance(opt, (tuple, list)) and opt else opt
                for opt in self.options
            }
            if value not in allowed:
                raise InvalidParamsError(
                    f"Недопустимое значение '{value}' для поля '{self.name}'"
                )
            return value
        if t == "list[str]":
            if not isinstance(value, list) or not all(type(item) is str for item in value):
                raise InvalidParamsError(f"Поле '{self.name}' должно быть списком строк")
            return list(value)
        raise InvalidParamsError(f"Неподдерживаемый тип поля '{self.name}': {t}")

    def to_dict(self, *, effective_mode: SettingMode | None = None) -> dict[str, Any]:
        mode = effective_mode if effective_mode is not None else self.mode
        opts = [
            {"value": opt[0], "label": opt[1]}
            if isinstance(opt, (tuple, list)) and len(opt) >= 2
            else {"value": opt, "label": str(opt)}
            for opt in self.options
        ]
        return {
            "name": self.name,
            "type": self.type,
            "label": self.label,
            "description": self.description,
            "default": SECRET_MASK if (self.type == "secret" and self.default) else self.default,
            "mode": mode,
            "base_mode": self.mode,
            "min": self.min,
            "max": self.max,
            "options": opts,
        }


@dataclass(frozen=True, slots=True)
class PluginAction:
    """Описание быстрого действия (кнопки) в карточке плагина в `/pyferro_admin`."""

    name: str
    label: str
    description: str = ""
    confirm: str = ""
    danger: bool = False
    handler: Callable[[Any, dict[str, Any]], Awaitable[Any]] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "description": self.description,
            "confirm": self.confirm,
            "danger": self.danger,
        }


@dataclass(frozen=True, slots=True)
class PluginTableView:
    """Описание встроенного read-only просмотра записей плагина в разделе «Плагины»."""

    title: str
    columns: tuple[dict[str, str], ...]
    searchable: bool = True
    rpc_method: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "columns": [dict(col) for col in self.columns],
            "searchable": self.searchable,
            "rpc_method": self.rpc_method,
        }


class PluginConfigRecord(Base):
    """
    Таблица сохранённых онлайн-настроек плагинов (`pf_plugin_config`).
    """

    __tablename__ = "pf_plugin_config"

    id = None  # type: ignore[assignment]
    plugin_name: Mapped[str] = mapped_column(String(64), primary_key=True, nullable=False)
    config_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
        nullable=False,
    )


class PyFerroPlugin:
    """Базовый класс подключаемого плагина PyFerro 2.0."""

    name: str = ""
    title: str = ""
    description: str = ""
    settings_schema: tuple[SettingField, ...] = ()
    actions: tuple[PluginAction, ...] = ()
    table_view: PluginTableView | None = None
    migrations: list[Migration] = []

    def __init__(
        self,
        *,
        locked_fields: Iterable[str] | None = None,
        **initial_settings: Any,
    ) -> None:
        self.locked_fields: frozenset[str] = frozenset(str(f) for f in (locked_fields or ()))
        defaults: dict[str, Any] = {f.name: f.default for f in self.settings_schema}
        defaults.update(initial_settings)
        self._settings: dict[str, Any] = defaults
        self._saved_restart_values: dict[str, Any] = {}
        self._pending_restart_fields: set[str] = set()
        self.migrations = list(type(self).migrations)

    def _schema_map(self) -> dict[str, SettingField]:
        return {f.name: f for f in self.settings_schema}

    def effective_field_mode(self, field: SettingField) -> SettingMode:
        """Возвращает итоговый режим поля с учётом `locked_fields`."""
        if field.name in self.locked_fields:
            return "readonly"
        return field.mode

    def get_settings(self) -> dict[str, Any]:
        """Возвращает копию текущих runtime-настроек плагина."""
        return dict(self._settings)

    def apply_settings(self, cfg: dict[str, Any]) -> None:
        """Применяет `live`-настройки (или стартовый конфиг из БД) в рантайме."""
        self._settings.update(cfg)

    async def get_status(self, app: PyFerroApp) -> dict[str, Any]:
        """Возвращает живые метрики и состояние плагина для `/pyferro_admin`."""
        return {"active": True}

    async def run_action(
        self,
        app: PyFerroApp,
        action_name: str,
        params: dict[str, Any],
    ) -> Any:
        """Выполняет именованное действие из `self.actions`."""
        from pyferro2.rpc.errors import NotFoundError

        for action in self.actions:
            if action.name == action_name:
                if action.handler is None:
                    raise NotFoundError(f"У действия '{action_name}' не задан обработчик")
                return await action.handler(app, params)
        raise NotFoundError(f"Действие '{action_name}' не найдено в плагине '{self.name}'")

    async def query_table(
        self,
        app: PyFerroApp,
        db: AsyncSession,
        *,
        search: str = "",
        page: int = 1,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Read-only выборка строк для встроенного `table_view` карточки плагина."""
        from pyferro2.rpc.errors import NotFoundError

        raise NotFoundError(f"Плагин '{self.name}' не предоставляет табличное представление")

    def setup(self, app: PyFerroApp) -> None:
        """Фаза 1 (синхронная): регистрация провайдеров, RPC-методов и хуков."""

    async def on_startup(self, app: PyFerroApp) -> None:
        """Фаза 2 (асинхронная): выполняется после `setup` всех плагинов и загрузки `pf_plugin_config`."""

    async def on_shutdown(self, app: PyFerroApp) -> None:
        """Фаза 3 (асинхронная): корректная остановка в обратном порядке регистрации."""


async def load_plugin_configs_from_db(
    db: AsyncSession,
    plugins: Iterable[PyFerroPlugin],
) -> None:
    """
    Загружает сохранённые настройки плагинов из `pf_plugin_config` и применяет поля
    с режимом `live` и `restart` (поля `readonly` и `locked_fields` всегда берутся из кода/env).
    """
    plugin_map = {p.name: p for p in plugins}
    if not plugin_map:
        return

    try:
        rows = (await db.execute(select(PluginConfigRecord))).scalars().all()
    except Exception:
        logger.debug("pf_plugin_config table is unavailable; skipping plugin config load")
        return

    from pyferro2.rpc.errors import InvalidParamsError

    for row in rows:
        plugin = plugin_map.get(row.plugin_name)
        if plugin is None:
            continue
        try:
            saved = orjson.loads(row.config_json)
        except Exception:
            logger.warning("Corrupt config_json in pf_plugin_config for plugin '%s'", row.plugin_name)
            continue
        if not isinstance(saved, dict):
            continue

        schema_map = plugin._schema_map()
        to_apply: dict[str, Any] = {}
        for k, raw_val in saved.items():
            field = schema_map.get(k)
            if field is None:
                continue
            if plugin.effective_field_mode(field) == "readonly":
                continue
            try:
                to_apply[k] = field.validate(raw_val)
            except InvalidParamsError:
                logger.warning("Ignoring invalid saved setting '%s.%s'", plugin.name, k)
        if to_apply:
            plugin.apply_settings(to_apply)
        plugin._saved_restart_values.clear()
        plugin._pending_restart_fields.clear()


def _serialize_plugin_values(plugin: PyFerroPlugin) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field in plugin.settings_schema:
        val = (
            plugin._saved_restart_values[field.name]
            if field.name in plugin._saved_restart_values
            else plugin._settings.get(field.name, field.default)
        )
        if field.type == "secret" and val:
            out[field.name] = SECRET_MASK
        else:
            out[field.name] = val
    return out


def register_plugins_rpc(router: RpcRouter, app: PyFerroApp) -> None:
    """Регистрирует системные RPC-методы `plugins.*` (роль `admRole.adm_settings`)."""
    from pyferro2.rpc.errors import ForbiddenError, InvalidParamsError, NotFoundError

    class plugins:
        @router.rpc_method(role=[admRole.adm_settings])
        async def list() -> list[dict[str, Any]]:
            items: list[dict[str, Any]] = []
            for plugin in app.plugins:
                try:
                    status = await plugin.get_status(app)
                except Exception:
                    logger.exception("Error calling get_status for plugin '%s'", plugin.name)
                    status = {"active": False, "error": "status_unavailable"}
                items.append({
                    "name": plugin.name,
                    "title": plugin.title or plugin.name,
                    "description": plugin.description,
                    "schema": [
                        f.to_dict(effective_mode=plugin.effective_field_mode(f))
                        for f in plugin.settings_schema
                    ],
                    "values": _serialize_plugin_values(plugin),
                    "pending_restart": sorted(plugin._pending_restart_fields),
                    "locked_fields": sorted(plugin.locked_fields),
                    "status": status,
                    "actions": [a.to_dict() for a in plugin.actions],
                    "table_view": plugin.table_view.to_dict() if plugin.table_view else None,
                })
            return items

        @router.rpc_method(role=[admRole.adm_settings])
        async def save_settings(
            db: AsyncSession,
            plugin_name: str,
            values: dict[str, Any],
        ) -> dict[str, Any]:
            plugin = app.get_plugin(plugin_name)
            if plugin is None:
                raise NotFoundError(f"Плагин '{plugin_name}' не зарегистрирован")
            if not isinstance(values, dict):
                raise InvalidParamsError("Поле 'values' должно быть словарём")

            schema_map = plugin._schema_map()
            row = (
                await db.execute(
                    select(PluginConfigRecord).where(PluginConfigRecord.plugin_name == plugin_name)
                )
            ).scalar_one_or_none()
            saved_cfg: dict[str, Any] = {}
            if row is not None:
                try:
                    parsed = orjson.loads(row.config_json)
                    if isinstance(parsed, dict):
                        saved_cfg = parsed
                except Exception:
                    saved_cfg = {}

            live_updates: dict[str, Any] = {}
            for k, raw_val in values.items():
                field = schema_map.get(k)
                if field is None:
                    raise InvalidParamsError(f"Неизвестный параметр '{k}' плагина '{plugin_name}'")
                eff_mode = plugin.effective_field_mode(field)
                if eff_mode == "readonly":
                    raise ForbiddenError(
                        f"Параметр '{k}' плагина '{plugin_name}' доступен только для чтения"
                    )
                if field.type == "secret" and raw_val == SECRET_MASK:
                    if k in saved_cfg:
                        val = saved_cfg[k]
                    else:
                        val = plugin._settings.get(k, field.default)
                else:
                    val = field.validate(raw_val)

                saved_cfg[k] = val
                if eff_mode == "live":
                    live_updates[k] = val
                else:
                    plugin._saved_restart_values[k] = val
                    plugin._pending_restart_fields.add(k)

            encoded = json_dumps(saved_cfg).decode("utf-8")
            if row is None:
                db.add(PluginConfigRecord(plugin_name=plugin_name, config_json=encoded))
            else:
                row.config_json = encoded
            await db.commit()

            if live_updates:
                await app.bus.publish(
                    EVENT_PLUGIN_SETTINGS_UPDATED,
                    {"plugin_name": plugin_name, "values": live_updates},
                )

            return {
                "status": "saved",
                "plugin_name": plugin_name,
                "applied_live": sorted(live_updates),
                "pending_restart": sorted(plugin._pending_restart_fields),
            }

        @router.rpc_method(role=[admRole.adm_settings])
        async def run_action(
            plugin_name: str,
            action_name: str,
            params: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            plugin = app.get_plugin(plugin_name)
            if plugin is None:
                raise NotFoundError(f"Плагин '{plugin_name}' не зарегистрирован")
            result = await plugin.run_action(app, action_name, dict(params or {}))
            return {"status": "ok", "plugin_name": plugin_name, "action": action_name, "result": result}

        @router.rpc_method(role=[admRole.adm_settings])
        async def table_query(
            db: AsyncSession,
            plugin_name: str,
            search: str = "",
            page: int = 1,
            limit: int = 50,
        ) -> dict[str, Any]:
            plugin = app.get_plugin(plugin_name)
            if plugin is None:
                raise NotFoundError(f"Плагин '{plugin_name}' не зарегистрирован")
            return await plugin.query_table(
                app, db, search=search, page=max(1, int(page)), limit=max(1, min(int(limit), 200))
            )
