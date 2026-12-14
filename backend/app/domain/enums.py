"""Value sets shared by the domain, the ORM models and the API schemas."""

from enum import StrEnum


class StudentType(StrEnum):
    NONE = "NONE"
    JUNIOR_HIGH = "JUNIOR_HIGH"
    HIGH_SCHOOL = "HIGH_SCHOOL"
    UNIVERSITY = "UNIVERSITY"


class SkillLevel(StrEnum):
    BEGINNER = "BEGINNER"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"


class GameStatus(StrEnum):
    OPEN = "OPEN"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    FINISHED = "FINISHED"


class CancelReason(StrEnum):
    # Fewer players than `min_players` when the 24-hour check ran.
    NOT_ENOUGH_PLAYERS = "NOT_ENOUGH_PLAYERS"


class JoinPolicy(StrEnum):
    FREE = "FREE"
    APPROVAL = "APPROVAL"


class BookingStatus(StrEnum):
    BOOKED = "BOOKED"
    NOT_NEEDED = "NOT_NEEDED"


class ParticipationStatus(StrEnum):
    PENDING = "PENDING"
    JOINED = "JOINED"
    WAITLISTED = "WAITLISTED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class CheckInMethod(StrEnum):
    GPS = "GPS"
    QR = "QR"
    PEER = "PEER"


class Attendance(StrEnum):
    ATTENDED = "ATTENDED"
    NO_SHOW = "NO_SHOW"
    LATE_CANCEL = "LATE_CANCEL"
    VOID = "VOID"


class LeaveReason(StrEnum):
    INJURY = "INJURY"
    PERSONAL = "PERSONAL"


class SeatOfferStatus(StrEnum):
    OFFERED = "OFFERED"
    ACCEPTED = "ACCEPTED"
    EXPIRED = "EXPIRED"
    DECLINED = "DECLINED"


class FriendshipStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"


class ConversationType(StrEnum):
    DM = "DM"
    GAME = "GAME"
