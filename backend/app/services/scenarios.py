"""Валидация графа и сохранение активной конфигурации сценария."""

from collections import defaultdict, deque

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import selectinload

from ..models import Dialog, Scenario, Step, StepOption
from ..schemas import Option, ScenarioInput, StepInput


class InvalidScenario(ValueError):
    pass


def transitions(step, position):
    if step.kind == "buttons":
        labels = [option.label.casefold() for option in step.options]
        if len(labels) < 2 or len(set(labels)) != len(labels) or step.next_step_id:
            raise InvalidScenario(f"Шаг № {position} требует минимум две разные кнопки без общего перехода")
        return [option.next_step_id for option in step.options]
    if step.options:
        raise InvalidScenario(f"Кнопки допустимы только в шаге типа «Кнопки» (шаг № {position})")
    if step.kind == "end":
        if step.next_step_id:
            raise InvalidScenario(f"У завершающего шага № {position} не должно быть перехода")
        return []
    if not step.next_step_id:
        raise InvalidScenario(f"Выберите следующий шаг для № {position}")
    return [step.next_step_id]


def reachable(start, links):
    seen = set(start)
    queue = deque(seen)
    while queue:
        for target in links[queue.popleft()]:
            if target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


def validate(scenario: ScenarioInput):
    steps = {step.id: step for step in scenario.steps}
    if len(steps) != len(scenario.steps):
        raise InvalidScenario("Идентификаторы шагов должны быть уникальными")
    if scenario.start_step_id not in steps:
        raise InvalidScenario("Выберите существующий начальный шаг")

    positions = {key: index for index, key in enumerate(steps, 1)}
    links = {key: transitions(step, positions[key]) for key, step in steps.items()}
    incoming = defaultdict(list)
    for source, targets in links.items():
        for target in targets:
            if target not in steps:
                raise InvalidScenario(f"Шаг № {positions[source]} ссылается на отсутствующий шаг «{target}»")
            incoming[target].append(source)

    unseen = steps.keys() - reachable([scenario.start_step_id], links)
    if unseen:
        raise InvalidScenario("Недостижимые шаги: " + ", ".join(map(str, sorted(positions[key] for key in unseen))))

    # Только сообщения переводят диалог дальше без нового события от пользователя.
    checked = set()
    for key in steps:
        path = set()
        while steps[key].kind == "message" and key not in checked:
            if key in path:
                raise InvalidScenario(f"Цикл автоматических сообщений проходит через шаг № {positions[key]}")
            path.add(key)
            key = links[key][0]
        checked.update(path)

    exits = [key for key, step in steps.items() if step.kind == "end"]
    dead = steps.keys() - reachable(exits, incoming)
    if dead:
        raise InvalidScenario("Из этих шагов нельзя дойти до завершения: " + ", ".join(map(str, sorted(positions[key] for key in dead))))


async def load(db, bot_id):
    return await db.scalar(
        select(Scenario).where(Scenario.bot_id == bot_id)
        .options(selectinload(Scenario.steps).selectinload(Step.options))
    )


def snapshot(row: Scenario) -> ScenarioInput:
    return ScenarioInput(
        name=row.name, start_step_id=row.start_step_id,
        steps=[
            StepInput(
                id=step.id, kind=step.kind, text=step.text, next_step_id=step.next_step_id,
                options=[Option(label=opt.label, next_step_id=opt.next_step_id) for opt in step.options],
            )
            for step in row.steps
        ],
    )


async def interrupt_dialogs(db, bot_id):
    await db.execute(
        update(Dialog).where(Dialog.bot_id == bot_id, Dialog.status == "active")
        .values(status="interrupted", current_step_id=None, finished_at=func.now())
    )


async def save(db, bot_id, scenario: ScenarioInput):
    validate(scenario)
    old = await load(db, bot_id)
    if old is not None and snapshot(old) == scenario:
        return
    if old is not None:
        # Старые ответы сохраняют исходный вопрос независимо от новой схемы.
        await interrupt_dialogs(db, bot_id)
        await db.execute(delete(Scenario).where(Scenario.id == old.id))
    row = Scenario(bot_id=bot_id, name=scenario.name, start_step_id=scenario.start_step_id)
    row.steps = [
        Step(
            id=step.id, position=position, kind=step.kind, text=step.text,
            next_step_id=step.next_step_id,
            options=[
                StepOption(position=index, label=option.label, next_step_id=option.next_step_id)
                for index, option in enumerate(step.options)
            ],
        )
        for position, step in enumerate(scenario.steps)
    ]
    db.add(row)
