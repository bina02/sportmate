from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.middleware import (
    BodySizeLimitMiddleware,
    OriginVerifyMiddleware,
    UploadAuthMiddleware,
)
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
    # Starlette runs the middleware added last first: CORS sees every answer, including
    # a 413 from the size limit, so the browser can read it. The size limit runs before
    # the upload auth check, and both before the body is read.
    app.add_middleware(UploadAuthMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    if settings.origin_verify_secret:
        app.add_middleware(
            OriginVerifyMiddleware,
            secret=settings.origin_verify_secret,
            exempt=frozenset({f"{settings.api_v1_prefix}/health"}),
        )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    if settings.media_storage == "local":
        # On AWS, CloudFront serves /media/* from S3 and this mount does not exist.
        Path(settings.media_dir).mkdir(parents=True, exist_ok=True)
        app.mount(settings.media_base_url, StaticFiles(directory=settings.media_dir), "media")
    return app


app = create_app()
