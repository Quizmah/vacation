from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.api.deps import get_current_user
from team_scheduler.db.models.user import User
from team_scheduler.db.session import get_session
from team_scheduler.schemas.availability import AvailabilityPut, AvailabilityRead
from team_scheduler.services import availability as availability_service

router = APIRouter()


@router.get("", response_model=list[AvailabilityRead])
async def get_my_availability(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[AvailabilityRead]:
    rows = await availability_service.get_availability(session, user_id=current_user.id)
    return [AvailabilityRead.model_validate(r) for r in rows]


@router.put("", response_model=list[AvailabilityRead])
async def set_my_availability(
    payload: AvailabilityPut,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[AvailabilityRead]:
    try:
        rows = await availability_service.set_availability(
            session, user_id=current_user.id, intervals=payload.intervals
        )
    except availability_service.AvailabilityOverlapError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="availability_overlap",
        ) from None
    return [AvailabilityRead.model_validate(r) for r in rows]
