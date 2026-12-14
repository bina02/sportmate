from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class PushSubscription(TimestampMixin, Base):
    """One browser or installed app that takes Web Push for a user.

    The endpoint identifies the device's subscription at its push service. A device
    belongs to the account that registered it last, so a shared phone does not get
    another person's notifications after they switch accounts.
    """

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    # The keys the payload is encrypted with (RFC 8291), base64url as the browser gives them.
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    # When the account last registered this device.
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
