# Graph Report - pyferro2  (2026-12-03)

## Corpus Check
- 125 files · ~92,294 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: (none) 2, .css 1, .ini 1)

## Summary
- 1997 nodes · 4621 edges · 106 communities (68 shown, 38 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 593 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `512337e7`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- App.svelte
- Database
- sqlalchemy
- contract.py
- PermissionsView.svelte
- CacheView.svelte
- RpcError
- TestRegistrationAndCompilation
- app.py
- cache/manager.py
- asyncio
- SeoView.svelte
- package.json
- test_server_and_files.py
- test_pagination.py
- .transfer
- PyFerro 2.0 — Руководство разработчика и Архитектура
- seo/router.py
- UsersView.svelte
- ModelQueryWrapper
- index.js
- .call
- PaginationDemo.svelte
- pagination.py
- CacheManager
- OAuthView.svelte
- CrudEngine
- release.py
- PyFerroApp
- 🚀 PyFerro Showcase & Demo (pyferro-demo)
- HelpView.svelte
- HtmlBuilder
- UnauthorizedError
- .test_multireturn_yield_over_websocket
- register_oauth_rpc
- register_auth_rpc
- .test_site_tree_guest_permissions_and_bot_rendering
- ._patch_fake_granian
- sitemap.py
- Создание приложения на PyFerro `v2.3.2` (пособие для агента)
- .session
- register_help_rpc
- FileStorage
- rpc.js
- 🏛️ PyFerro Project Rules & Architecture Guidelines
- pyferro
- Session
- theme.svelte.js
- app
- MockRSGIWebsocketProtocol
- 📋 Таблица Токенов (Source of Truth: `frontend/src/app.css`)
- server/__init__.py
- mailer.py
- MockRSGIHTTPProtocol
- CRUD Engine и спецификации моделей
- runner.py
- auth/models.py
- migration_v2_0_0.py
- TTLCache
- Руководство для разработчиков: Быстрый старт
- .transfer
- Миграция приложения PyFerro: `v2.3.1` → `v2.3.2` (пособие для агента)
- RpcRouter
- register_crud_rpc
- User
- .notify
- seo/__init__.py
- seo/__init__.py
- Base
- core/__init__.py
- 3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile)
- ._bind_model_rpc
- EmailVerificationStore
- 🏛️ 7 Ключевых Правил Архитектуры GUI
- .startup
- loadData
- ⚡ Табличная пагинация в PyFerro 2.0 (`paginate_tabular` + JS Paginator)
- paginate_tabular
- TokenManager
- .handle_cli
- ModelSpec
- Глава 5: Автоматическое кеширование, Offline-First и Медиа-кеш (IndexedDB)
- TestParamsValidationAndRawWireProtocol
- SessionData
- .rpc_method
- db
- 4. Паттерны фронтенда (`rpc.call`)
- .test_session_notify_and_lazy_db_injection
- 5. Контракт RPC и статическая проверка (новое в `v2.3.2`)
- .is_guest
- .test_admin_settings_and_manifest
- TestConstants
- jinja_engine.py
- extract_token_from_scope
- .test_class_nesting_creates_plaque_method
- test_full_application_lifecycle
- isMethodAllowed
- .test_migration_upgrade_and_downgrade
- isCollapsed

## God Nodes (most connected - your core abstractions)
1. `SessionData` - 98 edges
2. `PyFerroApp` - 74 edges
3. `RpcRouter` - 66 edges
4. `Session` - 63 edges
5. `Database` - 62 edges
6. `CrudEngine` - 61 edges
7. `ForbiddenError` - 38 edges
8. `TokenManager` - 37 edges
9. `register_oauth_rpc()` - 36 edges
10. `Base` - 34 edges

## Surprising Connections (you probably didn't know these)
- `📦 5. Сетевой формат `$tabular`` --references--> `unpackTabular()`  [INFERRED]
  docs/v2_3/pagination.md → frontend/src/rpc.js
- `Пагинация (`createPaginator`)` --references--> `createPaginator()`  [INFERRED]
  docs/v2_3/create_app_v2_3_2.md → frontend/src/rpc.js
- `📜 Инварианты архитектуры (для любой версии)` --references--> `SessionData`  [INFERRED]
  GEMINI.md → src/pyferro2/core/session_data.py
