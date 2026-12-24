# План доработки PyFerro2 до v2.5.0 (Production Hardening, Plugin Architecture & Declarative Plugin GUI)

Базовая версия на момент аудита: `v2.4.1`.
Цель: сделать `pyferro2` готовым к высококритичным production-нагрузкам (включая финансовые системы), сохранив универсальность, простоту, гибкость и **100% обратную совместимость** для уже работающих приложений.

> [!NOTE]
> **Принцип чистой разработки фреймворка (clean-room):** проектирование и реализация `v2.5.0` ведутся строго в репозитории `pyferro2`, без оглядки на конкретное прикладное приложение и без смешивания прикладной бизнес-логики с ядром. Код приложения не изменяется до команды на старт. В соответствии с правилом проекта (`GEMINI.md`), минорный релиз `v2.5.0` обязательно сопровождается миграцией БД `src/pyferro2/migrations/migration_v2_5_0.py`.

---

## Зафиксированные архитектурные решения

1. **Двухслойная архитектура + `strict_security=True` (opt-in):**
   - **Ядро** — безусловно чиним все реальные баги и дыры безопасности (обратно совместимо для всех существующих приложений), плюс добавляем минимальный `PyFerroPlugin` API и предкомпилированный `validate_types`.
   - **Плагины (`pyferro2.plugins`)** — крупные инфраструктурные/политические фичи выносим в 5 цельных подключаемых плагинов через `app.use(...)`.
   - Жёсткие политики безопасности (запрет дефолтного/короткого `secret_key`, запрет `?token=` в URL, `Secure`-cookie, строгий `Origin` для WS, `validate_types=True`, `auto_create_tables=False`, `fail_on_pending_migrations=True`, `default_file_public=False`, жёсткий мастер-рубильник `enable_oauth=False`, `enable_registration=False`) включаются пресетом `PyFerroApp(..., strict_security=True)` с возможностью точечного переопределения любого параметра.
2. **Мультиворкерность на чистом PostgreSQL (без Redis):**
   - Расчёт на 1 мощный сервер с `workers=N` (общий диск для файлов) без новых обязательных зависимостей.
   - В ядро встраивается тонкий протокол `ClusterBus` (`LocalBus` по умолчанию для `workers=1` / SQLite / тестов) и прикладной метод `app.notify_user(user_id, event, payload)` с ограничением payload ≤ ~7.5 КБ (под лимит PG `NOTIFY` 8 КБ).
   - `PostgresClusterPlugin` реализует `PostgresBus` поверх PostgreSQL `LISTEN/NOTIFY`, перенос upload-транзакций в `pf_upload_tx`, защиту старта через `pg_advisory_lock`, сброс локальных кэшей при реконнекте и fail-fast при `workers > 1` без кластерной шины.
   - Интерфейс `ClusterBus` остаётся открытым для будущего опционального `RedisBus`, если когда-нибудь понадобятся десятки нод.
3. **Жизненный цикл сессий и отзыв токенов:**
   - **В ядре (`TokenManager`):** безусловный фикс бага `_revoked_users.pop`, колонка `User.token_version`, таблица `pf_revoked_tokens`, асинхронный холодный путь `resolve_token_async` (горячий путь остаётся ~20 нс в RAM).
   - **В плагине (`RefreshTokenPlugin`):** для комфортной долгой работы операционистов/агентов без «выкидывания» посреди формы — короткий `access` JWT (10–15 мин) + `refresh`-токен с ротацией в `pf_refresh_tokens` (`HttpOnly; Secure; SameSite=Strict; Path=/rpc`), grace window 5–10 с, reuse detection с отзывом всей цепочки `family_id` через `app.bus`, методы `auth.refresh` / `auth.sessions` / `auth.revoke_session` / `auth.logout_all`, и синхронизация вкладок в `rpc.js` (`navigator.locks` + `BroadcastChannel`).
4. **Единый мастер-рубильник подсистем (`Disable OAuth` / `Disable Registration` / `Disable Cache`):**
   - Подсистемы остаются частью фреймворка и по умолчанию включены (`True`) — конфликтов между ними и плагинами нет.
   - При выключенном мастер-рубильнике все публичные методы подсистемы (`oauth.get_auth_url`, `oauth.login`, `/auth/callback`, `auth.register`, `auth.verify_email_code`) **сразу отклоняют запросы с `ForbiddenError`**, а `system.get_public_config` возвращает `providers: []` / `allow_registration: False`. Если подсистема понадобится позже — достаточно снова включить рубильник.
   - Если в коде явно передано `enable_oauth=False` / `enable_registration=False` / `enable_cache=False` (или `strict_security=True`), мастер-рубильник **жёстко фиксируется в положении OFF (`readonly`)**: методы не работают, включить их из GUI нельзя, а соответствующие вкладки в `/pyferro_admin` не падают с `MethodNotFoundError`, а честно показывают статус «Отключено политикой приложения».
   - `enable_admin_ui: bool = True` — отдельная опция полного отключения раздачи `/pyferro_admin` на внешнем контуре.
