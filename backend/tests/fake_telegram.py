"""Детерминированный дублёр внешнего API на уровне сессии aiogram."""

import asyncio
from collections import defaultdict

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.methods import AnswerCallbackQuery, GetMe, GetUpdates, GetWebhookInfo, SendMessage
from aiogram.types import Update, User, WebhookInfo

from app.runtime.telegram import Telegram

TOKENS = ("10001:conference_test_token", "10002:feedback_test_token")


class Session(BaseSession):
    def __init__(self, server):
        super().__init__()
        self.server = server

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        raise AssertionError("Тест не ожидает запросов на скачивание")
        yield b""

    async def make_request(self, bot, method, timeout=None):
        server = self.server
        if bot.token not in TOKENS:
            raise TelegramUnauthorizedError(method, "Unauthorized")
        if isinstance(method, GetMe):
            name = {10001: "conference_demo_bot", 10002: "feedback_demo_bot"}[bot.id]
            return User(id=bot.id, username=name, is_bot=True, first_name="Demo")
        if isinstance(method, GetWebhookInfo):
            return WebhookInfo(
                url=server.webhooks.get(bot.id, ""), has_custom_certificate=False, pending_update_count=0
            )
        if isinstance(method, GetUpdates):
            queue = server.updates[bot.id]
            if method.offset is not None:
                queue[:] = [update for update in queue if update.update_id >= method.offset]
            if queue:
                return list(queue)
            await asyncio.sleep(.01)
            return []
        if isinstance(method, SendMessage):
            server.messages.append((bot.id, method))
            return None
        if isinstance(method, AnswerCallbackQuery):
            server.callbacks.append(method)
            return True
        raise AssertionError(type(method).__name__)


class FakeTelegram(Telegram):
    def __init__(self):
        self.updates = defaultdict(list)
        self.messages = []
        self.callbacks = []
        self.webhooks = {}
        self.sequence = 0

    def client(self, token):
        return Bot(token, session=Session(self))

    def push(self, telegram_id, user_id, *, text=None, click=None, private=True):
        self.sequence += 1
        user = {"id": user_id, "is_bot": False, "first_name": "Участник"}
        message = {
            "message_id": self.sequence, "from": user, "date": 1760000000,
            "chat": {"id": user_id, "type": "private" if private else "group"},
        }
        payload = {"update_id": self.sequence}
        if click is None:
            payload["message"] = {**message, "text": text}
        else:
            payload["callback_query"] = {
                "id": str(self.sequence), "from": user, "message": message,
                "chat_instance": "test", "data": click,
            }
        self.updates[telegram_id].append(Update.model_validate(payload))

    async def wait_messages(self, count):
        async with asyncio.timeout(4):
            while len(self.messages) < count:
                await asyncio.sleep(.01)

    async def wait_callbacks(self, count):
        async with asyncio.timeout(4):
            while len(self.callbacks) < count:
                await asyncio.sleep(.01)