- `Определение модели` --references--> `RowSecureModel`  [INFERRED]
  docs/help/02_crud_engine.md → src/pyferro2/db/base.py
- `5. Чеклист верификации после миграции` --references--> `verify_rpc_calls()`  [INFERRED]
  docs/v2_3/migrate_app_v2_3_1_to_v2_3_2.md → src/pyferro2/rpc/contract.py

## Import Cycles
- None detected.

## Communities (106 total, 38 thin omitted)

### Community 0 - "App.svelte"
Cohesion: 0.06
Nodes (50): activeTab, authMode, confirmSidebarTabSwitch(), createModelRow(), deleteModelRow(), doSwitchTab(), errorMsg, finishOAuthLogin() (+42 more)

### Community 1 - "Database"
Cohesion: 0.10
Nodes (22): Database, build_template_context(), is_model_allowed_for_seo(), _generator(), render_jinja_template(), resolve_foreign_target_spec(), serialize_safe_record(), preview_node() (+14 more)

### Community 2 - "sqlalchemy"
Cohesion: 0.05
Nodes (11): RowSecureModel, _utc_now(), StoredFile, FileMaxSizeExceededError, sanitize_filename(), SampleArticle, ContractBook, Category (+3 more)

### Community 3 - "contract.py"
Cohesion: 0.07
Nodes (16): export_rpc_typescript(), _extract_call_args(), _extract_static_string(), _find_top_level_colon(), _format_ts_prop_name(), _iter_frontend_files(), _parse_object_literal_keys(), _prepare_js_buffers() (+8 more)

### Community 4 - "PermissionsView.svelte"
Cohesion: 0.04
Nodes (33): ACTION_LABELS, allMethods, allowedMethodsCount, collapsedMap, currentVerifyMethod, currentVerifyRole, editableRoles, groupedMethodCards (+25 more)

### Community 5 - "CacheView.svelte"
Cohesion: 0.08
Nodes (18): buildSnapshot(), collapsedMap, config, filterMode, groupedCards, hasUnsavedChanges, isLoading, isPurging (+10 more)

### Community 6 - "RpcError"
Cohesion: 0.13
Nodes (9): register_file_rpc(), commit(), delete(), get_download_token(), rollback(), ForbiddenError, InvalidParamsError, RpcError (+1 more)

### Community 8 - "app.py"
Cohesion: 0.11
Nodes (4): admRole, JsonRpcErrorCode, WsCloseCode, MethodNotFoundError

### Community 9 - "cache/manager.py"
Cohesion: 0.07
Nodes (19): 2.3. Системные RPC-методы управления (`cache.*`), compute_etag(), load_cache_from_db(), purge_all_cache(), record_read_table(), save_cache_to_db(), start_table_tracking(), stop_table_tracking() (+11 more)

### Community 11 - "SeoView.svelte"
Cohesion: 0.06
Nodes (41): activeField, addChildNode(), allowedModels, availableModels, botRoutes, currentNode, currentParents, currentSelection (+33 more)

### Community 12 - "package.json"
Cohesion: 0.11
Nodes (22): dependencies, @lucide/svelte@^1.61.0, tailwindcss@^4.3.3, @tailwindcss/vite@^4.3.3, devDependencies, svelte@^5.0.0, @sveltejs/vite-plugin-svelte@^5.0.3, vite@^6.0.0 (+14 more)

### Community 13 - "test_server_and_files.py"
Cohesion: 0.17
Nodes (4): make_ws_close(), make_ws_message(), MockRSGIWebsocketProtocol, TestMultiReturnAndGracefulDisconnect

### Community 14 - "test_pagination.py"
Cohesion: 0.19
Nodes (11): unpack_tabular(), BookGenre, db_session(), DemoBook, test_count_false_mode(), test_cursor_pagination(), test_custom_select_and_column_projection(), test_offset_pagination_first_page() (+3 more)

### Community 16 - "PyFerro 2.0 — Руководство разработчика и Архитектура"
Cohesion: 0.29
Nodes (7): 2. Быстрый старт (приложение в 30 строк), 3. Виды RPC-методов и Smart DI, 4. Файловая подсистема (2PC) и проксирование (Nginx / Angie / Caddy), 6. Табличная пагинация и сжатие трафика ($tabular), 7. Документация актуальной версии (`v2.3.2`), PyFerro 2.0 — Руководство разработчика и Архитектура, Мультиретурн (`async def ... yield`) и уведомления (`session.notify`)

