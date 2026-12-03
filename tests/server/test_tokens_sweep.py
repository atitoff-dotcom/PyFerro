"""Тесты выметания просроченных записей и предупреждения о dev-ключе в `TokenManager`."""

import logging
import time

import pytest

from pyferro2.core import USER_ROLE, SessionData
from pyferro2.server import TokenManager
from pyferro2.server.tokens import DEFAULT_DEV_SECRET_KEY

SECRET = "test-secret-key-at-least-32-bytes-long!"


def _sd(uid: int) -> SessionData:
    return SessionData(user_id=uid, username=f"u{uid}", roles=frozenset({USER_ROLE}))


class TestTokenSweep:
    def test_sweep_removes_expired_cache_entries(self) -> None:
        tm = TokenManager(secret_key=SECRET)
        expired = tm.issue_token(_sd(1), ttl_seconds=-10)
        alive = tm.issue_token(_sd(2))

        assert tm.sweep_expired() == 1
        assert expired not in tm._cache
        assert alive in tm._cache
        assert tm.resolve_token(alive) == _sd(2)

    def test_sweep_removes_expired_revoked_jtis_only(self) -> None:
        tm = TokenManager(secret_key=SECRET)
        old = tm.issue_token(_sd(1), ttl_seconds=60)
        fresh = tm.issue_token(_sd(2))
        tm.revoke_token(old)
        tm.revoke_token(fresh)
        assert len(tm._revoked_jtis) == 2

        # Спустя 2 минуты истёк только старый токен
        assert tm.sweep_expired(now=int(time.time()) + 120) == 1
        assert len(tm._revoked_jtis) == 1
        # Живая запись отзыва по-прежнему блокирует свежий токен
        assert tm.resolve_token(fresh) is None

    def test_revoke_token_cold_path_stores_exp(self) -> None:
        tm = TokenManager(secret_key=SECRET)
        token = tm.issue_token(_sd(1), ttl_seconds=60)
        exp = tm._cache[token][1]
        tm._cache.clear()
        tm.revoke_token(token)

        assert list(tm._revoked_jtis.values()) == [exp]
        assert tm.sweep_expired(now=exp) == 1
        assert not tm._revoked_jtis

    def test_sweep_removes_expired_revoked_users(self) -> None:
        tm = TokenManager(secret_key=SECRET, default_ttl=1000)
        token = tm.issue_token(_sd(5))
        tm.revoke_user(5)
        revoked_at = tm._revoked_users[5]

        # До истечения default_ttl запись отзыва сохраняется
        tm.sweep_expired(now=revoked_at + 999)
        assert 5 in tm._revoked_users
        tm._cache.clear()
        assert tm.resolve_token(token) is None

        tm.sweep_expired(now=revoked_at + 1000)
        assert 5 not in tm._revoked_users

    def test_resolve_and_revoke_work_after_sweep(self) -> None:
        tm = TokenManager(secret_key=SECRET)
        token = tm.issue_token(_sd(7))
        tm.sweep_expired()
        assert tm.resolve_token(token) == _sd(7)

        tm.revoke_user(7)
        assert tm.resolve_token(token) is None
        tm.sweep_expired()
        assert tm.resolve_token(token) is None

        new_token = tm.issue_token(_sd(7))
        assert tm.resolve_token(new_token) == _sd(7)

    def test_issue_token_triggers_sweep_by_interval(self) -> None:
        tm = TokenManager(secret_key=SECRET)
        expired = tm.issue_token(_sd(1), ttl_seconds=-10)
        tm._last_sweep -= 10_000

        tm.issue_token(_sd(2))
        assert expired not in tm._cache

    def test_issue_token_rejects_ttl_above_default(self) -> None:
        tm = TokenManager(secret_key=SECRET, default_ttl=100)
        with pytest.raises(ValueError):
            tm.issue_token(_sd(1), ttl_seconds=101)


class TestDefaultSecretWarning:
    def test_warns_on_default_dev_key(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.WARNING, logger="pyferro2.server.tokens"):
            TokenManager()
        assert any(r.levelno == logging.WARNING and "secret_key" in r.getMessage() for r in caplog.records)

    def test_no_warning_for_custom_key(self, caplog: pytest.LogCaptureFixture) -> None:
        assert SECRET != DEFAULT_DEV_SECRET_KEY
        with caplog.at_level(logging.WARNING, logger="pyferro2.server.tokens"):
            TokenManager(secret_key=SECRET)
        assert not caplog.records
