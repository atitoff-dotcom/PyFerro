# Graph Report - pyferro2  (2026-12-24)

## Corpus Check
- 149 files · ~126,995 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: (none) 2, .css 1, .ini 1)

## Summary
- 2675 nodes · 6749 edges · 146 communities (99 shown, 47 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 1083 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `2e276e08`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- App.svelte
- Database
- sqlalchemy
- contract.py
- PermissionsView.svelte
- CacheView.svelte
- register_file_rpc
- TestRegistrationAndCompilation
- app.py
- cache/__init__.py
- asyncio
- SeoView.svelte
- package.json
- MockRSGIWebsocketProtocol
- _extract_from_clause_tables
- .transfer
- cache/manager.py
- sitemap.py
- UsersView.svelte
- ModelQueryWrapper
- index.js
- RpcRouter
- PaginationDemo.svelte
- paginate_tabular
- CacheManager
- OAuthView.svelte
- CrudEngine
- release.py
- PyFerroApp
- 🚀 PyFerro Showcase & Demo (pyferro-demo)
- HelpView.svelte
- RpcClient
- UnauthorizedError
- render_markdown_filter
- register_oauth_rpc
- register_auth_rpc
- .test_site_tree_guest_permissions_and_bot_rendering
- ._patch_fake_granian
- cache/models.py
- Создание приложения на PyFerro `v2.3.2` (пособие для агента)
- ensure_admin_user
- register_help_rpc
- FileStorage
- PyFerroPlugin
- _make_app
- pyferro
- SessionData
- PostgresClusterPlugin
- Any
- MockRSGIWebsocketProtocol
- 📋 Таблица Токенов (Source of Truth: `frontend/src/app.css`)
- server/__init__.py
- hash_password
- MockRSGIHTTPProtocol
- crud/engine.py
- runner.py
- User
- tokens.py
- TTLCache
- Руководство для разработчиков: Быстрый старт
- .transfer
- oauth/rpc.py
- Миграция приложения PyFerro: `v2.3.1` → `v2.3.2` (пособие для агента)
- router
- site_tree.py
- RpcMethodSpec
- .notify
- AuditLogPlugin
- 🌐 Интеграция Nginx / Angie / Caddy с PyFerro и Granian
- seo/__init__.py
- Base
- tabular.py
- 3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile)
- postgres_cluster.py
- EmailVerificationStore
- 🏛️ 7 Ключевых Правил Архитектуры GUI
- rpc/router.py
- Session
- ⚡ Табличная пагинация в PyFerro 2.0 (`paginate_tabular` + JS Paginator)
- 🧰 2. Возможности бэкенда (`paginate_tabular`)
- TokenManager
- CacheConfig
- ClusterBus
- Глава 5: Автоматическое кеширование, Offline-First и Медиа-кеш (IndexedDB)
- PluginsView.svelte
- SessionData
- _compile_method_spec
- Article
- RecordingBus
- .test_session_notify_and_lazy_db_injection
- PersistentIdempotencyPlugin
- .text
- LoginRateLimitPlugin
- Database
- TestConstants
- UploadTransaction
- RefreshTokenPlugin
- jinja_engine.py
- MockRSGIScope
- .test_class_nesting_creates_plaque_method
- IdempotencyStore
- .handle_cli
- 4. Plugin API и шина событий (`pyferro2.core`)
- NotFoundError
- pagination.py
- 2.1. `PyFerroPlugin`, `SettingField` и двухфазный жизненный цикл (`app.use(...)`)
- .is_admin
- .delete_record
- UploadTransactionStore
- asyncio
- ._bind_model_rpc
- ForbiddenError
- PyFerro 2.5.0 — Полный справочник архитектуры и API
- 3.4. RBAC, CRUD, файлы и OAuth
- .test_bus_publish_self_dedup_peer_delivery_and_reconnect_flush
- _format_tabular_rows
- .startup
- 4. Пять официальных плагинов
- test_migration_runner.py
- План улучшений и устранения технического долга PyFerro
- RpcError
- InMemoryUploadTransactionStore
- .test_audit_records_mutations_denials_and_table_view
- migration_v2_2_0.py
- downgrade
- CRUD Engine и спецификации моделей
- start_table_tracking
- get_settings
- downgrade
- .test_rotation_grace_window_and_reuse_detection
- _validate_tree_security
- .test_persistence_across_restart_conflict_mismatch_and_purge
- .test_lockout_reset_and_trusted_proxy_xff
- FileMaxSizeExceededError
- .test_precompiled_validate_types
- Category
- db_session
- BookGenre

## God Nodes (most connected - your core abstractions)
1. `PyFerroApp` - 168 edges
2. `SessionData` - 115 edges
3. `Database` - 95 edges
4. `RpcRouter` - 81 edges
5. `Session` - 79 edges
6. `ForbiddenError` - 73 edges
7. `CrudEngine` - 62 edges
8. `InvalidParamsError` - 56 edges
9. `TokenManager` - 54 edges
10. `Base` - 46 edges

