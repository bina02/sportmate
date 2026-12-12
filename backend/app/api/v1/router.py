from fastapi import APIRouter

from app.api.v1.routes import health, venues

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(venues.router)
