"""
Миграция схемы БД для PyFerro v2.4.0 (таблица учёта применённых миграций `pf_schema_version`).
"""

from __future__ import annotations

import logging

from sqlalchemy import Column, MetaData, String, Table
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pyferro.migrations")

_METADATA = MetaData()

_SCHEMA_VERSION = Table(
    "pf_schema_version",
    _METADATA,
    Column("version", String(32), primary_key=True, nullable=False),
    Column("applied_at", String(40), nullable=False),
)

TABLES: tuple[Table, ...] = (_SCHEMA_VERSION,)


async def upgrade(session: AsyncSession) -> None:
    """
    Создаёт таблицу `pf_schema_version` (версия миграции -> время применения).
    Раннер создаёт её и сам, поэтому операция идемпотентна.
    """
    logger.info("Applying migration for v2.4.0 (pf_schema_version)...")
    await session.run_sync(
        lambda s: _METADATA.create_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()


async def downgrade(session: AsyncSession) -> None:
    """Откат изменений схемы для версии 2.4.0."""
    logger.info("Reverting migration for v2.4.0 (pf_schema_version)...")
    await session.run_sync(
        lambda s: _METADATA.drop_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()
