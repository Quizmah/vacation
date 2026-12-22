from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from team_scheduler.config import settings
from team_scheduler.db.session import get_session
from team_scheduler.schemas.auth import LoginRequest, Token
from team_scheduler.schemas.user import UserCreate, UserRead
from team_scheduler.security.jwt import create_access_token
from team_scheduler.services import auth as auth_service

router = APIRouter()


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserCreate,
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    try:
        user = await auth_service.register(
            session, email=payload.email, name=payload.name, password=payload.password
        )
    except auth_service.EmailAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": {"code": "email_taken", "message": "Email already registered"}},
        ) from None
    return UserRead.model_validate(user)


@router.post("/login", response_model=Token)
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> Token:
    try:
        user = await auth_service.authenticate(
            session, email=payload.email, password=payload.password
        )
    except auth_service.InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized"
            ) from None
    token = create_access_token(subject=str(user.id))
    return Token(access_token=token, expires_in=settings.jwt_expire_minutes * 60)
