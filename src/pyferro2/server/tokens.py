"""
Гибридный менеджер JWT-токенов (`TokenManager`) для PyFerro 2.0.

Сочетает два преимущества:
1. **Совместимость с Nginx**: каждый токен — это стандартный JWT (`HS256`),
   который может проверяться напрямую прокси-сервером Nginx (`auth_jwt`).
2. **Мгновенная O(1) скорость в Python**: выпущенные и проверенные токены кэшируются
   в оперативной памяти (`token_str -> SessionData`), поэтому повторные HTTP/WS-запросы
   не тратят CPU на криптографию `jwt.decode` и не обращаются к базе данных (~20 нс).
3. **Надёжный отзыв**:
   - Не удаляет `_revoked_users` при повторном логине (старые JWT остаются отозванными).
   - Поддерживает `token_version` (`tv` claim) и таблицу `pf_revoked_tokens` на холодном пути
     (`resolve_token_async`).
"""

from __future__ import annotations

from http.cookies import SimpleCookie
import logging
import secrets
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs

import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pyferro2.core.constants import SESSION_COOKIE_NAME
from pyferro2.core.session_data import SessionData

if TYPE_CHECKING:
    from pyferro2.db.engine import Database

JWT_ALGORITHM = "HS256"
DEFAULT_TOKEN_TTL = 7 * 24 * 3600  # 7 суток
DEFAULT_DEV_SECRET_KEY = "pyferro2-dev-secret-key-change-in-prod-32b"
SWEEP_INTERVAL = 300  # секунд между автоматическими выметаниями
SWEEP_MIN_SIZE = 1024  # минимальный размер хранилища для выметания по росту

logger = logging.getLogger(__name__)


