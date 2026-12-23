from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import SkillLevel
from app.models._types import pg_enum
from app.models.base import Base, TimestampMixin
from app.models.sport import Sport


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # Both may be missing for an account made with LINE or Google: LINE shares an email
    # only if the user agrees, and a social account has no password until one is set.
    # PostgreSQL treats NULLs as distinct, so many accounts can have no email.
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    nickname: Mapped[str] = mapped_column(String(50))
    # The ID friends search for (domain/handles.py). None only for a deleted account,
    # which frees the handle for someone else.
    handle: Mapped[str | None] = mapped_column(String(20), unique=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    bio: Mapped[str | None] = mapped_column(Text)
    home_area: Mapped[str | None] = mapped_column(String(50))
    # None only for a deleted account.
    birth_date: Mapped[date | None] = mapped_column(Date)
    # Set when the user deleted their account. The row stays so that games, results and
    # chat messages keep pointing at someone; everything personal in it is wiped.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the account was tied to a phone: an SMS code, or a LINE account (LINE only
    # registers people with a phone). Needed before joining or hosting a game.
    identity_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # May review reports (docs/reports.md). Set by hand in the database, never by the API.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    # Never loaded implicitly: most requests only need the user's own columns. Code that
    # shows a profile loads both with `UserRepository.load_profile` (or selectinload).
    sports: Mapped[list["UserSport"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="UserSport.sport_id",
    )
    photos: Mapped[list["UserPhoto"]] = relationship(
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="UserPhoto.id",
    )


class UserSport(Base):
    """Skill level per sport. One row per (user, sport)."""

    __tablename__ = "user_sports"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    sport_id: Mapped[int] = mapped_column(ForeignKey("sports.id"), primary_key=True)
    skill_level: Mapped[SkillLevel] = mapped_column(pg_enum(SkillLevel, "skill_level"))

    user: Mapped[User] = relationship(back_populates="sports")
    sport: Mapped[Sport] = relationship(lazy="joined")


class UserPhoto(TimestampMixin, Base):
    """A picture shown with the self-introduction, oldest first."""

    __tablename__ = "user_photos"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(500))
