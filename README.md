# Team Scheduler

Инструмент для согласования графиков команды: участники отмечают недельную доступность, создают предложения встреч с несколькими слотами, голосуют за удобное время, автор подтверждает выбранный слот.

## Стек

- Python 3.12, FastAPI, Uvicorn
- PostgreSQL 16, SQLAlchemy 2 (async, asyncpg), Alembic
- Pydantic v2, pydantic-settings, python-jose (JWT), passlib (bcrypt)
- pytest + pytest-asyncio + httpx, ruff
- Docker / docker-compose, GitHub Actions

## Быстрый старт

```bash
cp .env.example .env
docker compose up -d db
uv sync
uv run python -m scripts.wait_for_db
uv run alembic upgrade head
uv run python -m scripts.seed
uv run uvicorn team_scheduler.main:app --reload
```

Приложение: http://localhost:8000, документация OpenAPI: http://localhost:8000/docs.

Проверка: `curl http://localhost:8000/health` → `{"status":"ok"}`.

## Переменные окружения

Все секреты и параметры подключения читаются из переменных окружения (`.env` локально, GitHub Secrets в CI). Пример — в `.env.example`:

| Переменная | Назначение |
|---|---|
| `APP_ENV` | `development` / `production` |
| `DATABASE_URL` | строка подключения, `postgresql+asyncpg://...` |
| `JWT_SECRET` | ключ подписи JWT |
| `JWT_EXPIRE_MINUTES` | время жизни access-токена |
| `LOG_LEVEL` | уровень логирования |

В коде нет захардкоженных строк подключения и секретов.

## Хранилище и модель данных

Выбрано реляционное хранилище **PostgreSQL 16**: предметная область естественно ложится в реляционную модель, а ограничения целостности (внешние ключи, `UNIQUE`, `CHECK`, частичные уникальные индексы, `EXCLUDE`) обеспечиваются на уровне хранилища. Основные сущности: `users`, `teams`, `team_members`, `availability`, `meetings`, `meeting_slots`, `votes`. Связи: команда ↔ пользователь через `team_members` (M:N, роль `owner`/`member`); встреча принадлежит команде и автору; слоты принадлежат встрече; голос — пара (`slot_id`, `user_id`) с ответом `yes`/`no`/`maybe`.

Ограничения, которые БД обеспечивает сама: `NOT NULL`, `CHECK (end > start)`, регистронезависимая уникальность email (уникальный индекс по `lower(email)`), `UNIQUE(team_id, user_id)`, `UNIQUE(slot_id, user_id)`, запрет пересечения интервалов доступности (`EXCLUDE USING gist` с `btree_gist`), «не более одного выбранного слота на встречу» (частичный уникальный индекс `meeting_slots_one_selected_uidx`), каскадное удаление зависимых сущностей.

Ограничения, которые обеспечиваются в коде приложения: владелец команды присутствует в `team_members` с ролью `owner` и совпадает с `teams.owner_id`; автор встречи и голосующий — участники команды встречи; у встречи ≥ 2 слота; допустимые переходы статуса (`proposed → confirmed → cancelled`, `proposed → cancelled`); подтверждать/отменять встречу может только её автор.

## Индексы

Помимо первичных ключей:

| Индекс / ограничение | Определение | Под какой запрос |
|---|---|---|
| `users_email_lower_uidx` | UNIQUE `users (lower(email))` | Вход/регистрация: `SELECT … FROM users WHERE lower(email) = lower($1)` |
| `team_members_team_user_uq` | UNIQUE `team_members (team_id, user_id)` | Проверка членства и запрет дублей: `SELECT … FROM team_members WHERE team_id = $1 AND user_id = $2` |
| `team_members_user_idx` | `team_members (user_id)` | «Мои команды»: join `teams` с `team_members` по `user_id` |
| `availability_user_weekday_idx` | `availability (user_id, weekday)` | Недельная доступность пользователя с сортировкой по дню и времени |
| `availability_no_overlap` | EXCLUDE USING gist (`user_id`, `weekday`, `tsrange(...)`) | Запрет пересечения интервалов доступности одного пользователя в один день |
| `meetings_team_created_idx` | `meetings (team_id, created_at)` | Список встреч команды с сортировкой по `created_at DESC` и пагинацией |
| `meeting_slots_meeting_idx` | `meeting_slots (meeting_id)` | Слоты встречи: `SELECT … FROM meeting_slots WHERE meeting_id = $1 ORDER BY start_at` |
| `meeting_slots_one_selected_uidx` | UNIQUE partial `meeting_slots (meeting_id) WHERE is_selected` | Одновременно ограничение «один выбранный слот» и выборка подтверждённого слота |
| `votes_slot_idx` | `votes (slot_id)` | Голоса по слоту: `SELECT user_id, response FROM votes WHERE slot_id = $1` |
| `votes_slot_user_uq` | UNIQUE `votes (slot_id, user_id)` | Upsert голоса (`ON CONFLICT (slot_id, user_id)`) и запрет дублей |

## Миграции

Схема развивается версионными файлами Alembic в `migrations/versions/` (по одному файлу на логическое изменение, без squash):

