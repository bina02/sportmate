from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

# Push services the browsers in use deliver through. The worker posts to the endpoint
# a client gives, so only these hosts are accepted.
PUSH_SERVICE_HOSTS = (
    "fcm.googleapis.com",
    "android.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)


def is_push_service(endpoint: str) -> bool:
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(
        host == allowed or host.endswith("." + allowed) for allowed in PUSH_SERVICE_HOSTS
    )


class PushConfig(BaseModel):
    public_key: str | None = Field(
        description="VAPID public key for `PushManager.subscribe`; null when push is off"
    )


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class PushSubscriptionCreate(BaseModel):
    """`PushSubscription.toJSON()` from the browser; `expirationTime` is ignored."""

    endpoint: str = Field(max_length=2000)
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def _known_push_service(cls, value: str) -> str:
        if not is_push_service(value):
            raise ValueError("not a known push service endpoint")
        return value