### Community 17 - "seo/router.py"
Cohesion: 0.09
Nodes (12): extract_cookies(), extract_header(), extract_query_params(), is_bot(), get_cached(), set_cached(), bot_page(), decorator() (+4 more)

### Community 18 - "UsersView.svelte"
Cohesion: 0.07
Nodes (25): activeAdminCount, activeCustomUserCount, adminRoles, assignableRoles, customUserRoles, errorMsg, handleCreateUser(), handleSaveRoles() (+17 more)

### Community 19 - "ModelQueryWrapper"
Cohesion: 0.08
Nodes (8): is_sensitive_field(), ModelQueryWrapper, RecordWrapper, render_markdown_filter(), _flush_para(), _flush_table(), _format_inline(), TestMarkdownFilterAndQueryRouting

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
Cohesion: 0.16
Nodes (5): _bind_user_params(), check_rpc_access(), encode_error(), RpcMethodSpec, _run_stream()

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

### Community 23 - "pagination.py"
Cohesion: 0.17
Nodes (6): decode_cursor(), encode_cursor(), _extract_item_value(), _format_tabular_rows(), _serialize_val(), test_cursor_encode_decode()

### Community 24 - "CacheManager"
Cohesion: 0.09
Nodes (3): CacheManager, make_canonical_params(), ServerCacheEntry

### Community 25 - "OAuthView.svelte"
Cohesion: 0.06
Nodes (27): accounts, accountToDelete, allowRegistration, appLogoSvg, appTitle, executeDelete(), filterProvider, isDeleting (+19 more)

### Community 26 - "CrudEngine"
Cohesion: 0.17
Nodes (4): CrudEngine, _delete(), _read(), _serialize_instance()

### Community 27 - "release.py"
Cohesion: 0.06
Nodes (21): build_help_bundle(), _file_to_slug_and_order(), HelpDocParser, _highlight_code(), main(), parse_markdown_doc(), _parse_widget_props(), _slugify() (+13 more)

### Community 28 - "PyFerroApp"
Cohesion: 0.11
Nodes (5): _granian_target_loader(), _iter_rsgi_chunks(), PyFerroApp, _resolve_main_target(), _set_scope_session_data()

### Community 29 - "🚀 PyFerro Showcase & Demo (pyferro-demo)"
Cohesion: 0.29
Nodes (6): 🚀 PyFerro Showcase & Demo (pyferro-demo), 🛡️ Безопасность и архитектурная изоляция, ⚡ Быстрый старт, 💡 Использование как шаблона, Установка и запуск в 1 команду:, 📂 Что входит в пример: SEO-Форум

### Community 30 - "HelpView.svelte"
Cohesion: 0.13
Nodes (17): activeArticle, articleLoading, articles, createSnippet(), { currentSlug = '', onNavigate = null }, errorMsg, escapeHtml(), escapeRegex() (+9 more)

### Community 32 - "UnauthorizedError"
Cohesion: 0.12
Nodes (10): async_http_json(), _sync_http_request(), BaseProvider, ExternalUserProfile, GoogleProvider, TelegramProvider, VkProvider, YandexProvider (+2 more)

### Community 34 - "register_oauth_rpc"
Cohesion: 0.18
Nodes (11): get_auth_config(), get_or_create_config(), seed_auth_configs(), register_oauth_rpc(), admin_delete(), admin_get_all_configs(), admin_update_config(), get_auth_url() (+3 more)

### Community 35 - "register_auth_rpc"
Cohesion: 0.18
Nodes (6): login(), register_auth_rpc(), login(), logout(), me(), serialize_session_data()

### Community 36 - ".test_site_tree_guest_permissions_and_bot_rendering"
Cohesion: 0.09
Nodes (11): SeoConfigRecord, clear_seo_cache(), apply_preset(), save_tree(), _validate_tree_security(), load_seo_from_db(), save_seo_to_db(), set_cached_site_tree() (+3 more)

### Community 38 - "sitemap.py"
Cohesion: 0.19
Nodes (7): build_sitemap_xml(), collect_all_sitemap_urls(), _format_lastmod(), handle_sitemap_http(), _render_sitemapindex_xml(), _render_urlset_xml(), _send_xml()