class TokenManager:
    """
    Управляет сессионными JWT-токенами и целевыми (capability) токенами для файлов.
    """

    __slots__ = (
        "secret_key",
        "default_ttl",
        "strict_security",
        "revocation_store",
        "_cache",
        "_revoked_jtis",
        "_revoked_users",
        "_last_sweep",
        "_sweep_size",
    )

    def __init__(
        self,
        secret_key: str = DEFAULT_DEV_SECRET_KEY,
        default_ttl: int = DEFAULT_TOKEN_TTL,
        *,
        strict_security: bool = False,
    ) -> None:
        if not secret_key:
            raise ValueError("secret_key не может быть пустым")
        if strict_security and (secret_key == DEFAULT_DEV_SECRET_KEY or len(secret_key) < 32):
            raise RuntimeError(
                "В режиме strict_security=True требуется уникальный secret_key длиной не менее 32 символов"
            )
        if secret_key == DEFAULT_DEV_SECRET_KEY:
            logger.warning(
                "TokenManager использует дефолтный dev-ключ secret_key; "
                "задайте собственный секрет перед запуском в production"
            )
        self.secret_key: str = secret_key
        self.default_ttl: int = default_ttl
        self.strict_security: bool = bool(strict_security)
        self.revocation_store: Any = None
        # Кэш активных токенов в памяти: token_str -> (SessionData, exp_timestamp, jti, issued_ts)
        self._cache: dict[str, tuple[SessionData, int, str, float]] = {}
        # Отозванные jti: jti -> exp токена (после exp запись можно удалить)
        self._revoked_jtis: dict[str, int] = {}
        # Отозванные пользователи: user_id -> float timestamp отзыва (защищает и холодный путь jwt.decode).
        # Запись НЕ удаляется при повторном логине; живёт default_ttl с момента отзыва.
        self._revoked_users: dict[int, float] = {}
        self._last_sweep: int = int(time.time())
        self._sweep_size: int = 0

    def issue_token(
        self,
        session_data: SessionData,
        ttl_seconds: int | None = None,
        *,
        token_version: int = 1,
    ) -> str:
        """
        Выпускает стандартный JWT (`HS256`) для авторизованного пользователя
        и сохраняет его `SessionData` в O(1) кэше памяти.
        """
        if session_data.is_guest:
            raise ValueError("Нельзя выпустить сессионный токен для гостя")

        now_f = time.time()
        now = int(now_f)
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        if ttl > self.default_ttl:
            raise ValueError("ttl_seconds не может превышать default_ttl")
        exp = now + ttl
        jti = secrets.token_hex(12)

        self._maybe_sweep(now)

        # НЕ удаляем _revoked_users[user_id], чтобы ранее украденные JWT не оживали!
        # Вместо этого гарантируем строгий порядок issued_ts > revoked_at для нового токена.
        revoked_at = self._revoked_users.get(session_data.user_id) if session_data.user_id is not None else None
        if revoked_at is not None and now_f <= revoked_at:
            issued_ts = revoked_at + 1e-6
        else:
            issued_ts = now_f

        payload: dict[str, Any] = {
            "typ": "access",
            "user_id": session_data.user_id,
            "username": session_data.username,
            "roles": sorted(session_data.roles),
            "permissions": sorted(session_data.permissions),
            "iat": now,
            "iat_ts": issued_ts,
            "tv": int(token_version),
            "exp": exp,
            "jti": jti,
        }
        token_str = jwt.encode(payload, self.secret_key, algorithm=JWT_ALGORITHM)
        self._cache[token_str] = (session_data, exp, jti, issued_ts)
        return token_str

    def decode_token_payload(
        self,
        token: str | None,
        *,
        verify_exp: bool = True,
    ) -> dict[str, Any] | None:
        """Безопасно проверяет подпись JWT и возвращает payload (или `None`)."""
        if not token or type(token) is not str:
            return None
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[JWT_ALGORITHM],
                options={"verify_exp": verify_exp},
            )
            return payload if isinstance(payload, dict) else None
        except Exception:
            return None

    @staticmethod
    def _token_issued_ts(payload: dict[str, Any]) -> float:
        raw_ts = payload.get("iat_ts")
        if raw_ts is not None:
            try:
                return float(raw_ts)
            except (TypeError, ValueError):
                pass
        try:
            return float(payload.get("iat") or 0)
        except (TypeError, ValueError):
            return 0.0

    def _is_cached_valid(
        self,
        cached: tuple[SessionData, int, str, float],
        now: int,
    ) -> bool:
        session_data, exp, jti, issued_ts = cached
        if now >= exp or (jti and jti in self._revoked_jtis):
            return False
        uid = session_data.user_id
        if uid is not None:
            revoked_at = self._revoked_users.get(uid)
            if revoked_at is not None and issued_ts <= revoked_at:
                return False
        return True

    def _validate_cold_payload(self, payload: dict[str, Any]) -> tuple[int, str, float, SessionData] | None:
        if payload.get("typ") != "access":
            return None

        jti = str(payload.get("jti") or "")
        if jti and jti in self._revoked_jtis:
            return None

        uid = payload.get("user_id")
        token_ts = self._token_issued_ts(payload)
        if type(uid) is int:
            revoked_at = self._revoked_users.get(uid)
            if revoked_at is not None and token_ts <= revoked_at:
                return None

        try:
            session_data = SessionData(
                user_id=uid,
                username=str(payload.get("username") or ""),
                roles=frozenset(payload.get("roles") or ()),
                permissions=frozenset(payload.get("permissions") or ()),
            )
        except (TypeError, ValueError):
            return None

        exp = int(payload.get("exp") or (int(time.time()) + self.default_ttl))
        return exp, jti, token_ts, session_data

    def resolve_token(self, token: str | None) -> SessionData | None:
        """
        Синхронно проверяет токен и возвращает `SessionData` (или `None`).

        Быстрый путь (99.9% вызовов): берет готовый `SessionData` из словаря в RAM за ~20 нс.
        Холодный путь (после перезапуска сервера): проверяет подпись JWT и восстанавливает `SessionData`.
        """
        if not token or type(token) is not str:
            return None

        now = int(time.time())

        cached = self._cache.get(token)
        if cached is not None:
            if self._is_cached_valid(cached, now):
                return cached[0]
            self._cache.pop(token, None)
            return None

        payload = self.decode_token_payload(token, verify_exp=True)
        if payload is None:
            return None

        validated = self._validate_cold_payload(payload)
        if validated is None:
            return None

        exp, jti, token_ts, session_data = validated
        self._cache[token] = (session_data, exp, jti, token_ts)
        return session_data

    async def resolve_token_async(
        self,
        token: str | None,
        db: Database | AsyncSession | None = None,
    ) -> SessionData | None:
        """
        Асинхронная проверка токена с защитой холодного пути через БД:
        1. Горячий путь (99.9% вызовов): ~20 нс из RAM без обращений к БД.
        2. Холодный путь: проверяет `pf_revoked_tokens`, `User.is_active` и `User.token_version == payload["tv"]`.
        """
        if not token or type(token) is not str:
            return None

        now = int(time.time())

        cached = self._cache.get(token)
        if cached is not None:
            if self._is_cached_valid(cached, now):
                return cached[0]
            self._cache.pop(token, None)
            return None

        payload = self.decode_token_payload(token, verify_exp=True)
        if payload is None:
            return None

        validated = self._validate_cold_payload(payload)
        if validated is None:
            return None

        exp, jti, token_ts, session_data = validated

        if db is not None:
            from pyferro2.auth.models import RevokedToken, User

            async def _check_db(db_sess: AsyncSession) -> bool:
                if jti:
                    rev_row = (
                        await db_sess.execute(select(RevokedToken.jti).where(RevokedToken.jti == jti))
                    ).scalar_one_or_none()
                    if rev_row is not None:
                        self._revoked_jtis[jti] = exp
                        return False
                if session_data.user_id is not None:
                    row = (
                        await db_sess.execute(
                            select(User.is_active, User.token_version).where(User.id == session_data.user_id)
                        )
                    ).first()
                    if row is None:
                        return False
                    is_active, db_tv = row
                    if not is_active:
                        return False
                    tok_tv = int(payload.get("tv", 1))
                    if int(db_tv) != tok_tv:
                        return False
                return True

            if isinstance(db, AsyncSession):
                ok = await _check_db(db)
            else:
                async with db.session() as db_sess:
                    ok = await _check_db(db_sess)
            if not ok:
                return None

        self._cache[token] = (session_data, exp, jti, token_ts)
        return session_data

    def revoke_token(self, token: str | None) -> None:
        """Мгновенно аннулирует токен в оперативной памяти (при вызове `auth.logout`)."""
        if not token:
            return
        cached = self._cache.pop(token, None)
        if cached is not None:
            _, exp, jti, _ = cached
            if jti:
                self._revoked_jtis[jti] = exp
            return

        payload = self.decode_token_payload(token, verify_exp=False)
        if payload is not None:
            jti = payload.get("jti")
            if jti:
                exp = int(payload.get("exp") or (int(time.time()) + self.default_ttl))
                self._revoked_jtis[str(jti)] = exp

    async def revoke_token_async(
        self,
        token: str | None,
        db: Database | AsyncSession | None = None,
    ) -> None:
        """Аннулирует токен в памяти и сохраняет его `jti` в таблице `pf_revoked_tokens`."""
        if not token:
            return
        jti: str | None = None
        exp: int = int(time.time()) + self.default_ttl

        cached = self._cache.get(token)
        if cached is not None:
            exp = cached[1]
            jti = cached[2] or None
        else:
            payload = self.decode_token_payload(token, verify_exp=False)
            if payload is not None:
                raw_jti = payload.get("jti")
                if raw_jti:
                    jti = str(raw_jti)
                    exp = int(payload.get("exp") or exp)

        self.revoke_token(token)

        if jti and db is not None:
            from pyferro2.auth.models import RevokedToken

            async def _persist(db_sess: AsyncSession) -> None:
                existing = (
                    await db_sess.execute(select(RevokedToken.jti).where(RevokedToken.jti == jti))
                ).scalar_one_or_none()
                if existing is None:
                    db_sess.add(RevokedToken(jti=jti, expires_at=exp))
                    try:
                        await db_sess.commit()
                    except Exception:
                        await db_sess.rollback()

            if isinstance(db, AsyncSession):
                await _persist(db)
            else:
                async with db.session() as db_sess:
                    await _persist(db_sess)

    def revoke_user(self, user_id: int) -> None:
        """Отзывает все активные токены указанного пользователя (при блокировке, смене ролей или пароля)."""
        max_issued = max(
            (entry[3] for entry in self._cache.values() if entry[0].user_id == user_id),
            default=0.0,
        )
        prev = self._revoked_users.get(user_id, 0.0)
        self._revoked_users[user_id] = max(time.time(), max_issued + 1e-6, prev)
        to_remove = [
            tok for tok, entry in self._cache.items() if entry[0].user_id == user_id
        ]
        for tok in to_remove:
            cached = self._cache.pop(tok, None)
            if cached and cached[2]:
                self._revoked_jtis[cached[2]] = cached[1]

    def sweep_expired(self, now: int | float | None = None) -> int:
        """
        Удаляет просроченные записи из `_cache`, `_revoked_jtis` и `_revoked_users`.

        Запись отзыва пользователя живёт `default_ttl` с момента отзыва: к этому моменту
        истекают все токены, выпущенные до отзыва (`issue_token` не допускает ttl > default_ttl).
        Возвращает число удалённых записей.
        """
        if now is None:
            now = time.time()
        removed = 0

        for tok in [t for t, entry in self._cache.items() if entry[1] <= now]:
            del self._cache[tok]
            removed += 1
        for jti in [j for j, exp in self._revoked_jtis.items() if exp <= now]:
            del self._revoked_jtis[jti]
            removed += 1
        ttl = self.default_ttl
        for uid in [u for u, revoked_at in self._revoked_users.items() if revoked_at + ttl <= now]:
            del self._revoked_users[uid]
            removed += 1

        self._last_sweep = int(now)
        self._sweep_size = len(self._cache) + len(self._revoked_jtis)
        return removed

    def _maybe_sweep(self, now: int) -> None:
        """Запускает выметание по интервалу или при двукратном росте хранилища."""
        size = len(self._cache) + len(self._revoked_jtis)
        if (
            now - self._last_sweep >= SWEEP_INTERVAL
            or size >= max(SWEEP_MIN_SIZE, 2 * self._sweep_size)
        ):
            self.sweep_expired(now)

    def issue_file_token(self, file_id: int, ttl_seconds: int = 3600) -> str:
        """
        Выпускает короткоживущий JWT-токен (`typ: 'file_download'`) для скачивания
        приватного файла через Nginx или файловый эндпоинт.
        """
        if type(file_id) is not int or file_id <= 0:
            raise ValueError("file_id должен быть положительным целым числом")
        now = int(time.time())
        payload = {
            "typ": "file_download",
            "file_id": file_id,
            "iat": now,
            "exp": now + ttl_seconds,
        }
        return jwt.encode(payload, self.secret_key, algorithm=JWT_ALGORITHM)

    def verify_file_token(self, token: str | None) -> int | None:
        """Проверяет файловый JWT-токен и возвращает `file_id` (или `None`)."""
        if not token or type(token) is not str:
            return None
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[JWT_ALGORITHM])
        except Exception:
            return None
        if payload.get("typ") != "file_download":
            return None
        file_id = payload.get("file_id")
        return file_id if type(file_id) is int and file_id > 0 else None


