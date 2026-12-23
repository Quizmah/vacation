"""Идемпотентный seed: заполняет БД тестовыми данными.

Запуск: uv run python -m scripts.seed
Повторный запуск безопасен: существующие записи не дублируются.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.db.models.availability import Availability
from team_scheduler.db.models.meeting import Meeting, MeetingSlot, Vote
from team_scheduler.db.models.team import Team, TeamMember
from team_scheduler.db.models.user import User
from team_scheduler.db.session import SessionLocal
from team_scheduler.security.password import hash_password

PASSWORD = "secret123"

USERS = [
    ("owner@example.com", "Owner"),
    ("anna@example.com", "Anna"),
    ("boris@example.com", "Boris"),
]

TEAM_NAME = "Backend"
MEETING_TITLE = "Sync по спринту"


async def get_or_create_user(session: AsyncSession, *, email: str, name: str) -> User:
    stmt = select(User).where(User.email.ilike(email))
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is not None:
        return user
    user = User(email=email, name=name, password_hash=hash_password(PASSWORD))
    session.add(user)
    await session.flush()
    return user


async def get_or_create_team(session: AsyncSession, *, owner: User, name: str) -> Team:
    stmt = select(Team).where(Team.owner_id == owner.id, Team.name == name)
    team = (await session.execute(stmt)).scalar_one_or_none()
    if team is not None:
        return team
    team = Team(name=name, owner_id=owner.id)
    session.add(team)
    await session.flush()
    session.add(TeamMember(team_id=team.id, user_id=owner.id, role="owner"))
    await session.flush()
    return team


async def ensure_member(session: AsyncSession, *, team: Team, user: User) -> None:
    stmt = select(TeamMember).where(
        TeamMember.team_id == team.id, TeamMember.user_id == user.id
    )
    member = (await session.execute(stmt)).scalar_one_or_none()
    if member is None:
        session.add(TeamMember(team_id=team.id, user_id=user.id, role="member"))
        await session.flush()


async def ensure_availability(session: AsyncSession, *, user: User) -> None:
    stmt = select(Availability).where(Availability.user_id == user.id).limit(1)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        return
    intervals = [
        (0, "10:00:00", "14:00:00"),
        (2, "09:00:00", "12:00:00"),
        (4, "15:00:00", "18:00:00"),
    ]
    from datetime import time

    for weekday, start_time, end_time in intervals:
        session.add(
            Availability(
                user_id=user.id,
                weekday=weekday,
                start_time=time.fromisoformat(start_time),
                end_time=time.fromisoformat(end_time),
            )
        )
    await session.flush()


async def get_or_create_meeting(
    session: AsyncSession, *, team: Team, author: User, title: str
) -> Meeting:
    stmt = select(Meeting).where(Meeting.team_id == team.id, Meeting.title == title)
    meeting = (await session.execute(stmt)).scalar_one_or_none()
    if meeting is not None:
        return meeting

    base = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(days=3)
    slots_data = [
        (base, base + timedelta(hours=1)),
        (base + timedelta(hours=4), base + timedelta(hours=5)),
    ]
    meeting = Meeting(
        team_id=team.id,
        created_by=author.id,
        title=title,
        description="Обсудить прогресс за неделю",
    )
    session.add(meeting)
    await session.flush()
    for start_at, end_at in slots_data:
        session.add(MeetingSlot(meeting_id=meeting.id, start_at=start_at, end_at=end_at))
    await session.flush()
    return meeting


async def ensure_votes(session: AsyncSession, *, meeting: Meeting) -> None:
    stmt = select(MeetingSlot).where(MeetingSlot.meeting_id == meeting.id).order_by(
        MeetingSlot.start_at
    )
    slots = list((await session.execute(stmt)).scalars().all())
    if len(slots) < 2:
        return

    users_stmt = select(User).where(User.email.in_(["anna@example.com", "boris@example.com"]))
    users = list((await session.execute(users_stmt)).scalars().all())
    if len(users) < 2:
        return

    # Anna голосует "yes" за первый слот, Boris — "maybe" за второй
    votes_to_create = [
        (slots[0].id, users[0].id, "yes"),
        (slots[1].id, users[1].id, "maybe"),
    ]
    for slot_id, user_id, response in votes_to_create:
        stmt = select(Vote).where(Vote.slot_id == slot_id, Vote.user_id == user_id)
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing is None:
            session.add(Vote(slot_id=slot_id, user_id=user_id, response=response))
    await session.flush()


async def seed() -> None:
    async with SessionLocal() as session:
        users = [
            await get_or_create_user(session, email=email, name=name)
            for email, name in USERS
        ]
        owner, anna, boris = users

        team = await get_or_create_team(session, owner=owner, name=TEAM_NAME)
        for user in (anna, boris):
            await ensure_member(session, team=team, user=user)

        for user in users:
            await ensure_availability(session, user=user)

        meeting = await get_or_create_meeting(
            session, team=team, author=owner, title=MEETING_TITLE
        )
        await ensure_votes(session, meeting=meeting)

        await session.commit()

    print("Seed completed:")
    print(f"  users: {[u[0] for u in USERS]} (password: {PASSWORD})")
    print(f"  team: {TEAM_NAME}")
    print(f"  meeting: {MEETING_TITLE}")


if __name__ == "__main__":
    asyncio.run(seed())