### Community 39 - "Создание приложения на PyFerro `v2.3.2` (пособие для агента)"
Cohesion: 0.20
Nodes (10): 1. Главные инварианты `v2.3.2`, 2. Минимальный каркас приложения, 3. Паттерны бэкенда, 3 режимы `@rpc_method`, `main.py`, Встроенные маршруты `PyFerroApp`, Встроенные подсистемы (точки входа), Потоковый мультиретурн (`async def ... yield`) (+2 more)

### Community 40 - ".session"
Cohesion: 0.14
Nodes (7): ensure_admin_user(), load_guest_session_data(), seed_system_roles(), _run(), TestDatabaseAndModels, cache_app(), add_crop()

### Community 41 - "register_help_rpc"
Cohesion: 0.15
Nodes (7): register_help_rpc(), get_article(), get_search_index(), get_tree(), search_index(), tree(), _resolve_bundle_path()

### Community 42 - "FileStorage"
Cohesion: 0.08
Nodes (10): 1. Загрузка файлов (Upload): Потоковый Fail-Fast (RSGI), 2. Скачивание файлов (Download): `X-Accel-Redirect` и защита от XSS, 4. Полная боевая конфигурация Nginx / Angie, 5. Конфигурация Caddy v2 (`Caddyfile`), 🏛️ Архитектурный паттерн: «Золотая середина», Двухфазная загрузка (2PC) в PyFerro:, Защита от Disk Exhaustion DoS и Slowloris, 🌐 Интеграция Nginx / Angie / Caddy с PyFerro и Granian (+2 more)

### Community 43 - "rpc.js"
Cohesion: 0.09
Nodes (8): 6. Антипаттерны (чего НЕ делать), canonicalParamsString(), extractMediaUrls(), generateUuid(), _makeAbortError(), PyFerroIndexedDB, RpcClient, unpackTabular()

### Community 46 - "Session"
Cohesion: 0.12
Nodes (3): Session, TestSession, TestHelpRpcIntegration

### Community 47 - "theme.svelte.js"
Cohesion: 0.33
Nodes (5): currentTheme, initTheme(), isDark(), setTheme(), toggleTheme()

### Community 50 - "📋 Таблица Токенов (Source of Truth: `frontend/src/app.css`)"
Cohesion: 0.20
Nodes (10): 1. Поверхности и фоны, 2. Границы и разделители, 3. Типографика, 4. Статусы и Акценты, 🎨 PyFerro GUI & Design System Guidelines, Карточка контента (Content Card), Кнопка действия (Action Button), 🛠️ Примеры (Do's and Don'ts) (+2 more)

### Community 51 - "server/__init__.py"
Cohesion: 0.11
Nodes (5): call_rsgi_http(), MockRSGIScope, app(), TestCoreFileSubsystem, TestHttpAndWebSocketTransport

### Community 52 - "mailer.py"
Cohesion: 0.27
Nodes (3): send_email(), _send_smtp_sync(), admin_test_smtp()

### Community 54 - "CRUD Engine и спецификации моделей"
Cohesion: 0.40
Nodes (4): CRUD Engine и спецификации моделей, Автоматическая валидация, Интерактивный пример, Определение модели

### Community 55 - "runner.py"
Cohesion: 0.06
Nodes (27): downgrade(), upgrade(), downgrade(), upgrade(), downgrade(), upgrade(), downgrade(), upgrade() (+19 more)

### Community 56 - "auth/models.py"
Cohesion: 0.09
Nodes (7): _prevent_system_role_deletion(), _prevent_system_role_modification(), Role, RolePermission, hash_password(), verify_password(), TestPasswords

### Community 59 - "Руководство для разработчиков: Быстрый старт"
Cohesion: 0.25
Nodes (7): Архитектура системы, Быстрый старт полноценного приложения, Интерактивный компонент: Пагинация, Полезные ссылки, Простейшее приложение, Руководство для разработчиков: Быстрый старт, Установка

### Community 62 - "Миграция приложения PyFerro: `v2.3.1` → `v2.3.2` (пособие для агента)"
Cohesion: 0.20
Nodes (10): 1. Паспорт релиза, 2.1. Удалён `rpc.stream(...)`, 2.2. Удалён прямой вызов `rpc(...)` (Proxy-обёртка), 2.3. `createPaginator(...)` принимает фетчер вместо строки метода, 2.4. Если в приложении используется своя копия/обёртка `rpc.js`, 2. Breaking Changes (поиск и замена на фронтенде), 3. Миграция базы данных, 4. Новые возможности для внедрения в проект (+2 more)

