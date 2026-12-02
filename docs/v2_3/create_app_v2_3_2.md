# Создание приложения на PyFerro `v2.3.2` (пособие для агента)

**Целевая версия:** `pyferro==2.3.2` (Python 3.11+, Granian RSGI, SQLAlchemy 2.0 async, Svelte 5 / JS / TS).

---

## 1. Главные инварианты `v2.3.2`

1. **Единое имя метода `Плашка.метод`:** `@rpc_method` объявляется только внутри класса (`class Book: async def transfer(...) -> Book.transfer`). Отдельные функции вне класса запрещены.
2. **Zero Runtime Reflection:** `inspect.signature` и `sqlalchemy.inspect` выполняются строго 1 раз при старте сервера (`RpcMethodSpec`, `ModelSpec`).
3. **O(1) RBAC в памяти (`frozenset`):**
   - **Control Plane (`admRole`):** `admin`, `adm_crud`, `adm_users`, `adm_roles`, `adm_settings`, `adm_rpc`, `adm_help`, `adm_seo`, `adm_cache`.
   - **Data Plane (`Плашка.метод` / `Плашка.метод_own`):** управляется чекбоксами в `/pyferro_admin` с поддержкой построчного владения (`RowSecureModel.creator_id`).
4. **Lazy DB (Smart DI):** пул соединений открывает `AsyncSession` только если в сигнатуре RPC-метода объявлен `db: AsyncSession` (или параметр `db`). Зависимости `session_data: SessionData` и `session: Session` также инжектируются по типу или каноническому имени.
5. **Единый клиентский вызов `rpc.call(method, params?, options?)`:**
   - В `v2.3.2` `rpc.call(...)` — **единственная** точка входа и **всегда возвращает `Promise`**.
   - `rpc.stream(...)` и прямой вызов `rpc(...)` удалены.
   - `unpackTabular(...)` встроен внутри `rpc.call(...)` и потокового обработчика.

---

## 2. Минимальный каркас приложения

Рекомендуемая структура:

```text
my_app/
├── main.py              # Модели, RPC-сервисы, инициализация PyFerroApp
├── frontend/
│   ├── src/
│   │   ├── lib/
│   │   │   ├── rpc.js           # Клиент PyFerro (или обертка с типами)
│   │   │   └── rpc-schema.d.ts  # Автогенерируется через --export-rpc-ts
│   │   └── App.svelte
│   └── dist/
└── tests/
    └── test_rpc_contract.py     # Проверка verify_rpc_calls + синхронности .d.ts
```

### `main.py`

```python
from typing import Any
from sqlalchemy import String
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from pyferro2 import paginate_tabular
from pyferro2.core import SessionData
from pyferro2.db import Database, RowSecureModel
from pyferro2.rpc import ForbiddenError, rpc_method
from pyferro2.server import PyFerroApp


class Book(RowSecureModel):
    """RowSecureModel автоматически добавляет id, creator_id, created_at, updated_at."""

    __tablename__ = "books"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    author: Mapped[str] = mapped_column(String(120), nullable=False)

    class Crud:
        title = "Книги"
        searchable = ("title", "author")
        readonly = ()
        hidden = ()

    @rpc_method
    async def transfer(
        book_id: int,
        new_owner_id: int,
        session_data: SessionData,
        db: AsyncSession,
    ) -> dict[str, Any]:
        """Регистрируется как Book.transfer и появляется в плашке Book в /pyferro_admin."""
        book = await db.get(Book, book_id)
        if not book:
            raise ForbiddenError("Книга не найдена")
        if session_data.is_own_only("Book.transfer") and book.creator_id != session_data.user_id:
            raise ForbiddenError("Можно передавать только свои книги")
        book.creator_id = new_owner_id
        await db.commit()
        return {"id": book.id, "creator_id": book.creator_id}


db = Database("sqlite+aiosqlite:///./pyferro2.db")
app = PyFerroApp(db=db, secret_key="replace-with-32-byte-production-secret-key!")

# Регистрирует Book.create, Book.read, Book.update, Book.delete и кастомный Book.transfer
app.crud.register(Book)


class catalog:
    @rpc_method(public=True, tabular=True)
    async def list(
        db: AsyncSession,
        page: int = 1,
        limit: int = 20,
        search: str = "",
    ) -> dict[str, Any]:
        return await paginate_tabular(
            db,
            Book,
            page=page,
            limit=limit,
            search=search,
            search_fields=("title", "author"),
        )


if __name__ == "__main__":
    # app.run() автоматически вызывает app.handle_cli() перед запуском Granian RSGI
    app.run(host="0.0.0.0", port=8000)
```

