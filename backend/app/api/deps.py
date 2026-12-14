from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.redis import get_redis
from app.core.security import InvalidTokenError, decode_access_token
from app.models import User
from app.repositories.game_repository import GameRepository
from app.repositories.sport_repository import SportRepository
from app.repositories.user_repository import UserRepository
from app.repositories.venue_repository import VenueRepository
from app.services.auth_service import AuthService
from app.services.game_service import GameService
from app.services.user_service import UserService
from app.services.venue_service import VenueService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def get_venue_service(session: SessionDep) -> VenueService:
    return VenueService(VenueRepository(session))


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(session, UserRepository(session))


def get_user_service(session: SessionDep) -> UserService:
    return UserService(session, UserRepository(session), SportRepository(session))


def get_game_service(session: SessionDep) -> GameService:
    return GameService(
        session, GameRepository(session), SportRepository(session), VenueRepository(session)
    )


VenueServiceDep = Annotated[VenueService, Depends(get_venue_service)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
GameServiceDep = Annotated[GameService, Depends(get_game_service)]

# auto_error=False so a missing header gets the same 401 as a bad token
# (HTTPBearer's own error is a 403 in older FastAPI releases).
_bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")


async def get_current_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise unauthorized from None
    # Look the user up on every request: a deleted account stops working immediately
    # even though its token has not expired yet.
    user = await UserRepository(session).get(user_id)
    if user is None:
        raise unauthorized
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
