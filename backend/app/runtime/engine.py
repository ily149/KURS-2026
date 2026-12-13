"""Исполнение сценария без зависимости от Telegram или HTTP."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select

from ..models import Answer, Dialog


@dataclass(frozen=True)
class Event:
    user_id: int
    start: bool = False
    text: str | None = None
    callback: str | None = None


@dataclass(frozen=True)
class Reply:
    text: str
    buttons: tuple[tuple[str, str], ...] = ()


@dataclass
class Outcome:
    replies: list[Reply]
    notice: str | None = None


class Engine:
    def __init__(self, scenario):
        self.initial = scenario.start_step_id
        self.steps = {step.id: step for step in scenario.steps}

    async def handle(self, db, bot_id: int, event: Event) -> Outcome:
        dialog = await db.scalar(
            select(Dialog).where(
                Dialog.bot_id == bot_id,
                Dialog.telegram_user_id == event.user_id,
                Dialog.status == "active",
            ).with_for_update()
        )
        if event.start:
            if dialog is not None:
                self.finish(dialog, "interrupted")
                await db.flush()
            dialog = Dialog(bot_id=bot_id, telegram_user_id=event.user_id)
            db.add(dialog)
            await db.flush()
            return self.enter(dialog, self.initial)
        if dialog is None:
            if event.callback is not None:
                return Outcome([], "Кнопка устарела. Для нового диалога отправьте /start.")
            return Outcome([Reply("Отправьте /start, чтобы начать диалог.")])

        step = self.steps[dialog.current_step_id]
        if event.callback is not None:
            prefix = f"a:{dialog.id}:{dialog.turn}:"
            if step.kind == "buttons" and event.callback.startswith(prefix):
                index = event.callback[len(prefix):]
                if index in ("0", "1", "2", "3", "4", "5", "6", "7"):
                    position = int(index)
                    if position < len(step.options):
                        option = step.options[position]
                        return self.record(db, dialog, step, option.label, option.next_step_id)
            return Outcome([], "Эта кнопка устарела. Используйте кнопки текущего шага.")

        if step.kind == "question":
            value = (event.text or "").strip()
            if value:
                return self.record(db, dialog, step, value, step.next_step_id)
            return Outcome([Reply("Отправьте ответ текстовым сообщением.")])
        return Outcome([Reply("Выберите вариант с помощью кнопок под вопросом.")])

    def record(self, db, dialog, step, value, target):
        db.add(Answer(
            session_id=dialog.id, step_id=step.id, question=step.text,
            turn=dialog.turn, value=value,
        ))
        return self.enter(dialog, target)

    def enter(self, dialog, target):
        replies = []
        # Валидация запрещает автоматические циклы. Предел защищает от повреждения данных.
        for _ in range(len(self.steps)):
            step = self.steps[target]
            dialog.current_step_id = step.id
            if step.kind == "buttons":
                dialog.turn += 1
                buttons = tuple(
                    (option.label, f"a:{dialog.id}:{dialog.turn}:{index}")
                    for index, option in enumerate(step.options)
                )
                replies.append(Reply(step.text, buttons))
                return Outcome(replies)
            replies.append(Reply(step.text))
            if step.kind == "question":
                dialog.turn += 1
                return Outcome(replies)
            if step.kind == "end":
                self.finish(dialog, "completed")
                return Outcome(replies)
            target = step.next_step_id
        raise RuntimeError("Превышен предел автоматических переходов")

    @staticmethod
    def finish(dialog, status):
        dialog.status = status
        dialog.current_step_id = None
        dialog.finished_at = datetime.now(UTC)
