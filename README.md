# D&D Character Sheet Manager

Async REST API with a web interface for creating and managing Dungeons & Dragons character sheets.

[План развития и правила конструктора персонажей](docs/ROADMAP.md)

## Расчёт персонажа

В листе откройте «Расчёт и эффекты». Здесь видны исходные значения, поправки,
итоги и источники. Можно включать и выключать эффекты Homebrew.
[Примеры, порядок операций и переход со старых листов](docs/EFFECTS.md).
Обновите схему до `a27c9dc08f31` через `alembic upgrade head` перед запуском
нового кода. Docker Compose делает это при старте.

## Личная библиотека рас

После входа откройте «Библиотека рас» на странице персонажей или «Расы из
библиотеки» в шапке листа. Для создания достаточно названия. Подвиды входят в
версию статьи. Подробный [пример с Боблинами и ограничения](docs/LIBRARY.md).

Миграция `459c3323aab1` создаёт таблицы `races` и `race_revisions` и подключает
расширение PostgreSQL `pg_trgm` для поиска. При работе с внешней БД проверьте
наличие расширения и права на его создание. Откат этой миграции удаляет
статьи и их историю, оставляя расширение и таблицу персонажей на месте.

| Метод | Путь | Результат |
|---|---|---|
| GET | `/library/races?q=бобл&offset=0&limit=25` | Только свои расы, без изображений и текста |
| POST | `/library/races` | Статья версии 1, минимальное тело `{"name":"Боблин"}` |
| GET | `/library/races/{id}?version=1` | Выбранная версия, без параметра — последняя |
| PUT | `/library/races/{id}?version=1` | Новая версия полной статьи или 409 при конфликте |

Все запросы требуют авторизации. При изменении передайте объект `article`
из ответа GET с нужными правками, сохраняя идентификаторы подвидов.

## Tech Stack

- **FastAPI** — async web framework
- **PostgreSQL** — database
- **SQLAlchemy** (async) — ORM
- **Alembic** — database migrations
- **JWT** — authentication (PyJWT, pwdlib, Argon2id)
- **Docker Compose v2** — containerization

## Features

- User registration and login with JWT authentication
- Create, read, update and delete character sheets
- Each user sees only their own characters
- Interactive API docs at `/docs` (Swagger UI)
- Simple web interface served from `/`

## Локальный запуск

Для новой установки нужны Docker с Compose v2 и OpenSSL. Из корня проекта
создайте закрытый файл окружения. Команда не перезапишет существующий `.env`.

```bash
(umask 077; set -C; printf 'POSTGRES_PASSWORD=%s\nSECRET_KEY=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > .env)
docker compose up --build
```

Приложение доступно на http://127.0.0.1:8000, Swagger — на /docs.
Контейнер приложения применяет миграции перед запуском одного экземпляра Uvicorn.
PostgreSQL доступен внутри сети Compose. Для доступа к БД используйте
`docker compose exec db psql -U postgres -d dnd_db`. pgAdmin исключён из сборки.

Если сборка идёт через корпоративный HTTPS-прокси, можно передать доверенные
сертификаты Linux только на время установки зависимостей через BuildKit.

```bash
docker build --secret id=ca_bundle,src=/etc/ssl/certs/ca-certificates.crt -t dnd-sheets .
```

### Обновление существующей установки

1. Сохраните резервную копию БД. Сохраните прежнее имя проекта Compose и том
   `postgres_data`. Не используйте `down -v`.
2. Задайте новые независимые значения в `.env` по образцу `.env.example`.
   Для `POSTGRES_PASSWORD` используйте случайную hex-строку, поскольку Compose
   подставляет её в URL. На существующем томе переменная не меняет пароль роли.
   Запустите `docker compose up -d --wait db`, затем
   `docker compose exec db psql -U postgres -d postgres` и выполните
   `\password postgres`, введя новый пароль из `.env`. Выйдите через `\q`.
3. Остановите прежний pgAdmin, если он ещё запущен. Замените ранее опубликованные
   пароли там, где они использовались. Запустите `docker compose up --build`.
   Создание индекса может временно заблокировать запись в таблицу персонажей.
4. После замены ключа JWT войдите заново. При первом успешном входе bcrypt
   заменяется на Argon2id. Для старых паролей длиннее 72 байт bcrypt проверяет
   только первые 72 байта, после перехода нужен весь введённый пароль.
   Старый сервер с Passlib не сможет проверить новые хеши при откате.

Вне Compose укажите `DATABASE_URL` с драйвером `postgresql+asyncpg` и случайный
`SECRET_KEY` длиной от 32 символов в окружении или корневом `.env`.
Для Alembic достаточно URL. Время жизни JWT задаёт положительное целое
`ACCESS_TOKEN_EXPIRE_MINUTES` (по умолчанию 30). Алгоритм подписи — HS256.

## API Overview

