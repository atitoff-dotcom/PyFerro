"""
Миграция схемы БД для PyFerro v2.4.0 (таблица учёта применённых миграций `pf_schema_version`).
"""

import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pyferro.migrations")


async def upgrade(session: AsyncSession) -> None:
    """
    Создаёт таблицу `pf_schema_version` (версия миграции -> время применения).
    Раннер создаёт её и сам, поэтому операция идемпотентна.
    """
    logger.info("Applying migration for v2.4.0 (pf_schema_version)...")
    await session.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS pf_schema_version (
                version VARCHAR(32) NOT NULL PRIMARY KEY,
                applied_at VARCHAR(40) NOT NULL
            );
            """
        )
    )
    await session.commit()


async def downgrade(session: AsyncSession) -> None:
    """Откат изменений схемы для версии 2.4.0."""
    logger.info("Reverting migration for v2.4.0 (pf_schema_version)...")
    await session.execute(text("DROP TABLE IF EXISTS pf_schema_version"))
    await session.commit()
