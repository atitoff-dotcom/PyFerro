"""
Менеджер бизнес-логики внешней авторизации, брендинга, CSRF state и регистрации.
"""

import re
import secrets
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pyferro2.auth.models import Role, User
from pyferro2.auth.passwords import hash_password_async
from pyferro2.core.json import json_dumps
from pyferro2.core.session_data import SessionData
from pyferro2.oauth.models import AuthConfig, OAuthAccount
from pyferro2.oauth.providers import ExternalUserProfile, PROVIDERS
from pyferro2.rpc.errors import ForbiddenError, NotFoundError, ValidationError

SECRET_CONFIG_KEYS: frozenset[str] = frozenset({"password", "client_secret", "bot_token"})
SECRET_MASK = "***"

DEFAULT_CONFIGS: dict[str, dict[str, Any]] = {
    "oauth": {
        "is_enabled": True,
        "config": {},
    },
    "branding": {
        "is_enabled": True,
        "config": {
            "app_title": "PyFerro 2.0 Admin",
            "app_logo_svg": "",
        },
    },
    "registration": {
        "is_enabled": True,
        "config": {
            "allow_registration": False,
            "require_email_verification": False,
        },
    },
    "smtp": {
        "is_enabled": False,
        "config": {
            "host": "smtp.gmail.com",
            "port": 587,
            "user": "",
            "password": "",
            "from_email": "",
            "use_ssl": False,
            "use_starttls": True,
        },
    },
    "vk": {
        "is_enabled": False,
        "config": {
            "client_id": "",
            "client_secret": "",
            "redirect_uri": "",
        },
    },
    "yandex": {
        "is_enabled": False,
        "config": {
            "client_id": "",
            "client_secret": "",
            "redirect_uri": "",
        },
    },
    "telegram": {
        "is_enabled": False,
        "config": {
            "bot_token": "",
            "bot_username": "",
        },
    },
    "google": {
        "is_enabled": False,
        "config": {
            "client_id": "",
            "client_secret": "",
            "redirect_uri": "",
        },
    },
}


class OAuthStateStore:
    """Одноразовое серверное хранилище CSRF `state` для OAuth2-провайдеров (TTL 10 мин)."""

    def __init__(self, ttl_seconds: float = 600.0) -> None:
        self.ttl_seconds: float = float(ttl_seconds)
        self._states: dict[tuple[str, str], float] = {}

    def sweep_expired(self, now: float | None = None) -> int:
        ts = time.monotonic() if now is None else now
        expired = [k for k, exp in self._states.items() if exp <= ts]
        for k in expired:
            self._states.pop(k, None)
        return len(expired)

    def issue(self, provider: str, state: str | None = None) -> str:
        now = time.monotonic()
        self.sweep_expired(now)
        actual_state = state.strip() if (state and state.strip()) else secrets.token_urlsafe(24)
        self._states[(provider, actual_state)] = now + self.ttl_seconds
        return actual_state

    def consume(self, provider: str, state: str | None) -> bool:
        now = time.monotonic()
        self.sweep_expired(now)
        if not state or not state.strip():
            return False
        exp = self._states.pop((provider, state.strip()), None)
        return exp is not None and exp > now

    def clear(self) -> None:
        self._states.clear()


oauth_state_store = OAuthStateStore()


def mask_config_secrets(config: dict[str, Any]) -> dict[str, Any]:
    """Возвращает копию словаря настроек с замаскированными секретными ключами (`"***"`)."""
    masked = dict(config)
    for key in SECRET_CONFIG_KEYS:
        if key in masked and masked[key]:
            masked[key] = SECRET_MASK
    return masked


def merge_config_secrets(existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    """Сохраняет прежние значения секретных полей, если клиент передал `"***"`."""
    merged = dict(incoming)
    for key in SECRET_CONFIG_KEYS:
        if merged.get(key) == SECRET_MASK and key in existing:
            merged[key] = existing[key]
    return merged


async def seed_auth_configs(db: AsyncSession) -> None:
    """Инициализирует дефолтные системные настройки брендинга и провайдеров, если они отсутствуют."""
    for key, spec in DEFAULT_CONFIGS.items():
        stmt = select(AuthConfig).where(AuthConfig.key == key)
        record = (await db.execute(stmt)).scalar_one_or_none()
        if record is None:
            record = AuthConfig(
                key=key,
                is_enabled=spec["is_enabled"],
                config_json=json_dumps(spec["config"]).decode("utf-8"),
            )
            db.add(record)
    await db.commit()


async def get_auth_config(db: AsyncSession, key: str) -> AuthConfig | None:
    """Получает запись конфигурации по ключу."""
    stmt = select(AuthConfig).where(AuthConfig.key == key)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_or_create_config(db: AsyncSession, key: str) -> AuthConfig:
    """Получает или создает запись конфигурации."""
    cfg = await get_auth_config(db, key)
    if cfg is None:
        def_spec = DEFAULT_CONFIGS.get(key, {"is_enabled": False, "config": {}})
        cfg = AuthConfig(
            key=key,
            is_enabled=def_spec["is_enabled"],
            config_json=json_dumps(def_spec["config"]).decode("utf-8"),
        )
        db.add(cfg)
        await db.commit()
    return cfg


def sanitize_username(raw: str) -> str:
    """Очищает строку логина, оставляя безопасные символы [a-zA-Z0-9_-]."""
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "", raw.strip().lower())
    return cleaned or "user"


