# Руководство по переходу на PyFerro 2.5.0

> **Варианты документации `v2.5.0`:**
> - **Кратко и чек-лист тестирования:** [quick_guide_v2_5_0.md](quick_guide_v2_5_0.md)
> - **Полный развёрнутый справочник:** [full_reference_v2_5_0.md](full_reference_v2_5_0.md)

Релиз **PyFerro 2.5.0** добавляет усиление безопасности (Production Hardening), модульную архитектуру плагинов с декларативными настройками, пять официальных плагинов, встроенный интерфейс управления плагинами в `/pyferro_admin` и миграцию базы данных `v2.5.0`.

> **Совместимость:** существующие приложения на `v2.4.x` продолжают работать без правок кода (`strict_security=False` по умолчанию). Для новых возможностей достаточно накатить миграцию БД `v2.5.0` и при необходимости включить нужные опции/плагины.

---

## 1. Обновление и миграция БД (`v2.5.0`)

После обновления пакета выполните миграцию базы данных:

```bash
# Рекомендуется (использует БД приложения и миграции плагинов):
python main.py --migrate
# или напрямую через пакет:
python -m pyferro2 --migrate
# или с явным указанием БД:
python -m pyferro2 --migrate --db postgresql+asyncpg://user:pass@localhost:5432/app
```

Миграция `migration_v2_5_0.py` полностью идемпотентна и совместима с PostgreSQL и SQLite. Она:
- добавляет колонку `token_version INTEGER NOT NULL DEFAULT 1` в `pf_auth_user`;
- создаёт таблицы `pf_revoked_tokens`, `pf_idempotency`, `pf_refresh_tokens`, `pf_upload_tx`, `pf_audit_log`, `pf_plugin_config`.

Если у ваших собственных плагинов есть свои миграции (`plugin.migrations`), CLI-команда `app.handle_cli(["--migrate"])` автоматически подхватывает их через `extra_migrations`.

---

## 2. Профиль безопасности и мастер-рубильники

Для продакшен-приложений (особенно с повышенными требованиями к безопасности) используйте пресет `strict_security=True` и явные параметры политики:

```python
import os
from pyferro2.server import PyFerroApp

app = PyFerroApp(
    db=db,
    secret_key=os.environ["PYFERRO_SECRET_KEY"],  # >= 32 байт
    strict_security=True,
    enable_oauth=False,
    enable_registration=False,
    enable_cache=False,
    allowed_ws_origins={"https://app.example.com"},
    max_rpc_body_bytes=2 * 1024 * 1024,
    max_ws_frame_bytes=1 * 1024 * 1024,
    max_concurrent_streams_per_session=4,
    auto_create_tables=False,
    fail_on_pending_migrations=True,
)
```

Что меняется при `strict_security=True`:
- отклоняются слабые/dev ключи `secret_key` короче 32 символов;
- `Set-Cookie` выставляется только из белого списка `auth_cookie_methods`, с `Secure` и строгим `SameSite`;
- запрещается передача токена в query-параметре WebSocket (`allow_query_token=False`);
- проверяется `Origin` для WebSocket (`allowed_ws_origins`);
- включаются защитные HTTP-заголовки, строгие лимиты тела/WS-фреймов/стримов;
- отключается `auto_create_tables` и включается проверка неприменённых миграций (`fail_on_pending_migrations=True`).

При `enable_oauth=False`, `enable_registration=False` или `enable_cache=False` соответствующие разделы блокируются на сервере (`ForbiddenError`), а в `/pyferro_admin` отображается статус **«Отключено политикой приложения»** с заблокированными переключателями.

### Основные исправления ядра в `v2.5.0`
- Единая сериализация JSON (`core/json.py`): `Decimal` передаётся строкой без потери точности.
- Асинхронный `scrypt` через `asyncio.to_thread` и dummy-проверка пароля для защиты от timing-атак.
- Надёжный отзыв токенов через `User.token_version` и таблицу `pf_revoked_tokens`.
- Предкомпилированная валидация типов параметров RPC и разделённые интерфейсы хранилищ (`ClusterBus`, `IdempotencyStore`, `UploadTransactionStore`, `TokenRevocationStore`).
- Усиленный RBAC: назначать/отзывать `admin`/`adm_*` и редактировать супер-админов может только `admin`.
- Удалены жёстко зашитые дефолты OAuth (`vk.is_enabled=False`, `allow_registration=False`), добавлен одноразовый CSRF `state`, маскирование секретов (`"***"`) и проверка `email_verified` при авто-линковке.

---

## 3. Архитектура плагинов (`PyFerroPlugin`)

Плагины подключаются через `app.use(plugin)` (порядок не важен, дубликаты запрещены). Жизненный цикл:
1. `setup(app)` — регистрация хуков, RPC-методов, миграций и замена провайдеров (`bus`, `idempotency_store`, `upload_tx_store`, `token_revocation_store`).
2. `on_startup(app)` — инициализация подключений и фоновых задач после загрузки настроек из `pf_plugin_config`.
3. `on_shutdown(app)` — корректная остановка в обратном порядке.

### Декларативные настройки (`SettingField`)

Каждый плагин может объявить `settings_schema`, `actions`, `table_view` и `get_status()` — они автоматически отображаются во вкладке **«Плагины»** в `/pyferro_admin` (роль `adm_settings`):