5. **`Decimal` и строгие типы в ядре:**
   - `Decimal` всегда сериализуется в строку (`str(val)`), никогда в `float`.
   - Предкомпилированная runtime-валидация типов (`validate_types`) живёт прямо в ядре (`_bind_user_params`), а не в отдельном плагине — быстрее и проще.
6. **Жизненный цикл `PyFerroPlugin` (независимость от порядка `app.use(...)`):**
   - Две фазы: `setup(app)` (только регистрация провайдеров, методов и хуков) → `on_startup(app)` (запуск фоновых задач и обращение к итоговым `app.bus` / `app.db`).
   - Уникальный `plugin.name` предотвращает двойную регистрацию.
   - Опциональное поле `plugin.migrations` позволяет будущим кастомным плагинам подключать свои миграции в `runner.py`.
7. **Аддитивная миграция `v2.5.0`:**
   - `migration_v2_5_0.py` идемпотентно добавляет `pf_auth_user.token_version` и создаёт таблицы ядра и 5 официальных плагинов (`pf_revoked_tokens`, `pf_idempotency`, `pf_refresh_tokens`, `pf_upload_tx`, `pf_audit_log`, `pf_plugin_config`), не удаляя и не ломая существующие структуры. Команда `python -m pyferro2 --migrate` продолжает работать автономно.
8. **GUI `/pyferro_admin` и декларативные онлайн-настройки плагинов:**
   - **CRUD в `/pyferro_admin` остаётся строго и исключительно про CRUD-модели** — служебные таблицы плагинов (`pf_audit_log`, `pf_refresh_tokens`, `pf_idempotency` и т.д.) не добавляются в CRUD.
   - `PyFerroPlugin` поддерживает декларативный `settings_schema` из объектов `SettingField` с **тремя режимами** каждого поля:
     - `"live"` (по умолчанию) — меняется онлайн в GUI, сохраняется в `pf_plugin_config`, сразу применяется на всех воркерах через `ClusterBus`, при рестарте берётся из БД (аргумент в коде — стартовый дефолт);
     - `"restart"` — сохраняется в `pf_plugin_config`, но в рантайме не переприменяется на лету (в UI бейдж «Применится после перезапуска»);
     - `"readonly"` — видно в GUI, на бэкенде попытка изменить отклоняется, значение всегда берётся из кода/env.
   - При подключении `app.use(Plugin(..., locked_fields={"enabled"}))` приложение может точечно перевести любое `live`-поле в `readonly`.
   - `PyFerroPlugin` также поддерживает `get_status()`, `actions` (быстрые кнопки) и опциональный read-only `table_view` (например, журнал `pf_audit_log` у `AuditLogPlugin` или активные сессии у `RefreshTokenPlugin`), которые рендерятся внутри единой вкладки **«Плагины»** (`PluginsView.svelte`, роль `adm_settings`).
   - Встроенный `/pyferro_admin` (`frontend/src/rpc.js` + `auth.svelte.js`) автоматически подстраивается под `system.get_public_config` и при активном `RefreshTokenPlugin` работает через `HttpOnly`-куки и фоновый `auth.refresh` (без `localStorage`).

---

## Этап 1. Исправления багов и усиление ядра (100% обратная совместимость)

### 1.1. `TokenManager`: надёжный отзыв токенов и защита `secret_key`
- **Файлы:** `src/pyferro2/server/tokens.py`, `src/pyferro2/auth/models.py`, `src/pyferro2/server/auth_rpc.py`, `src/pyferro2/server/app.py`, `tests/server/test_tokens_sweep.py`
- **Задачи:**
  - [x] Убрать `self._revoked_users.pop(session_data.user_id, None)` из `TokenManager.issue_token` (устранить воскрешение старых украденных JWT после повторного логина); сравнивать `iat <= revoked_at`.
  - [x] Добавить `token_version: Mapped[int]` (`default=1, server_default="1"`) в `User` (`pf_auth_user`) и включить `"tv": user.token_version` в JWT payload.
  - [x] Добавить ORM-модель `RevokedToken` (`pf_revoked_tokens`: `jti` PK, `expires_at` с индексом) и асинхронный метод `TokenManager.resolve_token_async(token, db)` для холодного пути (проверка `pf_revoked_tokens`, `user.is_active` и `user.token_version == payload["tv"]`). Сохранить синхронный `resolve_token()` для совместимости и горячего O(1) пути из RAM.
  - [x] При `revoke_user`, блокировке (`is_active=False`), смене ролей или пароля инкрементировать `user.token_version` в БД и рассылать событие через `app.bus`.
  - [x] При `strict_security=True` выбрасывать `RuntimeError`, если `secret_key == DEFAULT_DEV_SECRET_KEY` или `len(secret_key) < 32`; поддержать настраиваемый `token_ttl`.
  - [x] В `auth.logout` запретить неавторизованному гостю отзывать чужие токены без валидной подписи; при передаче `token` проверять принадлежность текущей сессии (или валидировать его и отзывать только его `jti`).
- **Готово когда:** старый JWT не оживает после `revoke_user` + нового `auth.login`, не оживает после пересоздания `TokenManager`, а деактивированный пользователь мгновенно теряет доступ.

