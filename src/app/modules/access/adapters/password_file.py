"""Adapter: the password hash in a file on /data, made with Werkzeug's scrypt (UI-03, SEC-09)."""

from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from app.kernel.errors import AdapterError
from app.platform.files import write_atomic

# Werkzeug writes method$salt$hash.
_HASH_PARTS = 3


class PasswordFile:
    """Keeps the salted scrypt hash in one file, readable only by the program's user and group.

    The file is part of every backup (BAK-02).

    Args:
        path: The file, `/data/web/password`.
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    def stored(self) -> str | None:
        """Returns the stored hash, `None` if the file does not exist.

        Raises:
            AdapterError: The file exists but cannot be read.
        """
        try:
            return self._path.read_text(encoding="utf-8").strip() or None
        except FileNotFoundError:
            return None
        except OSError as error:
            raise AdapterError("password_unreadable", file=str(self._path)) from error

    def store(self, password: str) -> None:
        """Hashes the password with a new salt and replaces the file atomically.

        Raises:
            AdapterError: The file cannot be written.
        """
        digest = generate_password_hash(password, method="scrypt")
        try:
            write_atomic(self._path, f"{digest}\n".encode(), mode=0o640)
        except OSError as error:
            raise AdapterError("password_unwritable", file=str(self._path)) from error

    def matches(self, password: str) -> bool:
        """Tells whether the password fits the stored hash, in constant time.

        Raises:
            AdapterError: The file holds no hash Werkzeug knows, for example after a manual edit;
                Werkzeug alone would only answer "no match", and nobody could sign in.
        """
        stored = self.stored()
        if stored is None:
            return False
        if len(stored.split("$")) != _HASH_PARTS:
            raise AdapterError("password_unreadable", file=str(self._path))
        try:
            return check_password_hash(stored, password)
        except ValueError as error:  # an unknown method
            raise AdapterError("password_unreadable", file=str(self._path)) from error
