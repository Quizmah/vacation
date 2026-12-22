from datetime import datetime

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.db.models.meeting import Meeting, MeetingSlot, Vote
from team_scheduler.db.models.team import TeamMember


class MeetingNotFoundError(Exception):
    pass


class NotTeamMemberError(Exception):
    pass


class InvalidStatusError(Exception):
    pass


class SlotNotFoundError(Exception):
    pass


class VoteNotFoundError(Exception):
    pass


async def _load_slot_context(
    session: AsyncSession, *, meeting_id: int, slot_id: int, user_id: int
) -> tuple[Meeting, MeetingSlot]:
    meeting = (
        await session.execute(select(Meeting).where(Meeting.id == meeting_id))
    ).scalar_one_or_none()
    if meeting is None:
        raise MeetingNotFoundError

    is_member = (
        await session.execute(
            select(TeamMember.id).where(
                TeamMember.team_id == meeting.team_id, TeamMember.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    if is_member is None:
        raise NotTeamMemberError

    slot = (
        await session.execute(
            select(MeetingSlot).where(
                MeetingSlot.id == slot_id, MeetingSlot.meeting_id == meeting_id
            )
        )
    ).scalar_one_or_none()
    if slot is None:
        raise SlotNotFoundError
    return meeting, slot


async def upsert_vote(
    session: AsyncSession,
    *,
    meeting_id: int,
    slot_id: int,
    user_id: int,
    response: str,
) -> Vote:
    meeting, _ = await _load_slot_context(
        session, meeting_id=meeting_id, slot_id=slot_id, user_id=user_id
    )
    if meeting.status != "proposed":
        raise InvalidStatusError

    stmt = (
        pg_insert(Vote)
        .values(slot_id=slot_id, user_id=user_id, response=response)
        .on_conflict_do_update(
            index_elements=["slot_id", "user_id"],
            set_={"response": response, "voted_at": datetime.now().astimezone()},
        )
    )
    await session.execute(stmt)
    await session.commit()

    vote = (
        await session.execute(
            select(Vote).where(Vote.slot_id == slot_id, Vote.user_id == user_id)
        )
    ).scalar_one()
    return vote


async def delete_vote(
    session: AsyncSession, *, meeting_id: int, slot_id: int, user_id: int
) -> None:
    await _load_slot_context(
        session, meeting_id=meeting_id, slot_id=slot_id, user_id=user_id
    )
    result = await session.execute(
        sa_delete(Vote).where(Vote.slot_id == slot_id, Vote.user_id == user_id)
    )
    if result.rowcount == 0:
        raise VoteNotFoundError
    await session.commit()
