"""The key that signs backups (BAK-03): made once, kept, or taken from the Docker secret."""

import hashlib
import stat
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ec import SECP256R1, generate_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.types import PublicKeyTypes
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_public_key,
)

from app.kernel.errors import ConfigError
from app.platform import signing
from app.platform.config_files import ConfigFiles
from app.platform.signing import KEY_FILE, SigningKey


def _public(key: PublicKeyTypes) -> bytes:
    return key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)


def _pem(key: Ed25519PrivateKey) -> str:
    return key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()


def test_the_key_is_made_at_the_first_use_and_kept(tmp_path: Path) -> None:
    key = SigningKey(lambda: None, ConfigFiles(tmp_path))
    assert not key.from_secret
    assert not (tmp_path / KEY_FILE).exists()  # nothing happens before it is used
    signature, public = key.sign(b"data")
    stored = tmp_path / KEY_FILE
    assert stat.S_IMODE(stored.stat().st_mode) == 0o640
    assert stored.read_bytes().startswith(b"-----BEGIN PRIVATE KEY-----")
    assert signing.checked(public, signature, b"data") == key.fingerprint()
    # another process, later, uses the same key
    assert SigningKey(lambda: None, ConfigFiles(tmp_path)).fingerprint() == key.fingerprint()


def test_the_fingerprint_is_the_sha256_of_the_public_key_in_der(tmp_path: Path) -> None:
    """As `openssl pkey -pubin -in backup_signing.pub -outform DER | sha256sum` prints it."""
    key = SigningKey(lambda: None, ConfigFiles(tmp_path))
    _, public = key.sign(b"")
    der = load_pem_public_key(public).public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    groups = key.fingerprint().split(" ")
    assert len(groups) == 16
    assert all(len(group) == 4 for group in groups)
    assert "".join(groups) == hashlib.sha256(der).hexdigest()


def test_the_docker_secret_replaces_the_file(tmp_path: Path) -> None:
    secret = Ed25519PrivateKey.generate()
    key = SigningKey(lambda: _pem(secret).rstrip("\n"), ConfigFiles(tmp_path))
    assert key.from_secret
    signature, public = key.sign(b"data")
    secret.public_key().verify(signature, b"data")
    assert signing.checked(public, signature, b"data") == key.fingerprint()
    assert not (tmp_path / "keys").exists()  # no file beside the secret


@pytest.mark.parametrize(
    "text",
    [
        "not a key",
        generate_private_key(SECP256R1())
        .private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
        .decode(),
    ],
    ids=["text", "ecdsa"],
)
def test_a_secret_without_an_ed25519_key_is_a_configuration_error(
    tmp_path: Path, text: str
) -> None:
    key = SigningKey(lambda: text, ConfigFiles(tmp_path))
    with pytest.raises(ConfigError) as raised:
        key.sign(b"data")
    assert raised.value.params["file"] == "backup_signing_key"
    assert text not in str(raised.value.params)  # the secret is never in the message


def test_a_damaged_key_file_is_a_configuration_error(tmp_path: Path) -> None:
    (tmp_path / "keys").mkdir()
    (tmp_path / KEY_FILE).write_text("broken", encoding="utf-8")
    with pytest.raises(ConfigError) as raised:
        SigningKey(lambda: None, ConfigFiles(tmp_path)).fingerprint()
    assert raised.value.params["file"] == str(tmp_path / KEY_FILE)


def test_a_signature_holds_only_for_its_data_and_key(tmp_path: Path) -> None:
    key = SigningKey(lambda: None, ConfigFiles(tmp_path))
    signature, public = key.sign(b"data")
    with pytest.raises(ValueError, match="does not match"):
        signing.checked(public, signature, b"other data")
    with pytest.raises(ValueError, match="does not match"):
        signing.checked(public, bytes(64), b"data")
    other = Ed25519PrivateKey.generate().public_key()
    with pytest.raises(ValueError, match="does not match"):
        signing.checked(_public(other), signature, b"data")
    with pytest.raises(ValueError, match="no Ed25519 key"):
        signing.checked(_public(generate_private_key(SECP256R1()).public_key()), signature, b"data")
    with pytest.raises(ValueError, match="no public key"):
        signing.checked(b"garbage", signature, b"data")