### Встроенные маршруты `PyFerroApp`

| Маршрут | Назначение |
| :--- | :--- |
| `WS /ws` | Полнодуплексный JSON-RPC 2.0, стриминг `yield`, серверные пуши `session.notify(...)` |
| `POST /rpc` | Синхронный JSON-RPC 2.0 поверх HTTP |
| `POST /upload` | Потоковая загрузка чанками (`O(1)` RAM) для 2PC |
| `GET /files/<folder>/<name>` | Защищённая отдача файлов (`X-Accel-Redirect` или Rust `response_file`) |
| `GET /pyferro_admin` | Встроенная панель управления RBAC, CRUD, OAuth, SEO и кешем |
| `GET /sitemap.xml` | Карта сайта и endpoints подсистемы SEO / Dynamic Rendering (`?bot=1`) |

---

## 3. Паттерны бэкенда

### 3 режимы `@rpc_method`

```python
from pyferro2.core import Session, SessionData, admRole
from pyferro2.rpc import rpc_method


class service:
    # 1. Публичный (доступен всем, включая guest)
    @rpc_method(public=True)
    async def ping() -> str:
        return "pong"

    # 2. Бизнес-метод (настраивается галочками в /pyferro_admin)
    @rpc_method
    async def export_report(session_data: SessionData) -> dict:
        return {"user": session_data.username}

    # 3. Административный метод (только указанные admRole)
    @rpc_method(role=[admRole.adm_settings])
    async def rebuild(session: Session) -> bool:
        await session.notify("service.rebuilt", {"ok": True})
        return True
```

### Потоковый мультиретурн (`async def ... yield`)

```python
from collections.abc import AsyncIterator


class jobs:
    @rpc_method
    async def run_sync() -> AsyncIterator[dict]:
        for step in (25, 50, 75):
            yield {"progress": step, "done": False}
        # Финальный чанк с done=True завершает Promise на клиенте
        yield {"progress": 100, "done": True}
```

### Модели (`Base` vs `RowSecureModel`) и `paginate_tabular`
- Для системных/общих таблиц без владельца наследуйтесь от `pyferro2.db.Base`.
- Для пользовательских сущностей с поддержкой `*_own` наследуйтесь от `pyferro2.db.RowSecureModel`.
- `paginate_tabular(db, Model, page=..., limit=..., cursor=..., search=..., filters=..., sort_by=..., order=...)` возвращает готовый `$tabular`-словарь с `items`/`rows`, `total`, `pages`, `has_next`, `has_prev`, `next_cursor`, `prev_cursor`.

### Файлы (2PC-загрузка)
1. Вызов `await rpc.call("files.init_upload")` → `{ folder_hash, upload_url }`.
2. Потоковый `POST /upload?folder=<folder_hash>&filename=<name>` с бинарным телом.
3. Вызов `await rpc.call("files.commit", { folder_hash, is_public: true })` → перенос из временной директории в постоянное хранилище и запись в `pf_file_metadata`.
4. Скачивание по `/files/<folder_hash>/<filename>`.

### Встроенные подсистемы (точки входа)
- **Auth & OAuth:** `auth.login`, `auth.logout`, `auth.register`, `auth.verify_email_code`, `oauth.get_auth_url`, `oauth.login` (VK ID OAuth 2.1 + PKCE, Yandex, Telegram, Google).
- **SEO & SSR:** `@bot_page("/items/{id}")`, `configure_seo(...)`, `register_sitemap_provider`, `notify_indexnow(...)`.
- **Кеширование:** L1 + IndexedDB кеш, ETag 304 и оффлайн-очередь настраиваются через `/pyferro_admin` (вкладка Cache) и управляются на бэкенде через `cache_manager`.

---

## 4. Паттерны фронтенда (`rpc.call`)

### Обычный вызов
```js
import { rpc, createPaginator } from "./rpc.js";

const cfg = await rpc.call("system.get_public_config");
const created = await rpc.call("Book.create", {
  data: { title: "Dune", author: "Frank Herbert" },
});
```

