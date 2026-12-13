"""Зависимости FastAPI для работы с БД и проверки владельца."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Bot, LoginSession, User
from .security import COOKIE, digest


async def get_db(request: Request):
    async with request.app.state.database.sessions() as db:
        yield db


Db = Annotated[AsyncSession, Depends(get_db)]


async def current_user(request: Request, db: Db) -> User:
    raw = request.cookies.get(COOKIE, "")
    if 0 < len(raw) <= 128:
        user = await db.scalar(
            select(User).join(LoginSession).where(
                LoginSession.digest == digest(raw),
                LoginSession.expires_at > datetime.now(UTC),
            )
        )
        if user is not None:
            return user
    raise HTTPException(401, "Войдите в аккаунт")


Owner = Annotated[User, Depends(current_user)]


async def owned_bot(db: AsyncSession, user: User, bot_id: int) -> Bot:
    bot = await db.scalar(select(Bot).where(Bot.id == bot_id, Bot.owner_id == user.id))
    if bot is None:
        raise HTTPException(404, "Бот не найден")
    return bot


def browser_write(request_header: Annotated[str | None, Header(alias="X-Builder-Request")] = None):
    # Нестандартный заголовок требует CORS preflight при запросе с другого origin.
    if request_header != "1":
        raise HTTPException(403, "Требуется заголовок X-Builder-Request")
