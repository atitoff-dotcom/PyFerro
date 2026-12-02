# 🏛️ PyFerro Project Rules & Architecture Guidelines

### 📜 Инварианты архитектуры (для любой версии)
* **Миграции БД (`x.Y.0`):** Каждый минорный/мажорный релиз со схемными изменениями обязан содержать миграцию в `src/pyferro2/migrations/`.
* **Zero-Paranoia & Boundary Defense:** Валидация выполняется строго один раз на внешней границе; внутри доверенного контура доверяем типам и контрактам.
* **Zero Runtime Reflection & O(1) Hot Path:** `inspect.signature` и `sqlalchemy.inspect` вызываются только при старте; проверка прав — в памяти (`frozenset`); `db: AsyncSession` открывается лениво (только если объявлена в сигнатуре).
* **Единый канонический API (No Synonyms / No Zoo):** Один способ для каждого действия — единственный транспорт `rpc.call(...)`, методы строго внутри класса `Плашка.метод`, канонические поля `SessionData` (`user_id`, `username`, `roles`, `permissions`).
* **Чистое ядро без лишних зависимостей:** Новые runtime-зависимости в `pyproject.toml` только по согласованию; CLI/проверки и тулинг пишутся на stdlib или выносятся в `optional-dependencies`.
* **Структура документации и релизов:**
  - В корне репозитория хранятся **только** `README.md` и `GEMINI.md` (новые `.md` в корень не добавляются).
  - На каждый минорный/мажорный релиз (`x.Y.0` / `X.0.0`) создаётся самодостаточный снимок `docs/vX_Y/` (`create_app_vX_Y_0.md`, `migrate_app_vPREV_to_vX_Y_0.md`, `gui.md`, `nginx.md`, `pagination.md`) и обновляются ссылки в `README.md`.
  - На каждый патч-релиз (`x.Y.Z`) внутри `docs/vX_Y/` добавляются `create_app_vX_Y_Z.md` и `migrate_app_vPREV_to_vX_Y_Z.md` (и обновляются затронутые гайды в этой же папке).
  - Все версии `docs/vX_Y/` сохраняются в репозитории как история и **не** упаковываются в wheel-пакет.
* **Проверка перед коммитом/релизом:** Запускать `pytest`; при правках `frontend/src/` выполнять `npm run build`, а перед сборкой wheel для PyPI синхронизировать `frontend/dist` → `src/pyferro2/frontend/dist`.
