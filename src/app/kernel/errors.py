"""The error hierarchy (ARC-09): every error raised on purpose, with exit code and message key."""

import secrets
from typing import ClassVar

from app.kernel.exit_codes import ExitCode


class AppError(Exception):
    """Base of every error the program raises on purpose.

    The entry points turn it into the translated message `error.<message_key>` and the class's exit
    code (ARC-10).

    Args:
        message_key: Key of the user message below `error.` in the i18n files.
        **params: Values for the placeholders of the message; they are also logged as context
            fields.
    """

    exit_code: ClassVar[ExitCode] = ExitCode.UNEXPECTED
    # The input was wrong, not the program: logged as a rejected command, not as an error (LOG-04).
    caused_by_input: ClassVar[bool] = False

    def __init__(self, message_key: str, /, **params: object) -> None:
        super().__init__(message_key, params)
        self.message_key = message_key
        self.params = params


class InvocationError(AppError):
    """The command line asks for something that does not exist, for example an unknown language."""

    exit_code = ExitCode.USAGE
    caused_by_input = True


class DomainError(AppError):
    """A business rule rejects the input."""

    exit_code = ExitCode.INPUT
    caused_by_input = True


class NotAllowedError(DomainError):
    """The requester may not do this, for example change another account's password (SEC-09)."""


class NotFoundError(DomainError):
    """The object the command names does not exist, for example a job number (HTTP 404, UI-18)."""


class ChangedMeanwhileError(DomainError):
    """The record changed since the caller read it: its version differs (HTTP 412, UI-18)."""


class UnsupportedVersionError(DomainError):
    """Data comes from a newer program version, for example a backup or a database."""

    exit_code = ExitCode.VERSION


class UpdateFailedError(AppError):
    """Migrating the data of an older version failed; the data was put back as it was (DAT-04)."""

    exit_code = ExitCode.VERSION


class BlockedError(DomainError):
    """The operation cannot run now, for example a restore while jobs are running."""

    exit_code = ExitCode.BLOCKED


class PathNotAllowedError(DomainError):
    """A path lies outside the allowed roots (SEC-03)."""


class ConfigError(AppError):
    """A shipped configuration file (TOML, YAML, JSON) is missing or invalid."""

    exit_code = ExitCode.CONFIGURATION


class SettingsError(AppError):
    """A user setting is unknown, not changeable or has an invalid value."""

    exit_code = ExitCode.CONFIGURATION
    caused_by_input = True


class AdapterError(AppError):
    """An adapter failed at a system boundary; no foreign exception type reaches the core."""

    exit_code = ExitCode.TOOL
    # A later attempt may succeed: a job of a command with `retries` is tried again (DAT-10).
    temporary: ClassVar[bool] = True


class RefusedError(AdapterError):
    """The other side refused the request and would refuse it again; a job is not tried again.

    For example a statement on a table that does not exist, or one without the permission for it.
    """

    temporary = False


class ToolNotFoundError(AdapterError):
    """An external program is missing from the image."""


class ToolExecutionError(AdapterError):
    """An external program failed.

    Args:
        message_key: Key of the user message below `error.`.
        returncode: The program's return code.
        stderr: The program's error output, shortened by the adapter.
        **params: Further values for the message.
    """

    def __init__(
        self, message_key: str, /, *, returncode: int, stderr: str, **params: object
    ) -> None:
        super().__init__(message_key, returncode=returncode, **params)
        self.returncode = returncode
        self.stderr = stderr


def new_error_id() -> str:
    """Returns a short error ID such as `E-3F9A` (LOG-05).

    Use cases call it too, for an item that fails unexpectedly in a job (DAT-10).

    Returns:
        The ID, `E-` and four hexadecimal digits.
    """
    return f"E-{secrets.token_hex(2).upper()}"
