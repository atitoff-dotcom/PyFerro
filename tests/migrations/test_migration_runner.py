"""Тесты раннера миграций БД (`pyferro2.migrations.runner`), совместимости с PostgreSQL и CLI-флага `--migrate`."""

import asyncio
import importlib
from pathlib import Path
import re

import pytest
from sqlalchemy import Integer, select, text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

import pyferro2.__main__ as cli_main
from pyferro2.auth.models import Role, User
from pyferro2.cache.models import CacheConfigRecord, CacheRuleRecord
from pyferro2.db import Base, DEFAULT_DB_URL, Database, resolve_db_url
import pyferro2.files.models  # noqa: F401
from pyferro2.migrations.runner import (
    Migration,
    MigrationError,
    discover_migrations,
    get_applied_versions,
    get_pending,
    run_migrations,
)
from pyferro2.oauth.models import AuthConfig, OAuthAccount
from pyferro2.seo.models import SeoConfigRecord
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
        assert {
            "pf_auth_user",
            "pf_auth_role",
            "pf_schema_version",
            "pf_cache_config",
            "pf_auth_oauth",
            "pf_seo_config",
        } <= tables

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


def test_migrations_compile_cleanly_for_postgresql_and_sqlite() -> None:
    pg_dialect = postgresql.dialect()
    sq_dialect = sqlite.dialect()

    for migration in discover_migrations():
        mod_name = f"pyferro2.migrations.migration_v{migration.version.replace('.', '_')}"
        module = importlib.import_module(mod_name)
        tables = getattr(module, "TABLES", ())
        assert tables, f"В {mod_name} должна быть определена кортеж-константа TABLES"

        for table in tables:
            pg_sql = str(CreateTable(table).compile(dialect=pg_dialect))
            sq_sql = str(CreateTable(table).compile(dialect=sq_dialect))
            assert "CREATE TABLE" in pg_sql
            assert "CREATE TABLE" in sq_sql

            # Проверяем отсутствие SQLite-специфики в PostgreSQL DDL
            assert "AUTOINCREMENT" not in pg_sql.upper()
            assert "DATETIME" not in pg_sql.upper()
            assert not re.search(r"BOOLEAN\s+DEFAULT\s+[01]\b", pg_sql, re.IGNORECASE)

            if "id" in table.c and isinstance(table.c.id.type, Integer) and table.c.id.primary_key:
                assert "SERIAL" in pg_sql.upper()

            for col in table.columns:
                if col.name in ("created_at", "updated_at"):
                    assert "TIMESTAMP WITH TIME ZONE" in pg_sql.upper()

            if any(col.server_default is not None and str(col.type) == "BOOLEAN" for col in table.columns):
                assert re.search(r"DEFAULT\s+(true|false)\b", pg_sql, re.IGNORECASE)

            for index in table.indexes:
                pg_idx = str(CreateIndex(index).compile(dialect=pg_dialect))
                sq_idx = str(CreateIndex(index).compile(dialect=sq_dialect))
                assert "CREATE" in pg_idx and "INDEX" in pg_idx
                assert "CREATE" in sq_idx and "INDEX" in sq_idx


def test_migrations_match_orm_metadata_schema() -> None:
    for version in ("2.0.0", "2.1.0", "2.2.0", "2.3.0"):
        mod_name = f"pyferro2.migrations.migration_v{version.replace('.', '_')}"
        module = importlib.import_module(mod_name)
        for table in module.TABLES:
            assert table.name in Base.metadata.tables, f"{table.name} отсутствует в Base.metadata"
            orm_table = Base.metadata.tables[table.name]
            assert {c.name for c in table.columns} == {c.name for c in orm_table.columns}
            assert {c.name for c in table.primary_key.columns} == {
                c.name for c in orm_table.primary_key.columns
            }
            for col in table.columns:
                assert col.nullable == orm_table.columns[col.name].nullable

    seo_cols = {c.name for c in Base.metadata.tables["pf_seo_config"].columns}
    assert "created_at" not in seo_cols
    assert "updated_at" not in seo_cols


