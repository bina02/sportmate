from fastapi import APIRouter

from app.api.v1.routes import (
    attendance,
    auth,
    chat,
    friends,
    games,
    health,
    host_transfers,
    my_games,
    notifications,
    oauth,
    participations,
    push,
    realtime,
    reference,
    reports,
    urgent_calls,
    users,
    venues,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(oauth.router)
api_router.include_router(my_games.router)
api_router.include_router(reports.router)
api_router.include_router(users.router)
api_router.include_router(friends.router)
api_router.include_router(reference.router)
api_router.include_router(venues.router)
api_router.include_router(games.router)
api_router.include_router(participations.router)
api_router.include_router(attendance.router)
api_router.include_router(urgent_calls.router)
api_router.include_router(host_transfers.router)
api_router.include_router(chat.router)
api_router.include_router(notifications.router)
api_router.include_router(push.router)
api_router.include_router(realtime.router)
