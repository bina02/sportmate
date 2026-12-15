from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import AuthProvider
from app.models._types import pg_enum
from app.models.base import Base
from app.models.user import User


class UserIdentity(Base):
    """A LINE or Google account linked to a user, found again by the provider's subject id.

    The subject (`sub` in the provider's ID token) never changes for one account, unlike
    the email, so it is what identifies the person on later logins.
    """

    __tablename__ = "user_identities"
    __table_args__ = (
        # One external account belongs to one user...
        UniqueConstraint("provider", "subject"),
        # ...and a user links at most one account per provider.
        UniqueConstraint("user_id", "provider"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[AuthProvider] = mapped_column(pg_enum(AuthProvider, "auth_provider"))
    subject: Mapped[str] = mapped_column(String(255))
    # The email the provider reported when the account was linked, shown in settings.
    email: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship()
