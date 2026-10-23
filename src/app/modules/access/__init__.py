"""The access module: the one password of the web interface (UI-03, SEC-09).

Building block `web-flask`. `edit password` sets it from the terminal; the web interface checks it
at login and sets it on the setup and settings pages. The names below are the public interface
(ARC-04).
"""

from app.modules.access.application.ports.password_store import PasswordStore
from app.modules.access.application.use_cases.check_password import CheckPassword
from app.modules.access.application.use_cases.set_password import SetPassword
from app.modules.access.domain.password import (
    MAX_LENGTH,
    MIN_LENGTH,
    PasswordRejectedError,
    PasswordReport,
)

__all__ = [
    "MAX_LENGTH",
    "MIN_LENGTH",
    "CheckPassword",
    "PasswordRejectedError",
    "PasswordReport",
    "PasswordStore",
    "SetPassword",
]