### 1.2. HTTP/WS транспорт: `Set-Cookie` whitelist, `Origin`, security headers и лимиты
- **Файлы:** `src/pyferro2/server/app.py`, `src/pyferro2/server/tokens.py`, `tests/server/test_server_and_files.py`
- **Задачи:**
  - [x] В `PyFerroApp._handle_http` (`POST /rpc`) убрать эвристику `if b'"token"' in resp_bytes` / `b'"logged_out"'`. Выставлять/удалять `Set-Cookie: ferro_session` **только** для явного белого списка `auth_cookie_methods` (по умолчанию `auth.login`, `auth.register`, `auth.verify_email_code`, `oauth.login`, `auth.logout`, расширяемо для кастомного логина) и проверять отсутствие CR/LF в значении токена.
  - [x] Добавить хук модификации HTTP auth-cookies для плагинов (чтобы `RefreshTokenPlugin` мог чисто выставлять/сбрасывать `ferro_refresh`).
  - [x] Добавить параметры `PyFerroApp`:
    - `cookie_secure: bool | None = None` (авто по `https` / `X-Forwarded-Proto: https`; при `strict_security=True` — всегда `True`);
    - `cookie_samesite: str = "Lax"` (поддержка `"Strict"`);
    - `allow_query_token: bool = True` (при `strict_security=True` — `False`, кроме `/files/` download-токенов);
    - `allowed_ws_origins: set[str] | None = None` — проверять `Origin` на `/ws` до `proto.accept()` (при несовпадении — close `1008`).
  - [x] Добавить базовые security headers на `/pyferro_admin` и `/rpc`: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` (+ настраиваемые `HSTS` / `CSP`).
  - [x] Ввести лимиты: `max_rpc_body_bytes` (2 МБ, `413 Payload Too Large` с fail-fast проверкой `Content-Length` и потоковым чтением), `max_ws_frame_bytes` (1 МБ), `max_concurrent_streams_per_session` (16).
- **Готово когда:** `files.get_download_token` по HTTP `/rpc` не трогает `ferro_session`, чужой `Origin` отклоняется, превышение лимитов возвращает `413` / `1009` / `1008`.

### 1.3. Защита `auth.login` и `passwords.py`
- **Файлы:** `src/pyferro2/auth/passwords.py`, `src/pyferro2/server/auth_rpc.py`, `tests/auth/test_db_and_auth_models.py`
- **Задачи:**
  - [x] Добавить `hash_password_async` / `verify_password_async` (вызов `hashlib.scrypt` через `asyncio.to_thread`) и использовать их в `auth.login` / `auth.register` / `admin.create_user`, чтобы не блокировать event loop Granian.
  - [x] Устранить timing side-channel: при `user is None` выполнять фиктивный `verify_password_async(password, _DUMMY_SCRYPT_HASH)`.
- **Готово когда:** параллельные запросы `auth.login` не замораживают `system.ping`.

### 1.4. Идемпотентность в ядре и интерфейс `IdempotencyStore`
- **Файлы:** `src/pyferro2/rpc/router.py`, `src/pyferro2/cache/manager.py`, новый `src/pyferro2/core/idempotency.py`, `tests/cache/test_cache_and_offline.py`
- **Задачи:**
  - [x] Выделить протокол `IdempotencyStore` (`acquire(scope, key, params_hash)` / `complete(...)` / `fail(...)`).
  - [x] Исправить дефолтный in-memory стор (устранить IDOR и TOCTOU): составной ключ `(user_id, method_name, key)`, проверка `params_hash` (SHA-256 канонических параметров), статус `pending` / in-flight защита от параллельного выполнения (`ConflictError`, код `-32009`), отказ при повторном ключе с другими параметрами (`InvalidParamsError`).
  - [x] Убрать зависимость проверки `$idempotency_key` от настроек кэша (`cache_manager`).
- **Готово когда:** два разных пользователя с одинаковым `$idempotency_key` изолированы; параллельные вызовы одного пользователя с тем же ключом не выполняются дважды.

### 1.5. `Decimal` и предкомпилированный `validate_types` в ядре
- **Файлы:** `src/pyferro2/core/json.py` (новый), `src/pyferro2/rpc/router.py`, `src/pyferro2/db/pagination.py`, `src/pyferro2/crud/spec.py`, `tests/rpc/test_rpc_router.py`, `tests/test_pagination.py`
- **Задачи:**
  - [x] Создать единый `json_dumps(obj)` поверх `orjson.dumps(..., default=_json_default)` с сериализацией `Decimal -> str(val)`, `datetime/date/time -> .isoformat()`, `UUID -> str(val)`, `Enum -> val.value`. Использовать в `RpcRouter`, `PyFerroApp`, `CacheManager`.
  - [x] В `db/pagination.py` заменить `float(val)` на `str(val)` для `Decimal` (с поддержкой декодирования курсора по `Decimal`-колонке) и продумать флаг обратной совместимости `decimal_as_str: bool = True` при необходимости.
  - [x] В `crud/spec.py` различать тип `"decimal"` для `Numeric`/`Decimal` (не путать с `"float"`).
  - [x] В `RpcRouter` предкомпилировать рантайм-валидаторы параметров из `type_hints` (один раз при старте, zero-reflection в рантайме): строгие `bool` (`type(v) is bool`), `int` (`type(v) is int`, без `bool`), `float` (запрет `NaN`/`Inf`), `Decimal` (`str | int | Decimal`, запрет `NaN`/`Inf`/`bool`), `str`, `list`, `dict`, `Optional`/`Union`, `UUID`, `datetime`/`date`. Управляется флагом `validate_types` (по умолчанию `False` для 100% обратной совместимости, `True` при `strict_security=True`).
- **Готово когда:** `Decimal("123456789012345.67")` проходит через RPC/CRUD/`paginate_tabular` без потери точности и падений `orjson`; при `validate_types=True` `"false"` в `bool` или `"abc"` в `int` даёт `InvalidParamsError`.

### 1.6. RBAC, ошибки и наблюдаемость
- **Файлы:** `src/pyferro2/crud/rpc.py`, `src/pyferro2/crud/engine.py`, `src/pyferro2/rpc/router.py`, `src/pyferro2/server/app.py`, `src/pyferro2/cache/manager.py`, `tests/crud/test_crud_and_multireturn.py`
- **Задачи:**
  - [x] В `admin.set_user_roles` и `admin.create_user` проверять `session_data`: назначать/снимать роль `admin` или любую `adm_*` может **только** `session_data.is_admin`; запретить не-`admin` редактировать/деактивировать/удалять супер-админов.
  - [x] В `admin.set_role_permissions` запретить не-`admin` изменять права системной роли `admin`.
  - [x] В `CrudEngine.create_record` / `update_record` / `admin.create_user` убрать сырые `{exc}` SQLAlchemy из ответа клиенту: полный traceback писать в `logger.exception(...)`, клиенту возвращать безопасное сообщение (различая `IntegrityError` и прочие ошибки).
  - [x] В `RpcRouter.handle_packet` и `PyFerroApp._dispatch_ws_frame` добавить `logger.exception(...)` на необработанных `except Exception:`.
  - [x] В `admin.verify_access` ограничить `delay_ms` сверху (`0..100`) и освобождать `AsyncSession` сразу после загрузки ролей (до цикла со `sleep`/`yield`).
  - [x] Добавить `cache_manager.invalidate_user(user_id)` и вызывать его из `PyFerroApp.disconnect_user(user_id)` (при смене ролей, блокировке, удалении); при `set_role_permissions` сбрасывать L1-кэш затронутых пользователей / очищать L1.

### 1.7. Файлы, OAuth и единый мастер-рубильник подсистем
- **Файлы:** `src/pyferro2/files/storage.py`, `src/pyferro2/files/rpc.py`, `src/pyferro2/oauth/manager.py`, `src/pyferro2/oauth/rpc.py`, `src/pyferro2/oauth/providers.py`, `src/pyferro2/oauth/mailer.py`, `src/pyferro2/server/app.py`, `tests/auth/test_oauth_and_registration.py`
- **Задачи:**
  - [x] `FileStorage`:
    - исправить порядок в `commit_upload` (проверять `tx.creator_id == creator_id` **до** `self._transactions.pop` и `_cleanup_dir`);
    - выделить протокол `UploadTransactionStore` (по умолчанию in-memory с `created_at`, `tx_ttl_seconds = 1800`, `sweep_expired_transactions()` и лимитом активных транзакций на пользователя);
    - добавить параметры `default_file_public: bool = True` (при `strict_security=True` → `False`) и `max_file_token_ttl: int = 3600` (при `strict_security=True` → `300`), ограничив `ttl_seconds` в `files.get_download_token`.
  - [x] `OAuth` и харднинг регистрации:
    - убрать чужие захардкоженные `client_id: "54878944"` и `https://stage.agrita.ru/auth/callback` из `DEFAULT_CONFIGS`; по умолчанию `vk.is_enabled = False`, `registration.allow_registration = False` (существующие БД с уже заполненной `pf_auth_config` не затрагиваются);
    - добавить `email_verified: bool = False` в `ExternalUserProfile` и запретить автопривязку по неподтверждённому email в `link_or_create_oauth_user`;
    - добавить серверную генерацию и одноразовую проверку CSRF `state` (TTL 10 мин) для всех OAuth2-провайдеров;
    - в `oauth.admin_get_all_configs` маскировать `password`, `client_secret`, `bot_token` (`"***"`) и не перезаписывать секрет в БД, если пришло `"***"`;
    - в `EmailVerificationStore` хранить `password_hash`, сравнивать код через `hmac.compare_digest`, добавить очистку протухших записей.
  - [x] **Единый мастер-рубильник подсистем:**
    - добавить мастер-ключ `"oauth"` в `pf_auth_config` (`is_enabled=True` по умолчанию) — при выключении (`Disable OAuth`) методы `oauth.get_auth_url`, `oauth.login`, `/auth/callback` сразу возвращают `ForbiddenError`, а `system.get_public_config` отдаёт `providers: []`; аналогично для регистрации (`auth.register`, `auth.verify_email_code` → `ForbiddenError`, `allow_registration: False`) и кэша (`CacheConfig.enabled`);
    - параметры `PyFerroApp`: `enable_oauth: bool = True`, `enable_registration: bool = True`, `enable_cache: bool = True`, `enable_admin_ui: bool = True` (при `strict_security=True`: `enable_oauth=False`, `enable_registration=False`). При `False` мастер-рубильник соответствующей подсистемы **жёстко фиксируется в положении OFF (`readonly`)**: методы всегда возвращают `ForbiddenError`, попытка включить из GUI отклоняется, а вкладка в `/pyferro_admin` не падает с `MethodNotFoundError`, а показывает состояние «Отключено политикой приложения».

