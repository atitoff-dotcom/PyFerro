"""
Модуль отправки почты (SMTP) и управления кодами подтверждения email.

Без сторонних библиотек: использует встроенный `smtplib` + `ssl` + `asyncio.to_thread`.
Хранилище `EmailVerificationStore` хранит только `password_hash`, сравнивает коды через
`hmac.compare_digest` и автоматически очищает протухшие записи.
"""

import asyncio
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import hmac
import logging
import secrets
import smtplib
import ssl
from typing import Any

from pyferro2.auth.passwords import hash_password

logger = logging.getLogger("pyferro2.oauth.mailer")


def _send_smtp_sync(
    host: str,
    port: int,
    user: str,
    password: str,
    to_email: str,
    subject: str,
    html_content: str,
    from_email: str = "",
    use_ssl: bool = False,
    timeout: float = 12.0,
) -> None:
    sender = from_email or user
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email

    msg.attach(MIMEText(html_content, "html", "utf-8"))

    context = ssl.create_default_context()

    if use_ssl or port == 465:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=timeout) as server:
            if user and password:
                server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=timeout) as server:
            server.ehlo()
            try:
                server.starttls(context=context)
                server.ehlo()
            except smtplib.SMTPNotSupportedError:
                pass  # Сервер без TLS (локальный relay)
            if user and password:
                server.login(user, password)
            server.send_message(msg)


async def send_email(
    host: str,
    port: int,
    user: str,
    password: str,
    to_email: str,
    subject: str,
    html_content: str,
    from_email: str = "",
    use_ssl: bool = False,
    timeout: float = 12.0,
) -> None:
    """Асинхронная отправка письма через SMTP в отдельном потоке."""
    await asyncio.to_thread(
        _send_smtp_sync,
        host=host,
        port=port,
        user=user,
        password=password,
        to_email=to_email,
        subject=subject,
        html_content=html_content,
        from_email=from_email,
        use_ssl=use_ssl,
        timeout=timeout,
    )


class EmailVerificationStore:
    """
    Хранилище временных кодов подтверждения email в памяти с TTL.
    Пароли хранятся исключительно в виде scrypt-хэша (`password_hash`).
    """

    def __init__(self, code_ttl_seconds: int = 600, max_attempts: int = 5) -> None:
        self.code_ttl_seconds = code_ttl_seconds
        self.max_attempts = max_attempts
        self._pending: dict[str, dict[str, Any]] = {}

    def generate_code(self) -> str:
        """Генерирует криптографически стойкий 6-значный цифровой код."""
        return f"{secrets.randbelow(1_000_000):06d}"

    def sweep_expired(self, now: float | None = None) -> int:
        """Удаляет просроченные черновики регистрации."""
        ts = datetime.now(timezone.utc).timestamp() if now is None else now
        expired = [email for email, rec in self._pending.items() if ts > rec["expires_at"]]
        for email in expired:
            self._pending.pop(email, None)
        return len(expired)

    def set_pending_registration(
        self,
        email: str,
        password: str | None = None,
        username: str = "",
        full_name: str = "",
        *,
        password_hash: str | None = None,
    ) -> str:
        """Сохраняет черновик регистрации (с `password_hash`) и возвращает 6-значный код."""
        now = datetime.now(timezone.utc).timestamp()
        self.sweep_expired(now)

        if password_hash:
            pw_hash = password_hash
        elif password:
            pw_hash = hash_password(password)
        else:
            raise ValueError("Требуется password_hash или password")

        norm_email = email.strip().lower()
        code = self.generate_code()
        self._pending[norm_email] = {
            "code": code,
            "password_hash": pw_hash,
            "username": username,
            "full_name": full_name,
            "expires_at": now + self.code_ttl_seconds,
            "attempts": 0,
        }
        return code

    def verify_code(self, email: str, code: str) -> dict[str, Any] | None:
        """
        Проверяет введенный код за постоянное время (`hmac.compare_digest`).
        Возвращает данные пользователя с `password_hash` при успехе, либо None.
        """
        now = datetime.now(timezone.utc).timestamp()
        self.sweep_expired(now)

        norm_email = email.strip().lower()
        record = self._pending.get(norm_email)
        if not record:
            return None

        if now > record["expires_at"]:
            self._pending.pop(norm_email, None)
            return None

        record["attempts"] += 1
        if record["attempts"] > self.max_attempts:
            self._pending.pop(norm_email, None)
            return None

        if hmac.compare_digest(record["code"], code.strip()):
            self._pending.pop(norm_email, None)
            return {
                "email": norm_email,
                "password_hash": record["password_hash"],
                "username": record["username"],
                "full_name": record["full_name"],
            }

        return None


verification_store = EmailVerificationStore()
