# PyFerro 2.5.0 — Краткое руководство и чек-лист тестирования

> **Варианты документации `v2.5.0`:**
> - **Кратко (вы здесь):** быстрый старт, шпаргалка и чек-лист ручного тестирования.
> - **Развёрнуто:** [full_reference_v2_5_0.md](full_reference_v2_5_0.md) — все параметры, контракты RPC, схемы таблиц и нюансы.
> - **Переход с `v2.4.x`:** [migrate_app_v2_4_x_to_v2_5_0.md](migrate_app_v2_4_x_to_v2_5_0.md).

---

## 1. Что нового в `v2.5.0` (в 6 пунктах)

1. **Production Hardening и пресет `strict_security=True`:** жёсткие проверки `secret_key`, куки `Secure`/`SameSite`, `Origin` для WebSocket, лимиты тела/WS-фреймов/стримов, async `scrypt`, `Decimal -> str`, отзыв токенов через `token_version` и `pf_revoked_tokens`.
2. **Plugin API + вкладка «Плагины» в `/pyferro_admin`:** единый класс `PyFerroPlugin`, декларативные настройки (`SettingField`), кнопки действий (`PluginAction`), встроенные read-only таблицы (`PluginTableView`) и межворкерная шина `ClusterBus`.
3. **5 официальных плагинов (`pyferro2.plugins`):** кластер PostgreSQL, персистентная идемпотентность, refresh-токены с ротацией, защита от брутфорса и журнал аудита.
4. **Мастер-рубильники политики:** `enable_oauth`, `enable_registration`, `enable_cache`. При отключении из кода сервер возвращает `ForbiddenError`, а в `/pyferro_admin` показывается баннер «Отключено политикой приложения».
5. **Миграция БД `v2.5.0`:** идемпотентное добавление `pf_auth_user.token_version` и создание 6 новых таблиц (PostgreSQL + SQLite), плюс поддержка `plugin.migrations` в `--migrate`.
6. **Встроенная раздача клиентского SDK (`GET /pyferro/rpc.js`):** не нужно копировать `rpc.js` в приложение — фронтенд импортирует его напрямую с сервера (`ETag` / `304`, работает и при `enable_admin_ui=False`).

---

## 2. Обновление за 2 шага

1. Обновите код/зависимости проекта на `pyferro==2.5.0`.
2. Выполните миграцию базы данных:

```bash
# Рекомендуется (использует БД приложения и миграции плагинов):
python main.py --migrate
# или напрямую через пакет:
python -m pyferro2 --migrate
# или для конкретной БД:
python -m pyferro2 --migrate --db postgresql+asyncpg://user:pass@localhost:5432/app
```

На фронтенде используйте встроенный SDK напрямую (без локальной копии `rpc.js`):

```js
import { rpc, createPaginator } from "/pyferro/rpc.js";
```

Для Vite/Svelte один раз добавьте `build.rollupOptions.external: ["/pyferro/rpc.js"]` и прокси `/pyferro` -> бэкенд в `server.proxy`.
---

## 3. Три готовых конфига запуска

### А. Существующее приложение (0 изменений, 100% совместимость)

```python
app = PyFerroApp(db=db, secret_key="ваш-секрет-минимум-32-символа-...")
```

### Б. Выборочное подключение плагинов

```python
from pyferro2.plugins import AuditLogPlugin, LoginRateLimitPlugin

app = PyFerroApp(db=db, secret_key="ваш-секрет-минимум-32-символа-...")
app.use(LoginRateLimitPlugin(max_attempts=5, lockout_sec=300))
app.use(AuditLogPlugin(store_in_db=True))
```

### В. Максимально защищённый продакшен-профиль

```python
import os
from pyferro2.plugins import (
    AuditLogPlugin,
    LoginRateLimitPlugin,
    PersistentIdempotencyPlugin,
    PostgresClusterPlugin,
    RefreshTokenPlugin,
)
from pyferro2.server import PyFerroApp

app = PyFerroApp(
    db=db,
    secret_key=os.environ["PYFERRO_SECRET_KEY"],
    strict_security=True,
    enable_oauth=False,
    enable_registration=False,
    enable_cache=False,
    allowed_ws_origins={"https://example.com"},
)
app.use(PostgresClusterPlugin())
app.use(PersistentIdempotencyPlugin(ttl=86400))
app.use(RefreshTokenPlugin(access_ttl=900, idle_ttl=3600, absolute_ttl=43200, grace_window_sec=10))
app.use(LoginRateLimitPlugin(max_attempts=5, lockout_sec=300))
app.use(AuditLogPlugin(store_in_db=True, locked_fields={"store_in_db"}))
```

---

## 4. Шпаргалка по 5 официальным плагинам

| Плагин | Зачем нужен | Таблица БД | RPC / Действия в GUI |
| --- | --- | --- | --- |
| `PostgresClusterPlugin` | Межворкерная шина `LISTEN/NOTIFY`, общие загрузки, advisory lock старта (нужен для `workers > 1`) | `pf_upload_tx` | — |
| `PersistentIdempotencyPlugin` | Защита от дублей мутаций по `$idempotency_key` между воркерами и рестартами | `pf_idempotency` | Действие: `purge_expired` |
| `RefreshTokenPlugin` | Короткий access JWT (в RAM) + `HttpOnly` cookie `ferro_refresh`, ротация и reuse detection | `pf_refresh_tokens` | RPC: `auth.refresh`, `auth.sessions`, `auth.revoke_session`, `auth.logout_all`; действия: `purge_expired`, `revoke_family`; read-only таблица сессий |
| `LoginRateLimitPlugin` | Защита `auth.login`/`register`/`verify_email_code` от брутфорса (код `-32029`) | — (RAM) | Действие: `reset_lockouts` |
| `AuditLogPlugin` | Лог мутаций, auth/admin-методов и отказов доступа с маскированием секретов (`***`) | `pf_audit_log` | Read-only таблица журнала (поиск + пагинация) |

