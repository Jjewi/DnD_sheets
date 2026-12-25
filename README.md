# D&D Character Sheet Manager

Async REST API with a web interface for creating and managing Dungeons & Dragons character sheets.

[План развития и правила конструктора персонажей](docs/ROADMAP.md)

## Tech Stack

- **FastAPI** — async web framework
- **PostgreSQL** — database
- **SQLAlchemy** (async) — ORM
- **Alembic** — database migrations
- **JWT** — authentication (python-jose + bcrypt)
- **Docker / docker-compose** — containerization

## Features

- User registration and login with JWT authentication
- Create, read, update and delete character sheets
- Each user sees only their own characters
- Interactive API docs at `/docs` (Swagger UI)
- Simple web interface served from `/`

## Getting Started

### Prerequisites

- Docker
- docker-compose

### Run locally

```bash
git clone https://github.com/Jjewi/DnD_sheets.git
cd DnD_sheets
cp .env.example .env    
docker-compose up --build
```

App will be available at `http://localhost:8000`
API docs at `http://localhost:8000/docs`

## Environment Variables

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | JWT secret key |
| `ALGORITHM` | JWT algorithm (e.g. HS256) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime |

## API Overview

All `/characters` endpoints require `Authorization: Bearer <token>` header.

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/users/register` | — | Register new user |
| POST | `/users/login` | — | Get JWT token |
| GET | `/users/me` | ✓ | Get current user info |
| GET | `/characters/` | ✓ | List your characters |
| POST | `/characters/` | ✓ | Create character |
| GET | `/characters/{id}` | ✓ | Get character by ID |
| PUT | `/characters/{id}` | ✓ | Update character |
| DELETE | `/characters/{id}` | ✓ | Delete character |

## Project Structure

```
app/
├── routers/       # users, characters endpoints
├── utils/         # auth helpers
├── models.py      # SQLAlchemy models
├── schemas.py     # Pydantic schemas
├── crud.py        # database operations
alembic/           # migrations
static/            # frontend (HTML/CSS/JS)

```

## Автотесты

Нужны Python 3.11, Docker Compose v2 и Chromium. Из корня репозитория в Bash:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.txt
# Если нет системной команды chromium:
python -m playwright install chromium
./tests/run.sh
```

В настроенной облачной среде используйте `source /workspace/dndenv/bin/activate`.
Скрипт запускает только сервис PostgreSQL, создаёт базу `dnd_test`, если она
отсутствует, и вызывает pytest. После первого запуска при работающей БД
можно запускать `pytest` напрямую. FastAPI и Uvicorn отдельно запускать не нужно.

Для внешнего PostgreSQL заранее создайте пустую базу `dnd_test` и передайте
её URL в `TEST_DATABASE_URL` (драйвер `postgresql+asyncpg`, без параметров запроса).
В этом режиме скрипт не вызывает Docker. Используйте отдельную тестовую базу
для одного прогона за раз. Рабочий `DATABASE_URL` тестами не используется.

- Alembic применяет миграции один раз за сеанс. Схема остаётся между прогонами.
- Каждый интеграционный тест открывает внешнюю транзакцию. Запросы используют
  отдельные сессии SQLAlchemy с SAVEPOINT. Даже при вызове `commit()` в приложении
  данные откатываются после теста. Проверяется пустота таблиц пользователей
  и персонажей. Последовательности PostgreSQL могут пропускать номера.
- HTTPX отправляет запросы в приложение через ASGI. Playwright выполняет
  HTML и JavaScript в Chromium и передаёт запросы этому же тестовому клиенту.
- Порог покрытия модуля `app` с учётом ветвлений составляет 70%.
  Покрытие JavaScript в этот процент не входит.

```bash
pytest -q                          # всё
pytest -m "not browser"            # без запуска Chromium
pytest tests/test_rules.py --no-cov # только правила, без БД и общего порога
pytest --cov-report=html            # отчёт в htmlcov/index.html
```
