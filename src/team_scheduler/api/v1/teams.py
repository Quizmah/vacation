from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.api.deps import get_current_user
from team_scheduler.db.models.user import User
from team_scheduler.db.session import get_session
from team_scheduler.schemas.team import (
    AddMemberRequest,
    TeamCreate,
    TeamListItem,
    TeamMemberRead,
    TeamPage,
    TeamRead,
    TeamReadWithMembers,
)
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


@router.get("", response_model=TeamPage)
async def list_my_teams(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TeamPage:
    rows, total = await teams_service.list_my_teams(
        session, user_id=current_user.id, limit=limit, offset=offset
    )
    items = [
        TeamListItem(
            id=team.id,
            name=team.name,
            owner_id=team.owner_id,
            role=role,
            created_at=team.created_at,
        )
        for team, role in rows
    ]
    return TeamPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{team_id}", response_model=TeamReadWithMembers)
async def get_team(
    team_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TeamReadWithMembers:
    try:
        team = await teams_service.get_team_with_members(session, team_id=team_id)
    except teams_service.TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None

    if not any(m.user_id == current_user.id for m in team.members):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not_found")

    return TeamReadWithMembers(
        id=team.id,
        name=team.name,
        owner_id=team.owner_id,
        created_at=team.created_at,
        members=[
            TeamMemberRead(
                user_id=m.user_id,
                name=m.user.name,
                role=m.role,
                joined_at=m.joined_at,
            )
            for m in team.members
        ],
    )


@router.post(
    "/{team_id}/members", response_model=TeamMemberRead, status_code=status.HTTP_201_CREATED
)
async def add_member(
    team_id: int,
    payload: AddMemberRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TeamMemberRead:
    try:
        member, user = await teams_service.add_member(
            session, team_id=team_id, actor_id=current_user.id, email=payload.email
        )
    except teams_service.TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except teams_service.NotTeamOwnerError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except teams_service.UserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except teams_service.AlreadyMemberError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="already_member"
        ) from None
    return TeamMemberRead(
        user_id=member.user_id, name=user.name, role=member.role, joined_at=member.joined_at
    )


@router.delete("/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    team_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await teams_service.remove_member(
            session, team_id=team_id, actor_id=current_user.id, target_user_id=user_id
        )
    except teams_service.TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except teams_service.NotTeamOwnerError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except teams_service.CannotRemoveOwnerError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="cannot_remove_owner"
        ) from None
    except teams_service.UserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
