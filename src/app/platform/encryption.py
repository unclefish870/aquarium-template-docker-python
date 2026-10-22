"""Encrypted backups: AES-256-GCM over the archive stream (BAK-07), block `backup-encryption`.

The password comes from the Docker secret `backup_password` (SEC-05); a key is derived from it with
scrypt and a random salt per archive. The archive is encrypted in chunks of 1 MiB, each with its own
nonce (a random prefix and the chunk's number) and authenticated together with the header and a
flag for the last chunk, so that a changed, reordered or truncated archive is refused. A lost
password means a lost backup; docs/backup.md says so.

File format: `AQBK`, format byte 1, the scrypt cost `log2(n)` as one byte, 16 bytes salt, 8 bytes
nonce prefix, a 16-byte check that tells a wrong password from a damaged archive, then the chunks,
each ciphertext with its 16-byte tag. Only the known scrypt cost is accepted, so that a crafted
archive cannot demand the memory of a small NAS.
"""

import os
import struct
from collections.abc import Callable
from typing import IO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from app.kernel.errors import ConfigError, DomainError

MAGIC = b"AQBK"
FORMAT = 1
CHUNK = 1 << 20
_TAG = 16
_SALT = 16
_PREFIX = 8
_COST = 15  # scrypt n = 2**15 with r = 8: 32 MiB of memory, about 0.1 s
_COSTS = range(10, 17)  # what a reader accepts: at most 64 MiB
_CHECK = 0xFFFFFFFF  # the nonce counter of the check, never reached by a chunk
_HEADER = struct.Struct(f">4sBB{_SALT}s{_PREFIX}s")


class BackupPasswordError(DomainError):
    """The password does not fit the archive, or the archive is damaged (`backup_damaged`)."""


class AesGcmCipher:
    """Encrypts and decrypts archive streams with the password of the Docker secret.

    Args:
        password: Returns the password; asked only when an archive is encrypted or decrypted, so
            that a missing secret matters only then.
    """

    def __init__(self, password: Callable[[], str | None]) -> None:
        self._password = password

    def writer(self, raw: IO[bytes]) -> _Writer:
        """Returns a stream that encrypts into `raw`."""
        salt, prefix = os.urandom(_SALT), os.urandom(_PREFIX)
        header = _HEADER.pack(MAGIC, FORMAT, _COST, salt, prefix)
        aes = AESGCM(self._key(salt, _COST))
        raw.write(header + aes.encrypt(_nonce(prefix, _CHECK), b"", header))
        return _Writer(raw, aes, header, prefix)

    def reader(self, raw: IO[bytes]) -> _Reader:
        """Returns a stream that decrypts from `raw`.

        Raises:
            BackupPasswordError: The header is not this format.
        """
        header, check = raw.read(_HEADER.size), raw.read(_TAG)
        if len(header) != _HEADER.size or len(check) != _TAG:
            raise BackupPasswordError("backup_damaged", detail="encryption header")
        magic, version, cost, salt, prefix = _HEADER.unpack(header)
        if magic != MAGIC or version != FORMAT or cost not in _COSTS:
            raise BackupPasswordError("backup_damaged", detail="encryption header")
        aes = AESGCM(self._key(salt, cost))
        try:
            aes.decrypt(_nonce(prefix, _CHECK), check, header)
        except InvalidTag as error:
            raise BackupPasswordError("backup_password_wrong") from error
        return _Reader(raw, aes, header, prefix)

    def _key(self, salt: bytes, cost: int) -> bytes:
        password = self._password()
        if not password:
            raise ConfigError("backup_password_missing")
        return Scrypt(salt=salt, length=32, n=2**cost, r=8, p=1).derive(password.encode("utf-8"))


def _nonce(prefix: bytes, number: int) -> bytes:
    return prefix + struct.pack(">I", number)


def _associated(header: bytes, *, last: bool) -> bytes:
    return header + (b"\x01" if last else b"\x00")


class _Writer:
    """Collects the archive and writes it in encrypted chunks; `close` writes the last one."""

    def __init__(self, raw: IO[bytes], aes: AESGCM, header: bytes, prefix: bytes) -> None:
        self._raw = raw
        self._aes = aes
        self._header = header
        self._prefix = prefix
        self._buffer = bytearray()
        self._number = 0

    def write(self, data: bytes, /) -> int:
        """Buffers the data; a chunk is written once more data follows it."""
        self._buffer += data
        while len(self._buffer) > CHUNK:
            self._emit(bytes(self._buffer[:CHUNK]), last=False)
            del self._buffer[:CHUNK]
        return len(data)

    def close(self) -> None:
        """Writes the last chunk, marked as the last one; `raw` stays open."""
        self._emit(bytes(self._buffer), last=True)
        self._buffer.clear()
        self._raw.flush()

    def _emit(self, chunk: bytes, *, last: bool) -> None:
        nonce = _nonce(self._prefix, self._number)
        self._raw.write(self._aes.encrypt(nonce, chunk, _associated(self._header, last=last)))
        self._number += 1


class _Reader:
    """Decrypts chunk by chunk; the last one must carry the last-chunk flag."""

    def __init__(self, raw: IO[bytes], aes: AESGCM, header: bytes, prefix: bytes) -> None:
        self._raw = raw
        self._aes = aes
        self._header = header
        self._prefix = prefix
        self._number = 0
        self._plain = bytearray()
        self._next = raw.read(CHUNK + _TAG)
        self._done = False

    def read(self, size: int = -1, /) -> bytes:
        """Returns up to `size` decrypted bytes; `b""` at the end."""
        while not self._done and (size < 0 or len(self._plain) < size):
            self._decrypt_next()
        if size < 0:
            size = len(self._plain)
        data = bytes(self._plain[:size])
        del self._plain[:size]
        return data

    def _decrypt_next(self) -> None:
        current = self._next
        self._next = self._raw.read(CHUNK + _TAG) if current else b""
        last = not self._next
        if len(current) < _TAG:
            raise BackupPasswordError("backup_damaged", detail="encrypted chunk cut off")
        try:
            plain = self._aes.decrypt(
                _nonce(self._prefix, self._number), current, _associated(self._header, last=last)
            )
        except InvalidTag as error:
            raise BackupPasswordError("backup_damaged", detail="encrypted chunk") from error
        self._plain += plain
        self._number += 1
        self._done = last
