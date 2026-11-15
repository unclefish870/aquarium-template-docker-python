"""The protections that need no framework (SEC-08, SEC-09).

Allowed host names against DNS rebinding, the content security policy, the secret key, the
one-time code of the first setup and growing waits after failed logins. Django applies them through
its settings and middleware.
"""

import hmac
import ipaddress
import math
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from app.kernel.errors import ConfigError
from app.platform.config_files import ConfigFiles

# The two inline styles the interface needs, by the SHA-256 of their fixed text: Number-Flow's
# stylesheet in the shadow DOM of a rolling figure, and the style element of the list of
# BootstrapVueNext's autocomplete (reka-ui), which hides its scroll bars. Nothing else, no style
# attributes; frontend/tests/app/inline-styles.test.ts computes both from the packages.
INLINE_STYLES = (
    "'sha256-HR6/MuuYfB8aijiNP5MPm3YOR8WqVmL7UkE3Q8OslTs='",
    "'sha256-0sLsI2a+NIcumVvBF9zD/ArGqlZR2xfnxsALPmK7nj8='",
)
# Only the program's own files; no inline scripts, no inline styles but the two above, no frames
# (SEC-08, UI-03).
CONTENT_SECURITY_POLICY: dict[str, tuple[str, ...]] = {
    "default-src": ("'self'",),
    "style-src": ("'self'", *INLINE_STYLES),
    "base-uri": ("'none'",),
    "form-action": ("'self'",),
    "frame-ancestors": ("'none'",),
    "object-src": ("'none'",),
    # As default-src, named so that they stay when default-src ever gets stricter: the app's service
    # worker and the manifest (UI-05).
    "worker-src": ("'self'",),
    "manifest-src": ("'self'",),
}
# Through Vite's dev server, in development mode only (UI-10): its client puts the styles into style
# elements, and Bootstrap's images stay data: addresses, which the build writes into files.
DEV_SERVER_POLICY: dict[str, tuple[str, ...]] = {
    **CONTENT_SECURITY_POLICY,
    "style-src": ("'self'", "'unsafe-inline'"),
    "img-src": ("'self'", "data:"),
}
# The shortest key the Docker secret `web_secret_key` may hold; a generated one has 64.
MIN_SECRET_KEY = 32
# The one-time code: letters and digits that cannot be mistaken for each other.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def allowed_hosts(text: str) -> frozenset[str]:
    """Returns the host names of `web.allowed_hosts`, lowercase.

    Args:
        text: Names separated by commas, for example `nas.local, photos.example.org`.

    Returns:
        The names, without empty entries; a port is dropped, as `host_allowed` drops it.
    """
    names = (_without_port(name.strip().lower()).rstrip(".") for name in text.split(","))
    return frozenset(name for name in names if name)


def trusted_origins(text: str) -> list[str]:
    """The origins Django's CSRF check trusts: `localhost` and each name of `web.allowed_hosts`.

    Each with `https` and `http`, as the program sees `http` behind a proxy with HTTPS; a name
    given with a port, such as `nas.local:8443` for a proxy on a port of its own, also with it,
    since the browser's `Origin` names the port. IP addresses need no entry.

    Args:
        text: Names separated by commas, for example `nas.local:8443, photos.example.org`.

    Returns:
        The origins, sorted.
    """
    hosts = {"localhost"}
    for entry in (entry.strip().lower() for entry in text.split(",")):
        name = _without_port(entry).rstrip(".")
        if not name or ":" in name:  # none, or an IPv6 address
            continue
        hosts.add(name)
        port = entry.rpartition(":")[2] if entry.count(":") == 1 else ""
        if port.isdecimal():
            hosts.add(f"{name}:{port}")
    return [f"{scheme}://{host}" for host in sorted(hosts) for scheme in ("https", "http")]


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