## Surprising Connections (you probably didn't know these)
- `Определение модели` --references--> `RowSecureModel`  [INFERRED]
  docs/help/02_crud_engine.md → src/pyferro2/db/base.py
- `Защита от Disk Exhaustion DoS и Slowloris` --references--> `FileStorage`  [INFERRED]
  docs/v2_3/nginx.md → src/pyferro2/files/storage.py
- `📦 5. Сетевой формат `$tabular`` --references--> `unpackTabular()`  [INFERRED]
  docs/v2_3/pagination.md → src/pyferro2/frontend/rpc.js
- `Этап 4. Миграция БД `v2.5.0` и поддержка миграций плагинов` --references--> `status()`  [INFERRED]
  docs/v2_5/audit_and_plan.md → src/pyferro2/oauth/rpc.py
- `3.4. `LoginRateLimitPlugin`` --references--> `LoginRateLimitPlugin`  [INFERRED]
  docs/v2_5/audit_and_plan.md → src/pyferro2/plugins/rate_limit.py

## Import Cycles
- None detected.

## Communities (146 total, 47 thin omitted)

### Community 0 - "App.svelte"
Cohesion: 0.05
Nodes (52): 6.3. Автоадаптация встроенного `rpc.js` (`src/pyferro2/frontend/rpc.js` / `/pyferro/rpc.js`), activeTab, authMode, confirmSidebarTabSwitch(), createModelRow(), deleteModelRow(), doSwitchTab(), errorMsg (+44 more)

### Community 1 - "Database"
Cohesion: 0.07
Nodes (20): is_model_allowed_for_seo(), render_jinja_template(), resolve_foreign_target_spec(), SeoPageData, HtmlBuilder, register_seo_rpc(), get_tree(), preview_node() (+12 more)

### Community 2 - "sqlalchemy"
Cohesion: 0.09
Nodes (3): load_plugin_configs_from_db(), StoredFile, sanitize_filename()

### Community 3 - "contract.py"
Cohesion: 0.07
Nodes (16): export_rpc_typescript(), _extract_call_args(), _extract_static_string(), _find_top_level_colon(), _format_ts_prop_name(), _iter_frontend_files(), _parse_object_literal_keys(), _prepare_js_buffers() (+8 more)

### Community 4 - "PermissionsView.svelte"
Cohesion: 0.04
Nodes (46): ACTION_LABELS, allMethods, allowedCards, allowedMethodsCount, collapsedMap, currentVerifyMethod, currentVerifyRole, disallowedCards (+38 more)

### Community 5 - "CacheView.svelte"
Cohesion: 0.08
Nodes (19): buildSnapshot(), collapsedMap, config, filterMode, groupedCards, hasUnsavedChanges, isLoading, isPurging (+11 more)

### Community 6 - "register_file_rpc"
Cohesion: 0.25
Nodes (6): 3.2. Авто-трекинг таблиц SQLAlchemy (`db/engine.py`), Поведение пресета `strict_security`, register_file_rpc(), commit(), init_upload(), rollback()

### Community 8 - "app.py"
Cohesion: 0.11
Nodes (5): admRole, JsonRpcErrorCode, WsCloseCode, _is_privileged_role(), _run_verify_access()

### Community 9 - "cache/__init__.py"
Cohesion: 0.15
Nodes (9): load_cache_from_db(), purge_all_cache(), record_read_table(), save_cache_to_db(), CacheConfigRecord, CacheRuleRecord, OAuthAccount, test_orm_roundtrip_on_migrated_db_without_create_all() (+1 more)

### Community 10 - "asyncio"
Cohesion: 0.11
Nodes (3): TestCheckAccess, TestParamsValidationAndRawWireProtocol, TestThreeStepAccessControl

### Community 11 - "SeoView.svelte"
Cohesion: 0.06
Nodes (41): activeField, addChildNode(), allowedModels, availableModels, botRoutes, currentNode, currentParents, currentSelection (+33 more)

### Community 12 - "package.json"
Cohesion: 0.11
Nodes (22): dependencies, @lucide/svelte@^1.61.0, tailwindcss@^4.3.3, @tailwindcss/vite@^4.3.3, devDependencies, svelte@^5.0.0, @sveltejs/vite-plugin-svelte@^5.0.3, vite@^6.0.0 (+14 more)

### Community 13 - "MockRSGIWebsocketProtocol"
Cohesion: 0.14
Nodes (5): make_ws_close(), make_ws_message(), MockRSGIWebsocketProtocol, before(), TestMultiReturnAndGracefulDisconnect

### Community 14 - "_extract_from_clause_tables"
Cohesion: 0.26
Nodes (7): 1.3. Гигиена горячих путей и сборки wheel, _extract_from_clause_tables(), _extract_statement_tables(), _on_session_after_commit(), _on_session_after_flush(), _on_session_after_rollback(), _on_session_orm_execute()

### Community 16 - "cache/manager.py"
Cohesion: 0.14
Nodes (7): compute_etag(), check_bus_payload_size(), compute_params_hash(), _json_default(), json_dumps(), json_dumps_str(), set_cache_hooks()

