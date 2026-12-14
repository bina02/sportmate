from fastapi import APIRouter

from app.api.v1.routes import (
    attendance,
    auth,
    friends,
    games,
    health,
    participations,
    reference,
    users,
    venues,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(friends.router)
api_router.include_router(reference.router)
api_router.include_router(venues.router)
api_router.include_router(games.router)
api_router.include_router(participations.router)
api_router.include_router(attendance.router)
