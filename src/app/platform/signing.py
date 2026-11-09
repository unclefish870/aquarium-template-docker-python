"""The key that signs backups: Ed25519 (BAK-03, SEC-05).

The private key is made at its first use and kept in `/config/keys/backup_signing.key` (PKCS #8,
PEM, `0640`), readable only by the program's user and group. It never goes into a backup, and never
onto the data volume: anyone who can read an unencrypted archive could otherwise sign a forged one.
A restore on the same `/config` keeps it; after the loss of `/config` a new key is made, and older
backups count as signed by another key: with `backup.signature: soft` they restore with a warning,
with `strict` after their key's fingerprint is confirmed. The Docker secret `backup_signing_key`
(the same PEM text) replaces the file; it survives the loss of `/config`, and with `strict` a
backup signed by another key is then refused without a question.

A signature is checked with the public key the archive carries; whose key that is, its fingerprint
tells: the SHA-256 of the public key in DER, as
`openssl pkey -pubin -in backup_signing.pub -outform DER | sha256sum` prints it.
"""

import hashlib
from collections.abc import Callable
from pathlib import PurePosixPath

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
    load_pem_public_key,
)

from app.kernel.errors import ConfigError
from app.platform.config_files import ConfigFiles

KEY_FILE = PurePosixPath("keys/backup_signing.key")
SECRET = "backup_signing_key"  # noqa: S105 - the secret's name
KEY_MODE = 0o640
SIGNATURE_SIZE = 64


class BadSignature(ValueError):  # noqa: N818 - a finding about an archive, no program error
    """A signature or public key from an archive does not hold; the text says why."""


class SigningKey:
    """The key of this installation, from the Docker secret or from its file on `/config`.

    Args:
        from_secret: Returns the Docker secret `backup_signing_key`, `None` without one; asked
            each time, so that a secret added later counts at once.
        files: The writer of the config volume, which holds `KEY_FILE`.
    """

    def __init__(self, from_secret: Callable[[], str | None], files: ConfigFiles) -> None:
        self._from_secret = from_secret
        self._files = files

    @property
    def from_secret(self) -> bool:
        """The key comes from the Docker secret, which survives the loss of `/config`."""
        return bool(self._from_secret())

    def prepare(self) -> None:
        """Makes the key at the first start, so that no later call writes; nothing with a secret.

        Raises:
            ConfigError: The key file cannot be written.
        """
        if not self._from_secret() and not self._files.path(KEY_FILE).exists():
            self._key()

    def sign(self, data: bytes) -> tuple[bytes, bytes]:
        """Signs `data`.

        Returns:
            The signature (64 bytes) and the public key as PEM, both for the archive.

        Raises:
            ConfigError: The secret or the key file holds no Ed25519 key, or the file cannot be
                read or written.
        """
        key = self._key()
        return key.sign(data), _public_pem(key.public_key())

    def fingerprint(self) -> str:
        """The fingerprint of this installation's public key, in groups of four (`status`)."""
        return fingerprint(_public_pem(self._key().public_key()))

    def _key(self) -> Ed25519PrivateKey:
        secret = self._from_secret()
        if secret:
            return _private(secret.encode(), SECRET)
        return self._stored_or_new()  # read each time: a backup or a restore, not every request

    def _stored_or_new(self) -> Ed25519PrivateKey:
        """The key in the file; at the first use a new one, which another process may beat."""
        path = self._files.path(KEY_FILE)
        try:
            return _private(path.read_bytes(), str(path))
        except FileNotFoundError:
            pass
        except OSError as error:
            raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
        pem = Ed25519PrivateKey.generate().private_bytes(
            Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
        )
        try:
            self._files.write(KEY_FILE, pem, mode=KEY_MODE, exclusive=True)
        except FileExistsError:
            pass  # made just now by another process: that one counts
        except OSError as error:
            raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error
        try:
            return _private(path.read_bytes(), str(path))
        except OSError as error:
            raise ConfigError("config_invalid", file=str(path), detail=str(error)) from error


def checked(public_pem: bytes, signature: bytes, data: bytes) -> str:
    """Checks a signature with the public key an archive carries.

    Returns:
        The fingerprint of that key, which tells whose it is.

    Raises:
        BadSignature: The key is no Ed25519 public key, or the signature does not match.
    """
    try:
        key = load_pem_public_key(public_pem)
    except (ValueError, UnsupportedAlgorithm) as error:
        raise BadSignature("no public key") from error
    if not isinstance(key, Ed25519PublicKey):
        raise BadSignature("no Ed25519 key")
    try:
        key.verify(signature, data)
    except InvalidSignature as error:
        raise BadSignature("signature does not match") from error
    return fingerprint(public_pem)


def fingerprint(public_pem: bytes) -> str:
    """The SHA-256 of a public key in DER, as hexadecimal in sixteen groups of four.

    Raises:
        BadSignature: It is no public key.
    """
    try:
        key = load_pem_public_key(public_pem)
    except (ValueError, UnsupportedAlgorithm) as error:
        raise BadSignature("no public key") from error
    digest = hashlib.sha256(key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo))
    text = digest.hexdigest()
    return " ".join(text[i : i + 4] for i in range(0, len(text), 4))


def _private(pem: bytes, source: str) -> Ed25519PrivateKey:
    try:
        key = load_pem_private_key(pem.strip() + b"\n", password=None)
    except (ValueError, TypeError, UnsupportedAlgorithm) as error:
        raise ConfigError(
            "config_invalid", file=source, detail="no Ed25519 private key in PEM"
        ) from error
    if not isinstance(key, Ed25519PrivateKey):
        raise ConfigError("config_invalid", file=source, detail="no Ed25519 private key in PEM")
    return key


def _public_pem(key: Ed25519PublicKey) -> bytes:
    return key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
