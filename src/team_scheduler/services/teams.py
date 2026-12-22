from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from team_scheduler.db.models.team import Team, TeamMember
from team_scheduler.db.models.user import User


class TeamNotFoundError(Exception):
    pass


class NotTeamOwnerError(Exception):
    pass


class UserNotFoundError(Exception):
    pass


class AlreadyMemberError(Exception):
    pass


class CannotRemoveOwnerError(Exception):
    pass


async def create_team(session: AsyncSession, *, owner_id: int, name: str) -> Team:
    team = Team(name=name, owner_id=owner_id)
    session.add(team)
    await session.flush()
    session.add(TeamMember(team_id=team.id, user_id=owner_id, role="owner"))
    await session.commit()
    await session.refresh(team)
    return team


async def list_my_teams(
    session: AsyncSession, *, user_id: int, limit: int, offset: int
) -> tuple[list[tuple[Team, str]], int]:
    total_stmt = (
        select(func.count())
        .select_from(Team)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(TeamMember.user_id == user_id)
    )
    total = (await session.execute(total_stmt)).scalar_one()

    stmt = (
        select(Team, TeamMember.role)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(TeamMember.user_id == user_id)
        .order_by(Team.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(stmt)).all()
    return list(rows), total


async def get_team_with_members(session: AsyncSession, *, team_id: int) -> Team:
    stmt = (
        select(Team)
        .where(Team.id == team_id)
        .options(selectinload(Team.members))
    )
    team = (await session.execute(stmt)).scalar_one_or_none()
    if team is None:
        raise TeamNotFoundError
    return team


async def add_member(
    session: AsyncSession, *, team_id: int, actor_id: int, email: str
) -> tuple[TeamMember, User]:
    team = await session.get(Team, team_id)
    if team is None:
        raise TeamNotFoundError
    if team.owner_id != actor_id:
        raise NotTeamOwnerError

    user_stmt = select(User).where(User.email.ilike(email))
    user = (await session.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        raise UserNotFoundError

    member = TeamMember(team_id=team_id, user_id=user.id, role="member")
    session.add(member)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AlreadyMemberError from exc
    await session.refresh(member)
    return member, user


async def remove_member(
    session: AsyncSession, *, team_id: int, actor_id: int, target_user_id: int
) -> None:
    team = await session.get(Team, team_id)
    if team is None:
        raise TeamNotFoundError
    if team.owner_id != actor_id:
        raise NotTeamOwnerError
    if target_user_id == team.owner_id:
        raise CannotRemoveOwnerError

    stmt = select(TeamMember).where(
        TeamMember.team_id == team_id, TeamMember.user_id == target_user_id
    )
    member = (await session.execute(stmt)).scalar_one_or_none()
    if member is None:
        raise UserNotFoundError

    await session.delete(member)
    await session.commit()