### 1.8. Production-дефолты PostgreSQL и строгий старт по миграциям
- **Файлы:** `src/pyferro2/db/engine.py`, `src/pyferro2/server/app.py`
- **Задачи:**
  - [x] В `Database.__init__` для не-SQLite драйверов задавать через `setdefault`: `pool_pre_ping=True`, `pool_recycle=1800`, `pool_size=20`, `max_overflow=10`, `pool_timeout=30`.
  - [x] Добавить параметры `PyFerroApp`: `auto_create_tables: bool = True`, `fail_on_pending_migrations: bool = False` (при `strict_security=True`: `auto_create_tables=False`, `fail_on_pending_migrations=True`).

---

## Этап 2. Минимальный Plugin API, декларативные настройки и `ClusterBus` в ядре

### 2.1. `PyFerroPlugin`, `SettingField` и двухфазный жизненный цикл (`app.use(...)`)
- **Файлы:** новый `src/pyferro2/core/plugin.py`, `src/pyferro2/server/app.py`, `tests/core/test_plugins.py`
- **Задачи:**
  - [x] Определить `SettingField` для декларативных онлайн-настроек плагинов:
    - `name`, `type` (`bool`, `int`, `float`, `str`, `secret`, `select`, `list[str]`), `label`, `description`, `default`, `min`/`max`, `options`;
    - `mode: Literal["live", "restart", "readonly"] = "live"`:
      - `"live"` — меняется онлайн в GUI, сохраняется в `pf_plugin_config`, применяется на всех воркерах через `ClusterBus` (`plugin.settings_updated`);
      - `"restart"` — сохраняется в `pf_plugin_config`, в рантайме не переприменяется (бейдж «Применится после перезапуска»);
      - `"readonly"` — видно в GUI, изменение через RPC отклоняется, значение всегда из кода/env.
  - [x] Определить базовый класс/протокол `PyFerroPlugin`:
    - `name: str` (уникальное имя — защита от двойной регистрации) и `title: str`;
    - `locked_fields: set[str]` (передаётся при `app.use(Plugin(..., locked_fields={...}))` для точечного перевода `live`-полей в `readonly`);
    - `settings_schema: tuple[SettingField, ...]` и `apply_settings(cfg: dict[str, Any])`;
    - `async get_status(app) -> dict[str, Any]` (живые метрики и состояние);
    - `actions` (опциональные быстрые кнопки действий, например «Сбросить блокировки», «Очистить истёкшие записи»);
    - `table_view` (опциональный read-only просмотр записей плагина прямо внутри его карточки в разделе «Плагины», не трогая CRUD);
    - `setup(app)` — синхронная регистрация провайдеров, RPC-методов и хуков (без захвата ссылок на дефолтный `LocalBus` и без запуска фоновых задач);
    - `async on_startup(app)` — вызывается после `setup` **всех** плагинов и загрузки `pf_plugin_config` (порядок `app.use(...)` не имеет значения);
    - `async on_shutdown(app)` — корректная остановка фоновых задач/соединений в обратном порядке;
    - опционально `migrations: list[Migration]` для поддержки кастомных плагинов в `runner.py`.
  - [x] Добавить модель `PluginConfigRecord` (`pf_plugin_config`: `plugin_name` PK, `config_json`, `updated_at`) и системные RPC-методы (роль `admRole.adm_settings`):
    - `plugins.list` (метаданные, схемы с учётом `locked_fields`, текущие значения с маскированием `secret`-полей, `status`, `actions`, `table_view`);
    - `plugins.save_settings(plugin_name, values)` (валидация по `settings_schema`, жёсткий запрет менять `readonly`/`locked_fields`, сохранение `"***"` для неизменённых `secret`-полей, запись в `pf_plugin_config`, вызов `apply_settings` для `live`-полей и рассылка `plugin.settings_updated` по `app.bus`);
    - `plugins.run_action(plugin_name, action_name, params)`.
  - [x] Добавить `app.use(plugin)` в `PyFerroApp`.
  - [x] Подменяемые провайдеры на `app`: `app.bus`, `app.idempotency_store`, `app.upload_tx_store` (`FileStorage`), `app.token_revocation_store` (`TokenManager`).