### Community 17 - "sitemap.py"
Cohesion: 0.11
Nodes (12): extract_cookies(), extract_header(), extract_query_params(), handle_bot_http(), build_sitemap_xml(), collect_all_sitemap_urls(), _format_lastmod(), handle_sitemap_http() (+4 more)

### Community 18 - "UsersView.svelte"
Cohesion: 0.07
Nodes (25): activeAdminCount, activeCustomUserCount, adminRoles, assignableRoles, customUserRoles, errorMsg, handleCreateUser(), handleSaveRoles() (+17 more)

### Community 19 - "ModelQueryWrapper"
Cohesion: 0.10
Nodes (6): build_template_context(), is_sensitive_field(), ModelQueryWrapper, _generator(), RecordWrapper, serialize_safe_record()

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

### Community 21 - "RpcRouter"
Cohesion: 0.11
Nodes (4): ConflictError, encode_error(), RpcRouter, _run_stream()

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
Cohesion: 0.29
Nodes (9): unpack_tabular(), paginate_tabular(), test_count_false_mode(), test_cursor_pagination(), test_custom_select_and_column_projection(), test_offset_pagination_first_page(), test_offset_pagination_last_page(), test_offset_pagination_second_page() (+1 more)

### Community 25 - "OAuthView.svelte"
Cohesion: 0.05
Nodes (31): accounts, accountToDelete, allowRegistration, appLogoSvg, appTitle, executeDelete(), filterProvider, isDeleting (+23 more)

### Community 26 - "CrudEngine"
Cohesion: 0.16
Nodes (4): CrudEngine, _read(), _serialize_instance(), ModelSpec

### Community 27 - "release.py"
Cohesion: 0.06
Nodes (21): build_help_bundle(), _file_to_slug_and_order(), HelpDocParser, _highlight_code(), main(), parse_markdown_doc(), _parse_widget_props(), _slugify() (+13 more)

### Community 28 - "PyFerroApp"
Cohesion: 0.06
Nodes (12): 1.2. HTTP/WS транспорт: `Set-Cookie` whitelist, `Origin`, security headers и лимиты, 1.5. `Decimal` и предкомпилированный `validate_types` в ядре, Этап 1. Исправления багов и усиление ядра (100% обратная совместимость), _get_scope_client_ip(), _get_scope_header(), _granian_target_loader(), _iter_rsgi_chunks(), PyFerroApp (+4 more)

### Community 29 - "🚀 PyFerro Showcase & Demo (pyferro-demo)"
Cohesion: 0.29
Nodes (6): 🚀 PyFerro Showcase & Demo (pyferro-demo), 🛡️ Безопасность и архитектурная изоляция, ⚡ Быстрый старт, 💡 Использование как шаблона, Установка и запуск в 1 команду:, 📂 Что входит в пример: SEO-Форум

### Community 30 - "HelpView.svelte"
Cohesion: 0.13
Nodes (17): activeArticle, articleLoading, articles, createSnippet(), { currentSlug = '', onNavigate = null }, errorMsg, escapeHtml(), escapeRegex() (+9 more)

### Community 31 - "RpcClient"
Cohesion: 0.09
Nodes (12): 6.1. Подключение клиентского SDK (`GET /pyferro/rpc.js`), canonicalParamsString(), extractMediaUrls(), generateUuid(), getStoredToken(), idbStorage, _makeAbortError(), PyFerroIndexedDB (+4 more)

### Community 32 - "UnauthorizedError"
Cohesion: 0.12
Nodes (10): async_http_json(), _sync_http_request(), BaseProvider, ExternalUserProfile, GoogleProvider, TelegramProvider, VkProvider, YandexProvider (+2 more)

### Community 33 - "render_markdown_filter"
Cohesion: 0.18
Nodes (5): render_markdown_filter(), _flush_para(), _flush_table(), _format_inline(), TestMarkdownFilterAndQueryRouting

### Community 34 - "register_oauth_rpc"
Cohesion: 0.17
Nodes (13): send_email(), get_or_create_config(), merge_config_secrets(), register_oauth_rpc(), admin_test_smtp(), admin_update_config(), get_auth_url(), get_public_config() (+5 more)

### Community 35 - "register_auth_rpc"
Cohesion: 0.14
Nodes (10): verify_password_async(), logout_all(), refresh(), revoke_session(), _set_scope_directive(), register_auth_rpc(), login(), logout() (+2 more)

### Community 36 - ".test_site_tree_guest_permissions_and_bot_rendering"
Cohesion: 0.16
Nodes (5): bot_page(), decorator(), BotRoute, _send_html(), custom_landing()

### Community 39 - "Создание приложения на PyFerro `v2.3.2` (пособие для агента)"
Cohesion: 0.14
Nodes (14): 1. Главные инварианты `v2.3.2`, 2. Минимальный каркас приложения, 3. Паттерны бэкенда, 3 режимы `@rpc_method`, 5. Контракт RPC и статическая проверка (новое в `v2.3.2`), CLI-команды (работают без запуска БД и сервера), `main.py`, Встроенные маршруты `PyFerroApp` (+6 more)

