"""The protections both web interfaces share, on their own (SEC-08, SEC-09)."""

import os
import re
import stat
from pathlib import Path

import pytest

from app.entrypoints.web import protection
from app.kernel.errors import ConfigError
from app.platform.config_files import ConfigFiles


@pytest.mark.parametrize(
    ("host", "allowed"),
    [
        ("localhost", True),
        ("localhost:8080", True),
        ("LOCALHOST.", True),
        ("127.0.0.1:8080", True),
        ("192.168.1.10", True),
        ("[::1]:8080", True),
        ("[fe80::1]", True),
        ("::1", True),
        ("nas.local:8080", True),
        ("Photos.Example.org", True),
        ("evil.example", False),
        ("nas.local.evil.example", False),
        ("192.168.1.10.evil.example", False),
        ("", False),
        (":8080", False),
        ("[::1", False),
    ],
)
def test_only_localhost_addresses_and_listed_names_are_answered(host: str, allowed: bool) -> None:
    names = protection.allowed_hosts(" nas.local, photos.example.org. ,,")
    assert protection.host_allowed(host, names) is allowed


def test_the_listed_names_are_lowercase_without_empty_entries() -> None:
    assert protection.allowed_hosts("") == frozenset()
    assert protection.allowed_hosts("A.example, b.example.") == {"a.example", "b.example"}
    assert protection.allowed_hosts("nas.local:8080, [::1]:80") == {"nas.local", "::1"}


def test_the_policy_allows_only_the_programs_own_files() -> None:
    header = protection.policy_header()
    assert header.startswith("default-src 'self'; ")
    assert "frame-ancestors 'none'" in header
    assert "object-src 'none'" in header
    assert "unsafe" not in header


def test_styles_come_from_the_programs_files_and_two_inline_styles_by_their_hash() -> None:
    styles = protection.CONTENT_SECURITY_POLICY["style-src"]
    assert styles == ("'self'", *protection.INLINE_STYLES)
    assert len(protection.INLINE_STYLES) == 2
    assert all(re.fullmatch(r"'sha256-[A-Za-z0-9+/]{43}='", value) for value in styles[1:])
    assert f"style-src {' '.join(styles)}" in protection.policy_header()


def test_a_setup_code_has_eight_unmistakable_characters() -> None:
    codes = {protection.new_setup_code() for _ in range(50)}
    assert len(codes) == 50
    for code in codes:
        assert (len(code), code[4]) == (9, "-")
        assert not set(code) & set("01IOL")


@pytest.mark.parametrize(
    ("given", "matches"),
    [
        ("ABCD-EFGH", True),
        ("abcd efgh", True),
        ("ABCDEFGH", True),
        ("ABCD-EFGX", False),
        ("", False),
    ],
)
def test_the_code_is_compared_without_case_spaces_and_hyphens(given: str, matches: bool) -> None:
    assert protection.code_matches("ABCD-EFGH", given) is matches


def test_without_a_code_nothing_matches() -> None:
    assert not protection.code_matches(None, "")


def test_a_secret_key_from_the_docker_secret_wins(tmp_path: Path) -> None:
    path = tmp_path / "web" / "secret_key"
    secret = "a key of thirty-two characters!!"
    assert protection.secret_key(secret, path, ConfigFiles(tmp_path)) == secret.encode()
    assert not path.exists()
    with pytest.raises(ConfigError, match="config_invalid"):
        protection.secret_key("short", path, ConfigFiles(tmp_path))


def test_the_secret_key_is_generated_once_and_kept(tmp_path: Path) -> None:
    path = tmp_path / "web" / "secret_key"
    key = protection.secret_key(None, path, ConfigFiles(tmp_path))
    assert len(key) == 64
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert protection.secret_key(None, path, ConfigFiles(tmp_path)) == key
    assert protection.secret_key("", path, ConfigFiles(tmp_path)) == key