| Файл | Что добавляет |
|---|---|
| `c5d8906a55b6_init_users_teams_team_members.py` | `users`, `teams`, `team_members`, индексы `users_email_lower_uidx`, `team_members_user_idx`, `UNIQUE(team_id, user_id)` |
| `f9aa62f5dc02_add_availability.py` | `availability`, `CHECK`-и, индекс `availability_user_weekday_idx`, `EXCLUDE`-ограничение `availability_no_overlap` (с `CREATE EXTENSION btree_gist`) |
| `a7513dbd4e5b_add_meetings_slots_votes.py` | `meetings`, `meeting_slots`, `votes`, индексы `meetings_team_created_idx`, `meeting_slots_meeting_idx`, `meeting_slots_one_selected_uidx`, `votes_slot_idx`, `UNIQUE(slot_id, user_id)` |

Развернуть схему на пустой БД одной командой:

```bash
alembic upgrade head

```bash
alembic upgrade head
```

`migrations/env.py` берёт `DATABASE_URL` из переменных окружения; строка подключения в `alembic.ini` не хранится.

## Seed

Скрипт Seed идемпотентен: создаёт трёх пользователей - owner@example.com, anna@example.com, boris@example.com (пароль secret123 для всех); команду Backend (владелец — owner@example.com), участники — anna@example.com, boris@example.com; недельную доступность для каждого пользователя (Пн 10:00–14:00, Ср 09:00–12:00, Пт 15:00–18:00); встречу Sync по спринту с двумя слотами (через 3 дня от текущего момента); голоса: anna@example.com — yes за первый слот, boris@example.com — maybe за второй.

```bash
python -m scripts.seed
```
## API

Базовый префикс `/api/v1`, JSON, аутентификация через `Authorization: Bearer <JWT>`. Полная интерактивная спецификация — `/docs` (OpenAPI). Единый формат ошибок:

```json
{ "error": { "code": "meeting_not_found", "message": "Meeting 42 not found", "details": null } }
```

Списки отдаются с пагинацией `limit`/`offset` в конверте `{ "items": [...], "total": N, "limit": L, "offset": O }`.

Сводка операций:

| Метод | Путь | Назначение | Успех |
|---|---|---|---|
| POST | `/auth/register` | Регистрация | 201 |
| POST | `/auth/login` | Вход, выдача JWT | 200 |
| GET | `/users/me` | Профиль | 200 |
| POST | `/teams` | Создать команду | 201 |
| GET | `/teams` | Мои команды (пагинация) | 200 |
| GET | `/teams/{id}` | Карточка команды | 200 |
| PATCH | `/teams/{id}` | Переименовать (owner) | 200 |
| DELETE | `/teams/{id}` | Удалить (owner) | 204 |
| POST | `/teams/{id}/members` | Добавить участника (owner) | 201 |
| DELETE | `/teams/{id}/members/{uid}` | Удалить участника (owner) | 204 |
| GET | `/users/me/availability` | Моя доступность | 200 |
| PUT | `/users/me/availability` | Заменить недельную доступность | 200 |
| POST | `/teams/{id}/meetings` | Создать встречу со слотами | 201 |
| GET | `/teams/{id}/meetings` | Встречи команды (пагинация) | 200 |
| GET | `/meetings/{id}` | Карточка встречи со слотами и голосами | 200 |
| PATCH | `/meetings/{id}` | Изменить (автор, `proposed`) | 200 |
| POST | `/meetings/{id}/confirm` | Подтвердить слот (автор) | 200 |
| POST | `/meetings/{id}/cancel` | Отменить (автор) | 200 |
| DELETE | `/meetings/{id}` | Удалить (автор) | 204 |
| PUT | `/meetings/{id}/slots/{sid}/vote` | Проголосовать (upsert) | 200 |
| DELETE | `/meetings/{id}/slots/{sid}/vote` | Отозвать голос | 204 |

## Тесты

```bash
pytest -q
```

Интеграционные тесты поднимают схему миграциями на чистой тестовой БД PostgreSQL и проверяют API через `httpx.AsyncClient`. Сквозной сценарий (`tests/test_e2e_scenario.py`): регистрация двух пользователей → создание команды → доступность → встреча с двумя слотами → голосование → подтверждение слота → встреча в списке со статусом `confirmed`.

## CI/CD

[![CI](https://github.com/USER/REPO/actions/workflows/ci.yml/badge.svg)](https://github.com/USER/REPO/actions/workflows/ci.yml)

- **CI** запускается на каждый `push` и `pull_request`: установка зависимостей, `ruff check .`, подъём PostgreSQL как service-контейнера, `alembic upgrade head` на чистой БД, `pytest`.
- **CD** запускается при слиянии в `main`: сборка образа, деплой, применение миграций. Секреты хранятся в GitHub Secrets.

## Структура репозитория

```
app/
  main.py            # FastAPI-приложение, /health, подключение роутеров
  config.py          # Settings из переменных окружения
  api/               # HTTP-слой: роутеры, зависимости, обработчики ошибок
  schemas/           # Pydantic-схемы запросов/ответов
  services/          # бизнес-логика и границы транзакций
  db/                # DeclarativeBase, session, модели
  security/          # хеширование паролей, JWT
migrations/          # Alembic, версионные файлы схемы
scripts/             # wait_for_db.py, seed.py
tests/               # интеграционные тесты
```