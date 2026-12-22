from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.api.deps import get_current_user
from team_scheduler.db.models.meeting import Meeting
from team_scheduler.db.models.user import User
from team_scheduler.db.session import get_session
from team_scheduler.schemas.meeting import (
    ConfirmRequest,
    MeetingCreate,
    MeetingListItem,
    MeetingPage,
    MeetingReadFull,
    MeetingUpdate,
    SlotRead,
    VoteRead,
)
from team_scheduler.services import meetings as meetings_service

router = APIRouter()


def _to_full(meeting: Meeting) -> MeetingReadFull:
    return MeetingReadFull(
        id=meeting.id,
        team_id=meeting.team_id,
        created_by=meeting.created_by,
        title=meeting.title,
        description=meeting.description,
        status=meeting.status,
        created_at=meeting.created_at,
        slots=[
            SlotRead(
                id=s.id,
                start_at=s.start_at,
                end_at=s.end_at,
                is_selected=s.is_selected,
                votes=[
                    VoteRead(user_id=v.user_id, name=v.user.name, response=v.response)
                    for v in s.votes
                ],
            )
            for s in meeting.slots
        ],
    )


@router.post(
    "/teams/{team_id}/meetings",
    response_model=MeetingReadFull,
    status_code=status.HTTP_201_CREATED,
)
async def create_meeting(
    team_id: int,
    payload: MeetingCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeetingReadFull:
    try:
        meeting = await meetings_service.create_meeting(
            session,
            team_id=team_id,
            author_id=current_user.id,
            title=payload.title,
            description=payload.description,
            slots=payload.slots,
        )
    except meetings_service.NotTeamMemberError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except meetings_service.TooFewSlotsError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="at_least_two_slots_required",
        ) from None
    return _to_full(meeting)


@router.get("/teams/{team_id}/meetings", response_model=MeetingPage)
async def list_meetings(
    team_id: int,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeetingPage:
    try:
        rows, total = await meetings_service.list_meetings(
            session,
            team_id=team_id,
            user_id=current_user.id,
            status=status_filter,
            limit=limit,
            offset=offset,
        )
    except meetings_service.NotTeamMemberError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None

    items = [
        MeetingListItem(
            id=m.id,
            team_id=m.team_id,
            title=m.title,
            status=m.status,
            created_by=m.created_by,
            created_at=m.created_at,
        )
        for m in rows
    ]
    return MeetingPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/meetings/{meeting_id}", response_model=MeetingReadFull)
async def get_meeting(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeetingReadFull:
    try:
        meeting = await meetings_service.get_meeting_full(
            session, meeting_id=meeting_id, user_id=current_user.id
        )
    except meetings_service.MeetingNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except meetings_service.NotTeamMemberError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    return _to_full(meeting)


@router.patch("/meetings/{meeting_id}", response_model=MeetingReadFull)
async def update_meeting(
    meeting_id: int,
    payload: MeetingUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeetingReadFull:
    try:
        meeting = await meetings_service.update_meeting(
            session,
            meeting_id=meeting_id,
            actor_id=current_user.id,
            title=payload.title,
            description=payload.description,
        )
    except meetings_service.MeetingNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except meetings_service.NotMeetingAuthorError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except meetings_service.InvalidStatusError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="invalid_status"
        ) from None
    return _to_full(meeting)


@router.post("/meetings/{meeting_id}/confirm", response_model=MeetingReadFull)
async def confirm_meeting(
    meeting_id: int,
    payload: ConfirmRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeetingReadFull:
    try:
        meeting = await meetings_service.confirm_meeting(
            session,
            meeting_id=meeting_id,
            actor_id=current_user.id,
            slot_id=payload.slot_id,
        )
    except meetings_service.MeetingNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except meetings_service.NotMeetingAuthorError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except meetings_service.InvalidStatusError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="invalid_status"
        ) from None
    except meetings_service.SlotNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="slot_not_in_meeting"
        ) from None
    return _to_full(meeting)


@router.post("/meetings/{meeting_id}/cancel", response_model=MeetingReadFull)
async def cancel_meeting(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MeetingReadFull:
    try:
        meeting = await meetings_service.cancel_meeting(
            session, meeting_id=meeting_id, actor_id=current_user.id
        )
    except meetings_service.MeetingNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except meetings_service.NotMeetingAuthorError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except meetings_service.InvalidStatusError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="invalid_status"
        ) from None
    return _to_full(meeting)


@router.delete("/meetings/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meeting(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await meetings_service.delete_meeting(
            session, meeting_id=meeting_id, actor_id=current_user.id
        )
    except meetings_service.MeetingNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except meetings_service.NotMeetingAuthorError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