### Community 40 - "ensure_admin_user"
Cohesion: 0.15
Nodes (5): ensure_admin_user(), seed_system_roles(), cache_app(), add_crop(), app()

### Community 41 - "register_help_rpc"
Cohesion: 0.16
Nodes (6): register_help_rpc(), get_search_index(), get_tree(), search_index(), tree(), _resolve_bundle_path()

### Community 43 - "PyFerroPlugin"
Cohesion: 0.06
Nodes (7): Зафиксированные архитектурные решения, 1. Что нового в `v2.5.0` (в 6 пунктах), PluginAction, PyFerroPlugin, list(), _serialize_plugin_values(), SettingField

### Community 44 - "_make_app"
Cohesion: 0.13
Nodes (9): db(), _create_user(), _make_app(), TestAsyncPasswordsAndTiming, TestFilesOAuthAndMasterSwitches, TestIdempotencyHardening, TestRbacAndErrorSanitization, TestTokenManagerHardening (+1 more)

### Community 46 - "SessionData"
Cohesion: 0.15
Nodes (5): 6. Антипаттерны (чего НЕ делать), 🏛️ PyFerro Project Rules & Architecture Guidelines, 📜 Инварианты архитектуры (для любой версии), SessionData, TestHelpRpcIntegration

### Community 47 - "PostgresClusterPlugin"
Cohesion: 0.09
Nodes (7): 3.1. `PostgresClusterPlugin`, 3.2. `PersistentIdempotencyPlugin`, 3.4. `LoginRateLimitPlugin`, Этап 3. Пять официальных плагинов (`src/pyferro2/plugins/`) и GUI `/pyferro_admin`, PostgresBus, _on_msg(), PostgresClusterPlugin

### Community 50 - "📋 Таблица Токенов (Source of Truth: `frontend/src/app.css`)"
Cohesion: 0.20
Nodes (10): 1. Поверхности и фоны, 2. Границы и разделители, 3. Типографика, 4. Статусы и Акценты, 🎨 PyFerro GUI & Design System Guidelines, Карточка контента (Content Card), Кнопка действия (Action Button), 🛠️ Примеры (Do's and Don'ts) (+2 more)

### Community 51 - "server/__init__.py"
Cohesion: 0.18
Nodes (3): app(), test_http_rpc_client_sdk_endpoint(), TestHttpAndWebSocketTransport

### Community 52 - "hash_password"
Cohesion: 0.17
Nodes (4): hash_password(), verify_password(), _send_smtp_sync(), TestPasswords

### Community 54 - "crud/engine.py"
Cohesion: 0.05
Nodes (22): Модели (`Base` vs `RowSecureModel`) и `paginate_tabular`, RevokedToken, RolePermission, PluginConfigRecord, PluginTableView, _is_privileged_role(), compile_model_spec(), FieldSpec (+14 more)

### Community 55 - "runner.py"
Cohesion: 0.11
Nodes (13): discover_migrations(), ensure_version_table(), get_pending(), Migration, MigrationError, run_migrations(), TestRpcHooksAndPluginMigrations, upgrade_plug() (+5 more)

### Community 56 - "User"
Cohesion: 0.16
Nodes (6): 1.3. Защита `auth.login` и `passwords.py`, 3.2. Пароли и аутентификация (`auth/passwords.py`, `server/tokens.py`, `server/auth_rpc.py`), User, hash_password_async(), register_crud_rpc(), create_user()

### Community 57 - "tokens.py"
Cohesion: 0.08
Nodes (6): downgrade(), upgrade(), downgrade(), upgrade(), downgrade(), upgrade()

### Community 58 - "TTLCache"
Cohesion: 0.15
Nodes (3): get_cached(), set_cached(), TTLCache

### Community 59 - "Руководство для разработчиков: Быстрый старт"
Cohesion: 0.25
Nodes (7): Архитектура системы, Быстрый старт полноценного приложения, Интерактивный компонент: Пагинация, Полезные ссылки, Простейшее приложение, Руководство для разработчиков: Быстрый старт, Установка

### Community 61 - "oauth/rpc.py"
Cohesion: 0.16
Nodes (8): 1.7. Файлы, OAuth и единый мастер-рубильник подсистем, find_available_username(), get_auth_config(), link_or_create_oauth_user(), mask_config_secrets(), sanitize_username(), seed_auth_configs(), admin_get_all_configs()

### Community 62 - "Миграция приложения PyFerro: `v2.3.1` → `v2.3.2` (пособие для агента)"
Cohesion: 0.20
Nodes (10): 1. Паспорт релиза, 2.1. Удалён `rpc.stream(...)`, 2.2. Удалён прямой вызов `rpc(...)` (Proxy-обёртка), 2.3. `createPaginator(...)` принимает фетчер вместо строки метода, 2.4. Если в приложении используется своя копия/обёртка `rpc.js`, 2. Breaking Changes (поиск и замена на фронтенде), 3. Миграция базы данных, 4. Новые возможности для внедрения в проект (+2 more)