### Потоковый вызов (всегда возвращает `Promise`, отмена через `AbortController`)
```js
const controller = new AbortController();

try {
  const finalResult = await rpc.call(
    "jobs.run_sync",
    {},
    {
      signal: controller.signal,
      onItem: (chunk) => {
        progress = chunk.progress;
      },
    }
  );
} catch (err) {
  if (err?.name !== "AbortError") {
    console.error(err);
  }
}

// Для отмены стрима:
controller.abort();
```

### Опции кеширования и оффлайн-очереди
```js
const items = await rpc.call("catalog.list", { page: 1 }, { policy: "network-first" });
const res = await rpc.call("Book.create", { data }, { queueIfOffline: true });
```

### Пагинация (`createPaginator`)
`createPaginator` принимает **функцию-фетчер**, а не строку метода:

```js
const books = createPaginator((params) => rpc.call("catalog.list", params), {
  limit: 20,
});

await books.load();
```

---

## 5. Контракт RPC и статическая проверка (новое в `v2.3.2`)

### CLI-команды (работают без запуска БД и сервера)

```bash
# 1. Выгрузить TypeScript-контракт (.d.ts) с типами параметров, возврата и stream/tabular флагами
python main.py --export-rpc-ts frontend/src/lib/rpc-schema.d.ts

# 2. Выгрузить детерминированную JSON-схему всех методов
python main.py --export-rpc-schema rpc-schema.json

# 3. Проверить все вызовы rpc.call(...) во фронтенде (exit 1 при расхождениях)
python main.py --check-frontend frontend/src
```

### Типизация `rpc.call` в TypeScript / Svelte
Используйте экспортируемый в `.d.ts` интерфейс `PyFerroRpcClient`:

```ts
import type { PyFerroRpcClient } from "./rpc-schema";
import { rpc as rawRpc } from "./rpc.js";

export const rpc = rawRpc as PyFerroRpcClient;
```

После этого `svelte-check` / `tsc` автоматически ловят:
- опечатки в имени метода;
- пропущенные обязательные или лишние параметры;
- передачу `onItem` для не-потоковых методов (и отсутствие `onItem` для `stream: true`).

### Тест контракта в `pytest`

```python
from pathlib import Path
from pyferro2.rpc import export_rpc_typescript, verify_rpc_calls
from main import app


def test_rpc_contract() -> None:
    issues = verify_rpc_calls(app.router, Path("frontend/src"))
    assert issues == []

    dts_path = Path("frontend/src/lib/rpc-schema.d.ts")
    assert dts_path.read_text(encoding="utf-8") == export_rpc_typescript(app.router)
```

---

## 6. Антипаттерны (чего НЕ делать)

- **НЕ объявляйте** `@rpc_method` вне класса — имя обязано строиться из `ИмяКласса.имя_функции`.
- **НЕ используйте** `rpc.stream(...)` и прямой вызов `rpc("...")` — в `v2.3.2` они удалены; используйте только `rpc.call(method, params, options)`.
- **НЕ передавайте** строку метода в `createPaginator("Model.read")` — передавайте `(params) => rpc.call("Model.read", params)`.
- **НЕ добавляйте** `db: AsyncSession` в аргументы RPC-метода, если он не работает с БД.
- **НЕ дублируйте** флаги `is_admin`, `uid`, `login` — используйте канонические поля `SessionData` (`user_id`, `username`, `roles`, `permissions`, `is_admin`, `is_own_only`).
- **НЕ распаковывайте** `$tabular` повторно на клиенте поверх встроенного `rpc.js` — `rpc.call` уже делает `unpackTabular` автоматически.

---

## 7. Связанная документация (`v2.3`)

- [gui.md](./gui.md) — правила дизайн-системы, семантические токены, запрет `dark:` и хардкодных цветов.
- [nginx.md](./nginx.md) — проксирование WebSocket/RSGI, Fail-Fast загрузки и `X-Accel-Redirect`.
- [pagination.md](./pagination.md) — серверная пагинация `paginate_tabular` и клиентский `createPaginator`.
- [migrate_app_v2_3_1_to_v2_3_2.md](./migrate_app_v2_3_1_to_v2_3_2.md) — обновление существующих приложений с `v2.3.1` на `v2.3.2`.
