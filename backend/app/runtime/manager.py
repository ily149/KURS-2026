"""Один цикл long polling на запущенного бота внутри процесса API."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from aiogram.exceptions import (
    TelegramAPIError, TelegramBadRequest, TelegramConflictError, TelegramForbiddenError,
    TelegramNetworkError, TelegramRetryAfter, TelegramUnauthorizedError,
)
from sqlalchemy import select

from ..models import Bot
from ..services.scenarios import load, snapshot
from .engine import Engine
from .telegram import deliver, read_event

logger = logging.getLogger(__name__)


@dataclass
class Poller:
    task: asyncio.Task
    error: str | None = None


class BotManager:
    def __init__(self, database, telegram, cipher):
        self.database = database
        self.telegram = telegram
        self.cipher = cipher
        self.pollers: dict[int, Poller] = {}
        # Сериализуем команды управления одним ботом, включая удаление и правку сценария.
        self.locks = [asyncio.Lock() for _ in range(64)]

    def lock(self, bot_id):
        return self.locks[bot_id % len(self.locks)]

    def status(self, bot):
        poller = self.pollers.get(bot.id)
        if not bot.enabled:
            return "stopped", None
        if poller and not poller.task.done():
            return "running", poller.error
        return "error", (poller.error if poller else None) or "Обработчик не запущен."

    async def restore(self):
        async with self.database.sessions() as db:
            bots = (await db.scalars(select(Bot).where(Bot.enabled.is_(True)))).all()
            for bot in bots:
                scenario = await load(db, bot.id)
                if scenario is None:
                    logger.error("Нет сценария для бота %s", bot.id)
                    continue
                self.start(bot, snapshot(scenario))

    def start(self, bot, scenario):
        self.pollers[bot.id] = Poller(asyncio.create_task(
            self.run(bot.id, bot.token_encrypted, Engine(scenario))
        ))

    async def stop(self, bot_id):
        poller = self.pollers.pop(bot_id, None)
        if poller:
            poller.task.cancel()
            await asyncio.gather(poller.task, return_exceptions=True)

    async def close(self):
        await asyncio.gather(*(self.stop(bot_id) for bot_id in tuple(self.pollers)))

    async def apply(self, bot_id, engine, update_id, event):
        async with self.database.sessions.begin() as db:
            bot = await db.get(Bot, bot_id, with_for_update=True)
            if bot is None or not bot.enabled:
                return None
            # Telegram может изменить последовательность ID после недели без обновлений.
            recent = bot.last_update_at and datetime.now(UTC) - bot.last_update_at < timedelta(days=1)
            if recent and bot.last_update_id is not None and update_id <= bot.last_update_id:
                return None
            bot.last_update_at = datetime.now(UTC)
            bot.last_update_id = update_id
            return await engine.handle(db, bot_id, event) if event else None

    async def poll(self, client, bot_id, engine):
        poller = self.pollers[bot_id]
        offset = None
        delay = 1
        last_received = 0.0
        clock = asyncio.get_running_loop().time
        while True:
            if offset is not None and clock() - last_received > 86400:
                offset = None
            try:
                updates = await client.get_updates(
                    offset=offset, timeout=20, request_timeout=30,
                    allowed_updates=["message", "callback_query"],
                )
                poller.error = None
                delay = 1
                if updates:
                    last_received = clock()
                for update in updates:
                    event = read_event(update)
                    result = await self.apply(bot_id, engine, update.update_id, event)
                    if result is not None:
                        try:
                            await deliver(client, event, result, update.callback_query)
                        except (TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError, TelegramRetryAfter) as exc:
                            # Записанное состояние не откатывается из-за ошибки доставки.
                            logger.warning("Доставка для бота %s: %s", bot_id, type(exc).__name__)
                    offset = update.update_id + 1
            except TelegramRetryAfter as exc:
                poller.error = "Telegram ограничил частоту запросов. Ожидается повтор."
                await asyncio.sleep(exc.retry_after)
            except TelegramNetworkError:
                poller.error = "Нет связи с Telegram. Ожидается повтор."
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)

    async def run(self, bot_id, encrypted_token, engine):
        poller = self.pollers[bot_id]
        try:
            token = self.cipher.decrypt(encrypted_token.encode()).decode()
            async with self.telegram.client(token).context() as client:
                await self.poll(client, bot_id, engine)
        except TelegramConflictError:
            poller.error = "Telegram отклонил опрос. Проверьте webhook и другие запуски бота."
        except TelegramUnauthorizedError:
            poller.error = "Токен отозван. Остановите бота и обновите токен."
        except TelegramAPIError as exc:
            poller.error = "Telegram прервал обработку. Повторите запуск."
            logger.warning("Опрос бота %s: %s", bot_id, type(exc).__name__)
        except Exception as exc:
            poller.error = "Обработка остановлена из-за внутренней ошибки. Повторите запуск."
            logger.error("Опрос бота %s: %s", bot_id, type(exc).__name__)
