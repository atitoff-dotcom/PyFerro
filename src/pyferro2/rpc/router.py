"""
Диспетчер JSON-RPC 2.0, компилятор сигнатур, предкомпилированная валидация типов,
мультиретурн (`yield`) и проверка прав (`pyferro2/rpc/router.py`).
"""

from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Iterable, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import inspect
import logging
import math
import time
from types import UnionType
from typing import Any, Union, get_args, get_origin, get_type_hints
from uuid import UUID

import orjson
from sqlalchemy.ext.asyncio import AsyncSession

from pyferro2.cache.manager import (
    cache_manager,
    start_table_tracking,
    stop_table_tracking,
)
from pyferro2.core.constants import JsonRpcErrorCode
from pyferro2.core.idempotency import (
    IdempotencyStore,
    InMemoryIdempotencyStore,
    compute_params_hash,
)
from pyferro2.core.json import json_dumps
from pyferro2.core.session import Session
from pyferro2.core.session_data import SessionData
from pyferro2.core.tabular import apply_tabular_result
from pyferro2.db.engine import Database
from pyferro2.rpc.errors import (
    ConflictError,
    ForbiddenError,
    InvalidParamsError,
    MethodNotFoundError,
    RpcError,
    UnauthorizedError,
)

logger = logging.getLogger(__name__)

# Текущий RSGI scope активного RPC-вызова (для чтения/установки HTTP cookies в auth-плагинах)
current_rpc_scope: ContextVar[Any] = ContextVar("current_rpc_scope", default=None)

RpcHandler = Callable[..., Any]
ParamValidator = Callable[[Any, str], Any]


@dataclass(slots=True)
class RpcContext:
    """Контекст вызова RPC для лёгких хуков `before_rpc` / `after_rpc`."""

    method_name: str
    params: dict[str, Any] | list[Any] | None
    session: Session
    session_data: SessionData
    transport: str = "rpc"
    client_ip: str = ""
    scope: Any = None
    state: dict[str, Any] = field(default_factory=dict)


