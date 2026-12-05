"""
Миграция схемы БД для PyFerro v2.2.0 (OAuth, SSO, внешняя аутентификация и системная конфигурация).
"""

from __future__ import annotations

import logging

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pyferro.migrations")

_METADATA = MetaData()

# Заглушка для разрешения ForeignKey("pf_auth_user.id"); в TABLES не входит и не создаётся/не удаляется здесь.
Table("pf_auth_user", _METADATA, Column("id", Integer, primary_key=True))

_AUTH_CONFIG = Table(
    "pf_auth_config",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("key", String(64), unique=True, index=True, nullable=False),
    Column("is_enabled", Boolean, server_default=true(), nullable=False),
    Column("config_json", Text, server_default="{}", nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

_AUTH_OAUTH = Table(
    "pf_auth_oauth",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column(
        "user_id",
        Integer,
        ForeignKey("pf_auth_user.id", ondelete="CASCADE", name="fk_pf_auth_oauth_user"),
        index=True,
        nullable=False,
    ),
    Column("provider", String(32), index=True, nullable=False),
    Column("provider_user_id", String(128), index=True, nullable=False),
    Column("data_json", Text, server_default="{}", nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    UniqueConstraint("provider", "provider_user_id", name="uq_pf_auth_oauth_provider_user"),
)

TABLES: tuple[Table, ...] = (_AUTH_CONFIG, _AUTH_OAUTH)


async def upgrade(session: AsyncSession) -> None:
    """
    Применяет изменения схемы БД для версии 2.2.0:
    1. Создаёт таблицу `pf_auth_config` для хранения настроек провайдеров, SMTP и брендинга.
    2. Создаёт таблицу `pf_auth_oauth` для связывания внешних профилей с пользователями.
    """
    logger.info("Applying migration for v2.2.0 (pf_auth_config & pf_auth_oauth)...")
    await session.run_sync(
        lambda s: _METADATA.create_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()


async def downgrade(session: AsyncSession) -> None:
    """Откат изменений схемы для версии 2.2.0."""
    logger.info("Reverting migration for v2.2.0 (pf_auth_oauth & pf_auth_config)...")
    await session.run_sync(
        lambda s: _METADATA.drop_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()
