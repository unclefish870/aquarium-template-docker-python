"""Encrypted secrets kept in the database (SEC-05, SEC-08)."""

import pytest

from app.platform.sealed import Sealer


def test_a_sealed_secret_opens_only_for_its_owner_purpose_and_key() -> None:
    sealer = Sealer(lambda: b"k" * 50, "connections")
    sealed = sealer.seal("token", "connection:ha")
    assert b"token" not in sealed
    assert sealer.seal("token", "connection:ha") != sealed  # fresh nonce each time
    assert sealer.open(sealed, "connection:ha") == "token"
    assert sealer.open(sealed, "connection:other") is None
    assert Sealer(lambda: b"k" * 50, "two-factor").open(sealed, "connection:ha") is None
    assert Sealer(lambda: b"x" * 50, "connections").open(sealed, "connection:ha") is None


def test_raw_bytes_round_trip_and_invalid_utf8_refuses_text_open() -> None:
    sealer = Sealer(lambda: b"k" * 50, "two-factor")
    raw = b"\xff\x00\xfe\x12secret"
    sealed = sealer.seal_bytes(raw, "anna")
    assert raw not in sealed
    assert sealer.open_bytes(sealed, "anna") == raw
    assert sealer.open_bytes(sealed, "ben") is None
    assert Sealer(lambda: b"k" * 50, "other").open_bytes(sealed, "anna") is None
    assert sealer.open(sealed, "anna") is None


def test_damaged_or_truncated_ciphertext_returns_none() -> None:
    sealer = Sealer(lambda: b"k" * 50, "connections")
    sealed = sealer.seal("token", "owner")
    tampered = bytearray(sealed)
    tampered[-1] ^= 1
    assert sealer.open(bytes(tampered), "owner") is None
    assert sealer.open(b"", "owner") is None
    assert sealer.open(sealed[:10], "owner") is None
    assert sealer.open_bytes(sealed[:20], "owner") is None


def test_purpose_must_not_be_empty() -> None:
    for purpose in ("", "   "):
        with pytest.raises(ValueError, match="purpose"):
            Sealer(lambda: b"k" * 50, purpose)