### 2.2. Протокол `ClusterBus`, `app.notify_user` и лёгкие RPC-хуки
- **Файлы:** новый `src/pyferro2/core/bus.py`, `src/pyferro2/rpc/router.py`, `src/pyferro2/server/app.py`
- **Задачи:**
  - [x] Определить протокол `ClusterBus`: `publish(event_type, payload)`, `subscribe(handler)`, `start()`, `stop()`, `is_distributed: bool`.
  - [x] Реализовать встроенный `LocalBus` (`is_distributed=False`, нулевой оверхед для `workers=1` / SQLite / тестов).
  - [x] Добавить `await app.notify_user(user_id, event, payload)` поверх `app.bus` (с проверкой лимита сериализованного payload ≤ 7500 байт) и перевести `disconnect_user`, `broadcast_notification`, `_update_guest_permissions`, `cache_invalidate`, `plugin.settings_updated` на `app.bus`.
  - [x] Добавить лёгкие RPC-хуки в `RpcRouter`: `before_rpc(ctx)` и `after_rpc(ctx, result, error, duration_ms)` — **ноль оверхеда**, когда списки хуков пусты (`if self._before_hooks:`).

---

## Этап 3. Пять официальных плагинов (`src/pyferro2/plugins/`) и GUI `/pyferro_admin`