### Community 64 - "site_tree.py"
Cohesion: 0.12
Nodes (8): configure_seo(), SeoConfigRecord, apply_preset(), get_cached_site_tree(), get_default_tree(), load_seo_from_db(), save_seo_to_db(), set_cached_site_tree()

### Community 65 - "RpcMethodSpec"
Cohesion: 0.11
Nodes (8): 3.1. Статический анализ Scope (`public` vs `user`), 3.3. Протокол ETag (`$if_none_match` и `$not_modified`), 3.4. Защита от дублей для Offline Outbox (`$idempotency_key`), 3. Архитектура серверного движка (`src/pyferro2/cache/`), 3.6. GUI `/pyferro_admin`: `PluginsView.svelte`, мастер-рубильники и клиентский `rpc.js`, MethodNotFoundError, check_rpc_access(), RpcMethodSpec

### Community 66 - ".notify"
Cohesion: 0.18
Nodes (10): 3. WebSocket и мультиретурн (`yield`), 2. Быстрый старт (приложение в 30 строк), 3. Виды RPC-методов и Smart DI, 4. Файловая подсистема (2PC) и проксирование (Nginx / Angie / Caddy), 5. Маршруты сервера (`PyFerroApp`), 6. Табличная пагинация и сжатие трафика ($tabular), 7. Документация актуальной версии (`v2.3.2`), 8. Документация `v2.5.0` (+2 more)

### Community 67 - "AuditLogPlugin"
Cohesion: 0.08
Nodes (20): 2. Обновление за 2 шага, 3. Три готовых конфига запуска, 4. Шпаргалка по 5 официальным плагинам, 5. Шпаргалка по политикам и режимам настроек, 6. Чек-лист ручного тестирования `v2.5.0`, `LoginRateLimitPlugin`, `AuditLogPlugin`, `PersistentIdempotencyPlugin`, PyFerro 2.5.0 — Краткое руководство и чек-лист тестирования, `RefreshTokenPlugin` (проверка в DevTools браузера) (+12 more)

### Community 68 - "🌐 Интеграция Nginx / Angie / Caddy с PyFerro и Granian"
Cohesion: 0.25
Nodes (8): 1. Загрузка файлов (Upload): Потоковый Fail-Fast (RSGI), 2. Скачивание файлов (Download): `X-Accel-Redirect` и защита от XSS, 4. Полная боевая конфигурация Nginx / Angie, 5. Конфигурация Caddy v2 (`Caddyfile`), 🏛️ Архитектурный паттерн: «Золотая середина», Двухфазная загрузка (2PC) в PyFerro:, Защита от Disk Exhaustion DoS и Slowloris, 🌐 Интеграция Nginx / Angie / Caddy с PyFerro и Granian

### Community 69 - "seo/__init__.py"
Cohesion: 0.11
Nodes (11): is_bot(), enqueue_indexnow_urls(), flush_indexnow_queue(), notify_indexnow(), _post_indexnow_sync(), _send_indexnow_background(), get_seo_config(), SeoConfig (+3 more)

### Community 70 - "Base"
Cohesion: 0.15
Nodes (11): AuthConfig, _enable_registration(), test_oauth_admin_api(), test_oauth_get_auth_url_providers(), test_oauth_login_seamless_linking_by_email(), test_oauth_login_telegram_flow(), test_oauth_login_telegram_invalid_hash(), test_oauth_login_vk_flow() (+3 more)

### Community 71 - "tabular.py"
Cohesion: 0.33
Nodes (3): apply_tabular_result(), is_tabular(), pack_tabular()

### Community 72 - "3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile)"
Cohesion: 0.22
Nodes (8): 1. Регистрация RPC-методов на бэкенде, 2. Системные роли безопасности, 3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile), RPC-маршрутизация и авторизация, 📦 Подключение клиентского SDK (`/pyferro/rpc.js`), 🌐 Подключение по WebSocket (`/ws`), 🔑 Хранение токена и работа с Cookie, ⚠️ Частые архитектурные ошибки и их решение

### Community 73 - "postgres_cluster.py"
Cohesion: 0.10
Nodes (4): _prevent_system_role_deletion(), _prevent_system_role_modification(), Role, load_guest_session_data()

### Community 75 - "🏛️ 7 Ключевых Правил Архитектуры GUI"
Cohesion: 0.25
Nodes (8): 1. Zero Hardcoded Colors (Только токены системы), 2. Theme Invariant (Запрет утилиты `dark:`), 3. Фотометрическая эргономика (Защита зрения), 4. Закон эшелонирования слоев (Elevation Law), 5. Эргономика Fitts & A11y (Доступность и сенсорика), 6. Zero Layout Shift via Floating Toasts (Уведомления без смещения контента), 7. Защита от потери несохраненных данных (Unsaved Changes Guard), 🏛️ 7 Ключевых Правил Архитектуры GUI

### Community 77 - "rpc/router.py"
Cohesion: 0.16
Nodes (16): InvalidParamsError, _bind_user_params(), _compile_param_validator(), _validate_dict(), _validate_list(), _validate_union(), _validate_bool(), _validate_date() (+8 more)