def secret_key(from_secret: str | None, path: Path, files: ConfigFiles) -> bytes:
    """Returns the key that signs session cookies and CSRF tokens (SEC-08).

    Args:
        from_secret: The Docker secret `web_secret_key`, if given.
        path: Where the key generated at the first start is kept, `/config/web/secret_key`;
            readable only by the program's user and group, in backups only with
            `web.backup_key`.
        files: The writer of the config volume, which holds `path`.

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
    key = _stored_key(path)  # every request asks: read, write only at the first start
    if key is not None:
        return key
    try:
        files.write(
            files.relative(path), secrets.token_hex(32).encode(), mode=0o640, exclusive=True
        )
    except FileExistsError:
        pass  # generated just now by another process
    except OSError as error:
        raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
    key = _stored_key(path)
    if key is None:
        raise ConfigError("config_invalid", file=str(path), detail="the key file disappeared")
    return key


def _stored_key(path: Path) -> bytes | None:
    """The key in the file; `None` if there is no file yet."""
    try:
        key = path.read_bytes().strip()
    except FileNotFoundError:
        return None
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


@dataclass(frozen=True, slots=True)
class Failures:
    """The failed attempts of one client address (SEC-09); times are seconds since 1970.

    Attributes:
        count: Failures in a row.
        until: The next attempt is refused unchecked before this.
        last: The last failure.
        checking: An attempt of the address is being checked until this.
    """

    count: int
    until: float
    last: float
    checking: float = 0.0


class ThrottleStore(Protocol):
    """Where the throttle keeps its state: shared by every process, kept across restarts."""

    def change[T](
        self, address: str, change: Callable[[Failures | None], tuple[Failures | None, T]]
    ) -> T:
        """Reads the address's entry and stores what `change` makes of it, as one step.

        Args:
            address: The client address.
            change: Gets the entry, `None` if there is none; returns the new entry, `None` to
                remove it, and a result.

        Returns:
            The result of `change`.
        """
        ...

    def forget(self, before: float) -> None:
        """Removes the entries whose last failure and wait both lie before `before`."""
        ...

    # aquarium:begin block external-access
    def get(self, address: str) -> Failures | None:
        """Reads the address's entry, without changing it; `None` if there is none."""
        ...

    # aquarium:end block external-access


class LoginThrottle:
    """Growing waits after failed attempts, per client address (SEC-09); never a lockout.

    After the n-th failure in a row, the next attempt is checked only after 2^(n-1) seconds, at
    most `longest`. Attempts during the wait are refused unchecked, so they cost nothing and do not
    count. While one attempt of an address is being checked, a parallel one waits too, so that
    several threads or processes cannot try at once. An address without a failure for an hour
    starts again from the beginning. The sign-in, the password confirmation and the second
    factor count together.

    Args:
        store: Where the state lives; the core database in the program.
        clock: Seconds since 1970; a wall clock, because every process must agree.
        longest: The longest wait in seconds.
    """

    _FORGET_AFTER = 3600.0
    # How long an allowed attempt keeps parallel ones out, unless it ends earlier.
    _CHECKING = 2.0

    def __init__(
        self, store: ThrottleStore, clock: Callable[[], float] = time.time, longest: int = 60
    ) -> None:
        self._store = store
        self._clock = clock
        self._longest = longest

    def wait(self, address: str) -> int:
        """Returns the whole seconds until the address may try again; 0 if it may now.

        A 0 reserves the attempt: until `failed` or `succeeded` (or a short time), parallel
        attempts of the address wait.
        """
        now = self._clock()

        def change(entry: Failures | None) -> tuple[Failures | None, int]:
            current = entry or Failures(0, 0.0, 0.0)
            ready = max(current.until, current.checking)
            if ready > now:
                return entry, math.ceil(ready - now)
            return replace(current, checking=now + self._CHECKING), 0

        return self._store.change(address, change)

    # aquarium:begin block external-access
    def blocked(self, address: str) -> int:
        """Whole seconds the address still waits after its failures; 0 if none. Reads only.

        For a check that costs no more than a lookup and needs no reservation, such as a bearer
        token of the API (UI-18): a call with a working token writes nothing.
        """
        entry = self._store.get(address)
        if entry is None:
            return 0
        return max(0, math.ceil(entry.until - self._clock()))

    # aquarium:end block external-access

    def failed(self, address: str) -> None:
        """Records a failed attempt of the address."""
        now = self._clock()

        def change(entry: Failures | None) -> tuple[Failures | None, None]:
            if entry is None or entry.count == 0 or now - entry.last > self._FORGET_AFTER:
                count = 1
            else:
                count = entry.count + 1
            delay = min(2 ** (count - 1), self._longest)
            return Failures(count, now + delay, now), None

        self._store.change(address, change)
        self._store.forget(now - self._FORGET_AFTER)

    def succeeded(self, address: str) -> None:
        """Forgets the address's failures."""
        self._store.change(address, lambda _entry: (None, None))

    def passed(self, address: str) -> None:
        """Ends the attempt without forgetting the failures: a first step passed, a second follows.

        The right password before the second factor must not reset the count, or every wrong
        code could start again at the shortest wait.
        """

        def change(entry: Failures | None) -> tuple[Failures | None, None]:
            if entry is None or entry.count == 0:
                return None, None
            return replace(entry, checking=0.0), None

        self._store.change(address, change)
