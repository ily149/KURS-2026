"""Адаптер aiogram. Все ошибки для интерфейса формулируются без токена."""

import re

from aiogram import Bot as TelegramBot
from aiogram.exceptions import (
    TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError,
    TelegramUnauthorizedError,
)
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from .engine import Event


class TelegramUnavailable(ValueError):
    def __init__(self, message, status_code=422):
        super().__init__(message)
        self.status_code = status_code


class Telegram:
    def client(self, token: str):
        return TelegramBot(token)

    async def identify(self, token: str, *, check_webhook=False):
        if not re.fullmatch(r"[0-9]{1,20}:[A-Za-z0-9_-]+", token):
            raise TelegramUnavailable("Проверьте формат токена, полученного в BotFather.")
        try:
            async with self.client(token).context() as client:
                user = await client.get_me(request_timeout=10)
                webhook = await client.get_webhook_info(request_timeout=10) if check_webhook else None
        except (ValueError, TelegramBadRequest, TelegramUnauthorizedError, TelegramForbiddenError):
            raise TelegramUnavailable("Telegram отклонил токен. Проверьте данные в BotFather.") from None
        except (TelegramNetworkError, TimeoutError, TelegramAPIError):
            raise TelegramUnavailable("Telegram временно недоступен. Повторите попытку.", 502) from None
        if webhook and webhook.url:
            raise TelegramUnavailable("У бота настроен webhook. Отключите его перед запуском.")
        if not user.is_bot or not user.username:
            raise TelegramUnavailable("Telegram не вернул имя бота.")
        return user.id, user.username


def read_event(update):
    message = update.message
    if message and message.chat.type == "private" and message.from_user:
        command = (message.text or "").split(maxsplit=1)
        is_start = bool(command and command[0] == "/start")
        return Event(message.from_user.id, start=is_start, text=message.text)
    callback = update.callback_query
    if callback and callback.message and callback.message.chat.type == "private":
        return Event(callback.from_user.id, callback=callback.data or "")
    return None


async def deliver(client, event, outcome, callback):
    if callback is not None:
        try:
            await client.answer_callback_query(callback.id, text=outcome.notice)
        except (TelegramBadRequest, TelegramNetworkError):
            # Просроченное подтверждение нажатия не должно мешать отправке нового шага.
            pass
    for reply in outcome.replies:
        # Каждый вариант получает отдельную строку клавиатуры для читаемости.
        markup = None
        if reply.buttons:
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=label, callback_data=data)]
                for label, data in reply.buttons
            ])
        await client.send_message(event.user_id, reply.text, reply_markup=markup)
