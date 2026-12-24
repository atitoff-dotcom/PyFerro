"""
Плагин защиты от перебора паролей и брутфорса (`pyferro2/plugins/rate_limit.py`).

- Sliding window + экспоненциальный lockout по `(ip, username/email)` и отдельно по `ip`.
- Возвращает `RateLimitError` (`-32029`) с `retry_after`.
- `X-Forwarded-For` учитывается ТОЛЬКО если `scope.client` входит в `trusted_proxies`.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
import ipaddress
import time
from typing import TYPE_CHECKING, Any

from pyferro2.core.plugin import PluginAction, PyFerroPlugin, SettingField
from pyferro2.rpc.errors import ForbiddenError, RateLimitError, UnauthorizedError, ValidationError
from pyferro2.rpc.router import RpcContext

if TYPE_CHECKING:
    from pyferro2.server.app import PyFerroApp

_TARGET_METHODS = frozenset({"auth.login", "auth.register", "auth.verify_email_code"})


@dataclass(slots=True)
class _Bucket:
    attempts: deque[float] = field(default_factory=deque)
    blocked_until: float = 0.0
    strikes: int = 0


def _extract_xff(scope: Any) -> str:
    headers = getattr(scope, "headers", None)
    if headers is None and isinstance(scope, dict):
        headers = scope.get("headers")
    if headers is None:
        return ""
    if hasattr(headers, "get"):
        val = headers.get("x-forwarded-for") or headers.get("X-Forwarded-For")
        return str(val or "")
    if isinstance(headers, list):
        for k, v in headers:
            ks = k.decode("latin-1").lower() if isinstance(k, bytes) else str(k).lower()
            if ks == "x-forwarded-for":
                return v.decode("latin-1") if isinstance(v, bytes) else str(v)
    return ""


def _ip_in_trusted(ip_str: str, trusted: list[str]) -> bool:
    if not ip_str or not trusted:
        return False
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return ip_str in trusted
    for entry in trusted:
        token = entry.strip()
        if not token:
            continue
        try:
            if "/" in token:
                if addr in ipaddress.ip_network(token, strict=False):
                    return True
            elif addr == ipaddress.ip_address(token):
                return True
        except ValueError:
            if ip_str == token:
                return True
    return False


class LoginRateLimitPlugin(PyFerroPlugin):
    """Официальный плагин rate-limit / lockout для `auth.login` и регистрации."""

    name = "login_rate_limit"
    title = "Защита от брутфорса (Rate Limit)"
    description = "Sliding window + экспоненциальный lockout по (IP, логин) и по IP."
    settings_schema = (
        SettingField(
            name="max_attempts",
            type="int",
            label="Попыток на (IP, логин)",
            default=5,
            mode="live",
            min=1,
            max=100,
        ),
        SettingField(
            name="window_sec",
            type="int",
            label="Окно подсчёта (сек)",
            default=300,
            mode="live",
            min=10,
            max=86400,
        ),
        SettingField(
            name="lockout_sec",
            type="int",
            label="Базовый lockout (сек)",
            default=300,
            mode="live",
            min=10,
            max=86400,
        ),
        SettingField(
            name="ip_max_attempts",
            type="int",
            label="Попыток на IP",
            default=20,
            mode="live",
            min=1,
            max=1000,
        ),
        SettingField(
            name="trusted_proxies",
            type="list[str]",
            label="Доверенные прокси (IP/CIDR)",
            default=[],
            mode="restart",
        ),
    )

    def __init__(
        self,
        *,
        max_attempts: int = 5,
        window_sec: int = 300,
        lockout_sec: int = 300,
        ip_max_attempts: int = 20,
        trusted_proxies: list[str] | None = None,
        locked_fields: Iterable[str] | None = None,
    ) -> None:
        super().__init__(
            locked_fields=locked_fields,
            max_attempts=max_attempts,
            window_sec=window_sec,
            lockout_sec=lockout_sec,
            ip_max_attempts=ip_max_attempts,
            trusted_proxies=list(trusted_proxies or []),
        )
        self._pair_buckets: dict[tuple[str, str], _Bucket] = {}
        self._ip_buckets: dict[str, _Bucket] = {}
        self.blocked_total: int = 0
        self.actions = (
            PluginAction(
                name="reset_lockouts",
                label="Сбросить все блокировки",
                description="Очистить счётчики неудачных попыток и снять активные блокировки.",
                confirm="Сбросить все активные блокировки входа?",
                handler=self._action_reset_lockouts,
            ),
        )

    def resolve_client_ip(self, ctx: RpcContext) -> str:
        peer_ip = (ctx.client_ip or "").strip()
        trusted = list(self._settings.get("trusted_proxies") or [])
        if trusted and _ip_in_trusted(peer_ip, trusted):
            xff = _extract_xff(ctx.scope)
            if xff:
                first_ip = xff.split(",")[0].strip()
                if first_ip:
                    return first_ip
        return peer_ip or "unknown"

    @staticmethod
    def _extract_identifier(ctx: RpcContext) -> str:
        if isinstance(ctx.params, dict):
            raw = ctx.params.get("username") or ctx.params.get("email") or ""
            return str(raw).strip().lower()
        return ""

    def _prune(self, bucket: _Bucket, now: float, window: float) -> None:
        cutoff = now - window
        while bucket.attempts and bucket.attempts[0] <= cutoff:
            bucket.attempts.popleft()

    def _record_failure(self, bucket: _Bucket, now: float, max_attempts: int, window: float, base_lockout: float) -> None:
        self._prune(bucket, now, window)
        bucket.attempts.append(now)
        if len(bucket.attempts) >= max_attempts:
            bucket.strikes += 1
            factor = min(16, 2 ** (bucket.strikes - 1))
            bucket.blocked_until = now + (base_lockout * factor)
            bucket.attempts.clear()

    async def _before_rpc(self, ctx: RpcContext) -> None:
        if ctx.method_name not in _TARGET_METHODS:
            return
        now = time.monotonic()
        ip = self.resolve_client_ip(ctx)
        ident = self._extract_identifier(ctx)
        ctx.state["_rl_ip"] = ip
        ctx.state["_rl_ident"] = ident

        ip_bucket = self._ip_buckets.get(ip)
        if ip_bucket is not None and ip_bucket.blocked_until > now:
            retry_after = max(1, int(ip_bucket.blocked_until - now))
            self.blocked_total += 1
            raise RateLimitError(
                f"Слишком много попыток с вашего IP. Повторите через {retry_after} с.",
                data={"retry_after": retry_after},
            )

        if ident:
            pair_bucket = self._pair_buckets.get((ip, ident))
            if pair_bucket is not None and pair_bucket.blocked_until > now:
                retry_after = max(1, int(pair_bucket.blocked_until - now))
                self.blocked_total += 1
                raise RateLimitError(
                    f"Вход временно заблокирован. Повторите через {retry_after} с.",
                    data={"retry_after": retry_after},
                )

    async def _after_rpc(
        self,
        ctx: RpcContext,
        result: Any,
        error: BaseException | None,
        duration_ms: float,
    ) -> None:
        if ctx.method_name not in _TARGET_METHODS:
            return
        if isinstance(error, RateLimitError):
            return

        ip = ctx.state.get("_rl_ip") or self.resolve_client_ip(ctx)
        ident = ctx.state.get("_rl_ident") if "_rl_ident" in ctx.state else self._extract_identifier(ctx)
        now = time.monotonic()
        window = float(self._settings["window_sec"])
        base_lockout = float(self._settings["lockout_sec"])

        if error is None:
            if ident:
                self._pair_buckets.pop((ip, ident), None)
            return

        if isinstance(error, (UnauthorizedError, ValidationError, ForbiddenError)):
            ip_bucket = self._ip_buckets.setdefault(ip, _Bucket())
            self._record_failure(ip_bucket, now, int(self._settings["ip_max_attempts"]), window, base_lockout)
            if ident:
                pair_bucket = self._pair_buckets.setdefault((ip, ident), _Bucket())
                self._record_failure(pair_bucket, now, int(self._settings["max_attempts"]), window, base_lockout)

    def reset_all(self) -> int:
        count = len(self._pair_buckets) + len(self._ip_buckets)
        self._pair_buckets.clear()
        self._ip_buckets.clear()
        return count

    async def _action_reset_lockouts(self, app: PyFerroApp, params: dict[str, Any]) -> dict[str, Any]:
        return {"cleared_buckets": self.reset_all()}

    def setup(self, app: PyFerroApp) -> None:
        app.router.add_before_hook(self._before_rpc)
        app.router.add_after_hook(self._after_rpc)

    async def get_status(self, app: PyFerroApp) -> dict[str, Any]:
        now = time.monotonic()
        active_lockouts = sum(1 for b in self._pair_buckets.values() if b.blocked_until > now) + sum(
            1 for b in self._ip_buckets.values() if b.blocked_until > now
        )
        return {
            "active_lockouts": active_lockouts,
            "blocked_total": self.blocked_total,
            "tracked_keys": len(self._pair_buckets) + len(self._ip_buckets),
            "max_attempts": int(self._settings["max_attempts"]),
            "window_sec": int(self._settings["window_sec"]),
            "lockout_sec": int(self._settings["lockout_sec"]),
        }
