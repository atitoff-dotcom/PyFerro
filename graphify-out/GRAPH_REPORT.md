# Graph Report - pyferro2  (2026-12-05)

## Corpus Check
- 125 files · ~93,299 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: (none) 2, .css 1, .ini 1)

## Summary
- 2011 nodes · 4683 edges · 97 communities (67 shown, 30 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 593 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9becd73c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- App.svelte
- Database
- sqlalchemy
- contract.py
- PermissionsView.svelte
- CacheView.svelte
- ForbiddenError
- TestRegistrationAndCompilation
- app.py
- cache/rpc.py
- asyncio
- SeoView.svelte
- package.json
- server/__init__.py
- db/engine.py
- .transfer
- cache/manager.py
- seo/__init__.py
- UsersView.svelte
- ModelQueryWrapper
- index.js
- .call
- PaginationDemo.svelte
- paginate_tabular
- CacheManager
- OAuthView.svelte
- CrudEngine
- release.py
- PyFerroApp
- 🚀 PyFerro Showcase & Demo (pyferro-demo)
- HelpView.svelte
- finishOAuthLogin
- UnauthorizedError
- render_markdown_filter
- register_oauth_rpc
- register_auth_rpc
- .test_site_tree_guest_permissions_and_bot_rendering
- ._patch_fake_granian
- cache/models.py
- Создание приложения на PyFerro `v2.3.2` (пособие для агента)
- .session
- register_help_rpc
- FileStorage
- rpc.js
- 🏛️ PyFerro Project Rules & Architecture Guidelines
- pyferro
- SessionData
- theme.svelte.js
- Any
- MockRSGIWebsocketProtocol
- 📋 Таблица Токенов (Source of Truth: `frontend/src/app.css`)
- server/__init__.py
- mailer.py
- MockRSGIHTTPProtocol
- Base
- runner.py
- auth/models.py
- sqlalchemy_ext_asyncio
- TTLCache
- Руководство для разработчиков: Быстрый старт
- oauth/rpc.py
- Миграция приложения PyFerro: `v2.3.1` → `v2.3.2` (пособие для агента)
- RpcRouter
- seo/rpc.py
- RpcMethodSpec
- .notify
- rpc.js
- 🌐 Интеграция Nginx / Angie / Caddy с PyFerro и Granian
- asyncio
- Base
- core/__init__.py
- 3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile)
- _prevent_system_role_deletion
- EmailVerificationStore
- 🏛️ 7 Ключевых Правил Архитектуры GUI
- migration_v2_3_0.py
- TestSession
- ⚡ Табличная пагинация в PyFerro 2.0 (`paginate_tabular` + JS Paginator)
- 🧰 2. Возможности бэкенда (`paginate_tabular`)
- TokenManager
- CacheConfig
- ModelSpec
- Глава 5: Автоматическое кеширование, Offline-First и Медиа-кеш (IndexedDB)
- TestBotDetector
- SessionData
- .rpc_method
- db
- unpackTabular
- .test_session_notify_and_lazy_db_injection
- .test_admin_settings_and_manifest
- runner.py
- jinja_engine.py
- extract_token_from_scope
- .test_class_nesting_creates_plaque_method

## God Nodes (most connected - your core abstractions)
1. `SessionData` - 98 edges
2. `PyFerroApp` - 75 edges
3. `RpcRouter` - 66 edges
4. `Database` - 65 edges
5. `Session` - 63 edges
6. `CrudEngine` - 61 edges
7. `ForbiddenError` - 38 edges
8. `TokenManager` - 37 edges
9. `register_oauth_rpc()` - 36 edges
10. `Base` - 34 edges

## Surprising Connections (you probably didn't know these)
- `📦 5. Сетевой формат `$tabular`` --references--> `unpackTabular()`  [INFERRED]
  docs/v2_3/pagination.md → frontend/src/rpc.js
- `📜 Инварианты архитектуры (для любой версии)` --references--> `SessionData`  [INFERRED]
  GEMINI.md → src/pyferro2/core/session_data.py