### 3.1. `PostgresClusterPlugin`
- **Файлы:** `src/pyferro2/plugins/postgres_cluster.py`, `tests/plugins/test_postgres_cluster.py`
- **Задачи:**
  - [x] Реализовать `PostgresBus` поверх выделенного соединения PostgreSQL (`LISTEN pf_cluster_events` / транзакционный `NOTIFY`, лимит payload ≤ 7500 байт).
  - [x] Реализовать авто-переподключение `LISTEN`-соединения с backoff; при каждом **реконнекте** автоматически сбрасывать `TokenManager._cache`, `CacheManager._l1` и перечитывать `guest_session_data` из БД (гарантия против пропущенных во время обрыва `revoke_user`).
  - [x] Реализовать `PostgresUploadTxStore` (таблица `pf_upload_tx`) для общей видимости двухфазных загрузок между воркерами на одном сервере.
  - [x] Защитить `startup()` (сидинг ролей/конфигов) через `pg_advisory_lock` и идемпотентный `ON CONFLICT DO NOTHING`.
  - [x] Fail-fast проверка при `app.run(workers=N)` где `N > 1` и `not app.bus.is_distributed` (понятная ошибка вместо тихого рассинхрона).
  - [x] `settings_schema` / `get_status()`: канал `LISTEN` (`readonly`/`restart`), статус соединения, число переподключений, счётчик опубликованных/полученных событий.

### 3.2. `PersistentIdempotencyPlugin`
- **Файлы:** `src/pyferro2/plugins/idempotency.py`, `tests/plugins/test_idempotency.py`
- **Задачи:**
  - [x] Реализовать `PostgresIdempotencyStore` / `SqlIdempotencyStore` поверх таблицы `pf_idempotency` (`user_id`, `method_name`, `idempotency_key`, `params_hash`, `status` = `pending|completed|failed`, `result_json`, `created_at`, `expires_at`, уникальный индекс `(user_id, method_name, idempotency_key)`).
  - [x] Атомарный захват слота (`INSERT ... ON CONFLICT DO NOTHING` / catch `IntegrityError`) до исполнения RPC-метода.
  - [x] Ошибка при несовпадении `params_hash`, `ConflictError (-32009)` при `status == "pending"`, возврат сохранённого результата при `status == "completed"`, удаление/пометка `failed` при исключении.
  - [x] Периодическая фоновая/ленивая очистка истёкших записей (`ttl`, по умолчанию 24 часа, `mode="live"`), action «Очистить истёкшие ключи» и метрики в `get_status()`.

### 3.3. `RefreshTokenPlugin`
- **Файлы:** `src/pyferro2/plugins/refresh_tokens.py`, `tests/plugins/test_refresh_tokens.py`
- **Задачи:**
  - [x] ORM-модель `RefreshTokenRecord` (`pf_refresh_tokens`: `id`, `token_hash` SHA-256 уникальный, `user_id`, `family_id`, `expires_at`, `idle_expires_at`, `rotated_at`, `revoked_at`, `ip`, `user_agent`).
  - [x] Настраиваемые параметры (`settings_schema`, `mode="live"` или с возможностью блокировки через `locked_fields`): `access_ttl` (по умолчанию `900` с / 15 мин), `idle_ttl` (по умолчанию `3600` с / 60 мин), `absolute_ttl` (по умолчанию `43200` с / 12 ч), `grace_window_sec` (по умолчанию `10` с).
  - [x] Выставление/сброс куки `ferro_refresh` (`HttpOnly; Secure; SameSite=Strict; Path=/rpc`) через auth-cookie hook ядра (JS её не видит).
  - [x] Регистрация методов: `auth.refresh`, `auth.sessions`, `auth.revoke_session`, `auth.logout_all`.
  - [x] **Ротация + Grace window:** повторное использование только что прокрученного токена в пределах `grace_window_sec` безопасно (защита от гонки вкладок); после `grace_window_sec` — **reuse detection**: отзыв всей цепочки `family_id` + `disconnect_user` через `app.bus`.
  - [x] При блокировке/удалении/смене пароля пользователя — отзыв всех его `family_id` в `pf_refresh_tokens`.
  - [x] В `get_status()` / `table_view`: число активных сессий и read-only список активных сессий с возможностью закрытия.