### Community 78 - "Session"
Cohesion: 0.10
Nodes (4): Session, TestCacheAndOfflineEngine, TestSession, _settings_admin_session()

### Community 79 - "⚡ Табличная пагинация в PyFerro 2.0 (`paginate_tabular` + JS Paginator)"
Cohesion: 0.14
Nodes (15): 4. Паттерны фронтенда (`rpc.call`), 7. Связанная документация (`v2.3`), Обычный вызов, Опции кеширования и оффлайн-очереди, Пагинация (`createPaginator`), Потоковый вызов (всегда возвращает `Promise`, отмена через `AbortController`), 🚀 1. Быстрый старт: Бэкенд за 1 строчку, 🎨 3. Быстрый старт: Фронтенд (JS / Svelte) (+7 more)

### Community 80 - "🧰 2. Возможности бэкенда (`paginate_tabular`)"
Cohesion: 0.40
Nodes (5): 1. Два режима пагинации «под капотом»:, 2. Авто-трансляция фильтров и поиска в SQL:, 🧰 2. Возможности бэкенда (`paginate_tabular`), 3. Оптимизация Zero-Hydration:, Сигнатура функции:

### Community 81 - "TokenManager"
Cohesion: 0.06
Nodes (16): 1.1. Очистка памяти и защита `secret_key` в `TokenManager`, 3.1. Многоворкерный режим Granian, 1. Схема БД, 2. Протокол стримов, 3. Прочее, 4. Удалён служебный параметр `_dry`, Миграция приложения с v2.3.x на v2.4.0, Клиент (`rpc.js`) (+8 more)

### Community 83 - "ClusterBus"
Cohesion: 0.09
Nodes (10): 2.2. Протокол `ClusterBus`, `app.notify_user` и лёгкие RPC-хуки, 3.3. `RefreshTokenPlugin`, План доработки PyFerro2 до v2.5.0 (Production Hardening, Plugin Architecture & Declarative Plugin GUI), Пример итоговой гибкости использования, Этап 2. Минимальный Plugin API, декларативные настройки и `ClusterBus` в ядре, Этап 4. Миграция БД `v2.5.0` и поддержка миграций плагинов, Этап 5. Тестирование, документация и релиз `v2.5.0`, 4.5. Шина событий (`ClusterBus`, `LocalBus`, `app.notify_user`) (+2 more)

### Community 84 - "Глава 5: Автоматическое кеширование, Offline-First и Медиа-кеш (IndexedDB)"
Cohesion: 0.12
Nodes (13): 1.1. Бэкенд (Python) — Чистая бизнес-логика, 1.2. Фронтенд (Svelte / JS) — Стандартные вызовы `rpc`, 1. Как это выглядит для прикладного разработчика, 2.1. Глобальные настройки (`pf_cache_config`), 2.2. Правила для методов по Плашкам (`pf_cache_rules`), 2.3. Системные RPC-методы управления (`cache.*`), 2. Управление кешированием в Админке (`CacheView.svelte`), 4.1. Схема базы `IndexedDB` (`pyferro2_storage`, version `1`) (+5 more)

### Community 86 - "PluginsView.svelte"
Cohesion: 0.10
Nodes (23): actionLoading, buildEditablePayload(), confirmModalOpen, confirmPendingAction(), convertDraftValue(), drafts, ensureTableState(), executeAction() (+15 more)

### Community 88 - "_compile_method_spec"
Cohesion: 0.25
Nodes (4): _compile_method_spec(), _normalize_type_hint(), _resolve_method_name(), _decorator()

### Community 89 - "Article"
Cohesion: 0.50
Nodes (3): 1. Ключевые принципы архитектуры, Article, Crud

### Community 90 - "RecordingBus"
Cohesion: 0.11
Nodes (6): DemoPlugin, _make_app(), RecordingBus, TestClusterBusAndNotifyUser, TestDeclarativeSettingsAndAdminRpc, TestPluginLifecycleAndOrderIndependence

### Community 92 - "PersistentIdempotencyPlugin"
Cohesion: 0.11
Nodes (9): 5.1. `PostgresClusterPlugin` (`name = "postgres_cluster"`), 5.2. `PersistentIdempotencyPlugin` (`name = "idempotency"`), 5.3. `RefreshTokenPlugin` (`name = "refresh_tokens"`), 5.4. `LoginRateLimitPlugin` (`name = "login_rate_limit"`), 5. Пять официальных плагинов (`pyferro2.plugins`), delete(), PersistentIdempotencyPlugin, SqlIdempotencyStore (+1 more)

### Community 93 - ".text"
Cohesion: 0.16
Nodes (15): get_applied_versions(), _applied(), _db(), _tables(), test_cli_migrate_flag(), test_cli_migrate_respects_database_url_and_db_flag(), test_migrate_empty_db_then_idempotent(), scenario() (+7 more)

