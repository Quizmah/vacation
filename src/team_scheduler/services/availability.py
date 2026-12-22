from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.db.models.availability import Availability
from team_scheduler.schemas.availability import AvailabilityInterval


class AvailabilityOverlapError(Exception):
    pass


async def get_availability(session: AsyncSession, *, user_id: int) -> list[Availability]:
    stmt = (
        select(Availability)
        .where(Availability.user_id == user_id)
        .order_by(Availability.weekday, Availability.start_time)
    )
    return list((await session.execute(stmt)).scalars().all())


async def set_availability(
    session: AsyncSession, *, user_id: int, intervals: list[AvailabilityInterval]
) -> list[Availability]:
    await session.execute(delete(Availability).where(Availability.user_id == user_id))
    for interval in intervals:
        session.add(
            Availability(
                user_id=user_id,
                weekday=interval.weekday,
                start_time=interval.start_time,
                end_time=interval.end_time,
            )
        )
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if "availability_no_overlap" in str(exc):
            raise AvailabilityOverlapError from exc
        raise
    return await get_availability(session, user_id=user_id)
