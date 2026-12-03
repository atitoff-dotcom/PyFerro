"""
Гибридный менеджер JWT-токенов (`TokenManager`) для PyFerro 2.0.

Сочетает два преимущества:
1. **Совместимость с Nginx**: каждый токен — это стандартный JWT (`HS256`),
   который может проверяться напрямую прокси-сервером Nginx (`auth_jwt`).
2. **Мгновенная O(1) скорость в Python**: выпущенные и проверенные токены кэшируются
   в оперативной памяти (`token_str -> SessionData`), поэтому повторные HTTP/WS-запросы
   не тратят CPU на криптографию `jwt.decode` и не обращаются к базе данных (~20 нс).
"""

from http.cookies import SimpleCookie
import logging
import secrets
import time
from typing import Any
from urllib.parse import parse_qs

import jwt

from pyferro2.core.constants import SESSION_COOKIE_NAME
from pyferro2.core.session_data import SessionData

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
    ) -> None:
        if not secret_key:
            raise ValueError("secret_key не может быть пустым")
        if secret_key == DEFAULT_DEV_SECRET_KEY:
            logger.warning(
                "TokenManager использует дефолтный dev-ключ secret_key; "
                "задайте собственный секрет перед запуском в production"
            )
        self.secret_key: str = secret_key
        self.default_ttl: int = default_ttl
        # Кэш активных токенов в памяти: token_str -> (SessionData, exp_timestamp, jti)
        self._cache: dict[str, tuple[SessionData, int, str]] = {}
        # Отозванные jti: jti -> exp токена (после exp запись можно удалить)
        self._revoked_jtis: dict[str, int] = {}
        # Отозванные пользователи: user_id -> timestamp отзыва (защищает и холодный путь jwt.decode).
        # Запись живёт default_ttl с момента отзыва.
        self._revoked_users: dict[int, int] = {}
        self._last_sweep: int = int(time.time())
        self._sweep_size: int = 0

    def issue_token(self, session_data: SessionData, ttl_seconds: int | None = None) -> str:
        """
        Выпускает стандартный JWT (`HS256`) для авторизованного пользователя
        и сохраняет его `SessionData` в O(1) кэше памяти.
        """
        if session_data.is_guest:
            raise ValueError("Нельзя выпустить сессионный токен для гостя")

        now = int(time.time())
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        if ttl > self.default_ttl:
            raise ValueError("ttl_seconds не может превышать default_ttl")
        exp = now + ttl
        jti = secrets.token_hex(12)

        self._maybe_sweep(now)

        if session_data.user_id is not None:
            self._revoked_users.pop(session_data.user_id, None)

        payload: dict[str, Any] = {
            "typ": "access",
            "user_id": session_data.user_id,
            "username": session_data.username,
            "roles": sorted(session_data.roles),
            "permissions": sorted(session_data.permissions),
            "iat": now,
            "exp": exp,
            "jti": jti,
        }
        token_str = jwt.encode(payload, self.secret_key, algorithm=JWT_ALGORITHM)
        self._cache[token_str] = (session_data, exp, jti)
        return token_str

    def resolve_token(self, token: str | None) -> SessionData | None:
        """
        Проверяет токен и возвращает `SessionData` (или `None`, если токен невалиден/истек/отозван).

        Быстрый путь (99.9% вызовов): берет готовый `SessionData` из словаря в RAM за ~20 нс.
        Холодный путь (после перезапуска сервера): проверяет подпись JWT и восстанавливает `SessionData`.
        """
        if not token or type(token) is not str:
            return None

        now = int(time.time())

        # 1. Быстрый O(1) поиск в кэше памяти без вызова jwt.decode
        cached = self._cache.get(token)
        if cached is not None:
            session_data, exp, jti = cached
            if (
                now < exp
                and jti not in self._revoked_jtis
                and (session_data.user_id is None or session_data.user_id not in self._revoked_users)
            ):
                return session_data
            self._cache.pop(token, None)
            return None

        # 2. Холодная проверка подписи JWT (например, если токен пережил рестарт воркера)
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[JWT_ALGORITHM])
        except Exception:
            return None

        if payload.get("typ") != "access":
            return None

        jti = str(payload.get("jti") or "")
        if jti and jti in self._revoked_jtis:
            return None

        uid = payload.get("user_id")
        iat = int(payload.get("iat") or 0)
        if type(uid) is int and uid in self._revoked_users:
            if iat <= self._revoked_users[uid]:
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

        exp = int(payload.get("exp") or (now + self.default_ttl))
        self._cache[token] = (session_data, exp, jti)
        return session_data

    def revoke_token(self, token: str | None) -> None:
        """Мгновенно аннулирует токен (при вызове `auth.logout`)."""
        if not token:
            return
        cached = self._cache.pop(token, None)
        if cached is not None:
            _, exp, jti = cached
            if jti:
                self._revoked_jtis[jti] = exp
            return

        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[JWT_ALGORITHM],
                options={"verify_exp": False},
            )
            jti = payload.get("jti")
            if jti:
                exp = int(payload.get("exp") or (int(time.time()) + self.default_ttl))
                self._revoked_jtis[str(jti)] = exp
        except Exception:
            pass

    def revoke_user(self, user_id: int) -> None:
        """Отзывает все активные токены указанного пользователя (например, при блокировке или смене ролей)."""
        self._revoked_users[user_id] = int(time.time())
        to_remove = [
            tok for tok, (sd, _, _) in self._cache.items() if sd.user_id == user_id
        ]
        for tok in to_remove:
            cached = self._cache.pop(tok, None)
            if cached and cached[2]:
                self._revoked_jtis[cached[2]] = cached[1]

    def sweep_expired(self, now: int | None = None) -> int:
        """
        Удаляет просроченные записи из `_cache`, `_revoked_jtis` и `_revoked_users`.

        Запись отзыва пользователя живёт `default_ttl` с момента отзыва: к этому моменту
        истекают все токены, выпущенные до отзыва (`issue_token` не допускает ttl > default_ttl).
        Возвращает число удалённых записей.
        """
        if now is None:
            now = int(time.time())
        removed = 0

        for tok in [t for t, (_, exp, _) in self._cache.items() if exp <= now]:
            del self._cache[tok]
            removed += 1
        for jti in [j for j, exp in self._revoked_jtis.items() if exp <= now]:
            del self._revoked_jtis[jti]
            removed += 1
        ttl = self.default_ttl
        for uid in [u for u, revoked_at in self._revoked_users.items() if revoked_at + ttl <= now]:
            del self._revoked_users[uid]
            removed += 1

        self._last_sweep = now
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


def extract_token_from_scope(scope: Any) -> str | None:
    """
    Извлекает токен сессии из scope (RSGI Scope или словарь) в строгом порядке приоритета:
    1. Заголовок `Authorization: Bearer <token>`.
    2. Кука `ferro_session`.
    3. Query-параметр `?token=<token>` (для WebSocket-хендшейков и прямых ссылок).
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
