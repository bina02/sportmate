from datetime import date

from sqlalchemy import BigInteger, Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import SkillLevel, StudentType
from app.models._types import pg_enum
from app.models.base import Base, TimestampMixin
from app.models.sport import Sport


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    nickname: Mapped[str] = mapped_column(String(50))
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    bio: Mapped[str | None] = mapped_column(Text)
    home_area: Mapped[str | None] = mapped_column(String(50))
    birth_date: Mapped[date] = mapped_column(Date)
    student_type: Mapped[StudentType] = mapped_column(
        pg_enum(StudentType, "student_type"), default=StudentType.NONE
    )

    # Loaded with the user (one extra SELECT) because every profile response shows them.
    sports: Mapped[list["UserSport"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="UserSport.sport_id",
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
