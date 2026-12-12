from typing import Annotated

from fastapi import Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.redis import get_redis
from app.repositories.venue_repository import VenueRepository
from app.services.venue_service import VenueService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def get_venue_service(session: SessionDep) -> VenueService:
    return VenueService(VenueRepository(session))


VenueServiceDep = Annotated[VenueService, Depends(get_venue_service)]