- `Защита от Disk Exhaustion DoS и Slowloris` --references--> `FileStorage`  [INFERRED]
  docs/v2_3/nginx.md → src/pyferro2/files/storage.py
- `5. Чеклист верификации после миграции` --references--> `verify_rpc_calls()`  [INFERRED]
  docs/v2_3/migrate_app_v2_3_1_to_v2_3_2.md → src/pyferro2/rpc/contract.py
- `3.4. Защита от дублей для Offline Outbox (`$idempotency_key`)` --references--> `RpcRouter`  [INFERRED]
  docs/help/05_caching_and_offline.md → src/pyferro2/rpc/router.py

## Import Cycles
- None detected.

## Communities (97 total, 30 thin omitted)

### Community 0 - "App.svelte"
Cohesion: 0.06
Nodes (31): activeTab, authMode, confirmSidebarTabSwitch(), createModelRow(), deleteModelRow(), doSwitchTab(), errorMsg, helpSlug (+23 more)

### Community 1 - "Database"
Cohesion: 0.09
Nodes (15): Database, build_template_context(), render_jinja_template(), SeoPageData, HtmlBuilder, _build_breadcrumbs(), _coerce_column_value(), collect_site_tree_sitemap_urls() (+7 more)

### Community 3 - "contract.py"
Cohesion: 0.06
Nodes (17): export_rpc_typescript(), _extract_call_args(), _extract_static_string(), _find_top_level_colon(), _format_ts_prop_name(), _iter_frontend_files(), _parse_object_literal_keys(), _prepare_js_buffers() (+9 more)

### Community 4 - "PermissionsView.svelte"
Cohesion: 0.04
Nodes (46): ACTION_LABELS, allMethods, allowedCards, allowedMethodsCount, collapsedMap, currentVerifyMethod, currentVerifyRole, disallowedCards (+38 more)

### Community 5 - "CacheView.svelte"
Cohesion: 0.08
Nodes (18): buildSnapshot(), collapsedMap, config, filterMode, groupedCards, hasUnsavedChanges, isLoading, isPurging (+10 more)

### Community 6 - "ForbiddenError"
Cohesion: 0.14
Nodes (8): register_file_rpc(), commit(), delete(), get_download_token(), rollback(), ForbiddenError, MethodNotFoundError, check_rpc_access()

### Community 8 - "app.py"
Cohesion: 0.13
Nodes (3): admRole, JsonRpcErrorCode, WsCloseCode

### Community 9 - "cache/rpc.py"
Cohesion: 0.15
Nodes (11): 2.3. Системные RPC-методы управления (`cache.*`), load_cache_from_db(), purge_all_cache(), save_cache_to_db(), CacheConfigRecord, infer_method_cache_scope(), is_app_cacheable_method(), register_cache_rpc() (+3 more)

### Community 11 - "SeoView.svelte"
Cohesion: 0.06
Nodes (41): activeField, addChildNode(), allowedModels, availableModels, botRoutes, currentNode, currentParents, currentSelection (+33 more)

### Community 12 - "package.json"
Cohesion: 0.11
Nodes (22): dependencies, @lucide/svelte@^1.61.0, tailwindcss@^4.3.3, @tailwindcss/vite@^4.3.3, devDependencies, svelte@^5.0.0, @sveltejs/vite-plugin-svelte@^5.0.3, vite@^6.0.0 (+14 more)

### Community 13 - "server/__init__.py"
Cohesion: 0.10
Nodes (7): call_rsgi_http(), make_ws_close(), make_ws_message(), MockRSGIScope, MockRSGIWebsocketProtocol, TestMultiReturnAndGracefulDisconnect, test_full_application_lifecycle()

### Community 14 - "db/engine.py"
Cohesion: 0.13
Nodes (11): 1.3. Гигиена горячих путей и сборки wheel, _extract_from_clause_tables(), _extract_statement_tables(), _on_session_after_commit(), _on_session_after_flush(), _on_session_after_rollback(), _on_session_orm_execute(), _pick_postgres_async_scheme() (+3 more)

