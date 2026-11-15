"""Secrets kept encrypted in the core database (UI-20, SEC-05, block `external-connections`).

AES-GCM under a key derived from the program's secret key (SEC-08) for this purpose alone, bound
to what the secret belongs to (`connection:<name>`, `webhook:<name>`), so that a sealed secret
copied to another row does not open. After a restore without that key (`web.backup_key` off) a
secret cannot be opened: the connection then counts as without its secret and the administrator
sets it again; `connection_secret_unreadable` says so.
"""

import hashlib
import hmac
import logging
import secrets
from collections.abc import Callable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.kernel.events import Event

logger = logging.getLogger(__name__)

_PURPOSE = b"aquarium connection secret 1"
_NONCE = 12


class Sealer:
    """Encrypts and decrypts the secrets of connections and webhooks.

    Args:
        secret_key: Returns the program's secret key.
    """

    def __init__(self, secret_key: Callable[[], bytes]) -> None:
        self._secret_key = secret_key

    def seal(self, secret: str, owner: str) -> bytes:
        """The secret, encrypted for its owner, with a fresh nonce in front."""
        nonce = secrets.token_bytes(_NONCE)
        return nonce + self._cipher().encrypt(nonce, secret.encode(), owner.encode())

    def open(self, sealed: bytes, owner: str) -> str | None:
        """The secret; `None` when it cannot be decrypted, which the log says."""
        try:
            plain = self._cipher().decrypt(sealed[:_NONCE], sealed[_NONCE:], owner.encode())
        except InvalidTag, ValueError:
            logger.warning(Event.CONNECTION_SECRET_UNREADABLE, extra={"owner": owner})
            return None
        return plain.decode()

    def _cipher(self) -> AESGCM:
        return AESGCM(hmac.new(self._secret_key(), _PURPOSE, hashlib.sha256).digest())
