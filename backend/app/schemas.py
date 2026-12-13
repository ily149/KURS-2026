"""Модели входных и выходных данных REST API."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
StepId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,40}$")]
Token = Annotated[SecretStr, Field(min_length=10, max_length=256)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: EmailStr
    password: Annotated[SecretStr, Field(min_length=8, max_length=128)]


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr


class BotCreate(Input):
    name: Name
    token: Token


class BotEdit(Input):
    name: Name
    token: Token | None = None


class BotView(BaseModel):
    id: int
    name: str
    username: str
    status: Literal["stopped", "running", "error"]
    enabled: bool
    error: str | None
    participants: int
    has_scenario: bool


class Option(Input):
    label: Name
    next_step_id: StepId


class StepInput(Input):
    id: StepId
    kind: Literal["message", "question", "buttons", "end"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    next_step_id: StepId | None = None
    options: list[Option] = Field(default_factory=list, max_length=8)


class ScenarioInput(Input):
    name: Name
    start_step_id: StepId
    steps: list[StepInput] = Field(min_length=1, max_length=100)


class Statistics(BaseModel):
    starts: int
    completed: int
    active: int
    interrupted: int
    participants: int


class AnswerView(BaseModel):
    id: int
    session_id: int
    telegram_user_id: str
    question: str
    value: str
    created_at: datetime


class Results(BaseModel):
    statistics: Statistics
    answers: list[AnswerView]
    total_answers: int
