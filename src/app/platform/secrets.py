"""The secrets reader (SEC-05): Docker secret files; an environment variable only as fallback."""

import logging
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.events import Event

logger = logging.getLogger(__name__)

# The secrets of the request or tool call that runs now; `None` in a process with one task.
_OF_CALL: ContextVar[set[str] | None] = ContextVar("secrets_of_call", default=None)


@contextmanager
def secrets_of_call() -> Iterator[None]:
    """Keeps what `SecretRegistry.add_for_call` registers only while the block runs.

    A process that serves many users opens one per request. A user's secret masked in the lines of
    another user's request would tell whoever reads the log that a guessed text is that secret, and
    a short one would make every line unreadable.
    """
    token = _OF_CALL.set(set())
    try:
        yield
    finally:
        _OF_CALL.reset(token)


class SecretRegistry:
    """The secret values read so far; the log filter masks them (LOG-11)."""

    def __init__(self) -> None:
        self._values: set[str] = set()

    def add(self, value: str) -> None:
        """Registers a value that must never appear in a log."""
        if value:
            self._values.add(value)

    def add_for_call(self, value: str) -> None:
        """Registers what one user entered: for the call that runs now (`secrets_of_call`).

        Outside such a call, in the process of a command or a job, it counts until the end.
        """
        of_call = _OF_CALL.get()
        if of_call is None:
            self.add(value)
        elif value:
            of_call.add(value)

    def values(self) -> frozenset[str]:
        """Returns the registered values, with those of the call that runs now."""
        return frozenset(self._values | (_OF_CALL.get() or set()))


class SecretsReader:
    """Reads a secret by name.

    The order:

    1. the file named in `<NAME>_FILE`,
    2. `/run/secrets/<name>`,
    3. the environment variable `<NAME>` (less safe: visible in `docker inspect`; logged as a
    warning, unless the caller allows the variable as an equal way); an empty one is not set.

    Args:
        folder: The Docker secrets folder.
        environ: The process environment.
        registry: Where every value read is registered for masking.
    """

    def __init__(self, folder: Path, environ: Mapping[str, str], registry: SecretRegistry) -> None:
        self._folder = folder
        self._environ = environ
        self._registry = registry

    def read(self, name: str, *, variable_allowed: bool = False) -> str | None:
        """Returns the secret, without a trailing line break, or `None` if it is not configured.

        Args:
            name: The secret's name in lowercase, for example `backup_password`.
            variable_allowed: The variable is an equal way the user may choose (SEC-05), read
                without the warning.

        Raises:
            ConfigError: `<NAME>_FILE` names a file that cannot be read.
        """
        variable = name.upper()
        value = self._from_file(variable)
        if value is None:
            value = self._from_environment(variable, warn=not variable_allowed)
        if value is not None:
            self._registry.add(value)
        return value

    def _from_file(self, variable: str) -> str | None:
        named = self._environ.get(f"{variable}_FILE")
        path = Path(named) if named else self._folder / variable.lower()
        try:
            return path.read_text(encoding="utf-8").rstrip("\r\n")
        except FileNotFoundError:
            if named:
                raise ConfigError("secret_file_missing", file=named) from None
            return None
        except OSError as error:
            raise ConfigError("secret_file_missing", file=str(path)) from error

    def _from_environment(self, variable: str, *, warn: bool) -> str | None:
        value = self._environ.get(variable) or None  # an empty field of a form sets nothing
        if value is not None and warn:
            logger.warning(Event.SECRET_FROM_ENVIRONMENT, extra={"variable": variable})
        return value
