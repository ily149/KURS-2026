"""Сводка и ответы с пагинацией в JSON, полный экспорт в CSV."""

import csv
from io import StringIO
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import distinct, func, select

from ..dependencies import Db, Owner, owned_bot
from ..models import Answer, Dialog
from ..schemas import AnswerView, Results, Statistics

router = APIRouter(prefix="/bots", tags=["Результаты"])


def answer_query(bot_id):
    return (
        select(Answer, Dialog.telegram_user_id).join(Dialog)
        .where(Dialog.bot_id == bot_id).order_by(Answer.id.desc())
    )


@router.get("/{bot_id}/results", response_model=Results)
async def results(
    bot_id: int, user: Owner, db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2_147_483_647)] = 0,
):
    await owned_bot(db, user, bot_id)
    row = (await db.execute(
        select(
            func.count().label("starts"),
            func.count().filter(Dialog.status == "completed").label("completed"),
            func.count().filter(Dialog.status == "active").label("active"),
            func.count().filter(Dialog.status == "interrupted").label("interrupted"),
            func.count(distinct(Dialog.telegram_user_id)).label("participants"),
        ).where(Dialog.bot_id == bot_id)
    )).one()
    count = await db.scalar(
        select(func.count(Answer.id)).join(Dialog).where(Dialog.bot_id == bot_id)
    )
    answers = (await db.execute(answer_query(bot_id).limit(limit).offset(offset))).all()
    return Results(
        statistics=Statistics(**row._mapping),
        total_answers=count,
        answers=[
            AnswerView(
                id=answer.id, session_id=answer.session_id, telegram_user_id=str(telegram_id),
                question=answer.question, value=answer.value, created_at=answer.created_at,
            )
            for answer, telegram_id in answers
        ],
    )


def safe_cell(value):
    # Excel и LibreOffice могут интерпретировать пользовательский текст как формулу.
    stripped = value.lstrip()
    if stripped.startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


async def csv_rows(database, bot_id):
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)

    def format_row(cells):
        buffer.seek(0)
        buffer.truncate()
        writer.writerow(cells)
        return buffer.getvalue()

    yield "\ufeff" + format_row(("session_id", "telegram_user_id", "question", "answer", "created_at"))
    async with database.sessions() as db:
        rows = await db.stream(answer_query(bot_id).execution_options(yield_per=250))
        async for answer, telegram_id in rows:
            yield format_row((
                answer.session_id, telegram_id, safe_cell(answer.question),
                safe_cell(answer.value), answer.created_at.isoformat(),
            ))


@router.get("/{bot_id}/results.csv")
async def export(bot_id: int, user: Owner, db: Db, request: Request):
    await owned_bot(db, user, bot_id)
    return StreamingResponse(
        csv_rows(request.app.state.database, bot_id),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="bot-{bot_id}-results.csv"'},
    )
