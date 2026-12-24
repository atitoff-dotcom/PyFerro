"""
Миграция схемы БД для PyFerro v2.5.0 (Production Hardening, Plugin Architecture & Plugin GUI).

Совместима с PostgreSQL и SQLite, 100% аддитивна и идемпотентна:
1. Добавляет колонку `token_version INTEGER NOT NULL DEFAULT 1` в `pf_auth_user`.
2. Создаёт служебные таблицы ядра и официальных плагинов:
   - `pf_revoked_tokens`
   - `pf_idempotency`
   - `pf_refresh_tokens`
   - `pf_upload_tx`
   - `pf_audit_log`
   - `pf_plugin_config`
"""

from __future__ import annotations

import logging

from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    inspect,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pyferro.migrations")

ADDED_COLUMNS: dict[str, set[str]] = {
    "pf_auth_user": {"token_version"},
}

_METADATA = MetaData()

_REVOKED_TOKENS = Table(
    "pf_revoked_tokens",
    _METADATA,
    Column("jti", String(64), primary_key=True, nullable=False),
    Column("expires_at", Integer, index=True, nullable=False),
)

_IDEMPOTENCY = Table(
    "pf_idempotency",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=True),
    Column("method_name", String(150), nullable=False),
    Column("idempotency_key", String(128), nullable=False),
    Column("params_hash", String(64), nullable=False),
    Column("status", String(16), nullable=False),
    Column("result_json", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("expires_at", Integer, index=True, nullable=False),
    UniqueConstraint("user_id", "method_name", "idempotency_key", name="uq_pf_idempotency_scope"),
)

_REFRESH_TOKENS = Table(
    "pf_refresh_tokens",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("token_hash", String(64), unique=True, nullable=False),
    Column("user_id", Integer, index=True, nullable=False),
    Column("family_id", String(64), index=True, nullable=False),
    Column("expires_at", Integer, index=True, nullable=False),
    Column("idle_expires_at", Integer, nullable=False),
    Column("rotated_at", Integer, nullable=True),
    Column("revoked_at", Integer, nullable=True),
    Column("ip", String(64), server_default="", nullable=False),
    Column("user_agent", String(255), server_default="", nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

_UPLOAD_TX = Table(
    "pf_upload_tx",
    _METADATA,
    Column("folder_hash", String(64), primary_key=True, nullable=False),
    Column("creator_id", Integer, index=True, nullable=True),
    Column("files_json", Text, server_default="{}", nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("expires_at", Integer, index=True, nullable=False),
)

_AUDIT_LOG = Table(
    "pf_audit_log",
    _METADATA,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), index=True, nullable=False),
    Column("user_id", Integer, index=True, nullable=True),
    Column("username", String(100), server_default="", nullable=False),
    Column("session_id", String(64), server_default="", nullable=False),
    Column("client_ip", String(64), server_default="", nullable=False),
    Column("transport", String(16), server_default="", nullable=False),
    Column("method_name", String(150), index=True, nullable=False),
    Column("status", String(16), index=True, nullable=False),
    Column("error_code", Integer, nullable=True),
    Column("duration_ms", Integer, server_default=text("0"), nullable=False),
    Column("params_summary", Text, server_default="", nullable=False),
)

_PLUGIN_CONFIG = Table(
    "pf_plugin_config",
    _METADATA,
    Column("plugin_name", String(64), primary_key=True, nullable=False),
    Column("config_json", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

TABLES: tuple[Table, ...] = (
    _REVOKED_TOKENS,
    _IDEMPOTENCY,
    _REFRESH_TOKENS,
    _UPLOAD_TX,
    _AUDIT_LOG,
    _PLUGIN_CONFIG,
)


def _add_token_version_sync(sync_session) -> None:  # noqa: ANN001
    conn = sync_session.connection()
    insp = inspect(conn)
    if not insp.has_table("pf_auth_user"):
        return
    cols = {c["name"] for c in insp.get_columns("pf_auth_user")}
    if "token_version" not in cols:
        conn.execute(
            text("ALTER TABLE pf_auth_user ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1")
        )


def _drop_token_version_sync(sync_session) -> None:  # noqa: ANN001
    conn = sync_session.connection()
    insp = inspect(conn)
    if not insp.has_table("pf_auth_user"):
        return
    cols = {c["name"] for c in insp.get_columns("pf_auth_user")}
    if "token_version" in cols:
        try:
            conn.execute(text("ALTER TABLE pf_auth_user DROP COLUMN token_version"))
        except Exception as exc:
            logger.warning("Could not drop pf_auth_user.token_version during downgrade: %s", exc)


async def upgrade(session: AsyncSession) -> None:
    """Применяет аддитивные изменения схемы БД для версии 2.5.0."""
    logger.info("Applying migration for v2.5.0 (token_version & plugin/security tables)...")
    await session.run_sync(_add_token_version_sync)
    await session.run_sync(
        lambda s: _METADATA.create_all(s.connection(), tables=list(TABLES), checkfirst=True)
    )
    await session.commit()


async def downgrade(session: AsyncSession) -> None:
    """Откат изменений схемы для версии 2.5.0."""
    logger.info("Reverting migration for v2.5.0...")
    await session.run_sync(
        lambda s: _METADATA.drop_all(s.connection(), tables=list(reversed(TABLES)), checkfirst=True)
    )
    await session.run_sync(_drop_token_version_sync)
    await session.commit()