### Community 16 - "cache/manager.py"
Cohesion: 0.20
Nodes (4): compute_etag(), record_read_table(), start_table_tracking(), stop_table_tracking()

### Community 17 - "seo/__init__.py"
Cohesion: 0.06
Nodes (25): extract_cookies(), extract_header(), extract_query_params(), is_bot(), configure_seo(), get_seo_config(), SeoConfig, get_cached() (+17 more)

### Community 18 - "UsersView.svelte"
Cohesion: 0.07
Nodes (25): activeAdminCount, activeCustomUserCount, adminRoles, assignableRoles, customUserRoles, errorMsg, handleCreateUser(), handleSaveRoles() (+17 more)

### Community 19 - "ModelQueryWrapper"
Cohesion: 0.10
Nodes (4): is_sensitive_field(), ModelQueryWrapper, RecordWrapper, serialize_safe_record()

### Community 20 - "index.js"
Cohesion: 0.08
Nodes (16): {
    variant = "default",
    children,
    class: customClass = "",
    ...restProps
  }, variantClasses, {
    title = "",
    headerExtra,
    children,
    class: customClass = "",
    ...restProps
  }, {
    checked = $bindable(),
    disabled = false,
    label = "",
    id = "",
    children,
    class: customClass = "",
    ...restProps
  }, elementId, {
    value = $bindable(),
    type = "text",
    disabled = false,
    error = false,
    class: customClass = "",
    ...restProps
  }, {
    open = false,
    onclose = () => {},
    title = "",
    children,
    footer,
    class: customClass = "",
    maxWidth = "max-w-xl",
  }, addToast() (+8 more)

### Community 21 - ".call"
Cohesion: 0.15
Nodes (3): _bind_user_params(), encode_error(), _run_stream()

### Community 22 - "PaginationDemo.svelte"
Cohesion: 0.09
Nodes (14): { paginator, showLimitSelect = true, showTotal = true }, sizeClasses, {
    variant = "primary",
    size = "md",
    type = "button",
    disabled = false,
    children,
    class: customClass = "",
    ...restProps
  }, variantClasses, {
    value = $bindable(),
    disabled = false,
    options = [],
    error = false,
    children,
    class: customClass = "",
    ...restProps
  }, hasNext, hasPrev, limit (+6 more)

### Community 23 - "paginate_tabular"
Cohesion: 0.10
Nodes (18): unpack_tabular(), decode_cursor(), encode_cursor(), _extract_item_value(), _find_model_class(), _format_tabular_rows(), _is_entity_select(), paginate_tabular() (+10 more)

### Community 25 - "OAuthView.svelte"
Cohesion: 0.06
Nodes (27): accounts, accountToDelete, allowRegistration, appLogoSvg, appTitle, executeDelete(), filterProvider, isDeleting (+19 more)

### Community 26 - "CrudEngine"
Cohesion: 0.07
Nodes (10): CrudEngine, _create(), _delete(), _read(), _update(), _serialize_instance(), ModelSpec, clear_seo_cache() (+2 more)

### Community 27 - "release.py"
Cohesion: 0.06
Nodes (21): build_help_bundle(), _file_to_slug_and_order(), HelpDocParser, _highlight_code(), main(), parse_markdown_doc(), _parse_widget_props(), _slugify() (+13 more)

### Community 28 - "PyFerroApp"
Cohesion: 0.09
Nodes (5): _granian_target_loader(), _iter_rsgi_chunks(), PyFerroApp, _resolve_main_target(), _set_scope_session_data()

### Community 29 - "🚀 PyFerro Showcase & Demo (pyferro-demo)"
Cohesion: 0.29
Nodes (6): 🚀 PyFerro Showcase & Demo (pyferro-demo), 🛡️ Безопасность и архитектурная изоляция, ⚡ Быстрый старт, 💡 Использование как шаблона, Установка и запуск в 1 команду:, 📂 Что входит в пример: SEO-Форум

