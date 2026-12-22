from fastapi import FastAPI

from team_scheduler.api.errors import register_exception_handlers
from team_scheduler.api.v1 import api_router

app = FastAPI(title="Team Scheduler", version="0.1.0")

register_exception_handlers(app)
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
