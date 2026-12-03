"""Тесты раннера миграций БД (`pyferro2.migrations.runner`) и CLI-флага `--migrate`."""

import asyncio
from pathlib import Path

import pytest
from sqlalchemy import text

from pyferro2.db import Database
from pyferro2.migrations.runner import (
    Migration,
    MigrationError,
    discover_migrations,
    get_applied_versions,
    get_pending,
    run_migrations,
)
from pyferro2.server import PyFerroApp


def _db(tmp_path: Path, name: str = "m.db") -> Database:
    return Database(f"sqlite+aiosqlite:///{tmp_path / name}")


async def _applied(db: Database) -> set[str]:
    async with db.session() as session:
        return await get_applied_versions(session)


async def _tables(db: Database) -> set[str]:
    async with db.session() as session:
        rows = await session.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        return {r[0] for r in rows}


def test_discover_sorted_numerically() -> None:
    versions = [m.version for m in discover_migrations()]
    assert versions == sorted(versions, key=lambda v: tuple(int(p) for p in v.split(".")))
    assert "2.4.0" in versions and "2.0.0" in versions


def test_migrate_empty_db_then_idempotent(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = _db(tmp_path)
        expected = [m.version for m in discover_migrations()]

        assert await run_migrations(db) == expected
        assert await _applied(db) == set(expected)
        tables = await _tables(db)
        assert {"pf_schema_version", "pf_cache_config", "pf_auth_oauth", "pf_seo_config"} <= tables

        assert await run_migrations(db) == []
        await db.close()

    asyncio.run(scenario())


def test_migrate_old_db_without_version_table(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = _db(tmp_path)
        await db.create_tables()
        async with db.session() as session:
            # Старая БД: таблицы есть (create_all), но учёта версий нет, а таблицы из поздних миграций отсутствуют
            await session.execute(text("DROP TABLE IF EXISTS pf_cache_rules"))
            await session.commit()

        applied = await run_migrations(db)
        assert applied == [m.version for m in discover_migrations()]
        assert await _applied(db) == set(applied)
        assert {"pf_cache_rules", "pf_cache_config"} <= await _tables(db)
        await db.close()

    asyncio.run(scenario())


def test_failed_migration_stops_and_keeps_previous(tmp_path: Path) -> None:
    async def ok(session) -> None:  # noqa: ANN001
        await session.execute(text("CREATE TABLE t_ok (id INTEGER)"))
        await session.commit()

    async def boom(session) -> None:  # noqa: ANN001
        raise RuntimeError("boom")

    async def never(session) -> None:  # noqa: ANN001
        raise AssertionError("не должна вызываться")

    migrations = [Migration("1.0.0", ok), Migration("1.1.0", boom), Migration("1.2.0", never)]

    async def scenario() -> None:
        db = _db(tmp_path)
        with pytest.raises(MigrationError) as info:
            await run_migrations(db, migrations)
        assert info.value.version == "1.1.0"
        assert await _applied(db) == {"1.0.0"}

        async with db.session() as session:
            pending = await get_pending(session, migrations)
        assert [m.version for m in pending] == ["1.1.0", "1.2.0"]
        await db.close()

    asyncio.run(scenario())


def test_cli_migrate_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = _db(tmp_path, "cli.db")
    app = PyFerroApp(db=db)

    assert app.handle_cli(["--migrate"]) is True
    first = capsys.readouterr().out
    assert "2.4.0" in first

    assert app.handle_cli(["--migrate"]) is True
    assert "актуальна" in capsys.readouterr().out
    assert asyncio.run(_applied(db)) == {m.version for m in discover_migrations()}