### 3.4. `LoginRateLimitPlugin`
- **Файлы:** `src/pyferro2/plugins/rate_limit.py`, `tests/plugins/test_rate_limit.py`
- **Задачи:**
  - [x] `before_rpc`/`after_rpc` хук на `auth.login` (и при включённой регистрации `auth.register` / `auth.verify_email_code`).
  - [x] Sliding window + lockout по `(ip, username)` и отдельно по `ip` (экспоненциальный backoff, настраиваемые `live`-поля `max_attempts`, `window_sec`, `lockout_sec`, ошибка `-32029`).
  - [x] Извлечение `client_ip` из `scope.client` и опционально из `X-Forwarded-For` **только** при указании `trusted_proxies` (`mode="restart"` или `"readonly"`).
  - [x] `get_status()` + action «Сбросить все блокировки».

### 3.5. `AuditLogPlugin`
- **Файлы:** `src/pyferro2/plugins/audit_log.py`, `tests/plugins/test_audit_log.py`
- **Задачи:**
  - [x] `after_rpc` хук для записи в `pf_audit_log` (`id`, `created_at`, `user_id`, `username`, `session_id`, `client_ip`, `transport`, `method_name`, `status` = `ok|error|denied`, `error_code`, `duration_ms`, `params_summary`) и/или в structured JSON-логгер `pyferro.audit`.
  - [x] Автоматическое редактирование секретных полей в `params_summary` (`password`, `token`, `refresh_token`, `secret`, `cvv`, `pin`, `card_number` + расширяемый список).
  - [x] Гибкий фильтр `include_methods` / `exclude_methods` / `log_reads: bool = False` (по умолчанию пишутся мутации, auth, admin и любые отказы `UnauthorizedError` / `ForbiddenError`).
  - [x] `table_view` для read-only просмотра журнала с поиском и пагинацией прямо внутри карточки плагина (CRUD не затрагивается).

### 3.6. GUI `/pyferro_admin`: `PluginsView.svelte`, мастер-рубильники и клиентский `rpc.js`
- **Файлы:** новый `frontend/src/PluginsView.svelte`, `frontend/src/App.svelte`, `frontend/src/OAuthView.svelte`, `frontend/src/CacheView.svelte`, `frontend/src/rpc.js`, `frontend/src/auth.svelte.js`
- **Задачи:**
  - [x] Создать `frontend/src/PluginsView.svelte` (вкладка «Плагины», роль `adm_settings`):
    - карточки всех подключённых плагинов со статусом и живыми метриками (`get_status()`);
    - авто-генерация форм по `settings_schema` с визуальными бейджами режимов (`live` / «Применится после перезапуска» для `restart` / замок для `readonly` и `locked_fields`) и маскированием `secret`-полей;
    - кнопки `actions` с подтверждением/тостами;
    - компактная read-only таблица `table_view` (поиск + пагинация) для плагинов вроде `AuditLogPlugin` и `RefreshTokenPlugin` — при этом **раздел CRUD остаётся чистым CRUD-ом**.
  - [x] В `OAuthView.svelte`, `CacheView.svelte` и `App.svelte`:
    - добавить мастер-рубильник `Disable OAuth` (рядом с существующим рубильником кэша и регистрации);
    - при жёстком запрете из кода (`enable_oauth=False` / `enable_registration=False` / `enable_cache=False`) корректно показывать баннер/статус «Отключено политикой приложения» с заблокированным переключателем вместо ошибок `MethodNotFoundError`.
  - [x] В `frontend/src/rpc.js` и `auth.svelte.js`:
    - автоматическая адаптация под `system.get_public_config`: если активен `RefreshTokenPlugin`, работа через `HttpOnly`-куки (без `localStorage`), прозрачный `auth.refresh` до истечения `access`-токена и на `-32001` с авто-повтором запроса;
    - межвкладочная синхронизация через `navigator.locks` (Web Locks API) + `BroadcastChannel` (открытый WebSocket не рвётся при обновлении токена).

---

## Этап 4. Миграция БД `v2.5.0` и поддержка миграций плагинов

