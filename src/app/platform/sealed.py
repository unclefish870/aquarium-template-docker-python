"""Secrets kept encrypted in the database (SEC-05, SEC-08).

AES-256-GCM under a key derived from the program's secret key (`web_secret_key` or
`/config/web/secret_key`) for one named purpose, bound to what the secret belongs to (`owner`) as
associated data so that a sealed value copied to another row or purpose does not open.

After a restore without that key (`web.backup_key` off), a sealed secret cannot be opened:
`open` and `open_bytes` return `None`, and the caller treats the secret as absent and logs its own
warning event.
"""

import hashlib
import hmac
import secrets
from collections.abc import Callable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_PREFIX = "aquarium sealed 1:"
_NONCE = 12
_TAG = 16


class Sealer:
    """Encrypts and decrypts secrets kept in the database, separated by purpose and owner.

    Args:
        secret_key: Returns the program's secret key.
        purpose: Non-empty name of the purpose; derives its own key from `secret_key`.
    """

    def __init__(self, secret_key: Callable[[], bytes], purpose: str) -> None:
        if not purpose.strip():
            raise ValueError(f"empty purpose: {purpose!r}")
        self._secret_key = secret_key
        self._purpose = f"{_PREFIX}{purpose}".encode()

    def seal(self, secret: str, owner: str) -> bytes:
        """The secret text, encrypted for its owner, with a fresh nonce in front."""
        return self.seal_bytes(secret.encode(), owner)

    def open(self, sealed: bytes, owner: str) -> str | None:
        """The secret text; `None` when it cannot be decrypted."""
        plain = self.open_bytes(sealed, owner)
        if plain is None:
            return None
        try:
            return plain.decode()
        except UnicodeDecodeError:
            return None

    def seal_bytes(self, secret: bytes, owner: str) -> bytes:
        """The secret bytes, encrypted for their owner, with a fresh nonce in front."""
        nonce = secrets.token_bytes(_NONCE)
        return nonce + self._cipher().encrypt(nonce, secret, owner.encode())

    def open_bytes(self, sealed: bytes, owner: str) -> bytes | None:
        """The secret bytes; `None` when they cannot be decrypted."""
        if len(sealed) < _NONCE + _TAG:
            return None
        try:
            return self._cipher().decrypt(sealed[:_NONCE], sealed[_NONCE:], owner.encode())
        except InvalidTag, ValueError:
            return None

    def _cipher(self) -> AESGCM:
        return AESGCM(hmac.new(self._secret_key(), self._purpose, hashlib.sha256).digest())
