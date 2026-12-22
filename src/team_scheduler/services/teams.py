from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.db.models.team import Team, TeamMember


async def create_team(session: AsyncSession, *, owner_id: int, name: str) -> Team:
    team = Team(name=name, owner_id=owner_id)
    session.add(team)
    await session.flush()  # получаем team.id до коммита

    session.add(TeamMember(team_id=team.id, user_id=owner_id, role="owner"))
    await session.commit()
    await session.refresh(team)
    return team
