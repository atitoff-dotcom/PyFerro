# Миграция приложения PyFerro: `v2.3.1` → `v2.3.2` (пособие для агента)

## 1. Паспорт релиза
- **From:** `v2.3.1`
- **To:** `v2.3.2`
- **Breaking Changes:** **Да** (унификация клиентского SDK `rpc.js`)
- **Миграция БД:** **Нет** (схема таблиц не изменилась)

---

## 2. Breaking Changes (поиск и замена на фронтенде)

В `v2.3.2` оставлена ровно одна точка входа для всех RPC-вызовов — `rpc.call(method, params?, options?)`, которая всегда возвращает `Promise`.

### 2.1. Удалён `rpc.stream(...)`
**Поиск:** `rpc.stream(` во всех `.js`, `.ts`, `.svelte` файлах.

**Было (`v2.3.1`):**
```js
const stop = rpc.stream("admin.verify_access", { delay_ms: 10 }, {
  onItem: (item) => { /* ... */ },
  onError: (err) => { toast.error(err.message); },
  onDone: (finalItem) => { /* ... */ },
});

// Отмена:
stop();
```

**Стало (`v2.3.2`):**
```js
const controller = new AbortController();

try {
  const finalItem = await rpc.call(
    "admin.verify_access",
    { delay_ms: 10 },
    {
      signal: controller.signal,
      onItem: (item) => {
        /* промежуточные и финальный чанки */
      },
    }
  );
  /* обработка finalItem после завершения (onDone больше не нужен) */
} catch (err) {
  if (err?.name !== "AbortError") {
    toast.error(err?.message || "Ошибка RPC");
  }
}

// Отмена:
controller.abort();
```

### 2.2. Удалён прямой вызов `rpc(...)` (Proxy-обёртка)
**Поиск:** `\brpc\(` (все прямые вызовы `rpc("...")`, отличные от `rpc.call(`).

**Было (`v2.3.1`):**
```js
const res = await rpc("Book.read", { page: 1 });
```

**Стало (`v2.3.2`):**
```js
const res = await rpc.call("Book.read", { page: 1 });
```

### 2.3. `createPaginator(...)` принимает фетчер вместо строки метода
**Поиск:** `createPaginator(`

**Было (`v2.3.1`):**
```js
const books = createPaginator("Book.read", { limit: 20 });
```

**Стало (`v2.3.2`):**
```js
const books = createPaginator((params) => rpc.call("Book.read", params), { limit: 20 });
```

### 2.4. Если в приложении используется своя копия/обёртка `rpc.js`
1. Удалите `stream(...)` и `Proxy`-обёртку `rpcFn`, экспортируйте экземпляр напрямую (`export const rpc = new RpcClient()`).
2. Поддержите `options.onItem` и `options.signal` (`AbortSignal`) внутри `rpc.call(...)` с возвратом `Promise`.
3. Убедитесь, что `unpackTabular(...)` вызывается централизованно внутри `rpc.call(...)`.
4. Обновите `createPaginator(fetcher, options)` на вызов `await fetcher(params)`.

---

## 3. Миграция базы данных
Для перехода `v2.3.1 → v2.3.2` миграция БД **не требуется**.

---

## 4. Новые возможности для внедрения в проект

1. **Экспорт TypeScript-контракта (`.d.ts`) и типизация `rpc.call`:**
   ```bash
   python main.py --export-rpc-ts frontend/src/lib/rpc-schema.d.ts
   ```
   Привяжите тип `PyFerroRpcClient` к экспортируемому клиенту `rpc`, чтобы `tsc` / `svelte-check` проверяли имена методов, обязательные/лишние параметры и флаг `stream`.

2. **Статическая проверка фронтенда в CI и `pytest`:**
   ```bash
   python main.py --check-frontend frontend/src
   ```
   Или добавьте тест в `tests/`:
   ```python
   from pyferro2.rpc import verify_rpc_calls
   from main import app

   def test_frontend_rpc_contract() -> None:
       assert verify_rpc_calls(app.router, "frontend/src") == []
   ```

3. **Экспорт JSON-схемы (при необходимости для внешних инструментов):**
   ```bash
   python main.py --export-rpc-schema rpc-schema.json
   ```

---

## 5. Чеклист верификации после миграции

1. Поиск по фронтенду даёт 0 совпадений для `rpc.stream(`, прямых вызовов `rpc(` и строкового первого аргумента в `createPaginator(`.
2. `python main.py --check-frontend frontend/src` завершается с кодом `0`.
3. `pytest` (включая проверку `verify_rpc_calls`) полностью проходит.
4. `npm run build` (и `svelte-check` / `tsc`, если настроен TypeScript) завершается без ошибок.
