from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from team_scheduler.db.base import Base

if TYPE_CHECKING:
    from team_scheduler.db.models.user import User


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="proposed")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    slots: Mapped[list["MeetingSlot"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('proposed','confirmed','cancelled')", name="meetings_status_check"
        ),
        CheckConstraint("length(btrim(title)) > 0", name="meetings_title_check"),
        Index("meetings_team_created_idx", "team_id", "created_at"),
    )


class MeetingSlot(Base):
    __tablename__ = "meeting_slots"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meeting_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_selected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    meeting: Mapped["Meeting"] = relationship(back_populates="slots")
    votes: Mapped[list["Vote"]] = relationship(
        back_populates="slot", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("end_at > start_at", name="meeting_slots_time_check"),
        Index("meeting_slots_meeting_idx", "meeting_id"),
        Index(
            "meeting_slots_one_selected_uidx",
            "meeting_id",
            unique=True,
            postgresql_where=text("is_selected"),
        ),
    )


class Vote(Base):
    __tablename__ = "votes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    slot_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("meeting_slots.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    response: Mapped[str] = mapped_column(String(10), nullable=False)
    voted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    slot: Mapped["MeetingSlot"] = relationship(back_populates="votes")
    user: Mapped["User"] = relationship(lazy="selectin")

    __table_args__ = (
        CheckConstraint("response IN ('yes','no','maybe')", name="votes_response_check"),
        UniqueConstraint("slot_id", "user_id", name="votes_slot_user_uq"),
        Index("votes_slot_idx", "slot_id"),
    )
