"""
Миграция схемы БД для PyFerro v2.3.0 (Автоматическое кеширование, Offline-First и Медиа-кеш IndexedDB).
"""

from __future__ import annotations

import logging

from sqlalchemy import Boolean, Column, Integer, MetaData, String, Table, false, text, true
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pyferro.migrations")

_METADATA = MetaData()

_CACHE_CONFIG = Table(
    "pf_cache_config",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("enabled", Boolean, server_default=true(), nullable=False),
    Column("liefi_timeout_ms", Integer, server_default=text("2500"), nullable=False),
    Column("max_media_mb", Integer, server_default=text("250"), nullable=False),
    Column("max_rpc_entries", Integer, server_default=text("2000"), nullable=False),
    Column("cache_epoch", Integer, server_default=text("1"), nullable=False),
)

_CACHE_RULES = Table(
    "pf_cache_rules",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("method_name", String(128), unique=True, index=True, nullable=False),
    Column("cache_enabled", Boolean, server_default=false(), nullable=False),
    Column("strategy", String(16), server_default="auto", nullable=False),
    Column("ttl_sec", Integer, server_default=text("300"), nullable=False),
    Column("prefetch_media", Boolean, server_default=false(), nullable=False),
    Column("preload_on_boot", Boolean, server_default=false(), nullable=False),
    Column("offline_outbox", Boolean, server_default=false(), nullable=False),
)

TABLES: tuple[Table, ...] = (_CACHE_CONFIG, _CACHE_RULES)


async def upgrade(session: AsyncSession) -> None:
    """
    Применяет изменения схемы БД для версии 2.3.0:
    1. Создаёт таблицу `pf_cache_config` для хранения глобальных настроек кеша и эпохи.
    2. Создаёт таблицу `pf_cache_rules` для хранения правил кеширования по методам.
    """
    logger.info("Applying migration for v2.3.0 (pf_cache_config & pf_cache_rules)...")
    await session.run_sync(
        lambda s: _METADATA.create_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()


async def downgrade(session: AsyncSession) -> None:
    """Откат изменений схемы для версии 2.3.0."""
    logger.info("Reverting migration for v2.3.0 (pf_cache_rules & pf_cache_config)...")
    await session.run_sync(
        lambda s: _METADATA.drop_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()
