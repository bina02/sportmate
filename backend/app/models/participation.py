from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    SmallInteger,
    UniqueConstraint,
    case,
    func,
    select,
    text,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.domain.enums import (
    EXCUSED_LEAVE_REASONS,
    Attendance,
    CheckInMethod,
    LeaveReason,
    ParticipationStatus,
    SeatOfferStatus,
    UrgentCallStatus,
)
from app.models._types import pg_enum
from app.models.base import Base, TimestampMixin
from app.models.game import Game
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
    __table_args__ = (
        UniqueConstraint("game_id", "user_id"),
        CheckConstraint("guest_count BETWEEN 0 AND 99", name="guest_count_range"),
        CheckConstraint(
            "requested_guest_count > guest_count AND requested_guest_count <= 99",
            name="requested_guest_count_range",
        ),
        Index(
            "ix_participations_urgent_call_id",
            "urgent_call_id",
            postgresql_where=text("urgent_call_id IS NOT NULL"),
        ),
        # The worker's look-up of invitations whose time is up.
        Index(
            "ix_participations_confirm_by",
            "confirm_by",
            postgresql_where=text("confirm_by IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # Shared by everyone applying together (up to 4 people); waitlist order is per group.
    group_id: Mapped[UUID | None] = mapped_column(index=True)
    status: Mapped[ParticipationStatus] = mapped_column(
        pg_enum(ParticipationStatus, "participation_status")
    )
    waitlist_no: Mapped[int | None] = mapped_column(Integer)
    # Friends without an account coming with this player ("+3"). They have no row of
    # their own: this row holds their seats, and the player answers for them.
    guest_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    # A seated player asks to bring more guests: the number they ask for, until the host
    # answers. The seats are only taken when the host says yes.
    requested_guest_count: Mapped[int | None] = mapped_column(SmallInteger)
    # The host reported that the guests did not come: the player is recorded as a
    # no-show when attendance is made final, even if they came themselves.
    guests_no_show: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_in_method: Mapped[CheckInMethod | None] = mapped_column(
        pg_enum(CheckInMethod, "check_in_method")
    )
    attendance: Mapped[Attendance | None] = mapped_column(pg_enum(Attendance, "attendance"))
    left_early_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    leave_reason: Mapped[LeaveReason | None] = mapped_column(pg_enum(LeaveReason, "leave_reason"))
    # The host confirmed the leave and its reason. Only then can the reason excuse it
    # (EXCUSED_LEAVE_REASONS); a leave nobody confirmed is recorded as LEFT_EARLY.
    leave_confirmed_by_host: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    # Set for a substitute: the call for players during the game that this seat came
    # from. Such a seat is counted in the call, not in `games.current_count`.
    urgent_call_id: Mapped[int | None] = mapped_column(
        ForeignKey("urgent_calls.id", ondelete="SET NULL")
    )
    # Left close to the start without a late cancellation being recorded, because a
    # user they had blocked was seated after them. Counted against a limit.
    late_cancel_waived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Who put this player in the game: the friend who applied with them as a companion,
    # or the host who listed them when posting. None when they applied themselves.
    invited_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # Set while a player who was brought along has not said yes yet. Their place is
    # held until then; past it the worker takes them out and frees the place.
    confirm_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Taken out by the host. The row stays (as REJECTED) so they cannot apply again.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="raise", foreign_keys=[user_id])

    @property
    def awaiting_confirmation(self) -> bool:
        """Brought along by someone else and has not said yes yet."""
        return self.confirm_by is not None and self.is_active

    @property
    def seats(self) -> int:
        """Seats this entry takes or waits for: the player and their guests."""
        return 1 + self.guest_count

    @property
    def is_active(self) -> bool:
        """Holds a seat, waits for one, or waits for the host's answer."""
        return self.status in ACTIVE_STATUSES

    @property
    def is_substitute(self) -> bool:
        """Came in during the game through the host's call for players."""
        return self.urgent_call_id is not None

    @property
    def leave_excused(self) -> bool:
        """Left during the game for a reason the host confirmed and that is excused."""
        return (
            self.left_early_at is not None
            and self.leave_confirmed_by_host
            and self.leave_reason in EXCUSED_LEAVE_REASONS
        )


class UrgentCall(TimestampMixin, Base):
    """The host asking for substitutes while the game is being played.

    `filled` only grows, through one conditional UPDATE per acceptance, so the seats
    go to whoever accepts first and never to more people than were asked for.
    """

    __tablename__ = "urgent_calls"
    __table_args__ = (
        CheckConstraint("seats > 0", name="seats_positive"),
        CheckConstraint("filled BETWEEN 0 AND seats", name="filled_within_seats"),
        # One open call per game.
        Index(
            "uq_urgent_calls_open_game",
            "game_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    opened_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    seats: Mapped[int] = mapped_column(SmallInteger)
    filled: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    status: Mapped[UrgentCallStatus] = mapped_column(
        pg_enum(UrgentCallStatus, "urgent_call_status"), default=UrgentCallStatus.OPEN
    )
    # Nobody can accept from this moment on, whatever the status says.
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    def is_open(self, now: datetime) -> bool:
        return self.status == UrgentCallStatus.OPEN and now < self.closes_at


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


# How the seats taken stand apart from `games.current_count` once the game is being
# played, so the count people see matches who is really there: a player who left no
# longer fills their seat, and a substitute who came in from a call (not counted in
# `current_count`) fills one until they leave. Zero before the start. Shown only:
# taking and freeing seats still goes by `current_count`.
_seats = 1 + Participation.guest_count
Game.seat_change_on_the_day = column_property(
    select(
        func.coalesce(
            func.sum(
                case(
                    (
                        Participation.urgent_call_id.is_(None)
                        & Participation.left_early_at.is_not(None),
                        -_seats,
                    ),
                    (
                        Participation.urgent_call_id.is_not(None)
                        & Participation.left_early_at.is_(None),
                        _seats,
                    ),
                    else_=0,
                )
            ),
            0,
        )
    )
    .where(
        Participation.game_id == Game.id,
        Participation.status == ParticipationStatus.JOINED,
    )
    .correlate_except(Participation)
    .scalar_subquery()
)
