"""Конфигурация процесса. Секреты поступают только из окружения."""

import os
from dataclasses import dataclass

from cryptography.fernet import Fernet


@dataclass(frozen=True)
class Settings:
    database_url: str
    token_key: str
    secure_cookie: bool = False

    @classmethod
    def from_env(cls):
        return cls(
            database_url=os.environ["DATABASE_URL"],
            token_key=os.environ["BOT_TOKEN_KEY"],
            secure_cookie=os.getenv("SECURE_COOKIE", "false").lower() == "true",
        )

    def cipher(self):
        return Fernet(self.token_key)
