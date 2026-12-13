"""Каждый интеграционный тест получает собственную временную схему PostgreSQL."""

import os
import subprocess
import sys
import uuid
from contextlib import asynccontextmanager

import psycopg
import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from psycopg import sql
from sqlalchemy.engine import make_url

from app.config import Settings
from app.main import create_app
from tests.fake_telegram import FakeTelegram

WRITE = {"X-Builder-Request": "1"}
OWNER = {"email": "owner@example.com", "password": "valid-password"}


@pytest.fixture
def settings():
    source = os.environ.get("TEST_DATABASE_URL")
    if not source:
        pytest.fail("Задайте TEST_DATABASE_URL для интеграционных проверок PostgreSQL", pytrace=False)
    url = make_url(source)
    raw = url.set(drivername="postgresql").render_as_string(hide_password=False)
    schema = f"test_{uuid.uuid4().hex}"
    identifier = sql.Identifier(schema)
    with psycopg.connect(raw, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        scoped = url.update_query_dict({"options": f"-csearch_path={schema}"})
        database_url = scoped.render_as_string(hide_password=False)
        try:
            subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                env={**os.environ, "DATABASE_URL": database_url}, check=True,
                capture_output=True, text=True,
            )
            yield Settings(database_url, Fernet.generate_key().decode())
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))


@asynccontextmanager
async def opened(settings, transport, cookies=None):
    app = create_app(settings, transport)
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            headers=WRITE, cookies=cookies,
        ) as client:
            yield app, client


@pytest.fixture
async def system(settings):
    transport = FakeTelegram()
    async with opened(settings, transport) as (app, client):
        yield app, client, transport


@pytest.fixture
def example():
    return {
        "name": "Регистрация", "start_step_id": "welcome",
        "steps": [
            {"id": "welcome", "kind": "message", "text": "Добро пожаловать", "next_step_id": "name"},
            {"id": "name", "kind": "question", "text": "Как вас зовут?", "next_step_id": "format"},
            {"id": "format", "kind": "buttons", "text": "Как будете участвовать?", "options": [
                {"label": "Очно", "next_step_id": "end"},
                {"label": "Онлайн", "next_step_id": "remote"},
            ]},
            {"id": "end", "kind": "end", "text": "Регистрация завершена"},
            {"id": "remote", "kind": "end", "text": "Ссылка придёт позже"},
        ],
    }