def test_orm_roundtrip_on_migrated_db_without_create_all(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = _db(tmp_path, "orm_migrated.db")
        await run_migrations(db)

        async with db.session() as session:
            role = Role(name="tester", description="QA", is_system=False)
            user = User(username="alice", password_hash="hash", email="a@example.com")
            user.roles.append(role)
            session.add_all(
                [
                    role,
                    user,
                    SeoConfigRecord(site_url="https://example.com"),
                    AuthConfig(key="registration", is_enabled=True, config_json="{}"),
                    CacheConfigRecord(enabled=True),
                    CacheRuleRecord(method_name="items.list", cache_enabled=True),
                ]
            )
            await session.flush()
            session.add(
                OAuthAccount(
                    user_id=user.id,
                    provider="github",
                    provider_user_id="gh-1",
                    data_json="{}",
                )
            )
            await session.commit()

        async with db.session() as session:
            seo = (await session.execute(select(SeoConfigRecord))).scalar_one()
            assert seo.site_url == "https://example.com"
            oauth = (await session.execute(select(OAuthAccount))).scalar_one()
            assert oauth.provider_user_id == "gh-1"
            rule = (await session.execute(select(CacheRuleRecord))).scalar_one()
            assert rule.cache_enabled is True

        await db.close()

    asyncio.run(scenario())


def test_resolve_db_url_and_env_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert resolve_db_url() == DEFAULT_DB_URL

    env_sqlite = f"sqlite+aiosqlite:///{tmp_path / 'env.db'}"
    monkeypatch.setenv("DATABASE_URL", env_sqlite)
    assert resolve_db_url() == env_sqlite
    db_from_env = Database()
    assert db_from_env.url == env_sqlite

    explicit_sqlite = f"sqlite+aiosqlite:///{tmp_path / 'explicit.db'}"
    db_explicit = Database(explicit_sqlite)
    assert db_explicit.url == explicit_sqlite

    asyncio.run(db_from_env.close())
    asyncio.run(db_explicit.close())

    pg_norm = resolve_db_url("postgresql://user:pass@localhost:5432/pl4")
    assert pg_norm in (
        "postgresql+asyncpg://user:pass@localhost:5432/pl4",
        "postgresql+psycopg://user:pass@localhost:5432/pl4",
    )
    pg_legacy = resolve_db_url("postgres://user:pass@localhost:5432/pl4")
    assert pg_legacy in (
        "postgresql+asyncpg://user:pass@localhost:5432/pl4",
        "postgresql+psycopg://user:pass@localhost:5432/pl4",
    )
    assert (
        resolve_db_url("postgresql+asyncpg://user:pass@localhost:5432/pl4")
        == "postgresql+asyncpg://user:pass@localhost:5432/pl4"
    )
    assert (
        resolve_db_url("postgresql+psycopg://user:pass@localhost:5432/pl4")
        == "postgresql+psycopg://user:pass@localhost:5432/pl4"
    )
    assert resolve_db_url("sqlite+aiosqlite:///custom.db") == "sqlite+aiosqlite:///custom.db"


def test_cli_migrate_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = _db(tmp_path, "cli.db")
    app = PyFerroApp(db=db)

    assert app.handle_cli(["--migrate"]) is True
    first = capsys.readouterr().out
    assert "2.4.0" in first

    assert app.handle_cli(["--migrate"]) is True
    assert "актуальна" in capsys.readouterr().out
    assert asyncio.run(_applied(db)) == {m.version for m in discover_migrations()}


def test_cli_migrate_respects_database_url_and_db_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env_db_path = tmp_path / "env_target.db"
    flag_db_path = tmp_path / "flag_target.db"
    app_db_path = tmp_path / "app_default.db"

    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{env_db_path}")
    cli_main.main(["--migrate"])
    assert "2.4.0" in capsys.readouterr().out
    env_db = Database(f"sqlite+aiosqlite:///{env_db_path}")
    assert asyncio.run(_applied(env_db)) == {m.version for m in discover_migrations()}
    asyncio.run(env_db.close())

    # --db переопределяет и DATABASE_URL, и app.db
    cli_main.main(["--migrate", "--db", f"sqlite+aiosqlite:///{flag_db_path}"])
    assert "2.4.0" in capsys.readouterr().out
    flag_db = Database(f"sqlite+aiosqlite:///{flag_db_path}")
    assert asyncio.run(_applied(flag_db)) == {m.version for m in discover_migrations()}
    asyncio.run(flag_db.close())

    override_db_path = tmp_path / "override_handle_cli.db"
    app = PyFerroApp(db=Database(f"sqlite+aiosqlite:///{app_db_path}"))
    assert app.handle_cli(["--migrate", f"--db=sqlite+aiosqlite:///{override_db_path}"]) is True
    assert "2.4.0" in capsys.readouterr().out
    assert not app_db_path.exists()
    override_db = Database(f"sqlite+aiosqlite:///{override_db_path}")
    assert asyncio.run(_applied(override_db)) == {m.version for m in discover_migrations()}
    asyncio.run(override_db.close())
    asyncio.run(app.db.close())

    with pytest.raises(SystemExit) as exc:
        cli_main.main(["--migrate", "--db"])
    assert exc.value.code == 2
