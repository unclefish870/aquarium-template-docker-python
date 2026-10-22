"""The secrets reader (SEC-05): Docker secret files; an environment variable only as fallback."""

import logging
from collections.abc import Mapping
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.events import Event

logger = logging.getLogger(__name__)


class SecretRegistry:
    """The secret values read so far; the log filter masks them (LOG-11)."""

    def __init__(self) -> None:
        self._values: set[str] = set()

    def add(self, value: str) -> None:
        """Registers a value that must never appear in a log."""
        if value:
            self._values.add(value)

    def values(self) -> frozenset[str]:
        """Returns the registered values."""
        return frozenset(self._values)


class SecretsReader:
    """Reads a secret by name.

    The order:

    1. the file named in `<NAME>_FILE`,
    2. `/run/secrets/<name>`,
    3. the environment variable `<NAME>` (less safe: visible in `docker inspect`; logged as a
    warning).

    Args:
        folder: The Docker secrets folder.
        environ: The process environment.
        registry: Where every value read is registered for masking.
    """

    def __init__(self, folder: Path, environ: Mapping[str, str], registry: SecretRegistry) -> None:
        self._folder = folder
        self._environ = environ
        self._registry = registry

    def read(self, name: str) -> str | None:
        """Returns the secret, without a trailing line break, or `None` if it is not configured.

        Args:
            name: The secret's name in lowercase, for example `backup_password`.

        Raises:
            ConfigError: `<NAME>_FILE` names a file that cannot be read.
        """
        variable = name.upper()
        value = self._from_file(variable)
        if value is None:
            value = self._from_environment(variable)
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

    def _from_environment(self, variable: str) -> str | None:
        value = self._environ.get(variable)
        if value is not None:
            logger.warning(Event.SECRET_FROM_ENVIRONMENT, extra={"variable": variable})
        return value