---

## 5. Шпаргалка по политикам и режимам настроек

### Мастер-рубильники (`PyFerroApp`)
- `enable_oauth=False` — скрывает OAuth на экране входа, блокирует `/auth/callback` и `oauth.*`.
- `enable_registration=False` — скрывает регистрацию, блокирует `auth.register` и авто-создание аккаунтов.
- `enable_cache=False` — выключает L1/клиентский кэш и блокирует включение кэша в `/pyferro_admin`.

### Режимы полей плагинов (`SettingField.mode`)
- `live` (зелёный бейдж **Live**) — применяется сразу и рассылается по `app.bus` всем воркерам.
- `restart` (жёлтый бейдж **После перезапуска**) — сохраняется в `pf_plugin_config` и ждёт рестарта сервера.
- `readonly` (значок замка **Только чтение**) — нельзя менять через GUI/RPC (`ForbiddenError`). Любое поле можно заблокировать из кода через `locked_fields={"имя_поля"}`.

---

## 6. Чек-лист ручного тестирования `v2.5.0`

### Миграции и запуск
- [ ] `python -m pyferro2 --migrate` на чистой/существующей БД применяет `2.5.0` и создаёт 6 таблиц (`pf_revoked_tokens`, `pf_idempotency`, `pf_refresh_tokens`, `pf_upload_tx`, `pf_audit_log`, `pf_plugin_config`) + `pf_auth_user.token_version`.
- [ ] Повторный `python -m pyferro2 --migrate` сообщает, что база актуальна (идемпотентно).
- [ ] При `strict_security=True` сервер **отказывается стартовать** с дефолтным/коротким `secret_key` (< 32 символов) и при неприменённых миграциях.
- [ ] Простой RPC без `db: AsyncSession` работает только в ОЗУ (0 SQL-запросов на горячем пути).

### Админка `/pyferro_admin` → вкладка «Плагины»
- [ ] Открыть вкладку **«Плагины»** (доступна с ролью `admin` или `adm_settings`).
- [ ] Проверить, что видны все подключённые плагины и их живые метрики (`get_status()`).
- [ ] Изменить любое `live`-поле (например, `max_attempts` у `LoginRateLimitPlugin`) → сохранить → тост «применены на лету (live)», новое значение работает сразу без рестарта.
- [ ] Изменить `restart`-поле (например, `trusted_proxies` у `LoginRateLimitPlugin` или `channel` у `PostgresClusterPlugin`) → появляется предупреждение «Применится после перезапуска».
- [ ] Проверить, что поле с `mode="readonly"` или из `locked_fields` отображается с замком и недоступно для редактирования.
- [ ] Нажать кнопку действия (например, `reset_lockouts` / `purge_expired`) → срабатывает модальное подтверждение (если задан `confirm`), появляется тост с результатом.
- [ ] Раскрыть встроенную таблицу (`table_view`) у `AuditLogPlugin` / `RefreshTokenPlugin` → проверить поиск и пагинацию; убедиться, что во вкладке **«Таблицы» (CRUD)** эти системные таблицы не появились.

### Мастер-рубильники
- [ ] Запустить приложение с `enable_oauth=False`, `enable_registration=False`, `enable_cache=False`.
- [ ] На экране входа скрыты кнопки OAuth и ссылка регистрации.
- [ ] В разделах «Внешняя авторизация» и «Кеш и Оффлайн» видны баннеры «Отключено политикой приложения», переключатели заблокированы.
- [ ] При `enable_oauth=True` выключить мастер-рубильник **«Внешняя авторизация (OAuth)»** в GUI → кнопки OAuth пропали на экране входа, при включении назад — вернулись.

### `RefreshTokenPlugin` (проверка в DevTools браузера)
- [ ] Войти в `/pyferro_admin`. В Application → **Local Storage** нет `pyferro2_token`.
- [ ] В Application → **Cookies** есть `ferro_refresh` (`HttpOnly`, `SameSite=Strict`, `Path=/rpc`).
- [ ] Перезагрузить страницу (F5) → сессия сохраняется автоматически через `auth.refresh`.
- [ ] Открыть вторую вкладку и подождать/спровоцировать обновление токена → обе вкладки остаются в системе, WebSocket не обрывается.
- [ ] Проверить `auth.sessions` (список активных сессий) и `auth.logout_all` (выход везде + очистка куки).

### `LoginRateLimitPlugin`, `AuditLogPlugin`, `PersistentIdempotencyPlugin`
- [ ] **Rate Limit:** сделать 5+ неудачных попыток `auth.login` подряд → получить ошибку `-32029` (RateLimitError). Нажать **«Сбросить все блокировки»** в GUI → логин снова доступен.
- [ ] **Audit Log:** выполнить любую мутацию и вызвать запрещённый метод (получить `-32001`/`-32003`) → записи появились в `table_view` плагина `AuditLogPlugin`; в `params_summary` поля `password`, `token`, `secret` заменены на `"***"`.
- [ ] **Idempotency:** отправить `POST /rpc` с `"$idempotency_key": "test-1"` дважды с одинаковыми параметрами → оба раза возвращается один и тот же результат. Отправить `"test-1"` с **другими** параметрами → ошибка `-32602` (`InvalidParamsError`).
- [ ] **Повторный `auth.logout` / смена роли:** старый access-токен перестаёт работать (инкремент `User.token_version`), чужой токен через `auth.logout` отозвать нельзя (`ForbiddenError`).
