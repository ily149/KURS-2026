"""Сборка приложения и управление ресурсами процесса."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import Settings
from .database import Database
from .routers import analytics, auth, bots
from .runtime.manager import BotManager
from .runtime.telegram import Telegram


def create_app(settings: Settings | None = None, telegram=None):
    @asynccontextmanager
    async def lifespan(app):
        config = settings or Settings.from_env()
        cipher = config.cipher()
        database = Database(config.database_url)
        transport = telegram if telegram is not None else Telegram()
        manager = BotManager(database, transport, cipher)
        app.state.settings = config
        app.state.database = database
        app.state.telegram = transport
        app.state.manager = manager
        try:
            await manager.restore()
            yield
        finally:
            await manager.close()
            await database.close()

    app = FastAPI(
        title="Конструктор Telegram-ботов",
        version="1.0.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
    )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Стандартный ответ Pydantic может включать введённый пароль или токен.
        fields = [".".join(map(str, error["loc"][1:])) or "запрос" for error in exc.errors()]
        return JSONResponse(
            status_code=422,
            content={"detail": "Проверьте поля: " + ", ".join(dict.fromkeys(fields))},
        )

    @app.middleware("http")
    async def prevent_private_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health", tags=["Состояние"])
    async def health(request: Request):
        async with request.app.state.database.sessions() as db:
            await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    app.include_router(auth.router, prefix="/api")
    app.include_router(bots.router, prefix="/api")
    app.include_router(analytics.router, prefix="/api")
    return app


app = create_app()