def extract_token_from_scope(
    scope: Any,
    *,
    allow_query_token: bool = True,
) -> str | None:
    """
    Извлекает токен сессии из scope (RSGI Scope или словарь) в строгом порядке приоритета:
    1. Заголовок `Authorization: Bearer <token>`.
    2. Кука `ferro_session`.
    3. Query-параметр `?token=<token>` (если `allow_query_token=True`).
    """
    headers = getattr(scope, "headers", None)
    if headers is None and isinstance(scope, dict):
        headers = scope.get("headers")

    auth_val: str | None = None
    cookie_header: str | None = None

    if hasattr(headers, "get"):
        auth_val = headers.get("authorization")
        cookie_header = headers.get("cookie")
    elif isinstance(headers, list):
        for name_bytes, value_bytes in headers:
            name_str = name_bytes.decode("latin-1").lower() if isinstance(name_bytes, bytes) else str(name_bytes).lower()
            val_str = value_bytes.decode("latin-1") if isinstance(value_bytes, bytes) else str(value_bytes)
            if name_str == "authorization":
                auth_val = val_str
            elif name_str == "cookie":
                cookie_header = val_str

    if auth_val:
        auth_clean = auth_val.strip()
        if auth_clean.lower().startswith("bearer "):
            token = auth_clean[7:].strip()
            if token:
                return token

    if cookie_header:
        cookie = SimpleCookie()
        try:
            cookie.load(cookie_header)
            if SESSION_COOKIE_NAME in cookie:
                val = cookie[SESSION_COOKIE_NAME].value.strip()
                if val:
                    return val
        except Exception:
            pass

    if not allow_query_token:
        return None

    qs = getattr(scope, "query_string", None)
    if qs is None and isinstance(scope, dict):
        qs = scope.get("query_string")

    if isinstance(qs, bytes):
        qs = qs.decode("latin-1")

    if qs:
        parsed = parse_qs(qs)
        token_list = parsed.get("token")
        if token_list and token_list[0]:
            return token_list[0].strip()

    return None
