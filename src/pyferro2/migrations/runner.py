"""
Раннер миграций БД PyFerro (`python -m pyferro2 --migrate`).

Находит модули `migration_vX_Y_Z.py`, сортирует их по числовой версии и применяет те, которых
ещё нет в таблице учёта `pf_schema_version`. Поддерживает дополнительные миграции из
`plugin.migrations` через параметр `extra_migrations`.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
import importlib
import logging
import pkgutil
import re

from sqlalchemy import Column, MetaData, String, Table, inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from pyferro2.db.engine import Database

logger = logging.getLogger("pyferro.migrations")

VERSION_TABLE = "pf_schema_version"
_MODULE_RE = re.compile(r"^migration_v(\d+)_(\d+)_(\d+)$")
_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

_VERSION_METADATA = MetaData()
_VERSION_TABLE = Table(
    VERSION_TABLE,
    _VERSION_METADATA,
    Column("version", String(32), primary_key=True, nullable=False),
    Column("applied_at", String(40), nullable=False),
)


class MigrationError(RuntimeError):
    """Миграция завершилась ошибкой; `version` содержит версию упавшей миграции."""

    def __init__(self, version: str, cause: BaseException) -> None:
        super().__init__(f"Миграция v{version} не применена: {cause}")
        self.version = version
        self.__cause__ = cause


@dataclass(frozen=True, slots=True)
class Migration:
    version: str
    upgrade: Callable[[AsyncSession], Awaitable[None]]

    @property
    def key(self) -> tuple[int, tuple[int, ...], str]:
        match = _SEMVER_RE.match(self.version)
        if match:
            return (0, tuple(int(p) for p in match.groups()), self.version)
        return (1, (), self.version)


def discover_migrations(
    extra_migrations: Iterable[Migration] | None = None,
) -> list[Migration]:
    """
    Возвращает все миграции пакета `pyferro2.migrations` плюс `extra_migrations`
    (дедуплицированные по `version` и отсортированные по ключу).
    """
    package = importlib.import_module("pyferro2.migrations")
    by_version: dict[str, Migration] = {}
    for info in pkgutil.iter_modules(package.__path__):
        match = _MODULE_RE.match(info.name)
        if not match:
            continue
        module = importlib.import_module(f"pyferro2.migrations.{info.name}")
        version = ".".join(match.groups())
        by_version[version] = Migration(version=version, upgrade=module.upgrade)
    if extra_migrations:
        for mig in extra_migrations:
            by_version.setdefault(mig.version, mig)
    found = list(by_version.values())
    found.sort(key=lambda m: m.key)
    return found


async def ensure_version_table(session: AsyncSession) -> None:
    await session.run_sync(lambda s: _VERSION_TABLE.create(s.connection(), checkfirst=True))
    await session.commit()


async def get_applied_versions(session: AsyncSession) -> set[str]:
    """Версии, записанные в `pf_schema_version` (пустое множество, если таблицы ещё нет)."""
    has_table = await session.run_sync(lambda s: inspect(s.connection()).has_table(VERSION_TABLE))
    if not has_table:
        return set()
    rows = await session.execute(text(f"SELECT version FROM {VERSION_TABLE}"))
    return {row[0] for row in rows}


async def get_pending(
    session: AsyncSession,
    migrations: list[Migration] | None = None,
    *,
    extra_migrations: Iterable[Migration] | None = None,
) -> list[Migration]:
    migrations = (
        discover_migrations(extra_migrations=extra_migrations)
        if migrations is None
        else migrations
    )
    applied = await get_applied_versions(session)
    return [m for m in migrations if m.version not in applied]


async def run_migrations(
    db: Database,
    migrations: list[Migration] | None = None,
    *,
    extra_migrations: Iterable[Migration] | None = None,
) -> list[str]:
    """Применяет ожидающие миграции по порядку. Возвращает список применённых версий."""
    migrations = (
        discover_migrations(extra_migrations=extra_migrations)
        if migrations is None
        else migrations
    )
    applied_now: list[str] = []
    async with db.session() as session:
        await ensure_version_table(session)
        for migration in await get_pending(session, migrations):
            try:
                await migration.upgrade(session)
                await session.execute(
                    text(f"INSERT INTO {VERSION_TABLE} (version, applied_at) VALUES (:v, :t)"),
                    {"v": migration.version, "t": datetime.now(timezone.utc).isoformat()},
                )
                await session.commit()
            except Exception as exc:
                await session.rollback()
                raise MigrationError(migration.version, exc) from exc
            logger.info("Applied migration v%s", migration.version)
            applied_now.append(migration.version)
    return applied_now