### Community 30 - "HelpView.svelte"
Cohesion: 0.13
Nodes (17): activeArticle, articleLoading, articles, createSnippet(), { currentSlug = '', onNavigate = null }, errorMsg, escapeHtml(), escapeRegex() (+9 more)

### Community 31 - "finishOAuthLogin"
Cohesion: 0.31
Nodes (13): finishOAuthLogin(), handleLoginSubmit(), handleOAuthMessage(), handleRegisterSubmit(), handleVerifySubmit(), loadActiveTab(), notifyAuthSuccess(), parseUrlRoute() (+5 more)

### Community 32 - "UnauthorizedError"
Cohesion: 0.12
Nodes (12): async_http_json(), _sync_http_request(), BaseProvider, ExternalUserProfile, GoogleProvider, TelegramProvider, VkProvider, YandexProvider (+4 more)

### Community 33 - "render_markdown_filter"
Cohesion: 0.18
Nodes (5): render_markdown_filter(), _flush_para(), _flush_table(), _format_inline(), TestMarkdownFilterAndQueryRouting

### Community 34 - "register_oauth_rpc"
Cohesion: 0.10
Nodes (21): User, send_email(), find_available_username(), get_or_create_config(), link_or_create_oauth_user(), sanitize_username(), seed_auth_configs(), register_oauth_rpc() (+13 more)

### Community 35 - "register_auth_rpc"
Cohesion: 0.29
Nodes (3): register_auth_rpc(), logout(), me()

### Community 36 - ".test_site_tree_guest_permissions_and_bot_rendering"
Cohesion: 0.15
Nodes (5): SeoConfigRecord, get_default_tree(), load_seo_from_db(), TestSeoSiteTreeRpcAndHttpIntegration, custom_landing()

### Community 39 - "Создание приложения на PyFerro `v2.3.2` (пособие для агента)"
Cohesion: 0.15
Nodes (13): 2. Минимальный каркас приложения, 3. Паттерны бэкенда, 3 режимы `@rpc_method`, 5. Контракт RPC и статическая проверка (новое в `v2.3.2`), CLI-команды (работают без запуска БД и сервера), `main.py`, Встроенные маршруты `PyFerroApp`, Встроенные подсистемы (точки входа) (+5 more)

### Community 40 - ".session"
Cohesion: 0.07
Nodes (11): 2.2. Раннер миграций БД (`--migrate`), ensure_admin_user(), load_guest_session_data(), seed_system_roles(), _run(), TestDatabaseAndModels, app(), cache_app() (+3 more)

### Community 41 - "register_help_rpc"
Cohesion: 0.12
Nodes (8): register_help_rpc(), get_article(), get_search_index(), get_tree(), search_index(), tree(), _resolve_bundle_path(), RpcError

### Community 42 - "FileStorage"
Cohesion: 0.07
Nodes (5): StoredFile, FileMaxSizeExceededError, FileStorage, sanitize_filename(), UploadTransaction

### Community 43 - "rpc.js"
Cohesion: 0.11
Nodes (5): canonicalParamsString(), extractMediaUrls(), _makeAbortError(), PyFerroIndexedDB, RpcClient

### Community 46 - "SessionData"
Cohesion: 0.09
Nodes (4): SessionData, Session, TestCrudEngineAndPermissionsMatrix, TestHelpRpcIntegration

### Community 47 - "theme.svelte.js"
Cohesion: 0.33
Nodes (5): currentTheme, initTheme(), isDark(), setTheme(), toggleTheme()

### Community 50 - "📋 Таблица Токенов (Source of Truth: `frontend/src/app.css`)"
Cohesion: 0.20
Nodes (10): 1. Поверхности и фоны, 2. Границы и разделители, 3. Типографика, 4. Статусы и Акценты, 🎨 PyFerro GUI & Design System Guidelines, Карточка контента (Content Card), Кнопка действия (Action Button), 🛠️ Примеры (Do's and Don'ts) (+2 more)

