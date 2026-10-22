"""Archive names, the manifest, retention and schedule (backup module, BAK-01, BAK-03, BAK-06)."""

import contextlib
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import DomainError, UnsupportedVersionError
from app.modules.backup import (
    BackupDamagedError,
    BackupName,
    Keep,
    Manifest,
    ManifestFile,
    next_run,
    parse_time,
)
from app.modules.backup.domain.archive import check_restorable, safe_path
from app.modules.backup.domain.retention import kept

MOMENT = datetime(2026, 10, 19, 14, 30, 5, tzinfo=UTC)
moments = st.datetimes(
    min_value=datetime(2000, 1, 1), max_value=datetime(2100, 1, 1), timezones=st.just(UTC)
).map(lambda moment: moment.replace(microsecond=0))
versions = st.from_regex(
    r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}((a|b|rc|\.post|\.dev)[0-9]{1,2})?", fullmatch=True
)


def test_the_name_follows_bak_03() -> None:
    name = BackupName("myprog", "1.4.0", MOMENT, encrypted=False)
    assert str(name) == "myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz"
    assert str(BackupName("myprog", "1.4.0", MOMENT, encrypted=True)).endswith(".tar.gz.enc")


@given(st.from_regex(r"[a-z][a-z0-9-]{0,10}", fullmatch=True), versions, moments, st.booleans())
def test_every_name_reads_back(program: str, version: str, created: datetime, enc: bool) -> None:
    name = BackupName(program, version, created, enc)
    assert BackupName.parse(str(name), program) == name


@given(st.from_regex(r"[a-z][a-z0-9]{0,6}", fullmatch=True), versions, moments)
def test_a_program_whose_name_extends_another_is_never_mistaken_for_it(
    program: str, version: str, created: datetime
) -> None:
    longer = BackupName(f"{program}-sorter", version, created, encrypted=False)
    assert BackupName.parse(str(longer), program) is None
    assert BackupName.parse(str(longer), f"{program}-sorter") == longer


@pytest.mark.parametrize(
    "name",
    [
        "other-1.0.0-backup-2026-10-19T14-30-05Z.tar.gz",
        "myprog-1.0.0-backup-2026-10-19T14-30Z.tar.gz",
        "myprog-1.0.0-backup-2026-10-19T14-30-05Z.zip",
        ".myprog-1.0.0-backup-2026-10-19T14-30-05Z.tar.gz.tmp",
    ],
)
def test_other_files_are_no_backups(name: str) -> None:
    assert BackupName.parse(name, "myprog") is None


files = st.lists(
    st.builds(
        ManifestFile,
        st.text(st.characters(exclude_characters="\x00"), min_size=1, max_size=20),
        st.integers(0, 2**40),
        st.text("0123456789abcdef", min_size=64, max_size=64),
    ),
    max_size=5,
)


@given(
    versions,
    moments,
    st.sampled_from(["manual", "scheduled", "migration", "restore"]),
    st.dictionaries(st.text(min_size=1, max_size=10), st.integers(0, 1000), max_size=3),
    files,
)
def test_the_manifest_reads_back_and_agrees_with_sha256sums(
    version: str,
    created: datetime,
    reason: str,
    schemas: dict[str, int],
    entries: list[ManifestFile],
) -> None:
    manifest = Manifest("myprog", version, created, reason, schemas, tuple(entries))  # type: ignore[arg-type]
    assert Manifest.from_document(manifest.document()) == manifest
    lines = manifest.sha256sums().split("\n")
    assert lines.pop() == ""
    assert len(lines) == len(entries)  # a line break in a name never splits a line
    for line, entry in zip(lines, entries, strict=True):
        escaped = line.startswith("\\")
        digest, path = line.removeprefix("\\").split("  ", 1)
        if escaped:
            path = path.replace("\\\\", "\0").replace("\\n", "\n").replace("\\r", "\r")
            path = path.replace("\0", "\\")
        assert (digest, path) == (entry.sha256, f"data/{entry.path}")


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.pop("files"),
        lambda d: d.update(format=2),
        lambda d: d.update(reason="whim"),
        lambda d: d.update(created="yesterday"),
        lambda d: d["schemas"].update(x="1"),
        lambda d: d["files"].append({"path": "a", "size": -1, "sha256": "x"}),
    ],
)
def test_a_broken_manifest_is_damaged(change: object) -> None:
    document = Manifest("p", "1", MOMENT, "manual", {}, ()).document()
    change(document)  # type: ignore[operator]
    with pytest.raises(BackupDamagedError) as raised:
        Manifest.from_document(document)
    assert (raised.value.message_key, raised.value.params) == (
        "backup_damaged",
        {"detail": "manifest.json"},
    )


