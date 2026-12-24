"""
Единая высокопроизводительная JSON-сериализация PyFerro 2.0 (`pyferro2/core/json.py`).

Обеспечивает безопасную сериализацию без потери точности:
- `Decimal` -> `str(val)` (никогда не `float`)
- `datetime` / `date` / `time` -> `.isoformat()`
- `UUID` -> `str(val)`
- `Enum` -> `val.value`
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

import orjson


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, (datetime, date, time)):
        return obj.isoformat()
    if isinstance(obj, UUID):
        return str(obj)
    if isinstance(obj, Enum):
        return obj.value
    raise TypeError(f"Type is not JSON serializable: {type(obj).__name__}")


def json_dumps(obj: Any, *, sort_keys: bool = False) -> bytes:
    """Сериализует объект в UTF-8 `bytes` через `orjson` с поддержкой `Decimal -> str`."""
    option = orjson.OPT_SORT_KEYS if sort_keys else 0
    return orjson.dumps(obj, default=_json_default, option=option)


def json_dumps_str(obj: Any, *, sort_keys: bool = False) -> str:
    """Сериализует объект в JSON-строку с поддержкой `Decimal -> str`."""
    return json_dumps(obj, sort_keys=sort_keys).decode("utf-8")
