from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class VotePut(BaseModel):
    response: Literal["yes", "no", "maybe"]


class VoteReadResponse(BaseModel):
    slot_id: int
    user_id: int
    response: str
    voted_at: datetime