All `/characters` endpoints require `Authorization: Bearer <token>` header.

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/users/register` | — | Register new user |
| POST | `/users/login` | — | Get JWT token |
| GET | `/users/me` | ✓ | Get current user info |
| GET | `/characters/` | ✓ | List your characters |
| POST | `/characters/preview` | ✓ | Preview a build without saving |
| POST | `/characters/` | ✓ | Create character |
| GET | `/characters/{id}` | ✓ | Get character by ID |
| PUT | `/characters/{id}` | ✓ | Update character |
| DELETE | `/characters/{id}` | ✓ | Delete character |

### Одновременное изменение листа

При создании и чтении листа сервер возвращает `version`. Для защиты от
потери изменений передавайте полученную версию вместе с правками в PUT,
например `{"hp": 5, "version": 1}`. PostgreSQL проверяет владельца и версию,
изменяет нужные поля и увеличивает номер версии в одной операции.
Используйте версию из ответа для следующего сохранения.

При конфликте сервер возвращает HTTP 409. В браузере правки остаются в форме.
Скопируйте их перед обновлением страницы и сравните со свежими данными.
Не повторяйте старый запрос с новым номером автоматически. Для совместимости
PUT без версии для старых листов и обычных полей принимается и тоже увеличивает версию. Для записи `build` версия обязательна. В этом режиме последний
запрос может перезаписать переданные поля, включая весь объект `details`.

Одновременная регистрация с одинаковым именем или почтой возвращает 200
одному клиенту и 400 другому. Уникальность обеспечивает PostgreSQL.

## Project Structure

```
app/
├── routers/       # users, characters endpoints
├── rules/         # levels, ability modifiers, skills and choice availability
├── rule_profiles.py  # personal and session rule profiles (domain models only)
├── models.py      # SQLAlchemy models
├── schemas.py     # Pydantic schemas
├── crud.py        # database operations
alembic/           # migrations
static/            # frontend (HTML/CSS/JS)

```

## Автотесты и облачная среда

Нужны uv, Python 3.11 (uv может установить его), Docker и Chromium.
В локальном и облачном окружениях используйте один и тот же lock-файл.
Для синхронизации установите uv 0.13.9 и выполните из корня проекта

```bash
uv sync --locked --python 3.11
# Если нет системной команды chromium
.venv/bin/playwright install --with-deps chromium
./tests/check.sh -q
```

Скрипт синхронизирует группы dev и test, проверяет код через Ruff, запускает
pytest и pip-audit для установленных пакетов. Аудиту нужен доступ к PyPI.
Для запуска только тестов активируйте `source .venv/bin/activate` и используйте
`./tests/run.sh -q`. Без dev-инструментов достаточно `uv sync --locked --no-dev --group test`.

Скрипт тестов создаёт временный PostgreSQL 15 с пустой `dnd_test`, случайным
паролем и портом на 127.0.0.1. При выходе контейнер удаляется. Рабочие
секреты, файл Compose и запущенное приложение для тестов не нужны.

Для внешнего PostgreSQL заранее создайте пустую базу `dnd_test` и передайте
её URL в `TEST_DATABASE_URL` (драйвер `postgresql+asyncpg`, без параметров запроса).
В этом режиме скрипт не вызывает Docker. Используйте отдельную тестовую базу
для одного прогона за раз. Рабочий `DATABASE_URL` тестами не используется.

- Alembic применяет миграции один раз за сеанс. На внешней БД схема остаётся между прогонами.
- Обычный интеграционный тест открывает внешнюю транзакцию. Запросы используют
  отдельные сессии SQLAlchemy с SAVEPOINT. Даже при вызове `commit()` в приложении
  данные откатываются после теста. Проверяется пустота таблиц пользователей
  и персонажей. Последовательности PostgreSQL могут пропускать номера.
- Тесты в `tests/test_concurrency.py` используют отдельные соединения и реальные
  коммиты в dnd_test. После теста удаляются созданные им строки.
- HTTPX отправляет запросы в приложение через ASGI. Playwright выполняет
  HTML и JavaScript в Chromium и передаёт запросы этому же тестовому клиенту.
- Порог покрытия модуля `app` с учётом ветвлений составляет 70%.
  Покрытие JavaScript в этот процент не входит.

```bash
./tests/run.sh -q                          # всё
./tests/run.sh -m "not browser"            # без запуска Chromium
pytest tests/test_rules.py --no-cov # только правила, без БД и общего порога
./tests/run.sh --cov-report=html            # отчёт в htmlcov/index.html
```

### Мутационные тесты и Hypothesis

`./tests/mutate.sh` устанавливает группу mutation через uv и запускает mutmut
под Linux. Тесты берутся из `tests/test_rules.py`, `tests/test_effects.py` и
`tests/test_rule_profiles.py`. Профиль отключает
общий conftest и запускает pytest в копии проекта без PostgreSQL и Chromium.
Скрипт завершится ошибкой, если нет мутаций или хотя бы одна осталась
необнаруженной. Посмотреть конкретную замену можно командой
`.venv/bin/mutmut show ИМЯ_МУТАНТА` после запуска скрипта.

Область проверки — функции в `app/rules/`. Константы на уровне модуля
проверяются отдельными примерами для всех порогов опыта и 18 навыков.
Hypothesis проверяет монотонность уровня и округление модификаторов вниз.
Мутации не моделируют чередование запросов, поэтому гонки проверяются
отдельными тестами с двумя сессиями. GitHub Actions запускает проверки
при push, pull request и по расписанию на основной ветке.
