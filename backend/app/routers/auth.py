"""Регистрация, вход и отзыв веб-сессии."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from ..dependencies import Db, Owner, browser_write
from ..models import LoginSession, User
from ..schemas import Account, Credentials
from ..security import COOKIE, DUMMY_HASH, SESSION_TIME, digest, hasher, new_session, password_matches

router = APIRouter(prefix="/auth", tags=["Аккаунт"])
write = [Depends(browser_write)]


async def attach_session(request, response, db, user):
    old = request.cookies.get(COOKIE, "")
    if old:
        await db.execute(delete(LoginSession).where(LoginSession.digest == digest(old)))
    raw, login = new_session(user.id)
    db.add(login)
    await db.commit()
    response.set_cookie(
        COOKIE, raw, max_age=int(SESSION_TIME.total_seconds()), httponly=True,
        secure=request.app.state.settings.secure_cookie, samesite="strict",
    )


@router.post("/register", response_model=Account, status_code=201, dependencies=write)
async def register(data: Credentials, request: Request, response: Response, db: Db):
    encoded = await run_in_threadpool(hasher.hash, data.password.get_secret_value())
    user = User(email=data.email.lower(), password_hash=encoded)
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(409, "Аккаунт с таким адресом уже существует") from None
    await attach_session(request, response, db, user)
    return user


@router.post("/login", response_model=Account, dependencies=write)
async def login(data: Credentials, request: Request, response: Response, db: Db):
    user = await db.scalar(select(User).where(User.email == data.email.lower()))
    password = data.password.get_secret_value()
    stored = user.password_hash if user else DUMMY_HASH
    valid = await run_in_threadpool(password_matches, stored, password)
    if user is None or not valid:
        raise HTTPException(401, "Неверный адрес или пароль")
    if hasher.check_needs_rehash(stored):
        user.password_hash = await run_in_threadpool(hasher.hash, password)
    await attach_session(request, response, db, user)
    return user


@router.get("/me", response_model=Account)
async def me(user: Owner):
    return user


@router.post("/logout", status_code=204, dependencies=write)
async def logout(request: Request, response: Response, db: Db):
    raw = request.cookies.get(COOKIE)
    if raw:
        await db.execute(delete(LoginSession).where(LoginSession.digest == digest(raw)))
        await db.commit()
    response.delete_cookie(COOKIE)
