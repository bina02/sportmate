from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import (
    Attendance,
    CheckInMethod,
    LeaveReason,
    ParticipationStatus,
    SeatOfferStatus,
)
from app.models._types import pg_enum
from app.models.base import Base, TimestampMixin
from app.models.user import User

# Waitlist numbers come from one sequence shared by all games: they only need to order
# requests by arrival, and nextval() never hands out the same number twice, even to
# concurrent requests. The position shown to a player is computed from these numbers.
WAITLIST_NO_SEQ = Sequence("participations_waitlist_no_seq")


ACTIVE_STATUSES = frozenset(
    {ParticipationStatus.JOINED, ParticipationStatus.WAITLISTED, ParticipationStatus.PENDING}
)


class Participation(Base):
    __tablename__ = "participations"
    __table_args__ = (UniqueConstraint("game_id", "user_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # Shared by everyone applying together (up to 4 people); waitlist order is per group.
    group_id: Mapped[UUID | None] = mapped_column(index=True)
    status: Mapped[ParticipationStatus] = mapped_column(
        pg_enum(ParticipationStatus, "participation_status")
    )
    waitlist_no: Mapped[int | None] = mapped_column(Integer)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_in_method: Mapped[CheckInMethod | None] = mapped_column(
        pg_enum(CheckInMethod, "check_in_method")
    )
    attendance: Mapped[Attendance | None] = mapped_column(pg_enum(Attendance, "attendance"))
    left_early_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    leave_reason: Mapped[LeaveReason | None] = mapped_column(pg_enum(LeaveReason, "leave_reason"))
    # Left close to the start without a late cancellation being recorded, because a
    # user they had blocked was seated after them. Counted against a limit.
    late_cancel_waived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    user: Mapped[User] = relationship(lazy="raise")

    @property
    def is_active(self) -> bool:
        """Holds a seat, waits for one, or waits for the host's answer."""
        return self.status in ACTIVE_STATUSES


class SeatOffer(TimestampMixin, Base):
    """A freed seat offered to a waitlisted participation, valid until `expires_at`."""

    __tablename__ = "seat_offers"
    __table_args__ = (
        # A waiting player holds at most one seat at a time.
        Index(
            "uq_seat_offers_open_participation",
            "participation_id",
            unique=True,
            postgresql_where=text("status = 'OFFERED'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    participation_id: Mapped[int] = mapped_column(
        ForeignKey("participations.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[SeatOfferStatus] = mapped_column(
        pg_enum(SeatOfferStatus, "seat_offer_status"), default=SeatOfferStatus.OFFERED
    )


class AttendanceConfirmation(TimestampMixin, Base):
    """What one checked-in player says about a player who did not check in.

    `attended` true vouches that they were there; false disputes it.
    """

    __tablename__ = "attendance_confirmations"
    __table_args__ = (UniqueConstraint("game_id", "confirmer_id", "target_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    confirmer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    attended: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
