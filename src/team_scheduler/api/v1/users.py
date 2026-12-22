from fastapi import APIRouter, Depends

from team_scheduler.api.deps import get_current_user
from team_scheduler.db.models.user import User
from team_scheduler.schemas.user import UserRead

router = APIRouter()


@router.get("/me", response_model=UserRead)
async def read_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)
