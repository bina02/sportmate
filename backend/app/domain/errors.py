"""Rule violations that more than one service raises.

Errors that belong to one use case stay next to it (for example
`AlreadyAppliedError` in `participation_service`). The ones here are raised across
services, so they live below all of them and no service imports another for them.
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
