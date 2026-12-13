"""Сквозные проверки REST, PostgreSQL и обработчика aiogram."""

import csv
from io import StringIO

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.models import Bot, User
from tests.conftest import OWNER, WRITE, opened
from tests.fake_telegram import FakeTelegram, TOKENS


async def register(client):
    response = await client.post("/api/auth/register", json=OWNER)
    assert response.status_code == 201, response.text
    return response


async def provision(client, scenario, token=TOKENS[0], name="Регистрация"):
    response = await client.post("/api/bots", json={"name": name, "token": token})
    assert response.status_code == 201, response.text
    path = "/api/bots/" + str(response.json()["id"])
    response = await client.put(path + "/scenario", json=scenario)
    assert response.status_code == 200, response.text
    return path


async def test_authentication_and_storage(system):
    app, client, _ = system
    response = await register(client)
    assert "HttpOnly" in response.headers["Set-Cookie"]
    assert OWNER["password"] not in response.text
    async with app.state.database.sessions() as db:
        user = await db.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$")
    assert (await client.post("/api/auth/register", json=OWNER)).status_code == 409
    assert (await client.get("/api/auth/me")).json()["email"] == OWNER["email"]
    assert (await client.post("/api/auth/logout")).status_code == 204
    assert (await client.get("/api/auth/me")).status_code == 401
    wrong = {**OWNER, "password": "some-wrong-password"}
    assert (await client.post("/api/auth/login", json=wrong)).status_code == 401
    assert (await client.post("/api/auth/login", json=OWNER)).status_code == 200


async def test_tokens_ownership_and_crud(system, example):
    app, client, telegram = system
    await register(client)
    for token in ("bad_format_000", "10001:rejected_token", "secret"):
        got = await client.post("/api/bots", json={"name": "Бот", "token": token})
        assert got.status_code == 422
        assert token not in got.text
    path = await provision(client, example)
    got = await client.get(path)
    assert TOKENS[0] not in got.text and "token" not in got.json()
    async with app.state.database.sessions() as db:
        bot = await db.scalar(select(Bot))
        assert bot.token_encrypted != TOKENS[0]
        assert app.state.manager.cipher.decrypt(bot.token_encrypted.encode()).decode() == TOKENS[0]

    assert (await client.post("/api/bots", json={"name": "Дубликат", "token": TOKENS[0]})).status_code == 409
    assert (await client.patch(path, json={"name": "Бот", "token": TOKENS[1]})).status_code == 422
    assert (await client.patch(path, json={"name": "Новая анкета"})).json()["name"] == "Новая анкета"
    example["steps"][0]["next_step_id"] = "absent"
    invalid = await client.put(path + "/scenario", json=example)
    assert invalid.status_code == 422 and "отсутствующий" in invalid.json()["detail"]

    telegram.webhooks[10001] = "https://example.com/webhook"
    denied = await client.post(path + "/start")
    assert denied.status_code == 422 and "webhook" in denied.json()["detail"]
    assert (await client.get(path)).json()["status"] == "stopped"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=WRITE) as other:
        assert (await other.get(path)).status_code == 401
        assert (await other.post("/api/auth/register", json={**OWNER, "email": "other@example.com"})).status_code == 201
        assert (await other.get("/api/bots")).json() == []
        for method, suffix in (("GET", ""), ("GET", "/results.csv"), ("POST", "/stop"), ("DELETE", "")):
            assert (await other.request(method, path + suffix)).status_code == 404

    response = await client.post(path + "/stop", headers={"X-Builder-Request": "bad"})
    assert response.status_code == 403
    assert (await client.delete(path)).status_code == 204
    assert (await client.get(path + "/scenario")).status_code == 404


async def test_dialog_branches_isolation_restart_and_export(settings, example):
    telegram = FakeTelegram()
    async with opened(settings, telegram) as (_, client):
        await register(client)
        first = await provision(client, example)
        second = await provision(client, example, TOKENS[1], "Обратная связь")
        for path in (first, second):
            assert (await client.post(path + "/start")).json()["status"] == "running"
        assert (await client.put(first + "/scenario", json=example)).status_code == 409
        telegram.push(10001, 500, text="/start", private=False)
        telegram.push(10001, 500, text="/start")
        await telegram.wait_messages(2)
        assert [msg.text for _, msg in telegram.messages] == ["Добро пожаловать", "Как вас зовут?"]
        telegram.push(10001, 500, text="=Анна")
        await telegram.wait_messages(3)
        choice = telegram.messages[2][1].reply_markup.inline_keyboard
        telegram.push(10001, 501, text="/start")
        telegram.push(10002, 500, text="/start")
        await telegram.wait_messages(7)
        assert {bot_id for bot_id, _ in telegram.messages} == {10001, 10002}
        cookies = client.cookies

    async with opened(settings, telegram, cookies) as (_, client):
        assert (await client.get(first)).json()["status"] == "running"
        assert (await client.get(second)).json()["status"] == "running"
        assert (await client.get(first + "/results")).json()["total_answers"] == 1
        telegram.push(10001, 501, click=choice[1][0].callback_data)
        telegram.push(10001, 500, click=choice[1][0].callback_data)
        await telegram.wait_messages(8)
        assert telegram.messages[-1][1].text == "Ссылка придёт позже"
        assert "устарела" in telegram.callbacks[0].text
        telegram.push(10001, 500, click=choice[0][0].callback_data)
        await telegram.wait_callbacks(3)
        summary = (await client.get(first + "/results?limit=1")).json()
        assert summary["statistics"] == {
            "starts": 2, "completed": 1, "active": 1, "participants": 2, "interrupted": 0,
        }
        assert summary["total_answers"] == 2 and summary["answers"][0]["value"] == "Онлайн"
        assert (await client.get(second + "/results")).json()["total_answers"] == 0

        csv_response = await client.get(first + "/results.csv")
        assert csv_response.headers["content-disposition"].startswith("attachment; ")
        rows = list(csv.DictReader(StringIO(csv_response.content.decode("utf-8-sig"))))
        assert {row["answer"] for row in rows} == {"'=Анна", "Онлайн"}

        assert (await client.post(first + "/stop")).json()["status"] == "stopped"
        example["steps"][1]["text"] = "Укажите имя"
        assert (await client.put(first + "/scenario", json=example)).status_code == 200
        data = (await client.get(first + "/results")).json()
        assert data["statistics"]["interrupted"] == 1
        assert any(answer["question"] == "Как вас зовут?" for answer in data["answers"])
        assert (await client.delete(first)).status_code == 204
        assert (await client.get(first + "/results")).status_code == 404


async def test_repeated_start_retires_previous_session(system, example):
    _, client, telegram = system
    await register(client)
    path = await provision(client, example)
    assert (await client.post(path + "/start")).status_code == 200
    telegram.push(10001, 500, text="/start invitation")
    await telegram.wait_messages(2)
    telegram.push(10001, 500)
    await telegram.wait_messages(3)
    assert "текстовым" in telegram.messages[-1][1].text
    telegram.push(10001, 500, text="/start")
    await telegram.wait_messages(5)
    telegram.push(10001, 500, text="Иван")
    await telegram.wait_messages(6)
    buttons = telegram.messages[-1][1].reply_markup.inline_keyboard
    telegram.push(10001, 500, click=buttons[0][0].callback_data)
    await telegram.wait_messages(7)
    assert telegram.messages[-1][1].text == "Регистрация завершена"
    data = (await client.get(path + "/results")).json()
    assert data["statistics"]["starts"] == 2
    assert data["statistics"]["interrupted"] == 1
    assert data["statistics"]["completed"] == 1
    assert data["total_answers"] == 2