async def find_available_username(db: AsyncSession, base_name: str) -> str:
    """Генерирует свободный username на основе базы, добавляя суффикс при коллизиях."""
    candidate = sanitize_username(base_name)
    suffix = 1
    current = candidate
    while True:
        stmt = select(User.id).where(User.username == current)
        exists = (await db.execute(stmt)).scalar_one_or_none()
        if exists is None:
            return current
        current = f"{candidate}_{suffix}"
        suffix += 1


async def link_or_create_oauth_user(
    db: AsyncSession,
    profile: ExternalUserProfile,
    session_data: SessionData,
    *,
    enable_registration: bool = True,
) -> User:
    """
    Основная логика связывания пользователя:
    1. Если сессия авторизована -> привязываем к текущему user_id.
    2. Если есть связка в pf_auth_oauth -> авторизуем найденного пользователя.
    3. Если email подтверждён (`email_verified=True`) и совпал с pf_auth_user -> привязываем к нему.
    4. Иначе -> проверяем флаг регистрации (политика и БД), создаем User + OAuthAccount.
    """
    # 1. Если пользователь уже вошел в систему
    if not session_data.is_guest and session_data.user_id is not None:
        user_stmt = select(User).where(User.id == session_data.user_id)
        current_user = (await db.execute(user_stmt)).scalar_one_or_none()
        if current_user is None:
            raise NotFoundError("Текущий пользователь не найден")

        acc_stmt = select(OAuthAccount).where(
            OAuthAccount.provider == profile.provider,
            OAuthAccount.provider_user_id == profile.provider_user_id,
        )
        existing_acc = (await db.execute(acc_stmt)).scalar_one_or_none()
        if existing_acc is not None:
            if existing_acc.user_id != current_user.id:
                raise ValidationError("Этот внешний профиль уже привязан к другому пользователю")
            existing_acc.profile_data = profile.raw_data
        else:
            new_acc = OAuthAccount(
                user_id=current_user.id,
                provider=profile.provider,
                provider_user_id=profile.provider_user_id,
            )
            new_acc.profile_data = profile.raw_data
            db.add(new_acc)
        await db.commit()
        return current_user

    # 2. Поиск существующей связки в pf_auth_oauth
    acc_stmt = select(OAuthAccount).where(
        OAuthAccount.provider == profile.provider,
        OAuthAccount.provider_user_id == profile.provider_user_id,
    )
    oauth_acc = (await db.execute(acc_stmt)).scalar_one_or_none()
    if oauth_acc is not None:
        user_stmt = select(User).where(User.id == oauth_acc.user_id)
        existing_user = (await db.execute(user_stmt)).scalar_one_or_none()
        if existing_user is not None:
            if not existing_user.is_active:
                raise ForbiddenError("Учетная запись заблокирована")
            oauth_acc.profile_data = profile.raw_data
            await db.commit()
            return existing_user

    # 3. Бесшовное связывание по Email (ТОЛЬКО для подтверждённых email)
    if profile.email and profile.email_verified:
        email_stmt = select(User).where(User.email == profile.email.strip().lower())
        matched_user = (await db.execute(email_stmt)).scalar_one_or_none()
        if matched_user is not None:
            if not matched_user.is_active:
                raise ForbiddenError("Учетная запись заблокирована")
            new_acc = OAuthAccount(
                user_id=matched_user.id,
                provider=profile.provider,
                provider_user_id=profile.provider_user_id,
            )
            new_acc.profile_data = profile.raw_data
            db.add(new_acc)
            await db.commit()
            return matched_user

    # 4. Регистрация нового пользователя
    if not enable_registration:
        raise ForbiddenError("Регистрация новых пользователей отключена политикой приложения")
    reg_cfg = await get_or_create_config(db, "registration")
    if not reg_cfg.is_enabled or not reg_cfg.config.get("allow_registration", False):
        raise ForbiddenError("Регистрация новых пользователей отключена администратором")

    base_username = profile.username or (
        profile.email.split("@")[0] if profile.email else f"{profile.provider}_{profile.provider_user_id}"
    )
    final_username = await find_available_username(db, base_username)

    new_user = User(
        username=final_username,
        email=profile.email.strip().lower() if profile.email else None,
        full_name=profile.display_name or final_username,
        is_active=True,
        password_hash=await hash_password_async(secrets.token_urlsafe(32)),
    )

    role_stmt = select(Role).where(Role.name == "user")
    user_role = (await db.execute(role_stmt)).scalar_one_or_none()
    if user_role is not None:
        new_user.roles.append(user_role)

    db.add(new_user)
    await db.flush()

    new_acc = OAuthAccount(
        user_id=new_user.id,
        provider=profile.provider,
        provider_user_id=profile.provider_user_id,
    )
    new_acc.profile_data = profile.raw_data
    db.add(new_acc)

    await db.commit()
    await db.refresh(new_user)
    return new_user