| Режим (`mode`) | Поведение при сохранении |
| --- | --- |
| `"live"` | Применяется мгновенно и рассылается по `app.bus` всем воркерам. |
| `"restart"` | Сохраняется в `pf_plugin_config`, в GUI помечается «Применится после перезапуска». |
| `"readonly"` | Только чтение; при попытке изменить через RPC возвращается `ForbiddenError`. |

Любое поле можно заблокировать из кода через `locked_fields={"field_name"}` (эффективный режим становится `"readonly"`).

```python
from pyferro2.core import PyFerroPlugin, SettingField, PluginAction

class MyPlugin(PyFerroPlugin):
    name = "my_plugin"
    title = "Мой плагин"
    description = "Пример расширения"
    settings_schema = [
        SettingField("enabled", "bool", "Активен", default=True, mode="live"),
        SettingField("api_key", "secret", "API-ключ", default="", mode="live"),
        SettingField("batch_size", "int", "Размер пакета", default=100, min=1, max=1000, mode="restart"),
    ]
    actions = [
        PluginAction("ping", "Проверить", description="Проверка доступности"),
    ]

    async def on_settings_changed(self, app, changed: dict) -> None:
        pass
```

Для межворкерных событий и уведомлений используйте `app.bus` и `app.notify_user(user_id, event, payload)` (с контролем лимита payload `MAX_BUS_PAYLOAD_BYTES = 7500`).

---

## 4. Пять официальных плагинов

```python
from pyferro2.plugins import (
    AuditLogPlugin,
    LoginRateLimitPlugin,
    PersistentIdempotencyPlugin,
    PostgresClusterPlugin,
    RefreshTokenPlugin,
)

app.use(PostgresClusterPlugin())
app.use(PersistentIdempotencyPlugin(ttl=86400))
app.use(
    RefreshTokenPlugin(
        access_ttl=900,
        idle_ttl=3600,
        absolute_ttl=43200,
        grace_window_sec=10,
    )
)
app.use(LoginRateLimitPlugin(max_attempts=5, lockout_sec=300))
app.use(AuditLogPlugin(store_in_db=True, locked_fields={"store_in_db"}))
```

1. **`PostgresClusterPlugin`** — `PostgresBus` на PostgreSQL `LISTEN/NOTIFY` (сброс кэша при переподключении), `PostgresUploadTxStore` (`pf_upload_tx`), распределённая блокировка старта `pg_advisory_lock`. Обязателен для `app.run(workers > 1)`.
2. **`PersistentIdempotencyPlugin`** — персистентная таблица `pf_idempotency` с контролем `params_hash`, обработкой in-flight конфликтов (`-32009`) и очисткой устаревших ключей.
3. **`RefreshTokenPlugin`** — короткоживущий access-токен + `HttpOnly SameSite=Strict Path=/rpc` cookie `ferro_refresh`, ротация, `grace_window_sec`, обнаружение повторного использования с отзывом семьи токенов, RPC `auth.refresh`, `auth.sessions`, `auth.revoke_session`, `auth.logout_all` и read-only `table_view`.
4. **`LoginRateLimitPlugin`** — скользящее окно попыток входа и экспоненциальная блокировка (`-32029`) с учётом `trusted_proxies` для `X-Forwarded-For`.
5. **`AuditLogPlugin`** — структурированный аудит RPC-вызовов в `pyferro.audit` и/или `pf_audit_log` с редактированием чувствительных параметров (`redact_params`), фильтрами `include_methods`/`exclude_methods`/`log_reads` и read-only `table_view`.

---

## 5. Подключение и адаптация фронтенда (`/pyferro/rpc.js`)

### Переход на встроенный `/pyferro/rpc.js`
Не копируйте `rpc.js` в репозиторий приложения — сервер `PyFerroApp` сам отдаёт актуальную версию SDK по `GET` / `HEAD /pyferro/rpc.js` (с `ETag` и `Cache-Control: no-cache`, в том числе при `enable_admin_ui=False`):

1. Удалите локальную копию `rpc.js` из репозитория приложения и замените импорты на:
   ```js
   import { rpc, createPaginator, unpackTabular } from "/pyferro/rpc.js";
   ```
2. Для Vite-проектов (Svelte / Vue / React) один раз добавьте в `vite.config.js`:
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
3. При раздаче фронтенда через Nginx убедитесь, что `/pyferro/rpc.js` проксируется на `pyferro_backend` (в конфиге из раздела 6 это уже покрывает `location /`).

### Адаптация к `RefreshTokenPlugin`
Встроенный клиентский SDK `/pyferro/rpc.js` автоматически подстраивается под ответ `system.get_public_config`:
- при `refresh_tokens_enabled: true` access-токен хранится **только в RAM** (не записывается в `localStorage` и `IndexedDB`, старые копии удаляются);
- запросы `fetch("/rpc")` отправляются с `credentials: "include"`;
- обновление access-токена выполняется проактивно до истечения `access_ttl` и прозрачно при `-32001` с авто-повтором исходного запроса;
- межвкладочная координация работает через `navigator.locks` (Web Locks API) и `BroadcastChannel("pyferro_auth")`;
- открытое WebSocket-соединение не разрывается при плановой ротации access-токена.
---

## 6. Рекомендуемая конфигурация Nginx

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

    # Согласовать с max_rpc_body_bytes / загрузкой файлов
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
