"""The protections both web interfaces share, without a framework (SEC-08, SEC-09).

Allowed host names against DNS rebinding, the content security policy, the secret key, the
one-time code of the first setup and growing waits after failed logins. Flask applies them in its
`security.py`, Django through its settings and middleware.
"""

import hmac
import ipaddress
import math
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import ConfigError
from app.platform.files import atomic_file

# Only the program's own files; no inline scripts or styles, no frames (SEC-08, UI-06).
CONTENT_SECURITY_POLICY: dict[str, tuple[str, ...]] = {
    "default-src": ("'self'",),
    "base-uri": ("'none'",),
    "form-action": ("'self'",),
    "frame-ancestors": ("'none'",),
    "object-src": ("'none'",),
}
# The shortest key the Docker secret `web_secret_key` may hold; a generated one has 64.
MIN_SECRET_KEY = 32
# The one-time code: letters and digits that cannot be mistaken for each other.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def policy_header(policy: dict[str, tuple[str, ...]] = CONTENT_SECURITY_POLICY) -> str:
    """Returns the policy as the value of a `Content-Security-Policy` header."""
    return "; ".join(f"{name} {' '.join(values)}" for name, values in policy.items())


def allowed_hosts(text: str) -> frozenset[str]:
    """Returns the host names of `web.allowed_hosts`, lowercase.

    Args:
        text: Names separated by commas, for example `nas.local, photos.example.org`.

    Returns:
        The names, without empty entries; a port is dropped, as `host_allowed` drops it.
    """
    names = (_without_port(name.strip().lower()).rstrip(".") for name in text.split(","))
    return frozenset(name for name in names if name)


def host_allowed(host: str, names: frozenset[str]) -> bool:
    """Tells whether the interface answers to this `Host` header (DNS rebinding, SEC-08).

    `localhost` and IP addresses are always allowed: a rebinding attack needs a host name, and a
    NAS is often reached by its address. Other names must be listed in `web.allowed_hosts`.

    Args:
        host: The `Host` header, with or without port.
        names: The allowed names.

    Returns:
        Whether the request may be answered.
    """
    name = _without_port(host.strip().lower()).rstrip(".")
    if not name:
        return False
    if name == "localhost" or name in names:
        return True
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return False
    return True


def _without_port(host: str) -> str:
    if host.startswith("["):  # an IPv6 address, [::1]:8080
        end = host.find("]")
        return host[1:end] if end > 0 else ""
    if host.count(":") == 1:
        return host.split(":", 1)[0]
    return host


def secret_key(from_secret: str | None, path: Path) -> bytes:
    """Returns the key that signs session cookies and CSRF tokens (SEC-08).

    Args:
        from_secret: The Docker secret `web_secret_key`, if given.
        path: Where the key generated at the first start is kept, `/data/web/secret_key`;
            readable only by the program's user and group, in backups only with
            `web.backup_key`.

    Returns:
        The key.

    Raises:
        ConfigError: The secret is shorter than `MIN_SECRET_KEY` characters, or the key file is
            empty or cannot be written or read.
    """
    if from_secret:
        if len(from_secret.strip()) < MIN_SECRET_KEY:
            raise ConfigError(
                "config_invalid",
                file="web_secret_key",
                detail=f"the key needs at least {MIN_SECRET_KEY} characters",
            )
        return from_secret.encode()
    try:
        with atomic_file(path, mode=0o640, exclusive=True) as file:
            file.write(secrets.token_hex(32).encode())
    except FileExistsError:
        pass  # generated at an earlier start, or just now by another process
    except OSError as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
    try:
        key = path.read_bytes().strip()
    except OSError as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
    if not key:
        raise ConfigError("config_invalid", file=str(path), detail="the key is empty")
    return key


def new_setup_code() -> str:
    """Returns a one-time code such as `K7QM-2XPA` for the first setup in the browser."""
    code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
    return f"{code[:4]}-{code[4:]}"


def code_matches(expected: str | None, given: str) -> bool:
    """Compares the one-time code; case, spaces and hyphens do not matter.

    Args:
        expected: The code of this start, `None` if none is used or it was used already.
        given: What the form sent.

    Returns:
        Whether they match.
    """
    plain = _plain_code(given)
    if expected is None or not plain.isascii():
        return False
    return hmac.compare_digest(_plain_code(expected).encode(), plain.encode())


def _plain_code(code: str) -> str:
    return "".join(char for char in code.upper() if char.isalnum())


@dataclass(slots=True)
class _Failures:
    count: int
    until: float
    last: float
    checking: float = -math.inf


class LoginThrottle:
    """Growing waits after failed logins, per client address (SEC-09); never a lockout.

    After the n-th failure in a row, the next attempt is checked only after 2^(n-1) seconds, at
    most `longest`. Attempts during the wait are refused unchecked, so they cost nothing and do not
    count. While one attempt of an address is being checked, a parallel one waits too, so that
    several threads cannot try at once. An address without a failure for an hour starts again from
    the beginning.

    Args:
        clock: Seconds of a monotonic clock.
        longest: The longest wait in seconds.
        addresses: How many addresses are remembered; the oldest are forgotten first.
    """

    _FORGET_AFTER = 3600.0
    # How long an allowed attempt keeps parallel ones out, unless it ends earlier.
    _CHECKING = 2.0

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        longest: int = 60,
        addresses: int = 4096,
    ) -> None:
        self._clock = clock
        self._longest = longest
        self._addresses = addresses
        self._failures: OrderedDict[str, _Failures] = OrderedDict()
        self._lock = threading.Lock()

    def wait(self, address: str) -> int:
        """Returns the whole seconds until the address may try again; 0 if it may now.

        A 0 reserves the attempt: until `failed` or `succeeded` (or a short time), parallel
        attempts of the address wait.
        """
        now = self._clock()
        with self._lock:
            entry = self._failures.get(address)
            if entry is None:
                entry = self._failures[address] = _Failures(0, now, -math.inf)
                self._forget_oldest()
            ready = max(entry.until, entry.checking)
            if ready > now:
                return math.ceil(ready - now)
            entry.checking = now + self._CHECKING
            return 0

    def failed(self, address: str) -> None:
        """Records a failed attempt of the address."""
        now = self._clock()
        with self._lock:
            entry = self._failures.pop(address, None)
            count = 1 if entry is None or now - entry.last > self._FORGET_AFTER else entry.count + 1
            delay = min(2 ** (count - 1), self._longest)
            self._failures[address] = _Failures(count, now + delay, now)
            self._forget_oldest()

    def succeeded(self, address: str) -> None:
        """Forgets the address's failures."""
        with self._lock:
            self._failures.pop(address, None)

    def _forget_oldest(self) -> None:
        while len(self._failures) > self._addresses:
            self._failures.popitem(last=False)
