from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.api.deps import get_current_user
from team_scheduler.db.models.user import User
from team_scheduler.db.session import get_session
from team_scheduler.schemas.team import TeamCreate, TeamRead
from team_scheduler.services import teams as teams_service

router = APIRouter()


@router.post("", response_model=TeamRead, status_code=status.HTTP_201_CREATED)
async def create_team(
    payload: TeamCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TeamRead:
    team = await teams_service.create_team(session, owner_id=current_user.id, name=payload.name)
    return TeamRead.model_validate(team)
