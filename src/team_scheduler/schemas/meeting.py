from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SlotCreate(BaseModel):
    start_at: datetime
    end_at: datetime

    @model_validator(mode="after")
    def check_times(self) -> "SlotCreate":
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be greater than start_at")
        return self


class MeetingCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    slots: list[SlotCreate]


class MeetingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None


class VoteRead(BaseModel):
    user_id: int
    name: str
    response: str


class SlotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    start_at: datetime
    end_at: datetime
    is_selected: bool
    votes: list[VoteRead] = []


class MeetingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    team_id: int
    created_by: int
    title: str
    description: str | None
    status: str
    created_at: datetime


class MeetingReadFull(MeetingRead):
    slots: list[SlotRead]


class MeetingListItem(BaseModel):
    id: int
    team_id: int
    title: str
    status: str
    created_by: int
    created_at: datetime


class MeetingPage(BaseModel):
    items: list[MeetingListItem]
    total: int
    limit: int
    offset: int


class ConfirmRequest(BaseModel):
    slot_id: int
