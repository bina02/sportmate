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

# +81 then a mobile prefix (60, 70, 80, 90) and eight digits: a Japanese mobile phone.
_JP_MOBILE = re.compile(r"^\+81[6-9]0\d{8}$")
# +1 then a US number (NANP): area code and exchange do not start with 0 or 1. Many
# players in Okinawa are Americans who keep their US number.
_US_NUMBER = re.compile(r"^\+1[2-9]\d{2}[2-9]\d{6}$")


class UnsupportedPhoneError(ValueError):
    """Neither a Japanese mobile number nor a US number."""


def normalize_phone(raw: str) -> str:
    """E.164 form of a Japanese mobile or US number.

    Japan: `090-1234-5678` -> `+819012345678` (E.164 drops the domestic leading 0);
    `+81 ...` and `81...` too. US: `+1 (202) 555-0123` -> `+12025550123`; US numbers
    need the `+1`, since ten digits alone could also be Japanese. Spaces, hyphens,
    dots and parentheses are ignored. Anything else raises UnsupportedPhoneError.
    """
    digits = re.sub(r"[\s\-().]", "", raw)
    if digits.startswith("+1"):
        if _US_NUMBER.match(digits):
            return digits
        raise UnsupportedPhoneError(raw)
    if digits.startswith("+81"):
        national = digits[3:]
    elif digits.startswith("81") and len(digits) == 12:
        national = digits[2:]
    elif digits.startswith("0"):
        national = digits
    else:
        raise UnsupportedPhoneError(raw)
    e164 = f"+81{national.removeprefix('0')}"
    if not _JP_MOBILE.match(e164):
        raise UnsupportedPhoneError(raw)
    return e164


def account_key(secret: str, kind: AccountKeyKind, value: str) -> bytes:
    return hmac.new(secret.encode(), f"{kind.value}:{value}".encode(), hashlib.sha256).digest()