### Community 94 - "LoginRateLimitPlugin"
Cohesion: 0.17
Nodes (7): 4.2. Хуки `before_rpc` / `after_rpc` и `RpcContext`, 8. Справочник кодов ошибок JSON-RPC, HTTP и WebSocket, _Bucket, _extract_xff(), LoginRateLimitPlugin, RateLimitError, RpcContext

### Community 95 - "Database"
Cohesion: 0.16
Nodes (4): Database, TestDatabaseAndModels, TestDatabaseDefaultsAndStrictStartup, TestMigrationV210

### Community 97 - "UploadTransaction"
Cohesion: 0.17
Nodes (3): UploadTransaction, PostgresUploadTxStore, UploadTxRecord

### Community 98 - "RefreshTokenPlugin"
Cohesion: 0.19
Nodes (5): _extract_header(), _extract_refresh_cookie(), _hash_token(), _pop_scope_directive(), RefreshTokenPlugin

### Community 99 - "jinja_engine.py"
Cohesion: 0.13
Nodes (6): get_jinja_env(), validate_jinja_template(), _format_datetime(), render_seo_page(), validate_template(), TestRendererAndTemplateValidation

### Community 100 - "MockRSGIScope"
Cohesion: 0.13
Nodes (4): call_rsgi_http(), MockRSGIScope, TestCoreFileSubsystem, test_full_application_lifecycle()

### Community 102 - "IdempotencyStore"
Cohesion: 0.12
Nodes (5): 1.4. Идемпотентность в ядре и интерфейс `IdempotencyStore`, IdempotencyAcquireResult, IdempotencyStore, _InMemoryIdempotencyEntry, InMemoryIdempotencyStore

### Community 103 - ".handle_cli"
Cohesion: 0.14
Nodes (7): 1.8. Production-дефолты PostgreSQL и строгий старт по миграциям, _pick_postgres_async_scheme(), resolve_db_url(), main(), extract_cli_db_url(), _resolve_cli_db(), _run()

### Community 104 - "4. Plugin API и шина событий (`pyferro2.core`)"
Cohesion: 0.15
Nodes (6): 4.3. Декларативные настройки (`SettingField`), 4.4. `PluginAction` и `PluginTableView`, 4.6. Системные RPC `plugins.*` (роль `admRole.adm_settings`), 4.7. Собственные миграции плагинов, 4. Plugin API и шина событий (`pyferro2.core`), _migrate()

### Community 105 - "NotFoundError"
Cohesion: 0.18
Nodes (8): register_plugins_rpc(), run_action(), save_settings(), table_query(), admin_delete(), my_accounts(), unlink(), NotFoundError

### Community 106 - "pagination.py"
Cohesion: 0.22
Nodes (4): decode_cursor(), encode_cursor(), _find_model_class(), test_cursor_encode_decode()

### Community 107 - "2.1. `PyFerroPlugin`, `SettingField` и двухфазный жизненный цикл (`app.use(...)`)"
Cohesion: 0.23
Nodes (5): 2.1. `PyFerroPlugin`, `SettingField` и двухфазный жизненный цикл (`app.use(...)`), 1. Обзор архитектуры `v2.5.0` и производительность, 4.1. Жизненный цикл плагина, 3. Архитектура плагинов (`PyFerroPlugin`), Декларативные настройки (`SettingField`)

### Community 108 - ".is_admin"
Cohesion: 0.21
Nodes (3): 1.6. RBAC, ошибки и наблюдаемость, _user_is_super_admin(), get_download_token()

### Community 109 - ".delete_record"
Cohesion: 0.18
Nodes (4): _delete(), clear_seo_cache(), invalidate_sitemap_cache(), TestSeoSiteTreeRpcAndHttpIntegration

### Community 113 - "ForbiddenError"
Cohesion: 0.22
Nodes (6): 3.5. `AuditLogPlugin`, 5.5. `AuditLogPlugin` (`name = "audit_log"`), register_cache_rpc(), save_settings(), status(), ForbiddenError

### Community 114 - "PyFerro 2.5.0 — Полный справочник архитектуры и API"
Cohesion: 0.18
Nodes (11): 2. Полный справочник параметров `PyFerroApp`, 6.2. Контракт `system.get_public_config`, 6.4. Изменения `/pyferro_admin`, 6. Клиентский SDK (`rpc.js`, `auth.svelte.js`) и `/pyferro_admin`, 7. База данных и миграция `v2.5.0`, 9. Продакшен-развёртывание: Nginx и multi-worker, CLI-команды миграций, PyFerro 2.5.0 — Полный справочник архитектуры и API (+3 more)

### Community 115 - "3.4. RBAC, CRUD, файлы и OAuth"
Cohesion: 0.22
Nodes (5): 3.1. JSON-сериализация и `Decimal` (`core/json.py`, `db/pagination.py`, `crud/spec.py`), 3.3. Безопасность HTTP / WebSocket транспорта (`server/app.py`), 3.4. RBAC, CRUD, файлы и OAuth, 3. Production Hardening ядра, OAuthStateStore

### Community 117 - "_format_tabular_rows"
Cohesion: 0.22
Nodes (4): _extract_item_value(), _format_tabular_rows(), _is_entity_select(), _serialize_val()

