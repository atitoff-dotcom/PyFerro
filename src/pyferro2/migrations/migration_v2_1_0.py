"""
Миграция схемы БД для PyFerro v2.1.0 (подсистема SEO, Dynamic Rendering и Site Tree).
"""

from __future__ import annotations

import logging

from sqlalchemy import Column, Integer, MetaData, String, Table, Text, text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pyferro.migrations")

_METADATA = MetaData()

_SEO_CONFIG = Table(
    "pf_seo_config",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("site_url", String(255), server_default="http://localhost:8080", nullable=False),
    Column("site_name", String(255), server_default="PyFerro 2.0 Application", nullable=False),
    Column("default_title", String(255), server_default="PyFerro 2.0 Application", nullable=False),
    Column(
        "default_description",
        Text,
        server_default="Современное реактивное веб-приложение на базе PyFerro 2.0",
        nullable=False,
    ),
    Column("default_og_image", String(512), server_default="", nullable=False),
    Column("default_lang", String(16), server_default="ru", nullable=False),
    Column("indexnow_key", String(128), server_default="", nullable=False),
    Column("sitemap_ttl", Integer, server_default=text("3600"), nullable=False),
    Column("tree_json", Text, server_default="{}", nullable=False),
)

TABLES: tuple[Table, ...] = (_SEO_CONFIG,)


async def upgrade(session: AsyncSession) -> None:
    """
    Применяет изменения схемы БД для версии 2.1.0:
    создаёт таблицу `pf_seo_config` для хранения настроек SEO и живого дерева сайта.
    """
    logger.info("Applying migration for v2.1.0 (pf_seo_config)...")
    await session.run_sync(
        lambda s: _METADATA.create_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()


async def downgrade(session: AsyncSession) -> None:
    """Откат изменений схемы для версии 2.1.0."""
    logger.info("Reverting migration for v2.1.0 (pf_seo_config)...")
    await session.run_sync(
        lambda s: _METADATA.drop_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()
