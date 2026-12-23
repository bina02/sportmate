"""Value sets shared by the domain, the ORM models and the API schemas."""

from enum import StrEnum


class AgeGroup(StrEnum):
    """Worked out from the birth date on each read (app/domain/school.py), never stored."""

    JUNIOR_HIGH = "JUNIOR_HIGH"
    HIGH_SCHOOL = "HIGH_SCHOOL"
    ADULT = "ADULT"


class SkillLevel(StrEnum):
    BEGINNER = "BEGINNER"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"


class GameLevel(StrEnum):
    """The level a game is aimed at. A user's own level is a SkillLevel, never ANY."""

    # Open to every level (レベル不問).
    ANY = "ANY"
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
    # The host deleted their account before the game took place.
    HOST_WITHDREW = "HOST_WITHDREW"
    # The host called the game off (rain, no court, ...). `games.cancel_note` may say why.
    HOST_CANCELLED = "HOST_CANCELLED"
    # The host chose to book the venue once enough players joined (BookingStatus.PENDING)
    # and had not marked it booked by the deadline. Not charged to the host.
    BOOKING_NOT_MADE = "BOOKING_NOT_MADE"


class JoinPolicy(StrEnum):
    FREE = "FREE"
    APPROVAL = "APPROVAL"


class BookingStatus(StrEnum):
    BOOKED = "BOOKED"
    NOT_NEEDED = "NOT_NEEDED"
    # 人数が集まり次第予約: the host books once the game fills, and marks it BOOKED.
    # Still PENDING at BOOKING_DEADLINE_BEFORE the start: the game is cancelled.
    PENDING = "PENDING"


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
    # Checked in, then left during the game without a reason the host excused.
    LEFT_EARLY = "LEFT_EARLY"
    VOID = "VOID"


class LeaveReason(StrEnum):
    INJURY = "INJURY"
    PERSONAL = "PERSONAL"


# Leaving for one of these is not held against the player once the host confirms it.
EXCUSED_LEAVE_REASONS = frozenset({LeaveReason.INJURY})


class UrgentCallStatus(StrEnum):
    """A host's call for substitutes during the game (docs/urgent-call.md)."""

    OPEN = "OPEN"
    # Every seat asked for was taken.
    FILLED = "FILLED"
    # Closed by the host before it filled.
    CLOSED = "CLOSED"


class SeatOfferStatus(StrEnum):
    OFFERED = "OFFERED"
    ACCEPTED = "ACCEPTED"
    EXPIRED = "EXPIRED"
    DECLINED = "DECLINED"


class HostTransferStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    # Withdrawn by the host, or the player it was offered to left the game.
    CANCELLED = "CANCELLED"


class FriendshipStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"


class ConversationType(StrEnum):
    DM = "DM"
    GAME = "GAME"


