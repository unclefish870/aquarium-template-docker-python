"""Archive names, the manifest, retention and schedule (backup module, BAK-01, BAK-03, BAK-06)."""

import contextlib
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import DomainError, UnsupportedVersionError
from app.modules.backup import (
    BackupDamagedError,
    BackupName,
    ExternalPart,
    Manifest,
    ManifestFile,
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


# A file name as Python reads it on Linux: any character but NUL; a byte that is no UTF-8 comes as
# one of the escape surrogates U+DC80 to U+DCFF, never as a pair of surrogates, which JSON joins.
names = st.text(
    st.characters(exclude_categories=["Cs"], exclude_characters="\x00")
    | st.characters(min_codepoint=0xDC80, max_codepoint=0xDCFF),
    min_size=1,
    max_size=20,
)
files = st.lists(
    st.builds(
        ManifestFile,
        names,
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
    manifest = Manifest("myprog", version, created, reason, schemas, tuple(entries))  # type: ignore[arg-type]  # drawn values, typed wider than the fields
    assert Manifest.from_document(manifest.document()) == manifest
    text = manifest.text()
    assert Manifest.from_document(json.loads(text)) == manifest
    lines = manifest.sha256sums(text).split("\n")
    assert lines.pop() == ""
    assert lines.pop(0) == f"{hashlib.sha256(text).hexdigest()}  manifest.json"
    assert len(lines) == len(entries)  # a line break in a name never splits a line
    for line, entry in zip(lines, entries, strict=True):
        escaped = line.startswith("\\")
        digest, path = line.removeprefix("\\").split("  ", 1)
        if escaped:
            path = path.replace("\\\\", "\0").replace("\\n", "\n").replace("\\r", "\r")
            path = path.replace("\0", "\\")
        assert (digest, path) == (entry.sha256, f"config/{entry.path}")


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.pop("files"),
        lambda d: d.update(format=2),
        lambda d: d.update(reason="whim"),
        lambda d: d.update(created="yesterday"),
        lambda d: d["schemas"].update(x="1"),
        lambda d: d["files"].append({"path": "a", "size": -1, "sha256": "x"}),
        lambda d: d.pop("external"),
        lambda d: d.update(external={"revisions": "0001", "files": []}),
        lambda d: d.update(external={"revisions": [1], "files": []}),
        lambda d: d.update(external={"files": []}),
        lambda d: d.update(external=[]),
    ],
)
def test_a_broken_manifest_is_damaged(change: object) -> None:
    document = Manifest("p", "1", MOMENT, "manual", {}, ()).document()
    change(document)  # type: ignore[operator]  # a parametrized function
    with pytest.raises(BackupDamagedError) as raised:
        Manifest.from_document(document)
    assert (raised.value.message_key, raised.value.params) == (
        "backup_damaged",
        {"detail": "manifest.json"},
    )


def test_the_export_of_the_external_database_is_a_second_part() -> None:
    """BAK-02: its files are `external/…` in the archive, after `config/…`, in SHA256SUMS too."""
    part = ExternalPart(
        ("0002",),
        (
            ManifestFile("ledger.jsonl", 10, "e1"),
            ManifestFile("database.json", 2, "e2"),
        ),
        1,
    )
    manifest = Manifest("p", "1", MOMENT, "manual", {}, (ManifestFile("a.txt", 1, "c"),), part)
    assert Manifest.from_document(json.loads(manifest.text())) == manifest
    assert part.tables == ("ledger",)
    assert [name for name, _ in manifest.members()] == [
        "config/a.txt",
        "external/ledger.jsonl",
        "external/database.json",
    ]
    assert manifest.sha256sums(b"").endswith(
        "c  config/a.txt\ne1  external/ledger.jsonl\ne2  external/database.json\n"
    )
    older = manifest.document()
    older["external"].pop("format")  # a backup from before the form had a number
    assert (read := Manifest.from_document(older).external) is not None
    assert read.format == 0
    without = Manifest("p", "1", MOMENT, "manual", {}, ())
    assert without.document()["external"] is None
    assert Manifest.from_document(without.document()).external is None


def test_paths_must_stay_inside_the_folder() -> None:
    assert safe_path("settings/notes.xml")
    assert not any(safe_path(p) for p in ("", "/etc/passwd", "../x", "a/../../x"))


def test_a_newer_schema_or_another_program_is_refused() -> None:
    manifest = Manifest("myprog", "2.0.0", MOMENT, "manual", {"core.sqlite": 3, "other": 9}, ())
    check_restorable(manifest, "myprog", {"core.sqlite": 3})
    with pytest.raises(UnsupportedVersionError) as newer:
        check_restorable(manifest, "myprog", {"core.sqlite": 2})
    assert (newer.value.message_key, newer.value.params) == (
        "backup_too_new",
        {"file": "core.sqlite", "version": 3, "supported": 2},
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
        ("a.txt", "d  config/a.txt\n"),
        ("a\\b", "\\d  config/a\\\\b\n"),
        ("a\nb", "\\d  config/a\\nb\n"),
        ("a\rb", "\\d  config/a\\rb\n"),
    ],
)
def test_special_names_are_escaped_as_sha256sum_does(path: str, line: str) -> None:
    manifest = Manifest("p", "1", MOMENT, "manual", {}, (ManifestFile(path, 0, "d"),))
    assert manifest.sha256sums(b"").endswith(f"  manifest.json\n{line}")


def _daily(count: int) -> list[tuple[str, datetime]]:
    return [(f"b{i}", MOMENT - timedelta(days=i)) for i in range(count)]


def test_the_newest_stay_and_never_fewer_than_two() -> None:
    backups = _daily(100)
    assert kept(backups, 5) == {"b0", "b1", "b2", "b3", "b4"}
    assert kept(backups, 2) == {"b0", "b1"}
    assert kept(backups, 1) == {"b0", "b1"}  # the schema refuses it; the rule holds anyway
    assert kept(_daily(1), 5) == {"b0"}


@given(st.lists(moments, min_size=1, max_size=30, unique=True), st.integers(0, 40))
def test_retention_keeps_the_newest_n(times: list[datetime], keep: int) -> None:
    backups = [(f"b{i}", moment) for i, moment in enumerate(times)]
    stays = kept(backups, keep)
    newest_first = sorted(backups, key=lambda b: (b[1], b[0]), reverse=True)
    assert stays == {name for name, _ in newest_first[: max(keep, 2)]}
    assert len(stays) == min(len(backups), max(keep, 2))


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