### Community 119 - "4. Пять официальных плагинов"
Cohesion: 0.22
Nodes (9): 1. Обновление и миграция БД (`v2.5.0`), 2. Профиль безопасности и мастер-рубильники, 4. Пять официальных плагинов, 5. Подключение и адаптация фронтенда (`/pyferro/rpc.js`), 6. Рекомендуемая конфигурация Nginx, Адаптация к `RefreshTokenPlugin`, Основные исправления ядра в `v2.5.0`, Переход на встроенный `/pyferro/rpc.js` (+1 more)

### Community 121 - "План улучшений и устранения технического долга PyFerro"
Cohesion: 0.25
Nodes (7): 1.2. Надёжность WebSocket и чистка `frontend/src/rpc.js`, 2.1. Протокольное завершение стрима (`yield`), 2.3. Убрать `_dry` с горячего пути RPC, План улучшений и устранения технического долга PyFerro, Этап 1. Безопасные исправления (`v2.3.x`, без смены протокола и схемы БД), Этап 2. Протокол и миграции (`v2.4.0`), Этап 3. Архитектурное решение по масштабированию (`workers > 1`)

### Community 126 - "downgrade"
Cohesion: 0.29
Nodes (4): _add_token_version_sync(), downgrade(), _drop_token_version_sync(), upgrade()

### Community 127 - "CRUD Engine и спецификации моделей"
Cohesion: 0.40
Nodes (4): CRUD Engine и спецификации моделей, Автоматическая валидация, Интерактивный пример, Определение модели

### Community 129 - "get_settings"
Cohesion: 0.40
Nodes (3): infer_method_cache_scope(), is_app_cacheable_method(), get_settings()

## Knowledge Gaps
- **1 isolated node(s):** `pyferro`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1143 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **47 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `PyFerroApp` connect `PyFerroApp` to `sqlalchemy`, `contract.py`, `.test_rotation_grace_window_and_reuse_detection`, `app.py`, `.test_lockout_reset_and_trusted_proxy_xff`, `FileMaxSizeExceededError`, `MockRSGIWebsocketProtocol`, `RpcRouter`, `CrudEngine`, `RpcClient`, `register_auth_rpc`, `.test_site_tree_guest_permissions_and_bot_rendering`, `Создание приложения на PyFerro `v2.3.2` (пособие для агента)`, `ensure_admin_user`, `FileStorage`, `PyFerroPlugin`, `_make_app`, `SessionData`, `PostgresClusterPlugin`, `server/__init__.py`, `crud/engine.py`, `oauth/rpc.py`, `.notify`, `AuditLogPlugin`, `Base`, `3. 📱 Памятка разработчика клиентских приложений (SPA / Web / Mobile)`, `postgres_cluster.py`, `Session`, `TokenManager`, `ClusterBus`, `RecordingBus`, `PersistentIdempotencyPlugin`, `.text`, `LoginRateLimitPlugin`, `Database`, `RefreshTokenPlugin`, `MockRSGIScope`, `IdempotencyStore`, `.handle_cli`, `4. Plugin API и шина событий (`pyferro2.core`)`, `NotFoundError`, `2.1. `PyFerroPlugin`, `SettingField` и двухфазный жизненный цикл (`app.use(...)`)`, `UploadTransactionStore`, `asyncio`, `PyFerro 2.5.0 — Полный справочник архитектуры и API`, `.test_bus_publish_self_dedup_peer_delivery_and_reconnect_flush`, `.startup`, `4. Пять официальных плагинов`, `RpcError`, `.test_audit_records_mutations_denials_and_table_view`?**
  _High betweenness centrality (0.236) - this node is a cross-community bridge._
- **Are the 65 inferred relationships involving `PyFerroApp` (e.g. with `📦 Подключение клиентского SDK (`/pyferro/rpc.js`)` and `3.1. Многоворкерный режим Granian`) actually correct?**
  _`PyFerroApp` has 65 INFERRED edges - model-reasoned connections that need verification._
- **What connects `pyferro` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `App.svelte` be split into smaller, more focused modules?**
  _Cohesion score 0.05427547363031234 - nodes in this community are weakly interconnected._
- **Why does `6.3. Автоадаптация встроенного `rpc.js` (`src/pyferro2/frontend/rpc.js` / `/pyferro/rpc.js`)` connect `App.svelte` to `RefreshTokenPlugin`, `register_auth_rpc`, `PyFerro 2.5.0 — Полный справочник архитектуры и API`, `RpcClient`?**
  _High betweenness centrality (0.143) - this node is a cross-community bridge._
- **Are the 52 inferred relationships involving `SessionData` (e.g. with `6. Антипаттерны (чего НЕ делать)` and `📜 Инварианты архитектуры (для любой версии)`) actually correct?**
  _`SessionData` has 52 INFERRED edges - model-reasoned connections that need verification._
- **Should `Database` be split into smaller, more focused modules?**
  _Cohesion score 0.07330827067669173 - nodes in this community are weakly interconnected._