### Community 65 - "User"
Cohesion: 0.18
Nodes (6): User, find_available_username(), link_or_create_oauth_user(), sanitize_username(), register(), verify_email_code()

### Community 68 - "seo/__init__.py"
Cohesion: 0.23
Nodes (4): SeoPageData, _format_datetime(), render_404_html(), render_seo_page()

### Community 69 - "seo/__init__.py"
Cohesion: 0.11
Nodes (12): enqueue_indexnow_urls(), flush_indexnow_queue(), notify_indexnow(), _post_indexnow_sync(), _send_indexnow_background(), configure_seo(), get_seo_config(), SeoConfig (+4 more)

### Community 70 - "Base"
Cohesion: 0.10
Nodes (15): Модели (`Base` vs `RowSecureModel`) и `paginate_tabular`, Base, AuthConfig, OAuthAccount, _utc_now(), test_oauth_admin_api(), test_oauth_get_auth_url_providers(), test_oauth_login_seamless_linking_by_email() (+7 more)

### Community 71 - "core/__init__.py"
Cohesion: 0.33
Nodes (3): apply_tabular_result(), is_tabular(), pack_tabular()

### Community 72 - "3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile)"
Cohesion: 0.25
Nodes (7): 1. Регистрация RPC-методов на бэкенде, 2. Системные роли безопасности, 3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile), RPC-маршрутизация и авторизация, 🌐 Подключение по WebSocket (`/ws`), 🔑 Хранение токена и работа с Cookie, ⚠️ Частые архитектурные ошибки и их решение

### Community 75 - "🏛️ 7 Ключевых Правил Архитектуры GUI"
Cohesion: 0.25
Nodes (8): 1. Zero Hardcoded Colors (Только токены системы), 2. Theme Invariant (Запрет утилиты `dark:`), 3. Фотометрическая эргономика (Защита зрения), 4. Закон эшелонирования слоев (Elevation Law), 5. Эргономика Fitts & A11y (Доступность и сенсорика), 6. Zero Layout Shift via Floating Toasts (Уведомления без смещения контента), 7. Защита от потери несохраненных данных (Unsaved Changes Guard), 🏛️ 7 Ключевых Правил Архитектуры GUI

### Community 78 - "loadData"
Cohesion: 0.29
Nodes (8): discardAndSwitchRole(), handleCreateRole(), handleDeleteRole(), handleRoleClick(), loadData(), saveAndSwitchRole(), savePermissions(), selectRole()

### Community 79 - "⚡ Табличная пагинация в PyFerro 2.0 (`paginate_tabular` + JS Paginator)"
Cohesion: 0.14
Nodes (15): 7. Связанная документация (`v2.3`), 🚀 1. Быстрый старт: Бэкенд за 1 строчку, 1. Два режима пагинации «под капотом»:, 2. Авто-трансляция фильтров и поиска в SQL:, 🧰 2. Возможности бэкенда (`paginate_tabular`), 🎨 3. Быстрый старт: Фронтенд (JS / Svelte), 3. Оптимизация Zero-Hydration:, 🛠️ 4. Методы и свойства `createPaginator` (+7 more)

### Community 80 - "paginate_tabular"
Cohesion: 0.32
Nodes (3): _find_model_class(), _is_entity_select(), paginate_tabular()

### Community 81 - "TokenManager"
Cohesion: 0.05
Nodes (27): 1.1. Очистка памяти и защита `secret_key` в `TokenManager`, 1.2. Надёжность WebSocket и чистка `frontend/src/rpc.js`, 1.3. Гигиена горячих путей и сборки wheel, 2.1. Протокольное завершение стрима (`yield`), 2.3. Убрать `_dry` с горячего пути RPC, 3.1. Многоворкерный режим Granian, План улучшений и устранения технического долга PyFerro, Этап 1. Безопасные исправления (`v2.3.x`, без смены протокола и схемы БД) (+19 more)

### Community 83 - "ModelSpec"
Cohesion: 0.19
Nodes (4): compile_model_spec(), FieldSpec, _map_sa_type(), ModelSpec

