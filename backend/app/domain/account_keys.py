"""Keyed hashes that recognise a person again after they delete their account.

Japanese mobile numbers fit in about 10^9 values, so a plain SHA-256 of one could be
reversed by trying them all. An HMAC with a server-side secret cannot be, without the
secret. The input is prefixed with the kind, so a phone number and a LINE id never
collide.
"""

import hashlib
import hmac
import re

from app.domain.enums import AccountKeyKind

# +81 then a mobile prefix (60, 70, 80, 90) and eight digits: what Firebase reports
# for a Japanese mobile phone, in E.164.
_JP_MOBILE = re.compile(r"^\+81[6-9]0\d{8}$")


class UnsupportedPhoneError(ValueError):
    """Not a Japanese mobile number."""


def normalize_jp_mobile(raw: str) -> str:
    """E.164 form of a Japanese mobile number: `090-1234-5678` -> `+819012345678`.

    Accepts the domestic form (leading 0, which E.164 drops), `+81 ...` and `81...`,
    with spaces, hyphens or parentheses. Anything else raises UnsupportedPhoneError.
    """
    digits = re.sub(r"[\s\-()]", "", raw)
    if digits.startswith("+81"):
        national = digits[3:]
    elif digits.startswith("81") and len(digits) == 12:
        national = digits[2:]
    elif digits.startswith("0"):
        national = digits
    else:
        raise UnsupportedPhoneError(raw)
    national = national.removeprefix("0")
    e164 = f"+81{national}"
    if not _JP_MOBILE.match(e164):
        raise UnsupportedPhoneError(raw)
    return e164


def account_key(secret: str, kind: AccountKeyKind, value: str) -> bytes:
    return hmac.new(secret.encode(), f"{kind.value}:{value}".encode(), hashlib.sha256).digest()
