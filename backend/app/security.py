"""Хеширование паролей и серверные сессии с непрозрачными идентификаторами."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from .models import LoginSession

COOKIE = "builder_session"
SESSION_TIME = timedelta(days=7)
hasher = PasswordHasher()
# При неизвестном адресе выполняется такая же дорогостоящая проверка пароля.
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))


def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_session(user_id: int):
    raw = secrets.token_urlsafe(32)
    return raw, LoginSession(
        digest=digest(raw), user_id=user_id, expires_at=datetime.now(UTC) + SESSION_TIME
    )


def password_matches(encoded: str, password: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False
