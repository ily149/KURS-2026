# Системные требования и установка

## Системные требования

| Среда | Требования |
| --- | --- |
| Рабочая станция | Windows, macOS или Linux с Docker Engine либо Docker Desktop и плагином Docker Compose. |
| Контейнеры | PostgreSQL 17, Python 3.13, Node.js 22 и Nginx. Compose собирает или загружает образы автоматически. |
| Режим разработки | Python 3.13, PostgreSQL 17 и Node.js 22.12+ либо более новая совместимая версия. |
| Пользователь | Современный Chrome, Firefox, Edge или Safari. Для диалогов нужен клиент Telegram. |
| Сеть | Свободный локальный порт 8080 и доступ к сети для скачивания зависимостей. Проверка токена и исполнение сценариев требуют исходящего HTTPS-доступа к Telegram Bot API. |
| Ресурсы | Для учебного запуска рекомендуется 2 ядра, 4 ГБ доступной памяти и 5 ГБ дискового пространства. |

## Запуск в Docker

Все команды этого раздела выполняются в каталоге `telegram-bot-builder`. Создайте `.env` копированием примера.

```sh
cp .env.example .env
```

В PowerShell используйте `Copy-Item .env.example .env`. Получите два случайных значения любым из следующих способов.

**С установленным Python 3**

```sh
python3 -c "import secrets; print(secrets.token_hex(24)); print(secrets.token_urlsafe(32) + '=')"
```

В Windows вместо `python3` можно использовать `py -3`.

**Через Docker**

```sh
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_hex(24)); print(secrets.token_urlsafe(32) + '=')"
```

Первую строку запишите в `DB_PASSWORD`, вторую в `BOT_TOKEN_KEY`. Для учебного запуска оставьте `SECURE_COOKIE=false`. Если порт 8080 занят, укажите другой свободный порт в `WEB_PORT`.

```sh
docker compose up -d --build --wait
docker compose ps
```

Откройте [http://127.0.0.1:8080/](http://127.0.0.1:8080/) с учётом выбранного порта. При запуске API применит миграцию командой `alembic upgrade head`. Готовность API можно проверить по адресу [http://127.0.0.1:8080/api/health](http://127.0.0.1:8080/api/health). Ожидается ответ `{"status":"ok"}`.

Для остановки и повторного запуска используйте следующие команды.

```sh
docker compose stop
docker compose up -d --wait
```

Данные хранятся в именованном томе `pgdata`. В рабочей установке храните резервную копию БД вместе с соответствующим ключом `BOT_TOKEN_KEY`. Если заменить ключ, ранее сохранённые токены перестанут расшифровываться. Команда `docker compose down -v` удаляет том вместе с базой данных.

## Запуск в режиме разработки

Создайте локальную базу PostgreSQL, затем перейдите в каталог `backend`. В следующем примере предполагается, что база называется `builder`, а пользователь `builder` уже имеет к ней доступ.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
export DATABASE_URL='postgresql+psycopg://builder:<пароль>@127.0.0.1:5432/builder'
export BOT_TOKEN_KEY='<ключ Fernet из .env>'
alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

В Windows активируйте окружение через `.venv\Scripts\Activate.ps1`, переменные задайте через `$env:DATABASE_URL` и `$env:BOT_TOKEN_KEY`. Укажите фактические пароль и ключ. Символы пароля, имеющие специальное значение в URL, нужно кодировать. Команда генерации выше выдаёт пароль из шестнадцатеричных символов.

В другом терминале из каталога `frontend` установите зависимости и запустите клиент.

```sh
npm ci
npm run dev
```

Откройте адрес из вывода Vite (обычно `http://127.0.0.1:5173`). Vite передаёт пути `/api` серверу на порту 8000. Другой адрес сервера можно задать переменной `API_TARGET`. Команда `npm run build` собирает статику в `frontend/dist`.

## Диагностика

| Ситуация | Действие |
| --- | --- |
| Интерфейс не открывается | Проверьте `docker compose ps`, значение `WEB_PORT` и сообщения `docker compose logs web api db`. |
| API не подключается к PostgreSQL | Сверьте пароль и журнал БД. Первый запуск контейнера привязывает пароль к уже созданной роли. Изменение `.env` само по себе её пароль не меняет. |
| Telegram отклоняет запуск | Проверьте, действует ли токен, отключён ли webhook и остановлен ли другой процесс, который получает обновления для этого бота. |
| Вход по локальному HTTP не сохраняется | Для локального HTTP установите `SECURE_COOKIE=false`. При размещении за HTTPS используйте `SECURE_COOKIE=true`. |
| В Swagger UI пустая страница | Разрешите браузеру загрузить ресурсы Swagger UI. Само описание API доступно по пути `/api/openapi.json`. |
