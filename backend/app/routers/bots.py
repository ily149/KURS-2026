"""Управление ботами и публикация сценария владельцем."""

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import distinct, func, select
from sqlalchemy.exc import IntegrityError

from ..dependencies import Db, Owner, browser_write, owned_bot
from ..models import Bot, Dialog, Scenario
from ..runtime.telegram import TelegramUnavailable
from ..schemas import BotCreate, BotEdit, BotView, ScenarioInput
from ..services import scenarios

router = APIRouter(prefix="/bots", tags=["Боты"])
write = [Depends(browser_write)]


def view(manager, bot, count, has_scenario):
    status, error = manager.status(bot)
    return BotView(
        id=bot.id, name=bot.name, username=bot.username, status=status,
        enabled=bot.enabled, error=error, participants=count, has_scenario=has_scenario,
    )


async def single_view(request, db, bot):
    count = await db.scalar(
        select(func.count(distinct(Dialog.telegram_user_id))).where(Dialog.bot_id == bot.id)
    )
    scenario = await db.scalar(select(Scenario.id).where(Scenario.bot_id == bot.id))
    return view(request.app.state.manager, bot, count, scenario is not None)


async def identify(request, token, *, check_webhook=False):
    try:
        return await request.app.state.telegram.identify(token, check_webhook=check_webhook)
    except TelegramUnavailable as exc:
        raise HTTPException(exc.status_code, str(exc)) from None


async def commit_bot(db):
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(409, "Этот бот уже подключён к конструктору") from None


@router.get("", response_model=list[BotView])
async def list_bots(user: Owner, request: Request, db: Db):
    counts = (
        select(Dialog.bot_id, func.count(distinct(Dialog.telegram_user_id)).label("participants"))
        .group_by(Dialog.bot_id).subquery()
    )
    rows = await db.execute(
        select(Bot, counts.c.participants, Scenario.id)
        .outerjoin(counts, counts.c.bot_id == Bot.id)
        .outerjoin(Scenario, Scenario.bot_id == Bot.id)
        .where(Bot.owner_id == user.id).order_by(Bot.id)
    )
    manager = request.app.state.manager
    return [view(manager, bot, count or 0, scenario is not None) for bot, count, scenario in rows]


@router.post("", response_model=BotView, status_code=201, dependencies=write)
async def create_bot(data: BotCreate, user: Owner, request: Request, db: Db):
    token = data.token.get_secret_value()
    telegram_id, username = await identify(request, token)
    cipher = request.app.state.manager.cipher
    bot = Bot(
        owner_id=user.id, name=data.name, username=username, telegram_id=telegram_id,
        token_encrypted=cipher.encrypt(token.encode()).decode(),
    )
    db.add(bot)
    await commit_bot(db)
    return view(request.app.state.manager, bot, 0, False)


@router.get("/{bot_id}", response_model=BotView)
async def get_bot(bot_id: int, user: Owner, request: Request, db: Db):
    return await single_view(request, db, await owned_bot(db, user, bot_id))


@router.patch("/{bot_id}", response_model=BotView, dependencies=write)
async def edit_bot(bot_id: int, data: BotEdit, user: Owner, request: Request, db: Db):
    manager = request.app.state.manager
    async with manager.lock(bot_id):
        bot = await owned_bot(db, user, bot_id)
        if data.token is not None:
            if bot.enabled:
                raise HTTPException(409, "Остановите бота перед обновлением токена")
            token = data.token.get_secret_value()
            telegram_id, username = await identify(request, token)
            if telegram_id != bot.telegram_id:
                raise HTTPException(422, "Новый токен должен принадлежать этому боту")
            bot.username = username
            bot.token_encrypted = manager.cipher.encrypt(token.encode()).decode()
        bot.name = data.name
        await commit_bot(db)
        return await single_view(request, db, bot)


@router.delete("/{bot_id}", status_code=204, dependencies=write)
async def delete_bot(bot_id: int, user: Owner, request: Request, db: Db):
    manager = request.app.state.manager
    async with manager.lock(bot_id):
        bot = await owned_bot(db, user, bot_id)
        if bot.enabled:
            raise HTTPException(409, "Остановите бота перед удалением")
        await db.delete(bot)
        await db.commit()
        await manager.stop(bot_id)


@router.get("/{bot_id}/scenario", response_model=ScenarioInput | None)
async def get_scenario(bot_id: int, user: Owner, db: Db):
    await owned_bot(db, user, bot_id)
    row = await scenarios.load(db, bot_id)
    return scenarios.snapshot(row) if row else None


@router.put("/{bot_id}/scenario", response_model=ScenarioInput, dependencies=write)
async def save_scenario(bot_id: int, data: ScenarioInput, user: Owner, request: Request, db: Db):
    manager = request.app.state.manager
    async with manager.lock(bot_id):
        bot = await owned_bot(db, user, bot_id)
        if bot.enabled:
            raise HTTPException(409, "Остановите бота перед сохранением сценария")
        try:
            await scenarios.save(db, bot_id, data)
        except scenarios.InvalidScenario as exc:
            raise HTTPException(422, str(exc)) from None
        await db.commit()
    return data


@router.post("/{bot_id}/start", response_model=BotView, dependencies=write)
async def start_bot(bot_id: int, user: Owner, request: Request, db: Db):
    manager = request.app.state.manager
    async with manager.lock(bot_id):
        bot = await owned_bot(db, user, bot_id)
        if manager.status(bot)[0] == "running":
            return await single_view(request, db, bot)
        row = await scenarios.load(db, bot_id)
        if row is None:
            raise HTTPException(409, "Сначала сохраните сценарий")
        scenario = scenarios.snapshot(row)
        try:
            token = manager.cipher.decrypt(bot.token_encrypted.encode()).decode()
        except InvalidToken:
            raise HTTPException(409, "Токен не расшифрован. Проверьте ключ или обновите токен.") from None
        _, bot.username = await identify(request, token, check_webhook=True)
        bot.enabled = True
        await db.commit()
        manager.start(bot, scenario)
        return await single_view(request, db, bot)


@router.post("/{bot_id}/stop", response_model=BotView, dependencies=write)
async def stop_bot(bot_id: int, user: Owner, request: Request, db: Db):
    manager = request.app.state.manager
    async with manager.lock(bot_id):
        bot = await owned_bot(db, user, bot_id)
        bot.enabled = False
        await db.commit()
        await manager.stop(bot_id)
        return await single_view(request, db, bot)
