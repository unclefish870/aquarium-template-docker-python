"""What a new password must meet, and what setting it reports (SEC-09)."""

from dataclasses import dataclass

from app.kernel.errors import DomainError

# Long enough against guessing with the login throttle in front (SEC-09); the upper limit keeps a
# hash computation from becoming a way to load the server.
MIN_LENGTH = 8
MAX_LENGTH = 1024


class PasswordRejectedError(DomainError):
    """A new password does not meet the rules."""


@dataclass(frozen=True, slots=True)
class PasswordReport:
    """The result of `edit password`.

    Attributes:
        changed: Whether the password was stored; `False` for a dry run. Browser sessions signed
            in with the old password end.
    """

    changed: bool


def check_new(password: str) -> None:
    """Checks a new password; any characters are allowed except control characters.

    Raises:
        PasswordRejectedError: It is too short, too long or contains a control character.
    """
    if len(password) < MIN_LENGTH:
        raise PasswordRejectedError("password_too_short", minimum=MIN_LENGTH)
    if len(password) > MAX_LENGTH:
        raise PasswordRejectedError("password_too_long", maximum=MAX_LENGTH)
    if not password.isprintable():
        raise PasswordRejectedError("password_control_character")