def test_a_stored_secret_key_is_only_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every request asks for the key; writing a file each time cost half the throughput."""
    path = tmp_path / "web" / "secret_key"
    key = protection.secret_key(None, path, ConfigFiles(tmp_path))
    before = path.stat()
    synced: list[int] = []
    monkeypatch.setattr(os, "fsync", synced.append)
    for _ in range(3):
        assert protection.secret_key(None, path, ConfigFiles(tmp_path)) == key
    after = path.stat()
    assert synced == []
    assert sorted(item.name for item in path.parent.iterdir()) == ["secret_key"]
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_an_empty_or_unreadable_key_file_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "secret_key"
    path.write_text("\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        protection.secret_key(None, path, ConfigFiles(tmp_path))
    path.unlink()
    path.mkdir()
    with pytest.raises(ConfigError):
        protection.secret_key(None, path, ConfigFiles(tmp_path))
    folder = tmp_path / "read-only"
    folder.mkdir(mode=0o500)
    with pytest.raises(ConfigError):
        protection.secret_key(None, folder / "web" / "secret_key", ConfigFiles(folder))


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_every_failure_doubles_the_wait_up_to_the_longest() -> None:
    clock = Clock()
    throttle = protection.LoginThrottle(protection.MemoryThrottleStore(), clock, longest=8)
    assert throttle.wait("a") == 0
    waits = []
    for _ in range(6):
        throttle.failed("a")
        waits.append(throttle.wait("a"))
        clock.now += waits[-1]
        assert throttle.wait("a") == 0
    assert waits == [1, 2, 4, 8, 8, 8]
    assert throttle.wait("b") == 0


def test_a_parallel_attempt_waits_while_one_is_checked() -> None:
    clock = Clock()
    throttle = protection.LoginThrottle(protection.MemoryThrottleStore(), clock)
    assert throttle.wait("a") == 0
    assert throttle.wait("a") == 2
    assert throttle.wait("b") == 0
    throttle.failed("a")
    assert throttle.wait("a") == 1
    clock.now += 1
    assert throttle.wait("a") == 0
    throttle.succeeded("a")
    assert throttle.wait("a") == 0
    clock.now += 2
    assert throttle.wait("a") == 0


def test_a_passed_first_step_ends_the_attempt_and_keeps_the_failures() -> None:
    """The right password before the second factor: the next code may be tried at once, but
    a wrong one waits as long as if the password had not been typed again (SEC-09)."""
    clock = Clock()
    throttle = protection.LoginThrottle(protection.MemoryThrottleStore(), clock)
    assert throttle.wait("a") == 0
    throttle.passed("a")
    assert throttle.wait("a") == 0  # no failure, nothing kept
    throttle.failed("a")
    clock.now += 1
    assert throttle.wait("a") == 0
    throttle.passed("a")
    assert throttle.wait("a") == 0  # not held by the attempt just passed
    throttle.failed("a")
    assert throttle.wait("a") == 2
    throttle.passed("b")  # an address never seen
    assert throttle.wait("b") == 0


def test_code_and_token_comparisons_refuse_other_characters_without_an_error() -> None:
    assert not protection.code_matches("K7QM-2XPA", "ÄBCD-EFGH")
    assert protection.code_matches("K7QM-2XPA", "k7qm 2xpa")


def test_success_and_an_hour_without_failure_start_again() -> None:
    clock = Clock()
    throttle = protection.LoginThrottle(protection.MemoryThrottleStore(), clock)
    throttle.failed("a")
    throttle.failed("a")
    throttle.succeeded("a")
    assert throttle.wait("a") == 0
    throttle.failed("a")
    assert throttle.wait("a") == 1
    throttle.failed("a")
    clock.now += 3601
    throttle.failed("a")
    assert throttle.wait("a") == 1


def test_addresses_without_a_failure_for_an_hour_are_forgotten() -> None:
    clock, store = Clock(), protection.MemoryThrottleStore()
    throttle = protection.LoginThrottle(store, clock)
    throttle.failed("a")  # its wait ends a second later
    clock.now += 3602
    throttle.failed("b")  # every failure removes what is older than an hour
    assert store.change("a", lambda entry: (entry, entry)) is None
    assert store.change("b", lambda entry: (entry, entry)) is not None