BeforeRpcHook = Callable[[RpcContext], Awaitable[None]]
AfterRpcHook = Callable[[RpcContext, Any, BaseException | None, float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class RpcMethodSpec:
    """
    Предкомпилированная спецификация RPC-метода.
    Создается один раз при старте сервера и используется для мгновенного вызова без рефлексии.
    """

    name: str
    handler: RpcHandler
    public: bool
    required_roles: frozenset[str] | None
    allowed_permissions: frozenset[str]
    is_stream: bool  # True, если функция использует мультиретурн (`yield`)
    tabular: bool  # True, если списки словарей автоматически сжимаются в $tabular

    # Имена аргументов для автоматического внедрения зависимостей (Smart DI)
    session_data_arg: str | None
    session_arg: str | None
    db_arg: str | None

    # Метаданные пользовательских аргументов (для валидации за O(1) без inspect)
    param_names: tuple[str, ...]
    allowed_params: frozenset[str]
    required_params: frozenset[str]
    accepts_kwargs: bool
    param_types: tuple[tuple[str, str], ...] = ()
    return_type: str = "any"
    param_validators: tuple[tuple[str, ParamValidator], ...] = ()


def _normalize_type_hint(hint: Any) -> str:
    """Нормализует Python-аннотацию типа в компактное строковое представление для схемы."""
    if hint is inspect.Parameter.empty or hint is Any:
        return "any"
    if hint is None or hint is type(None):
        return "null"
    if hint is bool:
        return "bool"
    if hint is int:
        return "int"
    if hint is float:
        return "float"
    if hint is Decimal:
        return "decimal"
    if hint is str or hint is UUID or hint is datetime or hint is date:
        return "str"

    origin = get_origin(hint)
    if origin is Union or isinstance(hint, UnionType):
        parts: list[str] = []
        for arg in get_args(hint):
            norm = _normalize_type_hint(arg)
            if norm not in parts:
                parts.append(norm)
        if not parts:
            return "any"
        if len(parts) == 1:
            return parts[0]
        return " | ".join(parts)

    if origin in (AsyncIterator, AsyncGenerator):
        args = get_args(hint)
        return _normalize_type_hint(args[0]) if args else "any"

    if origin in (list, tuple, set, frozenset, Sequence) or hint in (list, tuple, set, frozenset, Sequence):
        return "list"
    if origin in (dict, Mapping) or hint in (dict, Mapping):
        return "dict"

    if isinstance(hint, type):
        if issubclass(hint, bool):
            return "bool"
        if issubclass(hint, int):
            return "int"
        if issubclass(hint, float):
            return "float"
        if issubclass(hint, Decimal):
            return "decimal"
        if issubclass(hint, (str, UUID, datetime, date)):
            return "str"
        if issubclass(hint, (list, tuple, set, frozenset, Sequence)):
            return "list"
        if issubclass(hint, (dict, Mapping)):
            return "dict"

    return "any"


def _validate_none(value: Any, name: str) -> None:
    if value is not None:
        raise InvalidParamsError(f"Параметр '{name}' должен быть null")
    return None


def _validate_bool(value: Any, name: str) -> bool:
    if type(value) is not bool:
        raise InvalidParamsError(f"Параметр '{name}' должен иметь тип bool")
    return value


def _validate_int(value: Any, name: str) -> int:
    if type(value) is not int:
        raise InvalidParamsError(f"Параметр '{name}' должен иметь тип int")
    return value


def _validate_float(value: Any, name: str) -> float:
    if type(value) not in (int, float):
        raise InvalidParamsError(f"Параметр '{name}' должен иметь тип float")
    fval = float(value)
    if not math.isfinite(fval):
        raise InvalidParamsError(f"Параметр '{name}' должен быть конечным числом")
    return fval


def _validate_decimal(value: Any, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise InvalidParamsError(f"Параметр '{name}' должен быть Decimal (str, int или Decimal, не float/bool)")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, (str, int)):
        try:
            dec = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise InvalidParamsError(f"Параметр '{name}' не является корректным Decimal") from exc
    else:
        raise InvalidParamsError(f"Параметр '{name}' должен иметь тип Decimal")
    if not dec.is_finite():
        raise InvalidParamsError(f"Параметр '{name}' должен быть конечным числом Decimal")
    return dec


def _validate_str(value: Any, name: str) -> str:
    if type(value) is not str:
        raise InvalidParamsError(f"Параметр '{name}' должен иметь тип str")
    return value


def _validate_uuid(value: Any, name: str) -> UUID:
    if isinstance(value, UUID):
        return value
    if type(value) is str:
        try:
            return UUID(value)
        except ValueError as exc:
            raise InvalidParamsError(f"Параметр '{name}' не является корректным UUID") from exc
    raise InvalidParamsError(f"Параметр '{name}' должен иметь тип UUID")


def _validate_datetime(value: Any, name: str) -> datetime:
    if isinstance(value, datetime):
        return value
    if type(value) is str:
        try:
            return datetime.fromisoformat(value)
        except ValueError as exc:
            raise InvalidParamsError(f"Параметр '{name}' не является корректной датой/временем ISO-8601") from exc
    raise InvalidParamsError(f"Параметр '{name}' должен иметь тип datetime")


def _validate_date(value: Any, name: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if type(value) is str:
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise InvalidParamsError(f"Параметр '{name}' не является корректной датой ISO-8601") from exc
    raise InvalidParamsError(f"Параметр '{name}' должен иметь тип date")


def _compile_param_validator(hint: Any) -> ParamValidator | None:
    """Компилирует строгий runtime-валидатор из type hint ровно 1 раз при старте."""
    if hint is inspect.Parameter.empty or hint is Any:
        return None
    if hint is None or hint is type(None):
        return _validate_none
    if hint is bool:
        return _validate_bool
    if hint is int:
        return _validate_int
    if hint is float:
        return _validate_float
    if hint is Decimal:
        return _validate_decimal
    if hint is str:
        return _validate_str
    if hint is UUID:
        return _validate_uuid
    if hint is datetime:
        return _validate_datetime
    if hint is date:
        return _validate_date

    origin = get_origin(hint)
    if origin is Union or isinstance(hint, UnionType):
        branch_validators: list[ParamValidator] = []
        allows_none = False
        for arg in get_args(hint):
            if arg is None or arg is type(None):
                allows_none = True
                continue
            v = _compile_param_validator(arg)
            if v is None:
                return None
            branch_validators.append(v)

        def _validate_union(value: Any, name: str) -> Any:
            if value is None and allows_none:
                return None
            for validator in branch_validators:
                try:
                    return validator(value, name)
                except InvalidParamsError:
                    continue
            raise InvalidParamsError(f"Параметр '{name}' не соответствует допустимым типам")

        return _validate_union

    if origin in (list, Sequence) or hint is list or hint is Sequence:
        args = get_args(hint)
        elem_validator = _compile_param_validator(args[0]) if args else None

        def _validate_list(value: Any, name: str) -> list[Any]:
            if not isinstance(value, list):
                raise InvalidParamsError(f"Параметр '{name}' должен иметь тип list")
            if elem_validator is None:
                return value
            return [elem_validator(item, f"{name}[{i}]") for i, item in enumerate(value)]

        return _validate_list

    if origin in (dict, Mapping) or hint is dict or hint is Mapping:
        args = get_args(hint)
        key_validator = _compile_param_validator(args[0]) if len(args) == 2 else None
        val_validator = _compile_param_validator(args[1]) if len(args) == 2 else None

        def _validate_dict(value: Any, name: str) -> dict[Any, Any]:
            if not isinstance(value, dict):
                raise InvalidParamsError(f"Параметр '{name}' должен иметь тип dict")
            if key_validator is None and val_validator is None:
                return value
            out: dict[Any, Any] = {}
            for k, v in value.items():
                nk = key_validator(k, f"{name}.<key>") if key_validator is not None else k
                nv = val_validator(v, f"{name}[{k!r}]") if val_validator is not None else v
                out[nk] = nv
            return out

        return _validate_dict

    return None


def check_rpc_access(spec: RpcMethodSpec, session_data: SessionData) -> bool:
    """
    Прозрачная проверка прав доступа к RPC-методу (100% в оперативной памяти за O(1)):

    1. Публичный метод (`public=True`) или Главный администратор (`is_admin`) -> доступ открыт.
    2. Если указан `required_roles` и есть пересечение с `session_data.roles` -> доступ открыт.
    3. Если метод допускает проверку по матрице прав (`allowed_permissions`: `X.y` или `X.y_own`) ->
       проверяется пересечение с `session_data.permissions`.
    """
    if spec.public or session_data.is_admin:
        return True

    if spec.required_roles is not None and not session_data.roles.isdisjoint(spec.required_roles):
        return True

    if spec.allowed_permissions:
        return not session_data.permissions.isdisjoint(spec.allowed_permissions)

    return False


def _resolve_method_name(fn: RpcHandler) -> str:
    """
    Вычисляет имя метода `Плашка.метод` напрямую из структуры кода Python.
    RPC-метод обязан быть объявлен внутри класса (например: `class Note: @rpc_method async def call(...)`).
    Имя метода всегда формируется строго как `ИмяКласса.имя_функции`.
    """
    qual_parts = fn.__qualname__.split(".")
    if len(qual_parts) >= 2 and qual_parts[-2] != "<locals>":
        return f"{qual_parts[-2]}.{qual_parts[-1]}"
    raise TypeError(
        f"RPC-метод '{fn.__name__}' должен быть объявлен внутри класса "
        f"(например: 'class MyService: @rpc_method async def {fn.__name__}(...):')"
    )


def _compile_method_spec(
    fn: RpcHandler,
    *,
    role: Iterable[str] | str | None = None,
    public: bool = False,
    allow_permissions: bool | None = None,
    tabular: bool = False,
) -> RpcMethodSpec:
    """
    Инспектирует сигнатуру функции ровно 1 раз при регистрации и компилирует `RpcMethodSpec`.
    Поддерживает как обычные корутины (`return`), так и асинхронные генераторы (`yield` мультиретурн).
    """
    is_coro = inspect.iscoroutinefunction(fn)
    is_async_gen = inspect.isasyncgenfunction(fn)
    if not (is_coro or is_async_gen):
        raise TypeError(
            f"RPC-метод '{fn.__name__}' должен быть асинхронной функцией (async def с return или yield)"
        )

    method_name = _resolve_method_name(fn)

    if role is not None:
        if isinstance(role, str):
            req_roles: frozenset[str] | None = frozenset({role})
        else:
            req_roles = frozenset(str(r) for r in role)
    else:
        req_roles = None

    has_perms = (
        allow_permissions
        if allow_permissions is not None
        else (not public and req_roles is None)
    )
    allowed_perms: frozenset[str] = (
        frozenset({method_name, f"{method_name}_own"}) if has_perms else frozenset()
    )

    sig = inspect.signature(fn)
    try:
        type_hints = get_type_hints(fn)
    except Exception:
        type_hints = {}

    session_data_arg: str | None = None
    session_arg: str | None = None
    db_arg: str | None = None

    param_names: list[str] = []
    param_types: list[tuple[str, str]] = []
    param_validators: list[tuple[str, ParamValidator]] = []
    required_params: set[str] = set()
    accepts_kwargs = False

    for param_name, param in sig.parameters.items():
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            accepts_kwargs = True
            continue
        if param.kind == inspect.Parameter.VAR_POSITIONAL:
            raise TypeError(
                f"RPC-метод '{method_name}' не должен использовать *args, объявите явные аргументы"
            )

        hint = type_hints.get(param_name, param.annotation)

        # Распознаем зависимости фреймворка по типу или каноническому имени аргумента
        if hint is SessionData or param_name == "session_data":
            session_data_arg = param_name
        elif hint is Session or param_name == "session":
            session_arg = param_name
        elif hint is AsyncSession or param_name == "db":
            db_arg = param_name
        else:
            param_names.append(param_name)
            param_types.append((param_name, _normalize_type_hint(hint)))
            validator = _compile_param_validator(hint)
            if validator is not None:
                param_validators.append((param_name, validator))
            if param.default is inspect.Parameter.empty:
                required_params.add(param_name)

    return_hint = type_hints.get("return", sig.return_annotation)

    return RpcMethodSpec(
        name=method_name,
        handler=fn,
        public=bool(public),
        required_roles=req_roles,
        allowed_permissions=allowed_perms,
        is_stream=is_async_gen,
        tabular=bool(tabular),
        session_data_arg=session_data_arg,
        session_arg=session_arg,
        db_arg=db_arg,
        param_names=tuple(param_names),
        allowed_params=frozenset(param_names),
        required_params=frozenset(required_params),
        accepts_kwargs=accepts_kwargs,
        param_types=tuple(param_types),
        return_type=_normalize_type_hint(return_hint),
        param_validators=tuple(param_validators),
    )


def _bind_user_params(
    spec: RpcMethodSpec,
    raw_params: dict[str, Any] | list[Any] | None,
    *,
    validate_types: bool = False,
) -> dict[str, Any]:
    """
    Быстро связывает входные параметры JSON-RPC (`dict`, `list` или `None`)
    с аргументами функции по предкомпилированному `RpcMethodSpec`.
    При `validate_types=True` применяет предкомпилированные валидаторы типов.
    """
    if raw_params is None:
        bound: dict[str, Any] = {}
    elif type(raw_params) is dict:
        if not spec.accepts_kwargs:
            extra_keys = raw_params.keys() - spec.allowed_params
            if extra_keys:
                raise InvalidParamsError(
                    f"Неизвестные параметры для '{spec.name}': {', '.join(sorted(extra_keys))}"
                )
        bound = dict(raw_params)
    elif type(raw_params) is list:
        if len(raw_params) > len(spec.param_names):
            raise InvalidParamsError(
                f"Метод '{spec.name}' принимает максимум {len(spec.param_names)} аргументов, "
                f"передано: {len(raw_params)}"
            )
        bound = dict(zip(spec.param_names, raw_params))
    else:
        raise InvalidParamsError("Поле 'params' должно быть объектом (dict) или массивом (list)")

    missing = spec.required_params - bound.keys()
    if missing:
        raise InvalidParamsError(
            f"Пропущены обязательные параметры для '{spec.name}': {', '.join(sorted(missing))}"
        )

    if validate_types and spec.param_validators:
        for param_name, validator in spec.param_validators:
            if param_name in bound:
                bound[param_name] = validator(bound[param_name], param_name)

    return bound


class RpcRouter:
    """
    Скоростной реестр и диспетчер методов JSON-RPC 2.0.
    Хранит методы в плоском C-хеш-словаре для мгновенного поиска O(1).
    """

    __slots__ = ("_methods", "validate_types", "idempotency_store", "_before_hooks", "_after_hooks")

    def __init__(
        self,
        *,
        validate_types: bool = False,
        idempotency_store: IdempotencyStore | None = None,
    ) -> None:
        self._methods: dict[str, RpcMethodSpec] = {}
        self.validate_types: bool = bool(validate_types)
        self.idempotency_store: IdempotencyStore = (
            idempotency_store if idempotency_store is not None else InMemoryIdempotencyStore()
        )
        self._before_hooks: list[BeforeRpcHook] = []
        self._after_hooks: list[AfterRpcHook] = []

    def add_before_hook(self, hook: BeforeRpcHook) -> None:
        """Регистрирует лёгкий `before_rpc(ctx)` хук."""
        self._before_hooks.append(hook)

    def add_after_hook(self, hook: AfterRpcHook) -> None:
        """Регистрирует лёгкий `after_rpc(ctx, result, error, duration_ms)` хук."""
        self._after_hooks.append(hook)

    async def _run_before_hooks(self, ctx: RpcContext) -> None:
        for hook in self._before_hooks:
            await hook(ctx)

    async def _run_after_hooks(
        self,
        ctx: RpcContext,
        result: Any,
        error: BaseException | None,
        duration_ms: float,
    ) -> None:
        for hook in self._after_hooks:
            try:
                await hook(ctx, result, error, duration_ms)
            except Exception:
                logger.exception("Error in after_rpc hook for method '%s'", ctx.method_name)

    @property
    def methods(self) -> dict[str, RpcMethodSpec]:
        """Возвращает словарь всех зарегистрированных спецификаций методов."""
        return self._methods

    def business_methods(self) -> list[str]:
        """
        Возвращает отсортированный список всех прикладных методов (`Плашка.метод`),
        которые отображаются в матрице прав `/pyferro_admin`.
        """
        return sorted(
            spec.name for spec in self._methods.values() if spec.allowed_permissions
        )

    def export_schema(self) -> dict[str, dict[str, Any]]:
        """
        Возвращает детерминированную (отсортированную по имени) схему всех
        зарегистрированных RPC-методов без рефлексии в рантайме.
        """
        schema: dict[str, dict[str, Any]] = {}
        for name in sorted(self._methods):
            spec = self._methods[name]
            schema[name] = {
                "params": list(spec.param_names),
                "required": sorted(spec.required_params),
                "param_types": dict(spec.param_types),
                "return_type": spec.return_type,
                "accepts_kwargs": spec.accepts_kwargs,
                "tabular": spec.tabular,
                "is_stream": spec.is_stream,
                "public": spec.public,
            }
        return schema

    def get_spec(self, method_name: str) -> RpcMethodSpec | None:
        """Мгновенно возвращает спецификацию метода по имени за O(1)."""
        return self._methods.get(method_name)

    def include(self, other: RpcRouter) -> None:
        """Включает методы из другого роутера в текущий (без перезаписи уже существующих)."""
        for name, spec in other.methods.items():
            self._methods.setdefault(name, spec)

    def rpc_method(
        self,
        fn: RpcHandler | None = None,
        *,
        role: Iterable[str] | str | None = None,
        public: bool = False,
        allow_permissions: bool | None = None,
        tabular: bool = False,
    ) -> Any:
        """
        Универсальный декоратор регистрации RPC-метода (поддерживает `return`, мультиретурн `yield` и `tabular=True`).
        Имя метода (`Плашка.метод`) определяется автоматически из имени класса/модуля и функции.
        """
        def _decorator(func: RpcHandler) -> RpcHandler:
            spec = _compile_method_spec(
                func,
                role=role,
                public=public,
                allow_permissions=allow_permissions,
                tabular=tabular,
            )
            func.__rpc_spec__ = spec  # type: ignore[attr-defined]
            self._methods[spec.name] = spec
            return func

        if fn is not None:
            return _decorator(fn)
        return _decorator

    def check_access(self, method_name: str, session_data: SessionData) -> bool:
        """
        Проверяет, разрешён ли метод для данного паспорта (`SessionData`), не вызывая обработчик.
        Используется для верификации матрицы прав (`admin.verify_access`).
        """
        spec = self._methods.get(method_name)
        if spec is None:
            raise MethodNotFoundError(f"Метод '{method_name}' не зарегистрирован")
        return check_rpc_access(spec, session_data)

    def _prepare_call(
        self,
        method_name: str,
        session: Session,
        params: dict[str, Any] | list[Any] | None,
    ) -> tuple[RpcMethodSpec, dict[str, Any]]:
        """Проверяет существование метода, права доступа и связывает аргументы."""
        spec = self._methods.get(method_name)
        if spec is None:
            raise MethodNotFoundError(f"Метод '{method_name}' не зарегистрирован")

        if not check_rpc_access(spec, session.data):
            if session.data.is_guest:
                raise UnauthorizedError()
            raise ForbiddenError()

        call_kwargs = _bind_user_params(spec, params, validate_types=self.validate_types)
        if spec.session_data_arg is not None:
            call_kwargs[spec.session_data_arg] = session.data
        if spec.session_arg is not None:
            call_kwargs[spec.session_arg] = session

        return spec, call_kwargs

    async def stream(
        self,
        method_name: str,
        session: Session,
        params: dict[str, Any] | list[Any] | None = None,
        *,
        db: Database | AsyncSession | None = None,
    ) -> AsyncIterator[Any]:
        """
        Выполняет мультиретурн-метод (`async def ... yield`) и отдает поток значений.
        Если в процессе работы у сессии запрошен дисконнект (`session.is_closing`),
        аккуратно закрывает генератор через `await gen.aclose()`.
        """
        spec, call_kwargs = self._prepare_call(method_name, session, params)

        if not spec.is_stream:
            yield await self.call(method_name, session, params, db=db)
            return

        if spec.db_arg is not None:
            if isinstance(db, AsyncSession):
                call_kwargs[spec.db_arg] = db
                gen = spec.handler(**call_kwargs)
                try:
                    async for item in gen:
                        if session.is_closing:
                            break
                        yield apply_tabular_result(item) if spec.tabular else item
                finally:
                    await gen.aclose()
                return
            if isinstance(db, Database):
                async with db.session() as db_sess:
                    call_kwargs[spec.db_arg] = db_sess
                    gen = spec.handler(**call_kwargs)
                    try:
                        async for item in gen:
                            if session.is_closing:
                                break
                            yield apply_tabular_result(item) if spec.tabular else item
                    finally:
                        await gen.aclose()
                return
            raise RpcError(
                f"Метод '{spec.name}' требует базу данных ('{spec.db_arg}: AsyncSession'), но соединение не передано"
            )

        gen = spec.handler(**call_kwargs)
        try:
            async for item in gen:
                if session.is_closing:
                    break
                yield apply_tabular_result(item) if spec.tabular else item
        finally:
            await gen.aclose()

    async def call(
        self,
        method_name: str,
        session: Session,
        params: dict[str, Any] | list[Any] | None = None,
        *,
        db: Database | AsyncSession | None = None,
        _skip_hooks: bool = False,
        transport: str = "rpc",
        client_ip: str = "",
        scope: Any = None,
    ) -> Any:
        """
        Выполняет обычный атомарный (`return`) RPC-метод (или собирает поток `yield` в список).
        """
        has_hooks = not _skip_hooks and bool(self._before_hooks or self._after_hooks)
        ctx: RpcContext | None = None
        start_ts = 0.0
        result: Any = None
        caught_err: BaseException | None = None

        if has_hooks:
            ctx = RpcContext(
                method_name=method_name,
                params=params,
                session=session,
                session_data=session.data,
                transport=transport,
                client_ip=client_ip,
                scope=scope,
            )
            start_ts = time.perf_counter()

        scope_tok = current_rpc_scope.set(scope) if scope is not None else None
        try:
            if ctx is not None and self._before_hooks:
                await self._run_before_hooks(ctx)

            spec, call_kwargs = self._prepare_call(method_name, session, params)

            if spec.is_stream:
                items: list[Any] = []
                async for item in self.stream(method_name, session, params, db=db):
                    items.append(item)
                result = items
                return result

            session.begin_rpc()
            try:
                if spec.db_arg is not None:
                    if isinstance(db, AsyncSession):
                        call_kwargs[spec.db_arg] = db
                        res = await spec.handler(**call_kwargs)
                    elif isinstance(db, Database):
                        async with db.session() as db_sess:
                            call_kwargs[spec.db_arg] = db_sess
                            res = await spec.handler(**call_kwargs)
                    else:
                        raise RpcError(
                            f"Метод '{spec.name}' требует базу данных ('{spec.db_arg}: AsyncSession'), но соединение не передано"
                        )
                else:
                    res = await spec.handler(**call_kwargs)
                if spec.tabular:
                    res = apply_tabular_result(res)
                result = res
                return res
            finally:
                await session.end_rpc()
        except BaseException as exc:
            caught_err = exc
            raise
        finally:
            if scope_tok is not None:
                current_rpc_scope.reset(scope_tok)
            if ctx is not None and self._after_hooks:
                duration_ms = (time.perf_counter() - start_ts) * 1000.0
                await self._run_after_hooks(ctx, result, caught_err, duration_ms)

    async def handle_packet(
        self,
        packet: dict[str, Any],
        session: Session,
        *,
        db: Database | AsyncSession | None = None,
        transport: str = "rpc",
        client_ip: str = "",
        scope: Any = None,
    ) -> bytes | None:
        """
        Выполняет валидированный пакет JSON-RPC 2.0 (словарь) с поддержкой L1-кеша,
        ETag (`$if_none_match` / `$not_modified`), авто-трекинга таблиц, независимого `$idempotency_key`
        и лёгких хуков `before_rpc` / `after_rpc` (0 оверхеда при пустых списках хуков).
        """
        method_name = packet.get("method")
        is_notification = "id" not in packet
        req_id = packet.get("id")

        if type(method_name) is not str or not method_name:
            return encode_error(req_id, JsonRpcErrorCode.INVALID_REQUEST, "Отсутствует строковое поле 'method'")

        raw_params = packet.get("params")
        if_none_match = packet.get("$if_none_match")
        idempotency_key = packet.get("$idempotency_key")
        idem_active = False
        idem_user_id = session.data.user_id

        has_hooks = bool(self._before_hooks or self._after_hooks)
        ctx: RpcContext | None = None
        start_ts = 0.0
        result: Any = None
        caught_err: BaseException | None = None

        if has_hooks:
            ctx = RpcContext(
                method_name=method_name,
                params=raw_params,
                session=session,
                session_data=session.data,
                transport=transport,
                client_ip=client_ip,
                scope=scope,
            )
            start_ts = time.perf_counter()

        scope_tok = current_rpc_scope.set(scope) if scope is not None else None
        try:
            if ctx is not None and self._before_hooks:
                await self._run_before_hooks(ctx)

            if isinstance(idempotency_key, str) and idempotency_key:
                self._prepare_call(method_name, session, raw_params)
                params_hash = compute_params_hash(raw_params)
                acq = await self.idempotency_store.acquire(
                    idem_user_id,
                    method_name,
                    idempotency_key,
                    params_hash,
                )
                if acq.status == "completed":
                    result = acq.result
                    if is_notification:
                        return None
                    return json_dumps({
                        "jsonrpc": "2.0",
                        "result": acq.result,
                        "id": req_id,
                    })
                if acq.status == "pending":
                    raise ConflictError(
                        "Запрос с таким '$idempotency_key' уже выполняется"
                    )
                if acq.status == "mismatch":
                    raise InvalidParamsError(
                        "Повторное использование '$idempotency_key' с другими параметрами запрещено"
                    )
                idem_active = True

            if not idem_active:
                rule = cache_manager.get_rule(method_name)
                if rule is not None and rule.cache_enabled and not is_notification:
                    spec, _ = self._prepare_call(method_name, session, raw_params)
                    if not spec.is_stream:
                        scope_name = (
                            "public"
                            if (spec.public and spec.session_data_arg is None and spec.session_arg is None)
                            else "user"
                        )
                        cache_key = cache_manager.build_cache_key(
                            method_name, scope_name, session.data.user_id, raw_params
                        )
                        entry = cache_manager.get_entry(cache_key)
                        if entry is None:
                            tracked_tables, token = start_table_tracking()
                            try:
                                result = await self.call(
                                    method_name, session, raw_params, db=db, _skip_hooks=True
                                )
                            finally:
                                stop_table_tracking(token)
                            entry = cache_manager.put_entry(
                                cache_key=cache_key,
                                method_name=method_name,
                                scope=scope_name,
                                user_id=session.data.user_id,
                                result=result,
                                tables=tracked_tables,
                                ttl_sec=rule.ttl_sec,
                            )

                        result = entry.result
                        cache_meta = {
                            "etag": entry.etag,
                            "scope": scope_name,
                            "strategy": rule.strategy,
                            "ttl": rule.ttl_sec,
                            "prefetch_media": rule.prefetch_media,
                            "epoch": cache_manager.config.cache_epoch,
                        }
                        if isinstance(if_none_match, str) and if_none_match == entry.etag:
                            cache_manager.not_modified_hits += 1
                            return json_dumps({
                                "jsonrpc": "2.0",
                                "result": {"$not_modified": True},
                                "$cache": cache_meta,
                                "id": req_id,
                            })

                        return json_dumps({
                            "jsonrpc": "2.0",
                            "result": entry.result,
                            "$cache": cache_meta,
                            "id": req_id,
                        })

            try:
                result = await self.call(
                    method_name, session, raw_params, db=db, _skip_hooks=True
                )
            except BaseException:
                if idem_active:
                    await self.idempotency_store.fail(idem_user_id, method_name, idempotency_key)
                    idem_active = False
                raise

            if idem_active:
                await self.idempotency_store.complete(idem_user_id, method_name, idempotency_key, result)
                idem_active = False
        except RpcError as rpc_err:
            caught_err = rpc_err
            if is_notification:
                return None
            return encode_error(req_id, rpc_err.code, rpc_err.message, rpc_err.data)
        except Exception as exc:
            caught_err = exc
            logger.exception("Unhandled exception in RPC method '%s'", method_name)
            if is_notification:
                return None
            return encode_error(req_id, JsonRpcErrorCode.INTERNAL_ERROR, "Внутренняя ошибка сервера")
        finally:
            if scope_tok is not None:
                current_rpc_scope.reset(scope_tok)
            if ctx is not None and self._after_hooks:
                duration_ms = (time.perf_counter() - start_ts) * 1000.0
                await self._run_after_hooks(ctx, result, caught_err, duration_ms)

        if is_notification:
            return None

        return json_dumps({
            "jsonrpc": "2.0",
            "result": result,
            "id": req_id,
        })

    async def handle_raw(
        self,
        raw_payload: bytes | str,
        session: Session,
        *,
        db: Database | AsyncSession | None = None,
        transport: str = "rpc",
        client_ip: str = "",
        scope: Any = None,
    ) -> bytes | None:
        """
        Принимает сырой JSON-RPC 2.0 пакет (`bytes` или `str`), парсит через `orjson`,
        вызывает метод и возвращает готовые `bytes` ответа (или `None` для уведомлений без `id`).
        """
        try:
            packet = orjson.loads(raw_payload)
        except Exception:
            return encode_error(None, JsonRpcErrorCode.PARSE_ERROR, "Ошибка разбора JSON")

        if type(packet) is not dict or packet.get("jsonrpc") != "2.0":
            req_id = packet.get("id") if type(packet) is dict else None
            return encode_error(req_id, JsonRpcErrorCode.INVALID_REQUEST, "Некорректный пакет JSON-RPC 2.0")

        return await self.handle_packet(
            packet, session, db=db, transport=transport, client_ip=client_ip, scope=scope
        )


def encode_error(
    req_id: Any,
    code: int,
    message: str,
    data: Any = None,
) -> bytes:
    """Сериализует ошибку JSON-RPC 2.0 в `bytes` через `json_dumps`."""
    err_obj: dict[str, Any] = {
        "code": int(code),
        "message": message,
    }
    if data is not None:
        err_obj["data"] = data
    return json_dumps({
        "jsonrpc": "2.0",
        "error": err_obj,
        "id": req_id,
    })


# Глобальный роутер по умолчанию и удобный алиас декоратора
default_router = RpcRouter()
rpc_method = default_router.rpc_method
