# Миграция приложения с v2.3.x на v2.4.0

## 1. Схема БД
Выполните один раз перед запуском нового кода:

```bash
# SQLite по умолчанию (или база из переменной окружения DATABASE_URL)
python -m pyferro2 --migrate

# PostgreSQL / внешняя БД через переменную окружения DATABASE_URL
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/appdb python -m pyferro2 --migrate

# PostgreSQL / внешняя БД через явный флаг --db
python -m pyferro2 --migrate --db postgresql+asyncpg://user:password@localhost:5432/appdb

# Либо через точку входа приложения (использует Database(...), переданный в PyFerroApp)
python main.py --migrate
```

Команда создаёт таблицу `pf_schema_version` и применяет все ожидающие миграции (идемпотентно).
Если миграции не применены, при старте сервера в лог попадёт `WARNING` с подсказкой.

## 2. Протокол стримов
Сервер добавляет завершающий кадр `{"jsonrpc":"2.0","result":null,"id":N,"$stream":"end"}`
(см. [protocol_stream_end.md](protocol_stream_end.md)).

- Фронтенд на `rpc.js` из v2.4.0 менять не нужно; `done: true` в данных можно оставить или убрать.
- Собственные WebSocket-клиенты должны игнорировать кадры с `$stream` как данные и считать их концом стрима.
- Тесты, сравнивающие список кадров стрима целиком, нужно дополнить кадром конца.

## 3. Прочее
- `TokenManager`: `issue_token(ttl_seconds=...)` больше не принимает значение больше `default_ttl` (`ValueError`).
- Для дефолтного dev-`secret_key` в лог пишется `WARNING`: задайте собственный секрет.
- При обрыве WebSocket активные стримы завершаются ошибкой `WS_CLOSED`, соединение восстанавливается автоматически.

## 4. Удалён служебный параметр `_dry`
Параметр `params["_dry"] = true` больше не имеет особого смысла: роутер не проверяет его на пути вызова.
Теперь это обычный пользовательский параметр, и вызов с ним проходит обычную валидацию.

Для проверки прав без вызова обработчика используйте Python-метод:

```python
allowed = router.check_access("orders.list", session.data)  # bool; MethodNotFoundError для неизвестного метода
```

`admin.verify_access` уже использует `check_access`. Клиентам, которые вызывали методы с `_dry: true`
напрямую, нужно перейти на `admin.verify_access` или собственную серверную проверку.