### Community 84 - "Глава 5: Автоматическое кеширование, Offline-First и Медиа-кеш (IndexedDB)"
Cohesion: 0.11
Nodes (16): 1.1. Бэкенд (Python) — Чистая бизнес-логика, 1.2. Фронтенд (Svelte / JS) — Стандартные вызовы `rpc`, 1. Как это выглядит для прикладного разработчика, 2.1. Глобальные настройки (`pf_cache_config`), 2.2. Правила для методов по Плашкам (`pf_cache_rules`), 2. Управление кешированием в Админке (`CacheView.svelte`), 3.1. Статический анализ Scope (`public` vs `user`), 3.2. Авто-трекинг таблиц SQLAlchemy (`db/engine.py`) (+8 more)

### Community 87 - "SessionData"
Cohesion: 0.10
Nodes (4): SessionData, verify_access(), TestSessionData, TestHybridTokenManager

### Community 88 - ".rpc_method"
Cohesion: 0.24
Nodes (4): _compile_method_spec(), _normalize_type_hint(), _resolve_method_name(), _decorator()

### Community 89 - "db"
Cohesion: 0.29
Nodes (4): 1. Ключевые принципы архитектуры, db(), Article, Crud

### Community 90 - "4. Паттерны фронтенда (`rpc.call`)"
Cohesion: 0.40
Nodes (5): 4. Паттерны фронтенда (`rpc.call`), Обычный вызов, Опции кеширования и оффлайн-очереди, Пагинация (`createPaginator`), Потоковый вызов (всегда возвращает `Promise`, отмена через `AbortController`)

### Community 93 - "5. Контракт RPC и статическая проверка (новое в `v2.3.2`)"
Cohesion: 0.50
Nodes (4): 5. Контракт RPC и статическая проверка (новое в `v2.3.2`), CLI-команды (работают без запуска БД и сервера), Тест контракта в `pytest`, Типизация `rpc.call` в TypeScript / Svelte

### Community 99 - "jinja_engine.py"
Cohesion: 0.15
Nodes (4): get_jinja_env(), validate_jinja_template(), validate_template(), TestRendererAndTemplateValidation

### Community 103 - "isMethodAllowed"
Cohesion: 0.67
Nodes (3): allowedCards, disallowedCards, isMethodAllowed()

## Knowledge Gaps
- **1 isolated node(s):** `pyferro`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 937 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **38 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SessionData` connect `SessionData` to `sqlalchemy`, `RpcError`, `app.py`, `asyncio`, `.transfer`, `.call`, `CrudEngine`, `PyFerroApp`, `UnauthorizedError`, `.test_multireturn_yield_over_websocket`, `register_oauth_rpc`, `register_auth_rpc`, `.session`, `register_help_rpc`, `FileStorage`, `rpc.js`, `🏛️ PyFerro Project Rules & Architecture Guidelines`, `Session`, `server/__init__.py`, `auth/models.py`, `.transfer`, `RpcRouter`, `register_crud_rpc`, `User`, `Base`, `TokenManager`, `.rpc_method`, `._handle_websocket`, `.is_guest`, `._has_admin_bypass`, `.test_class_nesting_creates_plaque_method`?**
  _High betweenness centrality (0.284) - this node is a cross-community bridge._
- **Are the 41 inferred relationships involving `SessionData` (e.g. with `6. Антипаттерны (чего НЕ делать)` and `📜 Инварианты архитектуры (для любой версии)`) actually correct?**
  _`SessionData` has 41 INFERRED edges - model-reasoned connections that need verification._
- **What connects `pyferro` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `App.svelte` be split into smaller, more focused modules?**
  _Cohesion score 0.0647307924984876 - nodes in this community are weakly interconnected._
- **Why does `6. Антипаттерны (чего НЕ делать)` connect `rpc.js` to `Создание приложения на PyFerro `v2.3.2` (пособие для агента)`, `RpcError`, `SessionData`?**
  _High betweenness centrality (0.234) - this node is a cross-community bridge._
- **Are the 31 inferred relationships involving `PyFerroApp` (e.g. with `3.1. Многоворкерный режим Granian` and `Встроенные маршруты `PyFerroApp``) actually correct?**
  _`PyFerroApp` has 31 INFERRED edges - model-reasoned connections that need verification._
- **Should `Database` be split into smaller, more focused modules?**
  _Cohesion score 0.09724238026124818 - nodes in this community are weakly interconnected._