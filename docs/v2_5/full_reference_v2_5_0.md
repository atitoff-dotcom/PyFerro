# PyFerro 2.5.0 — Полный справочник архитектуры и API

> **Варианты документации `v2.5.0`:**
> - **Кратко и чек-лист тестирования:** [quick_guide_v2_5_0.md](quick_guide_v2_5_0.md).
> - **Развёрнуто (вы здесь):** полный технический справочник по ядру, плагинам, RPC-контрактам, БД, фронтенду и продакшен-развёртыванию.
> - **Миграция с `v2.4.x`:** [migrate_app_v2_4_x_to_v2_5_0.md](migrate_app_v2_4_x_to_v2_5_0.md).

---

## Содержание

1. [Обзор архитектуры `v2.5.0` и производительность](#1-обзор-архитектуры-v250-и-производительность)
2. [Полный справочник параметров `PyFerroApp`](#2-полный-справочник-параметров-pyferroapp)
3. [Production Hardening ядра](#3-production-hardening-ядра)
4. [Plugin API и шина событий (`pyferro2.core`)](#4-plugin-api-и-шина-событий-pyferro2core)
5. [Пять официальных плагинов (`pyferro2.plugins`)](#5-пять-официальных-плагинов-pyferro2plugins)
6. [Клиентский SDK (`rpc.js`, `auth.svelte.js`) и `/pyferro_admin`](#6-клиентский-sdk-rpcjs-authsveltejs-и-pyferro_admin)
7. [База данных и миграция `v2.5.0`](#7-база-данных-и-миграция-v250)
8. [Справочник кодов ошибок JSON-RPC, HTTP и WebSocket](#8-справочник-кодов-ошибок-json-rpc-http-и-websocket)
9. [Продакшен-развёртывание: Nginx и multi-worker](#9-продакшен-развёртывание-nginx-и-multi-worker)

---

## 1. Обзор архитектуры `v2.5.0` и производительность

PyFerro `2.5.0` сохраняет все базовые принципы `v2.x` и **100% обратную совместимость** со старыми приложениями (`strict_security=False` по умолчанию):

- **Единый формат методов `Плашка.метод`** (объявляются внутри класса через `@rpc_method`).
- **Нулевая рефлексия в рантайме:** `inspect.signature`, `sqlalchemy.inspect` и компиляция валидаторов типов выполняются один раз при старте.
- **Горячий путь строго в ОЗУ (RAM):** простой RPC без аргумента `db: AsyncSession` не открывает сессию БД. Токены проверяются из `TokenManager._cache` за $O(1)$, права — через `frozenset`. При подключении через WebSocket аутентификация выполняется один раз при handshake.
- **Zero-overhead хуки:** если плагины не зарегистрировали `before_rpc` / `after_rpc`, объект `RpcContext` не аллоцируется и таймер не запускается.
- **Развязанные интерфейсы хранилищ:** `app.bus` (`ClusterBus`), `app.idempotency_store` (`IdempotencyStore`), `app.upload_tx_store` (`UploadTransactionStore`), `app.token_revocation_store` — каждый заменяется плагином через `app.use(...)`.

---

## 2. Полный справочник параметров `PyFerroApp`

```python
PyFerroApp(
    db: Database | None = None,
    router: RpcRouter | None = None,
    token_manager: TokenManager | None = None,
    file_storage: FileStorage | None = None,
    crud: CrudEngine | None = None,
    secret_key: str = DEFAULT_DEV_SECRET_KEY,
    admin_path: str = "/pyferro_admin",
    frontend_dist: Path | None = None,
    docs_help_dir: Path | str = "docs/help",
    *,
    strict_security: bool = False,
    token_ttl: int | None = None,
    cookie_secure: bool | None = None,
    cookie_samesite: str = "Lax",
    allow_query_token: bool | None = None,
    allowed_ws_origins: set[str] | None = None,
    security_hsts: str | None = None,
    security_csp: str | None = None,
    max_rpc_body_bytes: int = 2 * 1024 * 1024,
    max_ws_frame_bytes: int = 1 * 1024 * 1024,
    max_concurrent_streams_per_session: int = 16,
    validate_types: bool | None = None,
    default_file_public: bool | None = None,
    max_file_token_ttl: int | None = None,
    enable_oauth: bool | None = None,
    enable_registration: bool | None = None,
    enable_cache: bool = True,
    enable_admin_ui: bool = True,
    auto_create_tables: bool | None = None,
    fail_on_pending_migrations: bool | None = None,
    auth_cookie_methods: set[str] | frozenset[str] | None = None,
)
```

### Поведение пресета `strict_security`

| Параметр | `strict_security=False` (по умолчанию) | `strict_security=True` | Назначение |
| --- | --- | --- | --- |
| `secret_key` | dev-ключ допустим с `WARNING` | `RuntimeError`, если dev-ключ или длина < 32 символов | Подпись JWT |
| `cookie_secure` | `None` (авто по HTTPS) | `True` | Флаг `Secure` на `Set-Cookie` |
| `cookie_samesite` | `"Lax"` | `"Lax"` (можно задать `"Strict"` / `"None"`) | Политика `SameSite` |
| `allow_query_token` | `True` | `False` | Разрешать ли `?token=` в WS/HTTP |
| `allowed_ws_origins` | `None` (любой Origin) | Задайте `{"https://..."}` явно | Проверка заголовка `Origin` для `/ws` |
| `security_hsts` | `None` | `None` (рекомендуется задать или через Nginx) | Заголовок `Strict-Transport-Security` |
| `security_csp` | `None` | `None` (опционально) | Заголовок `Content-Security-Policy` |
| `max_rpc_body_bytes` | `2 * 1024 * 1024` (2 МБ) | `2 * 1024 * 1024` | Лимит тела `POST /rpc` (иначе HTTP `413`) |
| `max_ws_frame_bytes` | `1 * 1024 * 1024` (1 МБ) | `1 * 1024 * 1024` | Лимит фрейма `/ws` (иначе WS `1009`) |
| `max_concurrent_streams_per_session` | `16` | `16` | Лимит активных `yield`-стримов на сессию (иначе `-32009`) |
| `validate_types` | `False` | `True` | Предкомпилированная проверка типов параметров RPC |
| `default_file_public` | `True` | `False` | Значение по умолчанию для `is_public` при `files.commit` |
| `max_file_token_ttl` | `3600` (1 ч) | `300` (5 мин) | Максимальный TTL подписанных ссылок на файлы |
| `enable_oauth` | `True` | `False` | Мастер-политика OAuth |
| `enable_registration` | `True` | `False` | Мастер-политика самостоятельной регистрации |
| `enable_cache` | `True` | `True` (можно передать `False`) | Мастер-политика L1/клиентского кэширования |
| `enable_admin_ui` | `True` | `True` (можно передать `False`) | Раздача SPA `/pyferro_admin` |
| `auto_create_tables` | `True` | `False` | Автоматический `create_all()` при старте |
| `fail_on_pending_migrations` | `False` | `True` | Падение старта при неприменённых миграциях |
| `auth_cookie_methods` | белый список по умолчанию | белый список по умолчанию | Методы, которым разрешено менять `Set-Cookie` |

### Запуск в несколько воркеров (`app.run(workers > 1)`)
Если `workers > 1` и `app.bus.is_distributed == False` (то есть не подключён `PostgresClusterPlugin` или своя распределённая `ClusterBus`), `app.run(...)` завершается с ошибкой (fail-fast), чтобы исключить рассинхронизацию кэшей, отзывов токенов и WebSocket-сессий между воркерами.

### Пул соединений SQLAlchemy (`db/engine.py`)
Для не-SQLite БД (PostgreSQL) используются продакшен-дефолты:
- `pool_pre_ping=True`
- `pool_recycle=1800`
- `pool_size=20`
- `max_overflow=10`
- `pool_timeout=30`

---

## 3. Production Hardening ядра

### 3.1. JSON-сериализация и `Decimal` (`core/json.py`, `db/pagination.py`, `crud/spec.py`)
- Функции `json_dumps(obj) -> bytes` и `json_dumps_str(obj) -> str` используются по всему фреймворку (`orjson` + единый serializer):
  - `Decimal` → `str` (без потери точности в IEEE-754 float);
  - `datetime` / `date` / `time` → ISO-8601 строка;
  - `UUID` → `str`;
  - `Enum` → `.value`.
- `paginate_tabular(..., decimal_as_str=True)` корректно кодирует и декодирует курсоры для `Numeric`-колонок через `Decimal`.
- В `crud/spec.py` колонки `Numeric`/`Decimal` имеют тип `"decimal"` (отдельно от `"float"`).

### 3.2. Пароли и аутентификация (`auth/passwords.py`, `server/tokens.py`, `server/auth_rpc.py`)
- Добавлены `hash_password_async` и `verify_password_async` (выполняют CPU-ёмкий `scrypt` в `asyncio.to_thread`, не блокируя event loop).
- Добавлен статический `DUMMY_PASSWORD_HASH`: при попытке входа несуществующего пользователя выполняется dummy-проверка для защиты от timing-атак.
- В модель `User` добавлено поле `token_version: int` (`default=1, server_default="1"`).
- Добавлена таблица `RevokedToken` (`pf_revoked_tokens`: `jti` PK, `expires_at` indexed).
- `TokenManager`:
  - при выпуске JWT добавляется claim `"tv"` (текущая `token_version`), в `_cache` хранится монотонный `iat_ts`;
  - горячий путь `resolve_token_async`: проверка в RAM (`_cache`) за $O(1)$ без SQL;
  - холодный путь (токен отсутствует в RAM-кэше воркера): проверяет `pf_revoked_tokens`, `User.is_active` и совпадение `User.token_version == payload["tv"]`;
  - удалён небезопасный `_revoked_users.pop` в `issue_token`.
- `auth.logout`:
  - запрещает отзывать чужие токены (`ForbiddenError`);
  - корректно игнорирует невалидные гостевые токены;
  - инкрементирует `User.token_version` для гарантированного отзыва старых access JWT.

### 3.3. Безопасность HTTP / WebSocket транспорта (`server/app.py`)
- **Белый список `Set-Cookie`:** кука `ferro_session` выставляется/сбрасывается только для методов из `auth_cookie_methods`.
- **Защита заголовками:** базовые security headers, опциональные `security_hsts` и `security_csp`.
- **Контроль `Origin`:** при заданном `allowed_ws_origins` запросы `/ws` с чужим `Origin` отклоняются.
- **Лимиты ресурсов:**
  - `POST /rpc` > `max_rpc_body_bytes` → HTTP `413`;
  - WS-фрейм > `max_ws_frame_bytes` → закрытие `1009`;
  - число активных `yield`-стримов > `max_concurrent_streams_per_session` → RPC `-32009` (`ConflictError`).

### 3.4. RBAC, CRUD, файлы и OAuth
- **`CrudEngine` / `crud/rpc.py`:** назначать/отзывать `admin` и `adm_*`, редактировать/удалять супер-админов и менять права роли `admin` может **только** `admin`. SQLAlchemy-исключения санитизируются (подробности в `logger.exception`). При изменении ролей/пользователей выполняется `token_version++` и инвалидация кэша. В `admin.verify_access` `delay_ms` ограничен `0..100`, а `AsyncSession` освобождается до начала стриминга.
- **`RpcRouter`:** необработанные исключения логируются через `logger.exception` и возвращают безопасный `-32603`. Доступен `current_rpc_scope` (`ContextVar`).
- **`files/storage.py`:** проверка владения файлом выполняется **до** `pop`/очистки транзакции в `commit_upload`. Выделен интерфейс `UploadTransactionStore` (по умолчанию `InMemoryUploadTransactionStore`, TTL 1800 с, sweep, лимит на пользователя) и async-методы `init_upload_async`, `get_transaction_async`, `rollback_upload_async`, `sweep_expired_transactions_async`.
- **`oauth/`:** удалены все зашитые дефолты (`54878944`, `stage.agrita.ru`); по умолчанию `vk.is_enabled=False`, `registration.allow_registration=False`, мастер-ключ `oauth.is_enabled=True`. Внедрены:
  - `OAuthStateStore` — одноразовый CSRF `state` с TTL 10 минут;
  - `ExternalUserProfile.email_verified` — авто-линковка существующего пользователя разрешена только при подтверждённом email;
  - маскирование секретов `"***"` с сохранением прежнего значения при передаче `"***"`;
  - `EmailVerificationStore` хранит `password_hash`, сравнивает коды через `hmac.compare_digest` и чистит просроченные записи.
- **`cache/`:** добавлены `policy_enabled`, `invalidate_user(user_id)`, `invalidate_tables_local(...)`, `"plugins."` в `_SYSTEM_CARD_PREFIXES`. `cache.get_settings` возвращает `policy_locked: bool`; при `policy_locked=True` `cache.save_settings` запрещает включение.

---

## 4. Plugin API и шина событий (`pyferro2.core`)

### 4.1. Жизненный цикл плагина
Подключение выполняется через `app.use(plugin)` (возвращает `app` для цепочек). Дубликаты по `plugin.name` запрещены, порядок вызова `app.use(...)` не критичен.

1. **`setup(app)`** — синхронная регистрация провайдеров (`app.bus`, `app.idempotency_store`, `app.upload_tx_store`, `app.token_revocation_store`), RPC-методов, хуков (`router.add_before_hook` / `add_after_hook`), cookie-хуков (`register_auth_cookie_hook`), полей публичного конфига (`register_public_config_provider`) и блокировки старта (`register_startup_lock_provider`).
2. **Загрузка `pf_plugin_config`** — при `app.startup()` сохранённые настройки плагинов читаются из БД и применяются через `apply_settings(...)`.
3. **`await on_startup(app)`** — запуск фоновых задач, LISTEN-подключений и подписок на `app.bus`.
4. **`await on_shutdown(app)`** — остановка всех плагинов в **обратном** порядке регистрации.

### 4.2. Хуки `before_rpc` / `after_rpc` и `RpcContext`
В `RpcContext` доступны: `method_name`, `params`, `session`, `session_data`, `transport` (`"http"`/`"ws"`/`"rpc"`), `client_ip`, `scope`.
- `before_rpc(ctx)` — вызывается до выполнения метода; может прервать вызов исключением (`RateLimitError`, `ForbiddenError` и т. д.).
- `after_rpc(ctx, result, error, duration_ms)` — вызывается в `finally` (даже при ошибке).

### 4.3. Декларативные настройки (`SettingField`)
```python
SettingField(
    name: str,
    type: Literal["bool", "int", "float", "str", "secret", "select", "list[str]"],
    label: str,
    description: str = "",
    default: Any = None,
    mode: Literal["live", "restart", "readonly"] = "live",
    min: int | float | None = None,
    max: int | float | None = None,
    options: tuple[Any, ...] = (),
)
```
- Валидация строгая (`type(value) is bool`, `type(value) is int`, конечный `float`, границы `min`/`max`, принадлежность `options`, список строк для `list[str]`).
- Поля с `type="secret"` возвращаются в API как `"***"`. Если при сохранении передано `"***"`, старое значение сохраняется.
- **`mode`:**
  - `"live"` — сохраняется в `pf_plugin_config` и рассылается по `app.bus` событием `EVENT_PLUGIN_SETTINGS_UPDATED` всем воркерам;
  - `"restart"` — сохраняется в `pf_plugin_config`, попадает в `pending_restart` до перезапуска процесса;
  - `"readonly"` — любая попытка записать поле через `plugins.save_settings` отклоняется с `ForbiddenError`.
- **`locked_fields`:** передача `locked_fields={"field_name"}` в конструктор плагина переводит эффективный режим поля в `"readonly"` (защита политики из кода).

### 4.4. `PluginAction` и `PluginTableView`
- **`PluginAction(name, label, description="", confirm="", danger=False, handler=...)`** — кнопка в карточке плагина в `/pyferro_admin`. При непустом `confirm` GUI показывает модальное окно подтверждения.
- **`PluginTableView(title, columns=..., searchable=True)`** — read-only таблица с поиском и пагинацией прямо внутри карточки плагина. Реализуется переопределением `async def query_table(self, app, db, *, search="", page=1, limit=50) -> dict`.

### 4.5. Шина событий (`ClusterBus`, `LocalBus`, `app.notify_user`)
- Максимальный размер сериализованного payload: `MAX_BUS_PAYLOAD_BYTES = 7500` байт (под ограничение PostgreSQL `NOTIFY` 8 КБ). Проверяется функцией `check_bus_payload_size(payload)`.
- Стандартные типы событий (`pyferro2.core.bus`):
  - `EVENT_USER_NOTIFY = "user.notify"`
  - `EVENT_USER_DISCONNECT = "user.disconnect"`
  - `EVENT_BROADCAST = "ws.broadcast"`
  - `EVENT_GUEST_PERMS_UPDATED = "guest.permissions_updated"`
  - `EVENT_CACHE_INVALIDATE = "cache.invalidate"`
  - `EVENT_PLUGIN_SETTINGS_UPDATED = "plugin.settings_updated"`
- Хелперы на `PyFerroApp`:
  - `await app.notify_user(user_id, event, payload)`
  - `await app.broadcast_notification(event, payload)`
  - `await app.disconnect_user(user_id, code=...)`

### 4.6. Системные RPC `plugins.*` (роль `admRole.adm_settings`)
| Метод | Параметры | Возврат |
| --- | --- | --- |
| `plugins.list` | — | Список объектов `{name, title, description, schema, values, pending_restart, locked_fields, status, actions, table_view}` |
| `plugins.save_settings` | `plugin_name: str`, `values: dict` | `{status: "saved", plugin_name, applied_live, pending_restart}` (строго запрещает передавать `readonly`/`locked_fields`) |
| `plugins.run_action` | `plugin_name: str`, `action_name: str`, `params: dict \| None = None` | `{status: "ok", plugin_name, action, result}` |
| `plugins.table_query` | `plugin_name: str`, `search: str = ""`, `page: int = 1`, `limit: int = 50` | `{items, total, page, pages}` (ограничение `limit` 1..200) |

### 4.7. Собственные миграции плагинов
Объявляйте `migrations` **атрибутом класса** (не `@property`):

```python
from sqlalchemy import text
from pyferro2.core import PyFerroPlugin
from pyferro2.migrations.runner import Migration

async def _create_my_table(session) -> None:
    await session.execute(text("CREATE TABLE IF NOT EXISTS pf_my_ext (id INTEGER PRIMARY KEY)"))
    await session.commit()

class MyExtensionPlugin(PyFerroPlugin):
    name = "my_extension"
    title = "Моё расширение"
    migrations = [Migration("my_extension_001", _create_my_table)]
```

`app.plugin_migrations()` автоматически передаёт их в `run_migrations(..., extra_migrations=...)` при запуске `app.handle_cli(["--migrate"])`.

---

## 5. Пять официальных плагинов (`pyferro2.plugins`)

### 5.1. `PostgresClusterPlugin` (`name = "postgres_cluster"`)
Реализует `PostgresBus` (PostgreSQL `LISTEN/NOTIFY` через `asyncpg`), `PostgresUploadTxStore` (`pf_upload_tx`) и распределённую блокировку старта `pg_advisory_lock`. При реконнекте `LISTEN` автоматически сбрасывает `TokenManager._cache`, L1-кэш и перезагружает гостевые права (защита от пропущенных `revoke_user`). На SQLite безопасно отключает `LISTEN`-цикл.

- **Конструктор:** `channel="pyferro_cluster"`, `advisory_lock_id=...`, `reconnect_max_delay=30.0`, `locked_fields=None`, `notify_fn=None`, `connect_fn=None`.
- **`settings_schema`:**
  | Поле | Тип | Дефолт | Режим | Границы |
  | --- | --- | --- | --- | --- |
  | `channel` | `str` | `"pyferro_cluster"` | `restart` | — |
  | `advisory_lock_id` | `int` | `DEFAULT_ADVISORY_LOCK_ID` | `readonly` | — |
  | `reconnect_max_delay` | `float` | `30.0` | `live` | `1.0 .. 300.0` |
- **Таблица БД:** `pf_upload_tx`.

### 5.2. `PersistentIdempotencyPlugin` (`name = "idempotency"`)
Заменяет `InMemoryIdempotencyStore` на `SqlIdempotencyStore` (`PostgresIdempotencyStore`) поверх таблицы `pf_idempotency`. Контролирует `params_hash` (SHA-256), обрабатывает in-flight конкуренцию (`-32009 ConflictError`) и повтор с другими параметрами (`-32602 InvalidParamsError`). Запускает фоновую задачу очистки истёкших ключей.

- **Конструктор:** `ttl=86400`, `sweep_interval_sec=300`, `locked_fields=None`.
- **`settings_schema`:**
  | Поле | Тип | Дефолт | Режим | Границы |
  | --- | --- | --- | --- | --- |
  | `ttl` | `int` | `86400` | `live` | `60 .. 2_592_000` |
  | `sweep_interval_sec` | `int` | `300` | `live` | `10 .. 86400` |
- **`actions`:** `purge_expired` — «Очистить истёкшие ключи».
- **Таблица БД:** `pf_idempotency`.

### 5.3. `RefreshTokenPlugin` (`name = "refresh_tokens"`)
Короткоживущий access JWT + `HttpOnly; SameSite=Strict; Path=/rpc` cookie `ferro_refresh` (с `Secure`, когда HTTPS/`cookie_secure=True`). Хранит SHA-256 хэши refresh-токенов цепочками `family_id`. Поддерживает ротацию при каждом `auth.refresh`, `grace_window_sec` (безопасный повтор при гонке вкладок) и **reuse detection** (при повторном использовании уже ротированного токена после grace-окна отзывает всё семейство `family_id`, инкрементирует `User.token_version` и отключает пользователя).

- **Конструктор:** `access_ttl=900`, `idle_ttl=3600`, `absolute_ttl=43200`, `grace_window_sec=10`, `locked_fields=None`.
- **`settings_schema`:**
  | Поле | Тип | Дефолт | Режим | Границы |
  | --- | --- | --- | --- | --- |
  | `access_ttl` | `int` | `900` | `live` | `60 .. 86400` |
  | `idle_ttl` | `int` | `3600` | `live` | `60 .. 2_592_000` |
  | `absolute_ttl` | `int` | `43200` | `live` | `300 .. 31_536_000` |
  | `grace_window_sec` | `int` | `10` | `live` | `0 .. 120` |
- **Добавляемые RPC:**
  - `auth.refresh(refresh_token: str | None = None)` (`public=True`) — читает cookie `ferro_refresh` (или аргумент), ротирует токен, возвращает `{token, user, expires_in}` (плюс `grace: True` в пределах окна).
  - `auth.sessions()` (авторизованный) — список активных сессий текущего пользователя.
  - `auth.revoke_session(family_id: str)` (авторизованный) — отзыв своей сессии (или любой для `admin`).
  - `auth.logout_all()` (авторизованный) — отзыв всех семейств, `token_version++`, `disconnect_user`, очистка куки.
- **Интеграция с `system.get_public_config`:** добавляет `refresh_tokens_enabled: true`, `access_ttl: <int>`.
- **`actions`:** `purge_expired`, `revoke_family` (`confirm`, `danger=True`).
- **`table_view`:** «Активные сессии» (`id`, `user_id`, `family_id`, `ip`, `user_agent`, `expires_at`).
- **Таблица БД:** `pf_refresh_tokens`.

### 5.4. `LoginRateLimitPlugin` (`name = "login_rate_limit"`)
Sliding window + экспоненциальный lockout для методов `auth.login`, `auth.register`, `auth.verify_email_code` по ключу `(IP, логин)` и отдельно по `IP`. При превышении выбрасывает `RateLimitError` (`-32029`). Заголовок `X-Forwarded-For` учитывается **только** если peer IP входит в `trusted_proxies` (IP или CIDR).

- **Конструктор:** `max_attempts=5`, `window_sec=300`, `lockout_sec=300`, `ip_max_attempts=20`, `trusted_proxies=None`, `locked_fields=None`.
- **`settings_schema`:**
  | Поле | Тип | Дефолт | Режим | Границы |
  | --- | --- | --- | --- | --- |
  | `max_attempts` | `int` | `5` | `live` | `1 .. 100` |
  | `window_sec` | `int` | `300` | `live` | `10 .. 86400` |
  | `lockout_sec` | `int` | `300` | `live` | `10 .. 86400` |
  | `ip_max_attempts` | `int` | `20` | `live` | `1 .. 1000` |
  | `trusted_proxies` | `list[str]` | `[]` | `restart` | IP/CIDR |
- **`actions`:** `reset_lockouts` (`confirm`) — «Сбросить все блокировки».

### 5.5. `AuditLogPlugin` (`name = "audit_log"`)
Логирует вызовы через `after_rpc` в таблицу `pf_audit_log` и/или JSON-логгер `pyferro.audit`. По умолчанию записывает мутации, `auth.*`/`admin.*`/`oauth.*` методы и любые отказы доступа (`UnauthorizedError`, `ForbiddenError`, `RateLimitError`). Автоматически маскирует параметры с именами из `redact_fields` через `redact_params(...)`.

- **Конструктор:** `store_in_db=True`, `log_to_logger=True`, `log_reads=False`, `include_methods=None`, `exclude_methods=None`, `redact_fields=None`, `locked_fields=None`.
- **Дефолтный `exclude_methods`:** `["system.ping", "auth.me", "plugins.table_query"]`.
- **Дефолтный `redact_fields`:** `["password", "token", "refresh_token", "secret", "cvv", "pin", "card_number", "api_key", "client_secret", "bot_token"]`.
- **`settings_schema`:** все 6 полей (`store_in_db`, `log_to_logger`, `log_reads`, `include_methods`, `exclude_methods`, `redact_fields`) имеют режим `live`.
- **`table_view`:** «Журнал аудита (`pf_audit_log`)» (`created_at`, `username`, `client_ip`, `transport`, `method_name`, `status`, `error_code`, `duration_ms`, `params_summary`).
- **Таблица БД:** `pf_audit_log`.

---

## 6. Клиентский SDK (`rpc.js`, `auth.svelte.js`) и `/pyferro_admin`

### 6.1. Подключение клиентского SDK (`GET /pyferro/rpc.js`)
> **Правило для разработчиков и AI-агентов:** **не копируйте `rpc.js` в репозиторий приложения.** Сервер `PyFerroApp` сам отдаёт актуальную версию SDK из пакета (`src/pyferro2/frontend/rpc.js`) по `GET` / `HEAD /pyferro/rpc.js`, включая режим `enable_admin_ui=False`.

- **Заголовки ответа:** `Content-Type: application/javascript; charset=utf-8`, `ETag` (SHA-256 содержимого, поддержка `If-None-Match` включая слабые `W/` и `*` → `304 Not Modified`), `Cache-Control: no-cache`, базовые security-заголовки.
- **Экспортируемые символы:** `rpc`, `createPaginator`, `unpackTabular`, `getStoredToken`, `setStoredToken`, `idbStorage`.
- **Импорт в приложении (ES Modules):**
  ```js
  import { rpc, createPaginator } from "/pyferro/rpc.js";
  ```
- **Настройка `vite.config.js` (Vite / Svelte / Vue / React):**
  ```js
  export default {
    server: {
      proxy: {
        "/pyferro": "http://127.0.0.1:8000",
        "/rpc": "http://127.0.0.1:8000",
        "/ws": { target: "ws://127.0.0.1:8000", ws: true },
      },
    },
    build: {
      rollupOptions: {
        external: ["/pyferro/rpc.js"],
      },
    },
  };
  ```
- **Nginx:** если статика SPA раздаётся напрямую из Nginx (а не через `location /` → `pyferro_backend`), добавьте:
  ```nginx
  location = /pyferro/rpc.js {
      proxy_pass http://pyferro_backend;
      proxy_http_version 1.1;
      proxy_set_header Host $host;
  }
  ```

### 6.2. Контракт `system.get_public_config`
```json
{
  "app_title": "PyFerro 2.0 Admin",
  "app_logo_svg": "",
  "oauth_enabled": true,
  "oauth_locked": false,
  "allow_registration": false,
  "registration_locked": false,
  "require_email_verification": false,
  "providers": [],
  "cache_enabled": true,
  "cache_locked": false,
  "cache_manifest": { "...": "..." },
  "refresh_tokens_enabled": true,
  "access_ttl": 900
}
```
Поля `refresh_tokens_enabled` и `access_ttl` добавляются автоматически, когда подключён `RefreshTokenPlugin`.

### 6.3. Автоадаптация встроенного `rpc.js` (`src/pyferro2/frontend/rpc.js` / `/pyferro/rpc.js`)
- `rpc.configureAuth({ refreshTokensEnabled, accessTtl })` вызывается автоматически при получении `system.get_public_config`.
- В режиме `refresh_tokens_enabled: true`:
  - `_useMemoryOnlyToken = true`: токен живёт только в RAM (`_memoryToken`); `localStorage` (`pyferro2_token`) и `IndexedDB` (`auth_token`) очищаются и не используются.
  - `fetch("/rpc", { credentials: "include", ... })` передаёт `HttpOnly`-куку `ferro_refresh`.
  - Проактивный таймер (`scheduleProactiveRefresh`) вызывает `auth.refresh` до истечения `access_ttl` (за 20%, в пределах 5–60 с).
  - При ответе RPC с кодом `-32001` выполняется `refreshAccessToken()` и один автоматический повтор исходного запроса.
  - Пакет `auth.refresh` отправляется через `_sendNetworkPacket` напрямую (не через `rpc.call("auth.refresh")`), чтобы `--check-frontend` проходил и в приложениях без `RefreshTokenPlugin`.
  - Координация вкладок: `navigator.locks.request("pyferro_token_refresh", ...)` + `BroadcastChannel("pyferro_auth")` (`token_refreshed`, `logout`).
  - Активное WebSocket-соединение **не закрывается** при плановой ротации access-токена.
- `auth.svelte.js`: при перезагрузке страницы `auth.me` возвращает гостя — `refreshSession()` обнаруживает `(!me?.user_id) && rpc.isRefreshTokensEnabled()` и автоматически вызывает `rpc.refreshAccessToken()`.

### 6.4. Изменения `/pyferro_admin`
- **`PluginsView.svelte`** (вкладка «Плагины», роль `adm_settings`): карточки плагинов, метрики `get_status()`, авто-генерация форм всех 7 типов полей (`bool`/`int`/`float`/`str`/`secret`/`select`/`list[str]`), бейджи `Live` / `После перезапуска` / `Только чтение`, исключение `readonly`-полей при сохранении, `actions` с модальным подтверждением, компактная read-only таблица `table_view`.
- **`OAuthView.svelte`:** удалены старые жёстко зашитые дефолты (`54878944`, `stage.agrita.ru`); добавлен мастер-рубильник `key="oauth"` и баннеры блокировки при `policy_locked`.
- **`CacheView.svelte`:** обработка `policy_locked`, баннер политики, блокировка переключателя/кнопок, исправлен `Toggle` (`checked` + `onchange`).
- **`App.svelte`:** вкладка «Плагины», скрытие OAuth и регистрации согласно `publicConfig`.
- **Проверка контракта:** `python main.py --check-frontend frontend/src` проверяет все вызовы `rpc.call(...)` относительно зарегистрированного роутера.

---

## 7. База данных и миграция `v2.5.0`

Файл миграции: `src/pyferro2/migrations/migration_v2_5_0.py` (PostgreSQL + SQLite, 100% идемпотентна, реализованы `upgrade(session)` и `downgrade(session)`).

- **Изменение существующей таблицы:** `pf_auth_user.token_version INTEGER NOT NULL DEFAULT 1` (добавляется с проверкой `inspector.get_columns`).
- **Новые таблицы:**

| Таблица | Колонки и ограничения |
| --- | --- |
| `pf_revoked_tokens` | `jti VARCHAR(64) PK`, `expires_at INTEGER NOT NULL INDEX` |
| `pf_idempotency` | `id INTEGER PK`, `user_id INTEGER NULL`, `method_name VARCHAR(150)`, `idempotency_key VARCHAR(128)`, `params_hash VARCHAR(64)`, `status VARCHAR(16)`, `result_json TEXT NULL`, `created_at TIMESTAMPTZ`, `expires_at INTEGER INDEX`, `UNIQUE (user_id, method_name, idempotency_key)` |
| `pf_refresh_tokens` | `id INTEGER PK`, `token_hash VARCHAR(64) UNIQUE`, `user_id INTEGER INDEX`, `family_id VARCHAR(64) INDEX`, `expires_at INTEGER INDEX`, `idle_expires_at INTEGER`, `rotated_at INTEGER NULL`, `revoked_at INTEGER NULL`, `ip VARCHAR(64)`, `user_agent VARCHAR(255)`, `created_at TIMESTAMPTZ` |
| `pf_upload_tx` | `folder_hash VARCHAR(64) PK`, `creator_id INTEGER NULL INDEX`, `files_json TEXT`, `created_at TIMESTAMPTZ`, `expires_at INTEGER INDEX` |
| `pf_audit_log` | `id INTEGER PK`, `created_at TIMESTAMPTZ INDEX`, `user_id INTEGER NULL INDEX`, `username VARCHAR(100)`, `session_id VARCHAR(64)`, `client_ip VARCHAR(64)`, `transport VARCHAR(16)`, `method_name VARCHAR(150) INDEX`, `status VARCHAR(16) INDEX`, `error_code INTEGER NULL`, `duration_ms INTEGER`, `params_summary TEXT` |
| `pf_plugin_config` | `plugin_name VARCHAR(64) PK`, `config_json TEXT NOT NULL`, `updated_at TIMESTAMPTZ` |

### CLI-команды миграций
```bash
# Рекомендуется для приложений со своей БД и/или плагинами:
python main.py --migrate
# Или напрямую через пакет:
python -m pyferro2 --migrate
python -m pyferro2 --migrate --db postgresql+asyncpg://user:pass@localhost:5432/app
```

---

## 8. Справочник кодов ошибок JSON-RPC, HTTP и WebSocket

| Протокол | Код | Константа / Исключение | Когда возникает |
| --- | --- | --- | --- |
| JSON-RPC | `-32700` | `PARSE_ERROR` | Невалидный JSON |
| JSON-RPC | `-32600` | `INVALID_REQUEST` | Нарушена структура пакета / отсутствует `method` |
| JSON-RPC | `-32601` | `METHOD_NOT_FOUND` | Метод не зарегистрирован |
| JSON-RPC | `-32602` | `INVALID_PARAMS` | Ошибка параметров, типов (`validate_types`), `mismatch` ключа идемпотентности |
| JSON-RPC | `-32603` | `INTERNAL_ERROR` | Необработанное исключение (детали пишутся только в лог) |
| JSON-RPC | `-32001` | `UNAUTHORIZED` | Неавторизованный гость / истёкший или отозванный токен |
| JSON-RPC | `-32003` | `FORBIDDEN` | Недостаточно прав, выключенный мастер-рубильник, правка `readonly`-поля |
| JSON-RPC | `-32009` | `CONFLICT` / `ConflictError` | In-flight `$idempotency_key` или превышение `max_concurrent_streams_per_session` |
| JSON-RPC | `-32029` | `RATE_LIMITED` / `RateLimitError` | Превышен лимит попыток входа (`LoginRateLimitPlugin`) |
| HTTP | `413` | Payload Too Large | Тело `POST /rpc` больше `max_rpc_body_bytes` |
| HTTP | `403` | Forbidden | `/auth/callback` при `enable_oauth=False` |
| WebSocket | `1008` | `POLICY_VIOLATION` | Отклонено политикой / смена прав |
| WebSocket | `1009` | `MESSAGE_TOO_BIG` | Размер WS-фрейма больше `max_ws_frame_bytes` |
| WebSocket | `4001` | `UNAUTHORIZED` | Неавторизованное/отозванное WS-соединение |
| WebSocket | `4003` | `FORBIDDEN` | Доступ запрещён |

---

## 9. Продакшен-развёртывание: Nginx и multi-worker

Для запуска нескольких воркеров (`app.run(workers=4)`) обязательно подключите `PostgresClusterPlugin()` и укажите `trusted_proxies` в `LoginRateLimitPlugin` (IP вашего Nginx, например `["127.0.0.1"]`).

```nginx
upstream pyferro_backend {
    server 127.0.0.1:8000;
    keepalive 32;
}

server {
    listen 443 ssl http2;
    server_name app.example.com;

    ssl_certificate     /etc/letsencrypt/live/app.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.example.com/privkey.pem;

    client_max_body_size 20m;

    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    location /ws {
        proxy_pass http://pyferro_backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    location /rpc {
        proxy_pass http://pyferro_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location / {
        proxy_pass http://pyferro_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
