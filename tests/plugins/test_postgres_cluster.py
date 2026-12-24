"""Тесты PostgresClusterPlugin (PostgresBus, PostgresUploadTxStore, advisory lock, workers>1 fail-fast)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import orjson
import pytest

from pyferro2.cache import cache_manager
from pyferro2.core import USER_ROLE, SessionData
from pyferro2.db import Database
from pyferro2.files import FileStorage
from pyferro2.plugins import PostgresBus, PostgresClusterPlugin, PostgresUploadTxStore
from pyferro2.server import PyFerroApp

SECRET = "postgres-cluster-plugin-test-secret-key-48bytes!!"


class TestPostgresClusterPlugin:
    @pytest.mark.asyncio
    async def test_fail_fast_workers_gt_1_without_distributed_bus(self, tmp_path: Path) -> None:
        app = PyFerroApp(
            db=Database("sqlite+aiosqlite:///:memory:"),
            file_storage=FileStorage(storage_dir=tmp_path / "s", tmp_root=tmp_path / "t"),
            secret_key=SECRET,
        )
        with pytest.raises(RuntimeError, match="ClusterBus"):
            app.run(workers=2)

    def test_channel_validation(self) -> None:
        db = Database("sqlite+aiosqlite:///:memory:")
        with pytest.raises(ValueError):
            PostgresBus(db, channel="bad; DROP TABLE users;--")

    @pytest.mark.asyncio
    async def test_bus_publish_self_dedup_peer_delivery_and_reconnect_flush(self, tmp_path: Path) -> None:
        published_wire: list[tuple[str, str]] = []
        connect_calls = 0
        reconnect_trigger = asyncio.Event()
        delivered_events: list[tuple[str, dict[str, Any]]] = []

        async def fake_notify(ch: str, msg: str) -> None:
            published_wire.append((ch, msg))

        async def fake_connect(ch: str, on_msg: Any) -> None:
            nonlocal connect_calls
            connect_calls += 1
            if connect_calls == 1:
                # Симулируем приход своего же сообщения (должно игнорироваться)
                if published_wire:
                    on_msg(published_wire[-1][1])
                # И чужого сообщения от другого воркера (должно доставиться)
                peer_msg = orjson.dumps({
                    "origin": "peer-worker-999",
                    "type": "user.notify",
                    "payload": {"user_id": 1, "event": "peer.ping", "payload": {"ok": True}},
                }).decode("utf-8")
                on_msg(peer_msg)
                await asyncio.sleep(0.01)
                raise ConnectionError("simulated PG drop")
            else:
                reconnect_trigger.set()
                await asyncio.sleep(5)

        plugin = PostgresClusterPlugin(
            channel="pf_test_chan",
            notify_fn=fake_notify,
            connect_fn=fake_connect,
            reconnect_max_delay=1.0,
        )
        app = PyFerroApp(
            db=Database("sqlite+aiosqlite:///:memory:"),
            file_storage=FileStorage(storage_dir=tmp_path / "s", tmp_root=tmp_path / "t"),
            secret_key=SECRET,
        )
        app.use(plugin)

        async def recorder(ev: str, pl: dict[str, Any]) -> None:
            delivered_events.append((ev, pl))

        app.bus.subscribe(recorder)

        # Заполняем локальные кэши, чтобы проверить их сброс при реконнекте
        tok = app.token_manager.issue_token(SessionData(7, "bob", frozenset({USER_ROLE})))
        cache_manager.put_entry("public:0:Demo.x:{}", "Demo.x", "public", None, {"v": 1}, set(), ttl_sec=60)
        assert tok in app.token_manager._cache
        assert "public:0:Demo.x:{}" in cache_manager._l1

        await app.startup()
        try:
            await asyncio.wait_for(reconnect_trigger.wait(), timeout=3.0)
            # После реконнекта кэши обязаны быть сброшены!
            assert plugin.bus is not None
            assert plugin.bus.reconnect_count >= 1
            assert tok not in app.token_manager._cache
            assert "public:0:Demo.x:{}" not in cache_manager._l1

            await app.bus.publish("custom.ev", {"x": 1})
            assert len(published_wire) >= 1
            assert published_wire[0][0] == "pf_test_chan"
            assert any(ev == "custom.ev" for ev, _ in delivered_events)

            status = await plugin.get_status(app)
            assert status["is_distributed"] is True
            assert status["channel"] == "pf_test_chan"
            assert status["reconnect_count"] >= 1
        finally:
            await app.shutdown()

    @pytest.mark.asyncio
    async def test_postgres_upload_tx_store_roundtrip_and_sweep(self, tmp_path: Path) -> None:
        db = Database("sqlite+aiosqlite:///:memory:")
        storage = FileStorage(storage_dir=tmp_path / "s", tmp_root=tmp_path / "t")
        plugin = PostgresClusterPlugin()
        app = PyFerroApp(db=db, file_storage=storage, secret_key=SECRET)
        app.use(plugin)
        await app.startup()
        try:
            assert isinstance(app.upload_tx_store, PostgresUploadTxStore)
            tx = await app.file_storage.init_upload_async(42)

            async def _chunks():
                yield b"multi-worker-file"

            await app.file_storage.receive_stream(tx.folder_hash, "mw.txt", "text/plain", _chunks())
            loaded = await app.file_storage.get_transaction_async(tx.folder_hash)
            assert loaded is not None
            assert loaded.creator_id == 42
            assert "mw.txt" in loaded.files

            async with db.session() as sess:
                recs = await app.file_storage.commit_upload(sess, tx.folder_hash, 42)
            assert len(recs) == 1
            assert await app.file_storage.get_transaction_async(tx.folder_hash) is None

            # Истёкшие записи удаляются sweep_expired_async
            tx2 = await app.file_storage.init_upload_async(42)
            expired = await app.upload_tx_store.sweep_expired_async(0, now=tx2.created_at + 99999)
            assert len(expired) == 1
        finally:
            await app.shutdown()
