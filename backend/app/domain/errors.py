"""Rule violations that more than one service raises.

Games and participation: `ParticipationService` (taking a place),
`WithdrawalService` (giving places back) and the host's game edits all raise them,
and the routes turn them into status codes. They live below the services so no
service imports another one for its errors. Errors that belong to one use case only
stay next to it (for example `HostTransferError` in `host_transfer_service`).
"""


class GameNotFoundError(Exception):
    pass


class ScheduleConflictError(Exception):
    """These users already have a live game (joined, waiting or pending) at that time."""

    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class ParticipationError(Exception):
    """A request that the participation rules turn down."""


class GameClosedError(ParticipationError):
    """The game was cancelled, has finished or has already started."""


class NotHostError(ParticipationError):
    pass


class AlreadyAppliedError(ParticipationError):
    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class NotFriendsError(ParticipationError):
    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class InvalidCompanionsError(ParticipationError):
    pass


class NotParticipatingError(ParticipationError):
    pass


class GroupTooLargeError(ParticipationError):
    """The group is larger than this game takes in one application."""

    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit


class JoinNotAllowedError(ParticipationError):
    """The host has taken these players out of the game, or does not want them in it.

    Which of the two is not said, so a blocked player cannot tell that they were blocked.
    """

    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class NoInvitationError(ParticipationError):
    """Nothing is waiting for this player's yes."""


class InvitationExpiredError(ParticipationError):
    pass


class CannotRemoveError(ParticipationError):
    """The host cannot take themselves out, and nobody can be taken out of a pending request."""


class HostCannotLeaveError(ParticipationError):
    pass


class RequestNotFoundError(ParticipationError):
    pass


class NotPendingError(ParticipationError):
    pass


class GameFullError(ParticipationError):
    pass


class GuestsNotReducedError(ParticipationError):
    """The number of guests asked for is the one the player already brings."""


class GuestsNotSeatedError(ParticipationError):
    """Only a seated player may ask to bring more guests; others apply again."""


class NoSeatOfferError(ParticipationError):
    """No seat is being held for this player."""


class SeatOfferExpiredError(ParticipationError):
    pass
