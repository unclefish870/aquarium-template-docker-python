"""Encrypted backup streams: round trip, wrong password, tampering (BAK-07, BAK-09)."""

import io

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.kernel.errors import ConfigError
from app.platform import encryption
from app.platform.encryption import AesGcmCipher, BackupPasswordError

PASSWORD = "geheim"
WRONG = "falsch"


def _encrypt(data: bytes, password: str = PASSWORD, pieces: int = 3) -> bytes:
    raw = io.BytesIO()
    writer = AesGcmCipher(lambda: password).writer(raw)
    step = max(1, len(data) // pieces)
    for start in range(0, len(data), step):
        writer.write(data[start : start + step])
    writer.close()
    return raw.getvalue()


def _decrypt(blob: bytes, password: str = PASSWORD, size: int = 7000) -> bytes:
    reader = AesGcmCipher(lambda: password).reader(io.BytesIO(blob))
    out = bytearray()
    while chunk := reader.read(size):
        out += chunk
    return bytes(out)


@pytest.fixture(autouse=True)
def small_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chunks of 4 KiB and a cheap key, so that the tests cross chunk borders quickly."""
    monkeypatch.setattr(encryption, "CHUNK", 4096)
    monkeypatch.setattr(encryption, "_COST", 10)


@settings(max_examples=25)
@given(st.binary(max_size=20_000), st.integers(1, 5))
def test_any_stream_round_trips(data: bytes, pieces: int) -> None:
    blob = _encrypt(data, pieces=pieces)
    assert blob.startswith(encryption.MAGIC)
    assert _decrypt(blob) == data


@pytest.mark.parametrize("length", [0, 4096, 8192, 4097])
def test_chunk_borders_round_trip(length: int) -> None:
    data = bytes(range(256)) * (length // 256) + bytes(length % 256)
    assert _decrypt(_encrypt(data), size=-1) == data


def test_a_wrong_password_is_told_apart_from_damage() -> None:
    with pytest.raises(BackupPasswordError) as raised:
        _decrypt(_encrypt(b"x" * 10_000), password=WRONG)
    assert raised.value.message_key == "backup_password_wrong"


@pytest.mark.parametrize(
    "tamper",
    [
        lambda blob: blob[: len(blob) - 4096 - 16],  # the last chunk cut off
        lambda blob: blob[:-1],
        lambda blob: blob[:40] + bytes([blob[40] ^ 1]) + blob[41:],
        lambda blob: blob[:10] + bytes([blob[10] ^ 1]) + blob[11:],  # the salt: wrong key
        lambda blob: blob[:5] + bytes([30]) + blob[6:],  # a cost that would take 8 GiB
        lambda blob: b"XXXX" + blob[4:],
        lambda blob: blob[:20],
    ],
)
def test_a_changed_or_truncated_stream_is_refused(tamper: object) -> None:
    blob = _encrypt(bytes(range(256)) * 50)
    changed = tamper(blob)  # type: ignore[operator]  # a parametrized function
    assert changed != blob
    with pytest.raises(BackupPasswordError):
        _decrypt(changed)


def test_without_a_password_nothing_is_encrypted() -> None:
    with pytest.raises(ConfigError) as raised:
        AesGcmCipher(lambda: None).writer(io.BytesIO())
    assert raised.value.message_key == "backup_password_missing"


@given(st.binary(max_size=200))
def test_any_bytes_are_refused_cleanly(blob: bytes) -> None:
    """QUA-12: whatever the file holds, the reader raises its own error and nothing else."""
    with pytest.raises(BackupPasswordError):
        _decrypt(blob)


def test_damage_after_the_header_is_reported_as_damage() -> None:
    blob = bytearray(_encrypt(bytes(range(256)) * 50))
    blob[-5] ^= 1
    with pytest.raises(BackupPasswordError) as raised:
        _decrypt(bytes(blob))
    assert raised.value.message_key == "backup_damaged"