class NotificationKind(StrEnum):
    # The game filled up. Sent once per player and game.
    GAME_CONFIRMED = "GAME_CONFIRMED"
    # Moved from the waitlist into the game without being asked.
    SEAT_CONFIRMED = "SEAT_CONFIRMED"
    # A seat is being held; `expires_at` says until when.
    SEAT_OFFERED = "SEAT_OFFERED"
    SEAT_OFFER_EXPIRED = "SEAT_OFFER_EXPIRED"
    # To the host of an approval game: a seat is free and people are waiting.
    WAITLIST_SEAT_FREE = "WAITLIST_SEAT_FREE"
    # The game was called off; `data.reason` is a CancelReason, and `data.note` the
    # host's own words when they called it off themselves.
    GAME_CANCELLED = "GAME_CANCELLED"
    # To the host of an approval game: someone asks to join.
    JOIN_REQUESTED = "JOIN_REQUESTED"
    # To the applicant: the host's answer, or REJECTED because the game filled up.
    REQUEST_APPROVED = "REQUEST_APPROVED"
    REQUEST_REJECTED = "REQUEST_REJECTED"
    # To the host: a seated player asks to bring more guests. `data.guests` is the
    # number asked for, `data.current` the number they bring now.
    GUESTS_REQUESTED = "GUESTS_REQUESTED"
    # To that player: the host's answer. `data.guests` is the number asked for.
    GUESTS_APPROVED = "GUESTS_APPROVED"
    GUESTS_REJECTED = "GUESTS_REJECTED"
    # To a friend who was included in someone else's application.
    ADDED_BY_FRIEND = "ADDED_BY_FRIEND"
    # To whoever brought a friend along: the friend said no, or did not answer in time
    # (`data.reason` DECLINED or EXPIRED).
    COMPANION_DECLINED = "COMPANION_DECLINED"
    # To a player the host took out of the game.
    REMOVED_BY_HOST = "REMOVED_BY_HOST"
    # Check-in has opened (30 minutes before the start).
    CHECK_IN_OPEN = "CHECK_IN_OPEN"
    FRIEND_REQUEST = "FRIEND_REQUEST"
    FRIEND_ACCEPTED = "FRIEND_ACCEPTED"
    # To a player already in the game: someone they blocked has just been seated.
    BLOCKED_USER_JOINED = "BLOCKED_USER_JOINED"
    # To a seated player: the host asks them to take the game over.
    HOST_TRANSFER_REQUESTED = "HOST_TRANSFER_REQUESTED"
    # To the former host.
    HOST_TRANSFER_ACCEPTED = "HOST_TRANSFER_ACCEPTED"
    HOST_TRANSFER_DECLINED = "HOST_TRANSFER_DECLINED"
    # To the host of a game whose venue is still to be booked: it has filled up, book
    # it now. `data.deadline` is when the game is cancelled if it is still not booked.
    BOOKING_NEEDED = "BOOKING_NEEDED"
    # Attendance is final and this player was recorded as a no-show.
    NO_SHOW_RECORDED = "NO_SHOW_RECORDED"
    # To the host: a checked-in player said they had to leave during the game.
    # `data.reason` is the LeaveReason they gave.
    PLAYER_LEFT_EARLY = "PLAYER_LEFT_EARLY"
    # Attendance is final and this player was recorded as having left during the game.
    LEFT_EARLY_RECORDED = "LEFT_EARLY_RECORDED"
    # A game that is being played is short of players and can be joined right now.
    # `data.expires_at` is when the call closes, `data.seats` how many are wanted.
    URGENT_CALL = "URGENT_CALL"
    # To the host: someone took a seat from their call for substitutes.
    URGENT_CALL_ACCEPTED = "URGENT_CALL_ACCEPTED"
    # A LINE or Google account was added to this account by someone who verified its
    # phone number by SMS (docs/phone-verification.md). `data.provider` says which.
    LOGIN_METHOD_ADDED = "LOGIN_METHOD_ADDED"
    # An admin looked at reports about this player and decided (docs/reports.md).
    # `data.kind` is the SanctionKind, `data.ends_at` the end of a suspension.
    ACCOUNT_SANCTIONED = "ACCOUNT_SANCTIONED"


class FriendshipState(StrEnum):
    """How the viewer and another user stand, from the viewer's side."""

    NONE = "NONE"
    REQUEST_SENT = "REQUEST_SENT"
    REQUEST_RECEIVED = "REQUEST_RECEIVED"
    FRIENDS = "FRIENDS"


class AuthProvider(StrEnum):
    """External accounts a user can sign up or log in with (docs/auth.md)."""

    GOOGLE = "google"
    LINE = "line"


class AccountKeyKind(StrEnum):
    """What a kept account key was made from (docs/phone-verification.md)."""

    # A phone number confirmed by SMS (Firebase Authentication).
    PHONE = "PHONE"
    # A LINE account. LINE itself only registers accounts with a phone number.
    LINE = "LINE"


class ReportReason(StrEnum):
    """Why a player reported another (docs/reports.md). No-shows are not on the list:
    the attendance record already counts them."""

    HARASSMENT = "HARASSMENT"
    SEXUAL = "SEXUAL"
    DANGEROUS_PLAY = "DANGEROUS_PLAY"
    SPAM = "SPAM"
    INAPPROPRIATE_PROFILE = "INAPPROPRIATE_PROFILE"
    OTHER = "OTHER"


class ReportStatus(StrEnum):
    OPEN = "OPEN"
    # An admin decided on the reported player; `reports.sanction_id` says how.
    ACTIONED = "ACTIONED"
    DISMISSED = "DISMISSED"


class SanctionKind(StrEnum):
    """What happens to a reported player.

    Every kind but WARNING keeps them from joining, hosting, chatting and sending
    friend requests while it is in force.
    """

    # Automatic: enough unrelated players reported them. Lasts until an admin decides.
    HOLD = "HOLD"
    WARNING = "WARNING"
    SUSPENSION = "SUSPENSION"
    BAN = "BAN"


RESTRICTING_SANCTIONS = frozenset({SanctionKind.HOLD, SanctionKind.SUSPENSION, SanctionKind.BAN})
