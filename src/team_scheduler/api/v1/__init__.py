from fastapi import APIRouter

from team_scheduler.api.v1 import auth, availability, meetings, teams, users, votes

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(teams.router, prefix="/teams", tags=["teams"])
api_router.include_router(
    availability.router, prefix="/users/me/availability", tags=["availability"]
)
api_router.include_router(meetings.router, tags=["meetings"])
api_router.include_router(votes.router, tags=["votes"])
