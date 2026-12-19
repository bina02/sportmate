"""The ID a player picks for themselves (`@kenta_okinawa`), for being found by friends.

Nicknames are free text and many people share one, so a nickname search cannot single
a person out. A handle is unique, typed on a phone keyboard without switching layouts
(lowercase letters, digits and `_`), and can be said aloud at a game.
"""

import re
import secrets

HANDLE_MIN = 3
HANDLE_MAX = 20
_PATTERN = re.compile(rf"[a-z0-9_]{{{HANDLE_MIN},{HANDLE_MAX}}}")

# Names that could pass for the service itself.
RESERVED_HANDLES = frozenset(
    {"admin", "administrator", "official", "sportmate", "staff", "support", "system"}
)


def normalize_handle(value: str) -> str:
    """The stored form: no leading `@`, lowercase. People type `@Kenta` and mean `kenta`."""
    return value.strip().removeprefix("@").lower()


def is_valid_handle(handle: str) -> bool:
    return _PATTERN.fullmatch(handle) is not None


def random_handle() -> str:
    """A placeholder for an account made without one; the owner can change it."""
    return f"user_{secrets.token_hex(5)}"
