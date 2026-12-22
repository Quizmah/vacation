import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from team_scheduler.db.session import engine
from team_scheduler.main import app


@pytest_asyncio.fixture(autouse=True)
async def clean_db():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE votes, meeting_slots, meetings, availability, "
                "team_members, teams, users RESTART IDENTITY CASCADE"
            )
        )
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
