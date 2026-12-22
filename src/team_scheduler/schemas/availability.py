from datetime import time

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AvailabilityInterval(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def check_times(self) -> "AvailabilityInterval":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be greater than start_time")
        return self


class AvailabilityRead(AvailabilityInterval):
    model_config = ConfigDict(from_attributes=True)

    id: int


class AvailabilityPut(BaseModel):
    intervals: list[AvailabilityInterval]
