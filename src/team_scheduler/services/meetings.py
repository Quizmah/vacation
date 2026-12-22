
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from team_scheduler.db.models.meeting import Meeting, MeetingSlot
from team_scheduler.db.models.team import TeamMember
from team_scheduler.schemas.meeting import SlotCreate


class MeetingNotFoundError(Exception):
    pass


class NotTeamMemberError(Exception):
    pass


class NotMeetingAuthorError(Exception):
    pass


class InvalidStatusError(Exception):
    pass


class TooFewSlotsError(Exception):
    pass


class SlotNotFoundError(Exception):
    pass


async def _is_team_member(session: AsyncSession, *, team_id: int, user_id: int) -> bool:
    stmt = select(TeamMember.id).where(
        TeamMember.team_id == team_id, TeamMember.user_id == user_id
    )
    return (await session.execute(stmt)).scalar_one_or_none() is not None


async def create_meeting(
    session: AsyncSession,
    *,
    team_id: int,
    author_id: int,
    title: str,
    description: str | None,
    slots: list[SlotCreate],
) -> Meeting:
    if not await _is_team_member(session, team_id=team_id, user_id=author_id):
        raise NotTeamMemberError
    if len(slots) < 2:
        raise TooFewSlotsError

    meeting = Meeting(
        team_id=team_id,
        created_by=author_id,
        title=title,
        description=description,
    )
    session.add(meeting)
    await session.flush()
    for slot in slots:
        session.add(
            MeetingSlot(
                meeting_id=meeting.id,
                start_at=slot.start_at,
                end_at=slot.end_at,
            )
        )
    await session.commit()

    stmt = (
        select(Meeting)
        .where(Meeting.id == meeting.id)
        .options(selectinload(Meeting.slots).selectinload(MeetingSlot.votes))
    )
    return (await session.execute(stmt)).scalar_one()


async def list_meetings(
    session: AsyncSession,
    *,
    team_id: int,
    user_id: int,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[Meeting], int]:
    if not await _is_team_member(session, team_id=team_id, user_id=user_id):
        raise NotTeamMemberError

    total_stmt = select(func.count()).select_from(Meeting).where(Meeting.team_id == team_id)
    if status is not None:
        total_stmt = total_stmt.where(Meeting.status == status)
    total = (await session.execute(total_stmt)).scalar_one()

    stmt = (
        select(Meeting)
        .where(Meeting.team_id == team_id)
        .order_by(Meeting.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if status is not None:
        stmt = stmt.where(Meeting.status == status)
    rows = list((await session.execute(stmt)).scalars().all())
    return rows, total


async def get_meeting_full(
    session: AsyncSession, *, meeting_id: int, user_id: int
) -> Meeting:
    stmt = (
        select(Meeting)
        .where(Meeting.id == meeting_id)
        .options(
            selectinload(Meeting.slots).selectinload(MeetingSlot.votes)
        )
    )
    meeting = (await session.execute(stmt)).scalar_one_or_none()
    if meeting is None:
        raise MeetingNotFoundError
    if not await _is_team_member(session, team_id=meeting.team_id, user_id=user_id):
        raise NotTeamMemberError
    return meeting


async def update_meeting(
    session: AsyncSession,
    *,
    meeting_id: int,
    actor_id: int,
    title: str | None,
    description: str | None,
) -> Meeting:
    stmt = select(Meeting).where(Meeting.id == meeting_id).with_for_update()
    meeting = (await session.execute(stmt)).scalar_one_or_none()
    if meeting is None:
        raise MeetingNotFoundError
    if meeting.created_by != actor_id:
        raise NotMeetingAuthorError
    if meeting.status != "proposed":
        raise InvalidStatusError
    if title is not None:
        meeting.title = title
    if description is not None:
        meeting.description = description
    await session.commit()
    return await get_meeting_full(session, meeting_id=meeting_id, user_id=actor_id)


async def confirm_meeting(
    session: AsyncSession, *, meeting_id: int, actor_id: int, slot_id: int
) -> Meeting:
    stmt = select(Meeting).where(Meeting.id == meeting_id).with_for_update()
    meeting = (await session.execute(stmt)).scalar_one_or_none()
    if meeting is None:
        raise MeetingNotFoundError
    if meeting.created_by != actor_id:
        raise NotMeetingAuthorError
    if meeting.status != "proposed":
        raise InvalidStatusError

    slot_stmt = select(MeetingSlot).where(
        MeetingSlot.id == slot_id, MeetingSlot.meeting_id == meeting_id
    )
    slot = (await session.execute(slot_stmt)).scalar_one_or_none()
    if slot is None:
        raise SlotNotFoundError

    await session.execute(
        update(MeetingSlot)
        .where(MeetingSlot.meeting_id == meeting_id)
        .values(is_selected=False)
    )
    await session.execute(
        update(MeetingSlot).where(MeetingSlot.id == slot_id).values(is_selected=True)
    )
    meeting.status = "confirmed"
    await session.commit()
    return await get_meeting_full(session, meeting_id=meeting_id, user_id=actor_id)


async def cancel_meeting(
    session: AsyncSession, *, meeting_id: int, actor_id: int
) -> Meeting:
    stmt = select(Meeting).where(Meeting.id == meeting_id).with_for_update()
    meeting = (await session.execute(stmt)).scalar_one_or_none()
    if meeting is None:
        raise MeetingNotFoundError
    if meeting.created_by != actor_id:
        raise NotMeetingAuthorError
    if meeting.status not in ("proposed", "confirmed"):
        raise InvalidStatusError

    await session.execute(
        update(MeetingSlot)
        .where(MeetingSlot.meeting_id == meeting_id)
        .values(is_selected=False)
    )
    meeting.status = "cancelled"
    await session.commit()
    return await get_meeting_full(session, meeting_id=meeting_id, user_id=actor_id)


async def delete_meeting(
    session: AsyncSession, *, meeting_id: int, actor_id: int
) -> None:
    stmt = select(Meeting).where(Meeting.id == meeting_id)
    meeting = (await session.execute(stmt)).scalar_one_or_none()
    if meeting is None:
        raise MeetingNotFoundError
    if meeting.created_by != actor_id:
        raise NotMeetingAuthorError
    await session.delete(meeting)
    await session.commit()
