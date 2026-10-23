"""The password of the web interface: rules, setting, checking, the file (UI-03, SEC-09)."""

import logging
import stat
from pathlib import Path

import pytest

from app.kernel.errors import AdapterError
from app.kernel.events import Event
from app.modules.access import (
    MAX_LENGTH,
    MIN_LENGTH,
    CheckPassword,
    PasswordRejectedError,
    PasswordReport,
    SetPassword,
)
from app.modules.access.adapters.password_file import PasswordFile
from conftest import logged


class MemoryPasswords:
    """The password store in memory; the "hash" is the password reversed, with a counter as salt."""

    def __init__(self) -> None:
        self.hash: str | None = None
        self.salt = 0

    def stored(self) -> str | None:
        return self.hash

    def store(self, password: str) -> None:
        self.salt += 1
        self.hash = f"{self.salt}${password[::-1]}"

    def matches(self, password: str) -> bool:
        return self.hash is not None and self.hash.split("$", 1)[1] == password[::-1]


@pytest.mark.parametrize(
    "password", ["x" * MIN_LENGTH, "x" * MAX_LENGTH, "pässwört mit Leerzeichen"]
)
def test_a_password_within_the_rules_is_stored(password: str) -> None:
    store = MemoryPasswords()
    assert SetPassword(store)(password) == PasswordReport(changed=True)
    assert CheckPassword(store)(password)


@pytest.mark.parametrize(
    ("password", "key", "params"),
    [
        ("x" * (MIN_LENGTH - 1), "password_too_short", {"minimum": MIN_LENGTH}),
        ("", "password_too_short", {"minimum": MIN_LENGTH}),
        ("x" * (MAX_LENGTH + 1), "password_too_long", {"maximum": MAX_LENGTH}),
        ("good password\n", "password_control_character", {}),
        ("good\tpassword", "password_control_character", {}),
    ],
)
def test_a_password_outside_the_rules_is_rejected(
    password: str, key: str, params: dict[str, int]
) -> None:
    store = MemoryPasswords()
    with pytest.raises(PasswordRejectedError) as raised:
        SetPassword(store)(password)
    assert (raised.value.message_key, raised.value.params) == (key, params)
    assert store.hash is None


def test_the_limits_are_what_the_texts_promise() -> None:
    assert (MIN_LENGTH, MAX_LENGTH) == (8, 1024)


def test_a_dry_run_checks_and_stores_nothing() -> None:
    store = MemoryPasswords()
    assert SetPassword(store)("long enough", dry_run=True) == PasswordReport(changed=False)
    assert store.hash is None
    with pytest.raises(PasswordRejectedError):
        SetPassword(store)("short", dry_run=True)


def test_setting_logs_whether_a_password_was_replaced(events: pytest.LogCaptureFixture) -> None:
    store = MemoryPasswords()
    SetPassword(store)("first password")
    assert logged(events, Event.PASSWORD_CHANGED) == {"replaced": False}
    events.clear()
    SetPassword(store)("second password")
    assert logged(events, Event.PASSWORD_CHANGED) == {"replaced": True}
    assert "second password" not in events.text


def test_without_a_password_nothing_matches() -> None:
    check = CheckPassword(MemoryPasswords())
    assert not check.is_set()
    assert not check("")
    assert check.generation() is None


def test_only_the_stored_password_matches() -> None:
    store = MemoryPasswords()
    SetPassword(store)("the password")
    check = CheckPassword(store)
    assert check.is_set()
    assert check("the password")
    assert not check("the password ")
    assert not check("THE PASSWORD")


def test_the_generation_changes_with_every_new_password() -> None:
    store = MemoryPasswords()
    check = CheckPassword(store)
    SetPassword(store)("the password")
    first = check.generation()
    assert first is not None
    assert len(first) == 16
    assert check.generation() == first
    SetPassword(store)("the password")
    assert check.generation() not in {None, first}


def test_the_file_keeps_a_salted_scrypt_hash_only(tmp_path: Path) -> None:
    path = tmp_path / "web" / "password"
    passwords = PasswordFile(path)
    assert passwords.stored() is None
    assert not passwords.matches("the password")
    passwords.store("the password")
    first = path.read_text(encoding="utf-8")
    assert first.startswith("scrypt:")
    assert "the password" not in first
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert passwords.matches("the password")
    assert not passwords.matches("another one")
    passwords.store("the password")
    assert path.read_text(encoding="utf-8") != first  # a new salt every time


def test_an_empty_file_counts_as_no_password(tmp_path: Path) -> None:
    path = tmp_path / "password"
    path.write_text("\n", encoding="utf-8")
    assert PasswordFile(path).stored() is None


@pytest.mark.parametrize("content", ["not a hash", "pbkdf2:x$only one", "unknown:1$salt$hash"])
def test_a_damaged_file_is_an_adapter_error(tmp_path: Path, content: str) -> None:
    path = tmp_path / "password"
    path.write_text(f"{content}\n", encoding="utf-8")
    with pytest.raises(AdapterError) as raised:
        PasswordFile(path).matches("the password")
    assert raised.value.message_key == "password_unreadable"


def test_an_unreadable_or_unwritable_file_is_an_adapter_error(tmp_path: Path) -> None:
    folder = tmp_path / "web"
    folder.mkdir()
    (folder / "password").mkdir()  # a folder where the file belongs
    passwords = PasswordFile(folder / "password")
    with pytest.raises(AdapterError) as read:
        passwords.stored()
    assert read.value.message_key == "password_unreadable"
    with pytest.raises(AdapterError) as written:
        passwords.store("the password")
    assert written.value.message_key == "password_unwritable"


def test_logging_never_shows_the_password(tmp_path: Path, events: pytest.LogCaptureFixture) -> None:
    events.set_level(logging.DEBUG)
    SetPassword(PasswordFile(tmp_path / "password"))("very secret words")
    assert "very secret words" not in events.text
