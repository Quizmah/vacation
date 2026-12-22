from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.api.deps import get_current_user
from team_scheduler.db.models.user import User
from team_scheduler.db.session import get_session
from team_scheduler.schemas.vote import VotePut, VoteReadResponse
from team_scheduler.services import votes as votes_service

router = APIRouter()


@router.put(
    "/meetings/{meeting_id}/slots/{slot_id}/vote",
    response_model=VoteReadResponse,
)
async def vote(
    meeting_id: int,
    slot_id: int,
    payload: VotePut,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> VoteReadResponse:
    try:
        vote = await votes_service.upsert_vote(
            session,
            meeting_id=meeting_id,
            slot_id=slot_id,
            user_id=current_user.id,
            response=payload.response,
        )
    except votes_service.MeetingNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except votes_service.NotTeamMemberError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except votes_service.SlotNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except votes_service.InvalidStatusError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="invalid_status"
        ) from None
    return VoteReadResponse(
        slot_id=vote.slot_id,
        user_id=vote.user_id,
        response=vote.response,
        voted_at=vote.voted_at,
    )


@router.delete(
    "/meetings/{meeting_id}/slots/{slot_id}/vote",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unvote(
    meeting_id: int,
    slot_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await votes_service.delete_vote(
            session, meeting_id=meeting_id, slot_id=slot_id, user_id=current_user.id
        )
    except votes_service.MeetingNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except votes_service.NotTeamMemberError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="forbidden"
        ) from None
    except votes_service.SlotNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
    except votes_service.VoteNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="not_found"
        ) from None
