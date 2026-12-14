from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUserDep, PushSubscriptionServiceDep
from app.core.config import get_settings
from app.schemas.push import PushConfig, PushSubscriptionCreate

router = APIRouter(prefix="/push", tags=["push"])

_NO_CONTENT = status.HTTP_204_NO_CONTENT


@router.get("/config", response_model=PushConfig)
async def push_config() -> PushConfig:
    """The key a browser subscribes with. `public_key` is null when push is not set up."""
    settings = get_settings()
    return PushConfig(public_key=settings.vapid_public_key if settings.web_push_enabled else None)


@router.put("/subscriptions", status_code=_NO_CONTENT)
async def register_device(
    body: PushSubscriptionCreate, user: CurrentUserDep, service: PushSubscriptionServiceDep
) -> Response:
    """Send your notifications to this device too. Registering again refreshes the keys.

    A device registered by another account moves to yours.
    """
    await service.register(user, body.endpoint, body.keys.p256dh, body.keys.auth)
    return Response(status_code=_NO_CONTENT)


@router.delete("/subscriptions", status_code=_NO_CONTENT)
async def unregister_device(
    endpoint: Annotated[str, Query(max_length=2000)],
    user: CurrentUserDep,
    service: PushSubscriptionServiceDep,
) -> Response:
    """Stop push to this device. Removing one that is not registered is fine."""
    await service.unregister(user, endpoint)
    return Response(status_code=_NO_CONTENT)