def test_paths_must_stay_inside_the_folder() -> None:
    assert safe_path("settings/user_settings.xml")
    assert not any(safe_path(p) for p in ("", "/etc/passwd", "../x", "a/../../x"))


def test_a_newer_schema_or_another_program_is_refused() -> None:
    manifest = Manifest("myprog", "2.0.0", MOMENT, "manual", {"user.sqlite": 3, "other": 9}, ())
    check_restorable(manifest, "myprog", {"user.sqlite": 3})
    with pytest.raises(UnsupportedVersionError) as newer:
        check_restorable(manifest, "myprog", {"user.sqlite": 2})
    assert (newer.value.message_key, newer.value.params) == (
        "backup_too_new",
        {"file": "user.sqlite", "version": 3, "supported": 2},
    )
    with pytest.raises(DomainError) as other:
        check_restorable(manifest, "other", {})
    assert (other.value.message_key, other.value.params) == (
        "backup_other_program",
        {"program": "myprog"},
    )


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("a.txt", "d  data/a.txt\n"),
        ("a\\b", "\\d  data/a\\\\b\n"),
        ("a\nb", "\\d  data/a\\nb\n"),
        ("a\rb", "\\d  data/a\\rb\n"),
    ],
)
def test_special_names_are_escaped_as_sha256sum_does(path: str, line: str) -> None:
    manifest = Manifest("p", "1", MOMENT, "manual", {}, (ManifestFile(path, 0, "d"),))
    assert manifest.sha256sums() == line


def _daily(count: int) -> list[tuple[str, datetime]]:
    return [(f"b{i}", MOMENT - timedelta(days=i)) for i in range(count)]


def test_the_newest_last_and_one_per_period_stay() -> None:
    backups = _daily(100)
    stays = kept(backups, Keep(last=2, daily=5, weekly=0, monthly=3))
    assert {"b0", "b1", "b2", "b3", "b4"} <= stays  # the five most recent days
    assert len(stays) == 5 + 2  # plus the newest of the two months before
    assert kept(backups, Keep(0, 0, 0, 0)) == {"b0"}


@given(
    st.lists(moments, min_size=1, max_size=30, unique=True),
    st.builds(Keep, *(st.integers(0, 5) for _ in range(4))),
)
def test_retention_keeps_the_newest_and_at_most_the_sum(times: list[datetime], keep: Keep) -> None:
    backups = [(f"b{i}", moment) for i, moment in enumerate(times)]
    stays = kept(backups, keep)
    newest = max(backups, key=lambda b: (b[1], b[0]))[0]
    assert newest in stays
    assert len(stays) <= max(keep.last, 1) + keep.daily + keep.weekly + keep.monthly
    assert kept(backups, keep) == stays
    assert stays <= {name for name, _ in backups}


def test_the_schedule_time_is_read_and_checked() -> None:
    assert parse_time("03:00") == time(3, 0)
    for text in ("3:00", "25:00", "03:60", "noon", "03:00:00"):
        with pytest.raises(ValueError):
            parse_time(text)


def test_the_next_run_is_today_or_tomorrow_in_local_time() -> None:
    berlin = ZoneInfo("Europe/Berlin")
    before = datetime(2026, 10, 24, 2, 0, tzinfo=berlin)
    assert next_run(before, time(3, 0)) == datetime(2026, 10, 24, 3, 0, tzinfo=berlin)
    after = datetime(2026, 10, 24, 3, 0, tzinfo=berlin)
    assert next_run(after, time(3, 0)) == datetime(2026, 10, 25, 3, 0, tzinfo=berlin)


@given(st.integers(0, 23), st.integers(0, 59))
def test_every_time_of_day_is_read(hour: int, minute: int) -> None:
    assert parse_time(f"{hour:02d}:{minute:02d}") == time(hour, minute)


@given(st.text(max_size=8))
def test_any_other_text_is_a_value_error_or_a_valid_time(text: str) -> None:
    try:
        parsed = parse_time(text)
    except ValueError:
        return
    assert text == parsed.strftime("%H:%M")


def test_the_next_run_starts_at_the_full_minute() -> None:
    now = datetime(2026, 10, 24, 2, 0, 30, 500, tzinfo=UTC)
    assert next_run(now, time(3, 15)) == datetime(2026, 10, 24, 3, 15, tzinfo=UTC)


json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=5),
    lambda children: (
        st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=8), children, max_size=4)
    ),
    max_leaves=12,
)


@given(json_values)
def test_any_json_is_a_manifest_or_damaged(document: object) -> None:
    """QUA-12: a manifest from an archive is untrusted; only BackupDamagedError may come out."""
    with contextlib.suppress(BackupDamagedError):
        Manifest.from_document(document)
