FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# uv из официального образа
COPY --from=ghcr.io/astral-sh/uv:0.4.28 /uv /uvx /bin/

# Зависимости (без проекта — кешируется отдельным слоем)
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# Код
COPY src ./src
COPY scripts ./scripts
COPY migrations ./migrations
COPY alembic.ini ./

# Установить проект в venv
RUN uv sync --frozen --no-dev

# Использовать venv напрямую
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# Миграции применяются при старте контейнера — это и есть «схема обновляется после деплоя»
CMD ["sh", "-c", "alembic upgrade head && uvicorn team_scheduler.main:app --host 0.0.0.0 --port 8000"]