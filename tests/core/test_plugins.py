"""
Тесты Plugin API (`PyFerroPlugin`, `SettingField`), `ClusterBus` / `LocalBus`,
`app.notify_user`, подменяемых провайдеров, `plugin.migrations` и лёгких RPC-хуков (Этап 2).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import orjson
import pytest
from sqlalchemy import text

from pyferro2.auth import User, hash_password
from pyferro2.core import (
    EVENT_BROADCAST,
    EVENT_CACHE_INVALIDATE,
    EVENT_PLUGIN_SETTINGS_UPDATED,
    EVENT_USER_DISCONNECT,
    EVENT_USER_NOTIFY,
    MAX_BUS_PAYLOAD_BYTES,
    USER_ROLE,
    InMemoryIdempotencyStore,
    LocalBus,
    PluginAction,
    PluginTableView,
    PyFerroPlugin,
    Session,
    SessionData,
    SettingField,
    admRole,
)
from pyferro2.db import Database
from pyferro2.files import FileStorage
from pyferro2.files.storage import InMemoryUploadTransactionStore
from pyferro2.migrations.runner import Migration, run_migrations
from pyferro2.rpc import ForbiddenError, InvalidParamsError, RpcContext
from pyferro2.server import (
    MockRSGIScope,
    MockRSGIWebsocketProtocol,
    PyFerroApp,
    make_ws_close,
    make_ws_message,
)

SECRET = "stage2-plugins-and-cluster-bus-secret-key-48b!!"


class RecordingBus(LocalBus):
    """Тестовая шина, фиксирующая все опубликованные события."""

    is_distributed: bool = True

    def __init__(self) -> None:
        super().__init__()
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.started: bool = False
        self.stopped: bool = False

    async def start(self) -> None:
        self.started = True
        await super().start()

    async def stop(self) -> None:
        self.stopped = True
        await super().stop()

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        self.events.append((event_type, payload))
        await super().publish(event_type, payload)


class DemoPlugin(PyFerroPlugin):
    name = "demo"
    title = "Демо плагин"
    description = "Проверка схемы настроек, действий и таблицы"
    settings_schema = (
        SettingField(name="enabled", type="bool", label="Включён", default=True, mode="live"),
        SettingField(name="limit", type="int", label="Лимит", default=10, mode="live", min=1, max=100),
        SettingField(name="mode", type="select", label="Режим", default="fast", mode="live", options=("fast", "safe")),
        SettingField(name="workers", type="int", label="Воркеры", default=2, mode="restart", min=1, max=32),
        SettingField(name="api_key", type="secret", label="API-ключ", default="init-secret", mode="live"),
        SettingField(name="fixed_tag", type="str", label="Фикс", default="from-code", mode="readonly"),
    )
    table_view = PluginTableView(
        title="Демо записи",
        columns=({"key": "k", "label": "Ключ"}, {"key": "v", "label": "Значение"}),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.reset_calls = 0
        self.actions = (
            PluginAction(
                name="reset",
                label="Сбросить",
                handler=self._do_reset,
            ),
        )

    async def _do_reset(self, app: PyFerroApp, params: dict[str, Any]) -> dict[str, Any]:
        self.reset_calls += 1
        return {"reset_calls": self.reset_calls, "echo": params.get("note", "")}

    async def get_status(self, app: PyFerroApp) -> dict[str, Any]:
        return {"enabled": self._settings["enabled"], "limit": self._settings["limit"]}

    async def query_table(
        self, app: PyFerroApp, db: Any, *, search: str = "", page: int = 1, limit: int = 50
    ) -> dict[str, Any]:
        rows = [{"k": "alpha", "v": "1"}, {"k": "beta", "v": "2"}]
        if search:
            rows = [r for r in rows if search in r["k"]]
        return {"items": rows, "total": len(rows), "page": page}


def _make_app(tmp_path: Path, **kwargs: Any) -> PyFerroApp:
    db = Database("sqlite+aiosqlite:///:memory:")
    storage = FileStorage(storage_dir=tmp_path / "storage", tmp_root=tmp_path / "tmp")
    kwargs.setdefault("secret_key", SECRET)
    return PyFerroApp(db=db, file_storage=storage, **kwargs)


def _settings_admin_session() -> Session:
    return Session(
        session_id="adm-settings",
        data=SessionData(user_id=1, username="cfg_admin", roles=frozenset({admRole.adm_settings.value})),
    )


class TestPluginLifecycleAndOrderIndependence:
    @pytest.mark.asyncio
    async def test_two_phase_lifecycle_and_reverse_shutdown(self, tmp_path: Path) -> None:
        events: list[str] = []
        bus_seen_by_a: list[Any] = []

        class PluginA(PyFerroPlugin):
            name = "plugin_a"

            def setup(self, app: PyFerroApp) -> None:
                events.append("setup:a")

            async def on_startup(self, app: PyFerroApp) -> None:
                events.append("startup:a")
                bus_seen_by_a.append(app.bus)

            async def on_shutdown(self, app: PyFerroApp) -> None:
                events.append("shutdown:a")

        custom_bus = RecordingBus()

        class PluginB(PyFerroPlugin):
            name = "plugin_b"

            def setup(self, app: PyFerroApp) -> None:
                events.append("setup:b")
                app.bus = custom_bus  # Подмена шины ПОСЛЕ регистрации PluginA!

            async def on_startup(self, app: PyFerroApp) -> None:
                events.append("startup:b")

            async def on_shutdown(self, app: PyFerroApp) -> None:
                events.append("shutdown:b")

        app = _make_app(tmp_path)
        # Регистрируем A ДО B
        app.use(PluginA()).use(PluginB())
        assert events == ["setup:a", "setup:b"]

        await app.startup()
        assert events == ["setup:a", "setup:b", "startup:a", "startup:b"]
        # PluginA в on_startup увидел итоговую шину, установленную PluginB!
        assert bus_seen_by_a == [custom_bus]
        assert custom_bus.started is True

        await app.shutdown()
        assert events == ["setup:a", "setup:b", "startup:a", "startup:b", "shutdown:b", "shutdown:a"]
        assert custom_bus.stopped is True

    def test_duplicate_plugin_name_rejected_and_swappable_providers(self, tmp_path: Path) -> None:
        app = _make_app(tmp_path)
        app.use(DemoPlugin())
        with pytest.raises(ValueError, match="уже зарегистрирован"):
            app.use(DemoPlugin())

        idem = InMemoryIdempotencyStore()
        tx_store = InMemoryUploadTransactionStore()
        sentinel_rev = object()
        bus = RecordingBus()

        app.idempotency_store = idem
        app.upload_tx_store = tx_store
        app.token_revocation_store = sentinel_rev
        app.bus = bus

        assert app.idempotency_store is idem
        assert app.upload_tx_store is tx_store
        assert app.token_revocation_store is sentinel_rev
        assert app.bus is bus


class TestDeclarativeSettingsAndAdminRpc:
    @pytest.mark.asyncio
    async def test_live_restart_readonly_locked_and_secret_masking(self, tmp_path: Path) -> None:
        bus = RecordingBus()
        db_path = tmp_path / "plugins.db"
        plugin = DemoPlugin(locked_fields={"mode"}, limit=15)
        app = PyFerroApp(
            db=Database(f"sqlite+aiosqlite:///{db_path}"),
            file_storage=FileStorage(storage_dir=tmp_path / "storage", tmp_root=tmp_path / "tmp"),
            secret_key=SECRET,
        )
        app.bus = bus
        app.use(plugin)
        await app.startup()
        try:
            # Без роли adm_settings — доступ запрещён
            guest_s = Session(session_id="g", data=app.guest_session_data)
            with pytest.raises(Exception):
                await app.router.call("plugins.list", guest_s, {}, db=app.db)

            adm_s = _settings_admin_session()
            listing = await app.router.call("plugins.list", adm_s, {}, db=app.db)
            assert len(listing) == 1
            entry = listing[0]
            assert entry["name"] == "demo"
            assert entry["values"]["api_key"] == "***"
            assert entry["values"]["limit"] == 15
            assert entry["status"] == {"enabled": True, "limit": 15}
            schema_by_name = {f["name"]: f for f in entry["schema"]}
            assert schema_by_name["mode"]["mode"] == "readonly"
            assert schema_by_name["fixed_tag"]["mode"] == "readonly"

            # Нельзя менять readonly или locked_fields
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "plugins.save_settings", adm_s,
                    {"plugin_name": "demo", "values": {"fixed_tag": "hack"}},
                    db=app.db,
                )
            with pytest.raises(ForbiddenError):
                await app.router.call(
                    "plugins.save_settings", adm_s,
                    {"plugin_name": "demo", "values": {"mode": "safe"}},
                    db=app.db,
                )

            # Валидация границ
            with pytest.raises(InvalidParamsError):
                await app.router.call(
                    "plugins.save_settings", adm_s,
                    {"plugin_name": "demo", "values": {"limit": 999}},
                    db=app.db,
                )

            # live применяется сразу через ClusterBus; restart сохраняется, но НЕ меняется в рантайме;
            # secret="***" не перезаписывает текущий секрет
            save_res = await app.router.call(
                "plugins.save_settings", adm_s,
                {
                    "plugin_name": "demo",
                    "values": {"limit": 42, "workers": 8, "api_key": "***"},
                },
                db=app.db,
            )
            assert save_res["applied_live"] == ["api_key", "limit"]
            assert save_res["pending_restart"] == ["workers"]
            assert plugin.get_settings()["limit"] == 42
            assert plugin.get_settings()["workers"] == 2  # ещё НЕ применилось!
            assert plugin.get_settings()["api_key"] == "init-secret"
            assert any(et == EVENT_PLUGIN_SETTINGS_UPDATED for et, _ in bus.events)

            # Действие и табличное представление
            act_res = await app.router.call(
                "plugins.run_action", adm_s,
                {"plugin_name": "demo", "action_name": "reset", "params": {"note": "ok"}},
                db=app.db,
            )
            assert act_res["result"] == {"reset_calls": 1, "echo": "ok"}

            tbl_res = await app.router.call(
                "plugins.table_query", adm_s,
                {"plugin_name": "demo", "search": "alp"},
                db=app.db,
            )
            assert tbl_res["total"] == 1
            assert tbl_res["items"][0]["k"] == "alpha"
        finally:
            await app.shutdown()

        # После "рестарта" поле restart ("workers": 8) и live ("limit": 42) загружаются из pf_plugin_config!
        plugin2 = DemoPlugin(locked_fields={"mode"}, limit=15)
        app2 = PyFerroApp(
            db=Database(f"sqlite+aiosqlite:///{db_path}"),
            file_storage=FileStorage(storage_dir=tmp_path / "storage", tmp_root=tmp_path / "tmp"),
            secret_key=SECRET,
        )
        app2.use(plugin2)
        await app2.startup()
        try:
            assert plugin2.get_settings()["limit"] == 42
            assert plugin2.get_settings()["workers"] == 8
            assert plugin2.get_settings()["mode"] == "fast"
            assert plugin2.get_settings()["fixed_tag"] == "from-code"
        finally:
            await app2.shutdown()


class TestClusterBusAndNotifyUser:
    @pytest.mark.asyncio
    async def test_notify_user_payload_limit_and_bus_events(self, tmp_path: Path) -> None:
        bus = RecordingBus()
        app = _make_app(tmp_path)
        app.bus = bus
        await app.startup()
        try:
            # Лимит payload 7500 байт
            with pytest.raises(ValueError, match="лимит"):
                await app.notify_user(1, "big.event", {"blob": "x" * (MAX_BUS_PAYLOAD_BYTES + 100)})

            # Записываем события notify_user / broadcast / disconnect_user на шине
            u1_notes: list[tuple[str, Any]] = []
            u2_notes: list[tuple[str, Any]] = []
            u1_closed: list[int] = []

            async def n1(ev: str, pl: Any) -> None:
                u1_notes.append((ev, pl))

            async def n2(ev: str, pl: Any) -> None:
                u2_notes.append((ev, pl))

            async def c1(code: int) -> None:
                u1_closed.append(code)

            s1 = Session("s1", SessionData(11, "u1", frozenset({USER_ROLE})), notify=n1, close=c1)
            s2 = Session("s2", SessionData(22, "u2", frozenset({USER_ROLE})), notify=n2)
            app._sessions.add(s1)
            app._sessions.add(s2)

            await app.notify_user(11, "balance.updated", {"amount": "100.00"})
            assert u1_notes == [("balance.updated", {"amount": "100.00"})]
            assert u2_notes == []

            await app.broadcast_notification("system.alert", {"msg": "hi"})
            assert ("system.alert", {"msg": "hi"}) in u1_notes
            assert ("system.alert", {"msg": "hi"}) in u2_notes

            await app.broadcast_notification("$cache.invalidate", {"methods": ["X.y"], "tables": ["t"]})
            await app.disconnect_user(11)
            assert len(u1_closed) == 1

            event_types = [et for et, _ in bus.events]
            assert EVENT_USER_NOTIFY in event_types
            assert EVENT_BROADCAST in event_types
            assert EVENT_CACHE_INVALIDATE in event_types
            assert EVENT_USER_DISCONNECT in event_types
        finally:
            await app.shutdown()


class TestRpcHooksAndPluginMigrations:
    @pytest.mark.asyncio
    async def test_rpc_hooks_order_error_and_zero_overhead_default(self, tmp_path: Path) -> None:
        app = _make_app(tmp_path)
        assert app.router._before_hooks == []
        assert app.router._after_hooks == []

        log: list[dict[str, Any]] = []

        async def before(ctx: RpcContext) -> None:
            ctx.state["tag"] = "seen"
            if ctx.method_name == "Demo.blocked":
                raise ForbiddenError("Blocked by hook")

        async def after(ctx: RpcContext, result: Any, error: BaseException | None, duration_ms: float) -> None:
            log.append({
                "method": ctx.method_name,
                "transport": ctx.transport,
                "ip": ctx.client_ip,
                "tag": ctx.state.get("tag"),
                "result": result,
                "error": type(error).__name__ if error else None,
                "duration_ms": duration_ms,
            })

        class Demo:
            @app.router.rpc_method(public=True)
            async def echo(text_val: str) -> str:
                return text_val

            @app.router.rpc_method(public=True)
            async def blocked() -> str:
                return "never"

        app.router.add_before_hook(before)
        app.router.add_after_hook(after)
        await app.startup()
        try:
            proto = MockRSGIWebsocketProtocol([
                make_ws_message(orjson.dumps({"jsonrpc": "2.0", "id": 1, "method": "Demo.echo", "params": {"text_val": "hi"}}).decode()),
                make_ws_message(orjson.dumps({"jsonrpc": "2.0", "id": 2, "method": "Demo.blocked"}).decode()),
                make_ws_close(),
            ])
            await app(MockRSGIScope(proto="websocket", path="/ws", client="10.0.0.5:54321"), proto)

            assert len(log) == 2
            assert log[0]["method"] == "Demo.echo"
            assert log[0]["transport"] == "ws"
            assert log[0]["ip"] == "10.0.0.5"
            assert log[0]["result"] == "hi"
            assert log[0]["error"] is None
            assert log[0]["duration_ms"] >= 0.0

            assert log[1]["method"] == "Demo.blocked"
            assert log[1]["error"] == "ForbiddenError"
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_plugin_extra_migrations(self, tmp_path: Path) -> None:
        async def upgrade_plug(session: Any) -> None:
            await session.execute(text("CREATE TABLE pf_custom_plugin_tbl (id INTEGER PRIMARY KEY)"))
            await session.commit()

        class MigPlugin(PyFerroPlugin):
            name = "mig_plug"
            migrations = [Migration(version="mig_plug:1.0.0", upgrade=upgrade_plug)]

        db = Database(f"sqlite+aiosqlite:///{tmp_path / 'plug_mig.db'}")
        app = PyFerroApp(db=db, secret_key=SECRET)
        app.use(MigPlugin())

        applied = await run_migrations(db, extra_migrations=app.plugin_migrations())
        assert "mig_plug:1.0.0" in applied
        assert await run_migrations(db, extra_migrations=app.plugin_migrations()) == []

        async with db.session() as session:
            tables = {
                r[0]
                for r in await session.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
            }
        assert "pf_custom_plugin_tbl" in tables
        await db.close()
