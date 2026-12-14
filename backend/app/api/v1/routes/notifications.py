from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import CurrentUserDep, NotificationServiceDep
from app.schemas.notification import NotificationRead, UnreadNotifications

router = APIRouter(prefix="/notifications", tags=["notifications"])

_NO_CONTENT = status.HTTP_204_NO_CONTENT


@router.get("", response_model=list[NotificationRead])
async def list_notifications(
    user: CurrentUserDep,
    service: NotificationServiceDep,
    before: Annotated[int | None, Query(description="Notification id; older ones only")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[NotificationRead]:
    """Your notifications, newest first. Page back with `before=<last id>`."""
    rows = await service.inbox(user, before_id=before, limit=limit)
    return [NotificationRead.build(row, game_title) for row, game_title in rows]


@router.get("/unread-count", response_model=UnreadNotifications)
async def count_unread_notifications(
    user: CurrentUserDep, service: NotificationServiceDep
) -> UnreadNotifications:
    return UnreadNotifications(unread_count=await service.unread_count(user))


@router.post("/read-all", status_code=_NO_CONTENT)
async def mark_all_read(user: CurrentUserDep, service: NotificationServiceDep) -> Response:
    await service.mark_read(user)
    return Response(status_code=_NO_CONTENT)


@router.post("/{notification_id}/read", status_code=_NO_CONTENT)
async def mark_read(
    notification_id: int, user: CurrentUserDep, service: NotificationServiceDep
) -> Response:
    """Mark one notification as read. Marking it again is fine."""
    if not await service.mark_read(user, notification_id) and not await service.owns(
        user, notification_id
    ):
        raise HTTPException(404, "Notification not found")
    return Response(status_code=_NO_CONTENT)
