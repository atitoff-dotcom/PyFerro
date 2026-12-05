"""
Миграция схемы БД для PyFerro v2.0.0 (базовые таблицы авторизации и метаданных файлов).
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
    false,
    func,
    text,
    true,
)
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pyferro.migrations")

_METADATA = MetaData()

_AUTH_ROLE = Table(
    "pf_auth_role",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(64), unique=True, index=True, nullable=False),
    Column("description", Text, server_default="", nullable=False),
    Column("is_system", Boolean, server_default=false(), nullable=False),
)

_AUTH_USER = Table(
    "pf_auth_user",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(100), unique=True, index=True, nullable=False),
    Column("password_hash", String(255), nullable=False),
    Column("email", String(255), nullable=True),
    Column("full_name", String(255), server_default="", nullable=False),
    Column("is_active", Boolean, server_default=true(), nullable=False),
)

_AUTH_USER_ROLE = Table(
    "pf_auth_user_role",
    _METADATA,
    Column("user_id", Integer, ForeignKey("pf_auth_user.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", Integer, ForeignKey("pf_auth_role.id", ondelete="CASCADE"), primary_key=True),
)

_AUTH_ROLE_PERMISSION = Table(
    "pf_auth_role_permission",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column(
        "role_id",
        Integer,
        ForeignKey("pf_auth_role.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    ),
    Column("permission", String(150), nullable=False),
    UniqueConstraint("role_id", "permission", name="uq_pf_role_permission"),
)

_FILE_METADATA = Table(
    "pf_file_metadata",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("creator_id", Integer, index=True, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("folder_hash", String(64), index=True, nullable=False),
    Column("filename", String(255), nullable=False),
    Column("original_name", String(512), nullable=False),
    Column("size", Integer, server_default=text("0"), nullable=False),
    Column("mime_type", String(128), server_default="application/octet-stream", nullable=False),
    Column("sha256", String(64), index=True, nullable=False),
    Column("is_public", Boolean, server_default=true(), nullable=False),
)

TABLES: tuple[Table, ...] = (
    _AUTH_ROLE,
    _AUTH_USER,
    _AUTH_USER_ROLE,
    _AUTH_ROLE_PERMISSION,
    _FILE_METADATA,
)


async def upgrade(session: AsyncSession) -> None:
    """Создаёт базовые таблицы v2.0.0 (`pf_auth_*` и `pf_file_metadata`), если их ещё нет."""
    logger.info("Applying migration for v2.0.0...")
    await session.run_sync(
        lambda s: _METADATA.create_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()


async def downgrade(session: AsyncSession) -> None:
    """Откат изменений схемы для версии 2.0.0."""
    logger.info("Reverting migration for v2.0.0...")
    await session.run_sync(
        lambda s: _METADATA.drop_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()