### Community 51 - "server/__init__.py"
Cohesion: 0.13
Nodes (3): app(), TestCoreFileSubsystem, TestHttpAndWebSocketTransport

### Community 54 - "Base"
Cohesion: 0.08
Nodes (17): CRUD Engine и спецификации моделей, Автоматическая валидация, Интерактивный пример, Определение модели, Модели (`Base` vs `RowSecureModel`) и `paginate_tabular`, Book, Crud, Base (+9 more)

### Community 55 - "runner.py"
Cohesion: 0.08
Nodes (25): main(), discover_migrations(), ensure_version_table(), get_applied_versions(), get_pending(), Migration, MigrationError, run_migrations() (+17 more)

### Community 56 - "auth/models.py"
Cohesion: 0.10
Nodes (6): RolePermission, hash_password(), verify_password(), register_crud_rpc(), create_user(), TestPasswords

### Community 57 - "sqlalchemy_ext_asyncio"
Cohesion: 0.08
Nodes (8): downgrade(), upgrade(), downgrade(), upgrade(), downgrade(), upgrade(), downgrade(), upgrade()

### Community 59 - "Руководство для разработчиков: Быстрый старт"
Cohesion: 0.25
Nodes (7): Архитектура системы, Быстрый старт полноценного приложения, Интерактивный компонент: Пагинация, Полезные ссылки, Простейшее приложение, Руководство для разработчиков: Быстрый старт, Установка

### Community 61 - "oauth/rpc.py"
Cohesion: 0.11
Nodes (7): Role, get_auth_config(), AuthConfig, OAuthAccount, _utc_now(), test_orm_roundtrip_on_migrated_db_without_create_all(), scenario()

### Community 62 - "Миграция приложения PyFerro: `v2.3.1` → `v2.3.2` (пособие для агента)"
Cohesion: 0.20
Nodes (10): 1. Паспорт релиза, 2.1. Удалён `rpc.stream(...)`, 2.2. Удалён прямой вызов `rpc(...)` (Proxy-обёртка), 2.3. `createPaginator(...)` принимает фетчер вместо строки метода, 2.4. Если в приложении используется своя копия/обёртка `rpc.js`, 2. Breaking Changes (поиск и замена на фронтенде), 3. Миграция базы данных, 4. Новые возможности для внедрения в проект (+2 more)

### Community 63 - "RpcRouter"
Cohesion: 0.14
Nodes (3): RpcRouter, router(), TestParamsValidationAndRawWireProtocol

### Community 64 - "seo/rpc.py"
Cohesion: 0.09
Nodes (18): InvalidParamsError, enqueue_indexnow_urls(), notify_indexnow(), is_model_allowed_for_seo(), _generator(), resolve_foreign_target_spec(), register_seo_rpc(), apply_preset() (+10 more)

### Community 65 - "RpcMethodSpec"
Cohesion: 0.22
Nodes (6): 3.1. Статический анализ Scope (`public` vs `user`), 3.2. Авто-трекинг таблиц SQLAlchemy (`db/engine.py`), 3.3. Протокол ETag (`$if_none_match` и `$not_modified`), 3.4. Защита от дублей для Offline Outbox (`$idempotency_key`), 3. Архитектура серверного движка (`src/pyferro2/cache/`), RpcMethodSpec

### Community 66 - ".notify"
Cohesion: 0.14
Nodes (9): 3. WebSocket и мультиретурн (`yield`), 2. Быстрый старт (приложение в 30 строк), 3. Виды RPC-методов и Smart DI, 4. Файловая подсистема (2PC) и проксирование (Nginx / Angie / Caddy), 5. Маршруты сервера (`PyFerroApp`), 6. Табличная пагинация и сжатие трафика ($tabular), 7. Документация актуальной версии (`v2.3.2`), PyFerro 2.0 — Руководство разработчика и Архитектура (+1 more)