- **Файлы:** `src/pyferro2/migrations/migration_v2_5_0.py`, `src/pyferro2/migrations/runner.py`, `tests/migrations/test_migration_runner.py`
- **Задачи (PostgreSQL + SQLite совместимо через SQLAlchemy DDL, 100% идемпотентно):**
  - [x] Добавить колонку `token_version INTEGER NOT NULL DEFAULT 1` в `pf_auth_user` (с проверкой `inspector.get_columns` перед `ALTER TABLE`).
  - [x] Создать таблицу `pf_revoked_tokens` (`jti VARCHAR(64) PK`, `expires_at INTEGER NOT NULL`, индекс по `expires_at`).
  - [x] Создать таблицу `pf_idempotency` (`id PK`, `user_id INTEGER`, `method_name VARCHAR(150)`, `idempotency_key VARCHAR(128)`, `params_hash VARCHAR(64)`, `status VARCHAR(16)`, `result_json TEXT`, `created_at`, `expires_at`, уникальный индекс `(user_id, method_name, idempotency_key)`).
  - [x] Создать таблицу `pf_refresh_tokens` (`id PK`, `token_hash VARCHAR(64) UNIQUE`, `user_id INTEGER INDEX`, `family_id VARCHAR(64) INDEX`, `expires_at`, `idle_expires_at`, `rotated_at`, `revoked_at`, `ip`, `user_agent`).
  - [x] Создать таблицу `pf_upload_tx` (`folder_hash VARCHAR(64) PK`, `creator_id INTEGER`, `files_json TEXT`, `created_at`, `expires_at`).
  - [x] Создать таблицу `pf_audit_log` (`id PK`, `created_at`, `user_id`, `username`, `session_id`, `client_ip`, `transport`, `method_name`, `status`, `error_code`, `duration_ms`, `params_summary`).
  - [x] Создать таблицу `pf_plugin_config` (`plugin_name VARCHAR(64) PK`, `config_json TEXT NOT NULL`, `updated_at`).
  - [x] Реализовать `upgrade(session)` и `downgrade(session)`.
  - [x] Обновить `runner.py` (опциональный параметр `extra_migrations`), чтобы `app.handle_cli(["--migrate"])` также умел накатывать миграции из `plugin.migrations` кастомных плагинов.

---

## Этап 5. Тестирование, документация и релиз `v2.5.0`

- **Задачи:**
  - [x] Создать тесты ядра и плагинов:
    - `tests/core/test_plugins.py` (жизненный цикл `setup` → `on_startup` → `on_shutdown`, независимость от порядка `app.use(...)`, запрет дублей, zero-overhead без хуков, `LocalBus` и `notify_user` с лимитом 7.5 КБ, `SettingField` режимы `live` / `restart` / `readonly` + `locked_fields`, RPC `plugins.list` / `plugins.save_settings` / `plugins.run_action` и `pf_plugin_config`);
    - `tests/security/test_core_hardening.py` (`TokenManager` + `token_version` + `pf_revoked_tokens`, `Set-Cookie` whitelist, `Secure`, `Origin`, лимиты тела/WS/стримов, async `scrypt` + dummy verify, `Decimal` -> `str`, `validate_types`, RBAC `adm_users -> admin`, `commit_upload`, OAuth и мастер-рубильник `Disable OAuth` / `Registration` / `Cache` с `ForbiddenError` и блокировкой из кода);
    - `tests/plugins/test_idempotency.py`, `test_refresh_tokens.py`, `test_rate_limit.py`, `test_audit_log.py`, `test_postgres_cluster.py` (с skip при отсутствии PG или через фикстуру/mock + реальная проверка SQL/логики);
    - обновить `tests/migrations/test_migration_runner.py` (прогон цепочки `v2.0.0` → `v2.5.0`, повторный идемпотентный запуск и `extra_migrations`).
  - [x] Прогнать `agentbox task test-backend` — все **136 существующих** + новые тесты должны пройти без поломки старых контрактов.
  - [x] Пересобрать `frontend/` после правок `PluginsView.svelte` / `App.svelte` / `OAuthView.svelte` / `CacheView.svelte` / `rpc.js` / `auth.svelte.js` и синхронизировать `src/pyferro2/frontend/dist/`.
  - [x] Написать `docs/v2_5/migrate_app_v2_4_x_to_v2_5_0.md` (миграция, Plugin API, `SettingField`, примеры подключения 5 плагинов и профиля `strict_security=True`, рекомендованный конфиг Nginx).
  - [x] Обновить версию в `pyproject.toml` и `src/pyferro2/__init__.py` до `2.5.0`.

---

## Пример итоговой гибкости использования

```python
# 1. Существующие приложения — 0 изменений, 100% совместимость:
app = PyFerroApp(db=db, secret_key=...)

# 2. Выборочное подключение отдельных плагинов:
app = PyFerroApp(db=db, secret_key=...)
app.use(PostgresClusterPlugin())
app.use(LoginRateLimitPlugin())

# 3. Максимально защищённый профиль (например, для финансовой системы):
from pyferro2.plugins import (
    AuditLogPlugin,
    LoginRateLimitPlugin,
    PersistentIdempotencyPlugin,
    PostgresClusterPlugin,
    RefreshTokenPlugin,
)

app = PyFerroApp(
    db=db,
    secret_key=os.environ["PYFERRO_SECRET_KEY"],
    strict_security=True,
    enable_oauth=False,
    enable_registration=False,
    enable_cache=False,
    allowed_ws_origins={"https://example.bank"},
)
app.use(PostgresClusterPlugin())
app.use(PersistentIdempotencyPlugin(ttl=86400))
app.use(RefreshTokenPlugin(access_ttl=900, idle_ttl=3600, absolute_ttl=43200, grace_window_sec=10))
app.use(LoginRateLimitPlugin(max_attempts=5, lockout_sec=300))
app.use(AuditLogPlugin(store_in_db=True, locked_fields={"store_in_db"}))
```
