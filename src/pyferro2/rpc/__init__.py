"""
Подсистема JSON-RPC 2.0: роутер, декоратор `@rpc_method`, O(1) проверка доступа и исключения (`pyferro2/rpc/`).
"""

from pyferro2.rpc.contract import (
    RpcContractIssue,
    export_rpc_typescript,
    verify_rpc_calls,
)
from pyferro2.rpc.errors import (
    ConflictError,
    ForbiddenError,
    InvalidParamsError,
    MethodNotFoundError,
    NotFoundError,
    RateLimitError,
    RpcError,
    UnauthorizedError,
    ValidationError,
)
from pyferro2.rpc.router import (
    AfterRpcHook,
    BeforeRpcHook,
    RpcContext,
    RpcMethodSpec,
    RpcRouter,
    check_rpc_access,
    default_router,
    rpc_method,
)

__all__ = [
    "RpcRouter",
    "RpcMethodSpec",
    "RpcContext",
    "BeforeRpcHook",
    "AfterRpcHook",
    "RpcContractIssue",
    "default_router",
    "rpc_method",
    "check_rpc_access",
    "export_rpc_typescript",
    "verify_rpc_calls",
    "RpcError",
    "UnauthorizedError",
    "ForbiddenError",
    "ConflictError",
    "RateLimitError",
    "MethodNotFoundError",
    "InvalidParamsError",
    "ValidationError",
    "NotFoundError",
]
