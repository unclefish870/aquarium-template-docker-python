"""Two-factor sign-in with time-based one-time codes after RFC 6238 (SEC-09, block `two-factor`).

Only the standard library: HMAC-SHA1 over the number of 30-second steps since 1970, six digits, as
every authenticator app expects. A code is accepted one step early or late, for clocks that drift,
and never twice: the last step used is stored. Recovery codes stand in for a lost device; each
works once and is stored only as its SHA-256.
"""

import base64
import hashlib
import hmac
import secrets
import struct
from dataclasses import dataclass
from urllib.parse import quote, urlencode

STEP_SECONDS = 30
DIGITS = 6
# Steps before and after the current one that still count, for clocks that drift.
WINDOW = 1
SECRET_BYTES = 20  # 160 bits, as RFC 4226 recommends
RECOVERY_CODES = 10
# Letters and digits that cannot be mistaken for each other, as the one-time setup code.
_RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


@dataclass(frozen=True, slots=True)
class TwoFactorSetup:
    """The result of `new two-factor`: what the authenticator app needs.

    Attributes:
        name: The account.
        secret: The secret in base32, for typing it in.
        uri: The `otpauth://` address the QR code holds.
        qr_side: The side of the QR code's square in modules, with the quiet zone.
        qr_path: An SVG path of its dark modules, drawn by the page itself: no markup, so that
            nothing reaches a page unescaped (SEC-08).
    """

    name: str
    secret: str
    uri: str
    qr_side: int
    qr_path: str


@dataclass(frozen=True, slots=True)
class TwoFactorReport:
    """The result of `edit two-factor` and `del two-factor`.

    Attributes:
        name: The account.
        enabled: Whether the second factor is on afterwards.
        recovery_codes: The new recovery codes, shown once when the second factor is switched on.
    """

    name: str
    enabled: bool
    recovery_codes: tuple[str, ...] = ()


def new_secret() -> bytes:
    """Returns a new random secret."""
    return secrets.token_bytes(SECRET_BYTES)


def base32(secret: bytes) -> str:
    """The secret as authenticator apps take it: base32 without padding."""
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def otpauth_uri(issuer: str, account: str, secret: bytes) -> str:
    """The address an authenticator app reads from the QR code (Key Uri Format)."""
    label = quote(f"{issuer}:{account}", safe="")
    query = urlencode({"secret": base32(secret), "issuer": issuer, "digits": DIGITS})
    return f"otpauth://totp/{label}?{query}"


def step_of(seconds: float) -> int:
    """The 30-second step a moment belongs to."""
    return int(seconds // STEP_SECONDS)


def code_at(secret: bytes, step: int) -> str:
    """The code of one step (RFC 4226, dynamic truncation)."""
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def matching_step(secret: bytes, code: str, seconds: float, last_used: int) -> int | None:
    """Returns the step a code belongs to, if it is valid now and newer than the last one used.

    Args:
        secret: The account's secret.
        code: What was typed; spaces do not matter.
        seconds: The current time as seconds since 1970.
        last_used: The step of the last accepted code; it and older ones never count again.

    Returns:
        The step to store as the last one used, or `None` if the code does not count.
    """
    plain = "".join(code.split())
    if len(plain) != DIGITS or not plain.isdigit():
        return None
    now = step_of(seconds)
    for step in range(now - WINDOW, now + WINDOW + 1):
        if step > last_used and hmac.compare_digest(code_at(secret, step), plain):
            return step
    return None


def new_recovery_codes() -> tuple[str, ...]:
    """Returns new recovery codes such as `k7qm-2xpa`."""
    codes = (
        "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(8)) for _ in range(RECOVERY_CODES)
    )
    return tuple(f"{code[:4]}-{code[4:]}" for code in codes)


def recovery_hash(code: str) -> str:
    """The stored form of a recovery code; case, spaces and hyphens do not matter.

    The codes are random and long, so a plain SHA-256 suffices; a slow hash would protect nothing.
    """
    plain = "".join(char for char in code.lower() if char.isalnum())
    return hashlib.sha256(plain.encode("ascii", "replace")).hexdigest()
