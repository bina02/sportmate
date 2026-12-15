from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.redis import redis_client
from app.realtime.hub import ConnectionHub
from app.services.oauth.providers import oauth_http


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # WebSocket connections of this process and their Redis subscription.
    app.state.hub = ConnectionHub(redis_client)
    await app.state.hub.start()
    yield
    await app.state.hub.stop()
    await oauth_http.aclose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Find people to play with in Okinawa. Games confirm when the roster fills.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