### Community 67 - "rpc.js"
Cohesion: 0.33
Nodes (7): authState, loginAdmin(), logoutAdmin(), generateUuid(), idbStorage, rpc, setStoredToken()

### Community 68 - "🌐 Интеграция Nginx / Angie / Caddy с PyFerro и Granian"
Cohesion: 0.25
Nodes (8): 1. Загрузка файлов (Upload): Потоковый Fail-Fast (RSGI), 2. Скачивание файлов (Download): `X-Accel-Redirect` и защита от XSS, 4. Полная боевая конфигурация Nginx / Angie, 5. Конфигурация Caddy v2 (`Caddyfile`), 🏛️ Архитектурный паттерн: «Золотая середина», Двухфазная загрузка (2PC) в PyFerro:, Защита от Disk Exhaustion DoS и Slowloris, 🌐 Интеграция Nginx / Angie / Caddy с PyFerro и Granian

### Community 69 - "asyncio"
Cohesion: 0.20
Nodes (3): flush_indexnow_queue(), _post_indexnow_sync(), _send_indexnow_background()

### Community 70 - "Base"
Cohesion: 0.16
Nodes (9): test_oauth_admin_api(), test_oauth_get_auth_url_providers(), test_oauth_login_seamless_linking_by_email(), test_oauth_login_telegram_flow(), test_oauth_login_telegram_invalid_hash(), test_oauth_login_vk_flow(), test_public_config_and_branding(), test_registration_direct_flow() (+1 more)

### Community 71 - "core/__init__.py"
Cohesion: 0.15
Nodes (3): apply_tabular_result(), is_tabular(), pack_tabular()

### Community 72 - "3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile)"
Cohesion: 0.25
Nodes (7): 1. Регистрация RPC-методов на бэкенде, 2. Системные роли безопасности, 3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile), RPC-маршрутизация и авторизация, 🌐 Подключение по WebSocket (`/ws`), 🔑 Хранение токена и работа с Cookie, ⚠️ Частые архитектурные ошибки и их решение

### Community 75 - "🏛️ 7 Ключевых Правил Архитектуры GUI"
Cohesion: 0.25
Nodes (8): 1. Zero Hardcoded Colors (Только токены системы), 2. Theme Invariant (Запрет утилиты `dark:`), 3. Фотометрическая эргономика (Защита зрения), 4. Закон эшелонирования слоев (Elevation Law), 5. Эргономика Fitts & A11y (Доступность и сенсорика), 6. Zero Layout Shift via Floating Toasts (Уведомления без смещения контента), 7. Защита от потери несохраненных данных (Unsaved Changes Guard), 🏛️ 7 Ключевых Правил Архитектуры GUI

### Community 79 - "⚡ Табличная пагинация в PyFerro 2.0 (`paginate_tabular` + JS Paginator)"
Cohesion: 0.14
Nodes (15): 4. Паттерны фронтенда (`rpc.call`), 7. Связанная документация (`v2.3`), Обычный вызов, Опции кеширования и оффлайн-очереди, Пагинация (`createPaginator`), Потоковый вызов (всегда возвращает `Promise`, отмена через `AbortController`), 🚀 1. Быстрый старт: Бэкенд за 1 строчку, 🎨 3. Быстрый старт: Фронтенд (JS / Svelte) (+7 more)

### Community 80 - "🧰 2. Возможности бэкенда (`paginate_tabular`)"
Cohesion: 0.40
Nodes (5): 1. Два режима пагинации «под капотом»:, 2. Авто-трансляция фильтров и поиска в SQL:, 🧰 2. Возможности бэкенда (`paginate_tabular`), 3. Оптимизация Zero-Hydration:, Сигнатура функции:

### Community 81 - "TokenManager"
Cohesion: 0.06
Nodes (21): 1.1. Очистка памяти и защита `secret_key` в `TokenManager`, 1.2. Надёжность WebSocket и чистка `frontend/src/rpc.js`, 2.1. Протокольное завершение стрима (`yield`), 2.3. Убрать `_dry` с горячего пути RPC, 3.1. Многоворкерный режим Granian, План улучшений и устранения технического долга PyFerro, Этап 1. Безопасные исправления (`v2.3.x`, без смены протокола и схемы БД), Этап 2. Протокол и миграции (`v2.4.0`) (+13 more)

### Community 83 - "ModelSpec"
Cohesion: 0.22
Nodes (3): compile_model_spec(), FieldSpec, _map_sa_type()

### Community 84 - "Глава 5: Автоматическое кеширование, Offline-First и Медиа-кеш (IndexedDB)"
Cohesion: 0.14
Nodes (11): 1.1. Бэкенд (Python) — Чистая бизнес-логика, 1.2. Фронтенд (Svelte / JS) — Стандартные вызовы `rpc`, 1. Как это выглядит для прикладного разработчика, 2.1. Глобальные настройки (`pf_cache_config`), 2.2. Правила для методов по Плашкам (`pf_cache_rules`), 2. Управление кешированием в Админке (`CacheView.svelte`), 4.1. Схема базы `IndexedDB` (`pyferro2_storage`, version `1`), 4.2. Алгоритм работы `rpc.call(method, params, options)` (+3 more)

### Community 88 - ".rpc_method"
Cohesion: 0.24
Nodes (4): _compile_method_spec(), _normalize_type_hint(), _resolve_method_name(), _decorator()

### Community 89 - "db"
Cohesion: 0.25
Nodes (5): 1. Главные инварианты `v2.3.2`, 1. Ключевые принципы архитектуры, db(), Article, Crud

### Community 99 - "jinja_engine.py"
Cohesion: 0.20
Nodes (4): get_jinja_env(), validate_jinja_template(), validate_template(), TestRendererAndTemplateValidation

## Knowledge Gaps
- **1 isolated node(s):** `pyferro`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 939 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **30 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SessionData` connect `SessionData` to `ForbiddenError`, `app.py`, `asyncio`, `server/__init__.py`, `.transfer`, `CrudEngine`, `PyFerroApp`, `UnauthorizedError`, `register_oauth_rpc`, `register_auth_rpc`, `.session`, `register_help_rpc`, `FileStorage`, `🏛️ PyFerro Project Rules & Architecture Guidelines`, `auth/models.py`, `.transfer`, `oauth/rpc.py`, `RpcRouter`, `Base`, `core/__init__.py`, `TokenManager`, `SessionData`, `.rpc_method`, `unpackTabular`, `.test_class_nesting_creates_plaque_method`?**
  _High betweenness centrality (0.295) - this node is a cross-community bridge._
- **Are the 41 inferred relationships involving `SessionData` (e.g. with `6. Антипаттерны (чего НЕ делать)` and `📜 Инварианты архитектуры (для любой версии)`) actually correct?**
  _`SessionData` has 41 INFERRED edges - model-reasoned connections that need verification._
- **What connects `pyferro` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `App.svelte` be split into smaller, more focused modules?**
  _Cohesion score 0.06456456456456457 - nodes in this community are weakly interconnected._
- **Why does `6. Антипаттерны (чего НЕ делать)` connect `unpackTabular` to `Создание приложения на PyFerro `v2.3.2` (пособие для агента)`, `SessionData`, `ForbiddenError`?**
  _High betweenness centrality (0.235) - this node is a cross-community bridge._
- **Are the 32 inferred relationships involving `PyFerroApp` (e.g. with `3.1. Многоворкерный режим Granian` and `Встроенные маршруты `PyFerroApp``) actually correct?**
  _`PyFerroApp` has 32 INFERRED edges - model-reasoned connections that need verification._
- **Should `Database` be split into smaller, more focused modules?**
  _Cohesion score 0.09485815602836879 - nodes in this community are weakly interconnected._