"""Проверки графа, включая допустимый цикл с пользовательским вводом."""

import pytest

from app.schemas import ScenarioInput
from app.services.scenarios import InvalidScenario, validate


def test_accepts_branching_and_interactive_cycle(example):
    step = example["steps"][2]
    step["options"].append({"label": "Переименовать", "next_step_id": "name"})
    validate(ScenarioInput.model_validate(example))


@pytest.mark.parametrize(("mutation", "message"), [
    ("missing_start", "начальный шаг"),
    ("duplicate_id", "уникальными"),
    ("missing_target", "отсутствующий"),
    ("unreachable", "Недостижимые"),
    ("never_ends", "нельзя дойти"),
    ("automatic_loop", "Цикл автоматических"),
    ("duplicate_button", "разные кнопки"),
    ("end_transition", "не должно быть перехода"),
])
def test_bad_graphs(example, mutation, message):
    steps = example["steps"]
    if mutation == "missing_start":
        example["start_step_id"] = "missing"
    elif mutation == "duplicate_id":
        steps.append(steps[0])
    elif mutation == "missing_target":
        steps[0]["next_step_id"] = "missing"
    elif mutation == "unreachable":
        steps.append({"id": "unused", "kind": "end", "text": "Недостижимый"})
    elif mutation == "never_ends":
        steps[4] = {"id": "remote", "kind": "question", "text": "Ответ", "next_step_id": "remote"}
    elif mutation == "automatic_loop":
        steps[4] = {"id": "remote", "kind": "message", "text": "Цикл", "next_step_id": "remote"}
    elif mutation == "duplicate_button":
        steps[2]["options"][1]["label"] = "ОЧНО"
    elif mutation == "end_transition":
        steps[3]["next_step_id"] = "welcome"
    with pytest.raises(InvalidScenario, match=message):
        validate(ScenarioInput.model_validate(example))
