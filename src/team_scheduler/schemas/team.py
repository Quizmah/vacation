from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class TeamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    owner_id: int
    created_at: datetime


class TeamMemberRead(BaseModel):
    user_id: int
    name: str
    role: str
    joined_at: datetime


class TeamReadWithMembers(TeamRead):
    members: list[TeamMemberRead]


class TeamListItem(BaseModel):
    id: int
    name: str
    owner_id: int
    role: str
    created_at: datetime


class TeamPage(BaseModel):
    items: list[TeamListItem]
    total: int
    limit: int
    offset: int


class AddMemberRequest(BaseModel):
    email: EmailStr
