"""scripts/python_audit.py: pip-audit with the accepted advisories of Python packages (SEC-13)."""

import datetime
import tomllib
from pathlib import Path

# Any (QUA-02): pip-audit's JSON report and its exception list.
from typing import Any

import python_audit

TODAY = datetime.date(2026, 11, 16)
GUARD = "tests/test_guard.py"


def _report(*vulns: tuple[str, str, list[str], list[str]]) -> dict[str, Any]:
    """pip-audit's JSON: one dependency per advisory (ID, package, aliases, fixed versions)."""
    return {
        "dependencies": [
            {
                "name": package,
                "version": "1.0",
                "vulns": [{"id": key, "aliases": aliases, "fix_versions": fixed}],
            }
            for key, package, aliases, fixed in vulns
        ]
        + [{"name": "clean", "version": "2.0", "vulns": []}]
    }


def _entry(**changes: Any) -> dict[str, Any]:
    entry = {
        "id": "CVE-1",
        "package": "cache",
        "reason": "never unpickled",
        "guard": GUARD,
        "review": datetime.date(2027, 1, 1),
    }
    return entry | changes


def _problems(report: dict[str, Any], exceptions: list[dict[str, Any]], root: Path) -> list[str]:
    (root / "tests").mkdir(exist_ok=True)
    (root / GUARD).write_text("", encoding="utf-8")
    return python_audit.audit_problems(report, exceptions, TODAY, root)


def test_an_advisory_without_an_exception_fails(tmp_path: Path) -> None:
    report = _report(("PYSEC-1", "cache", ["CVE-1"], []))
    assert _problems(report, [], tmp_path) == ["PYSEC-1 (cache) has no exception"]


def test_one_exception_covers_an_advisory_under_each_of_its_ids(tmp_path: Path) -> None:
    """pip-audit may report the same advisory as PYSEC and as GHSA; the CVE names both."""
    report = _report(
        ("PYSEC-1", "cache", ["CVE-1", "GHSA-1"], []), ("GHSA-1", "cache", ["CVE-1"], [])
    )
    assert _problems(report, [_entry()], tmp_path) == []


def test_an_exception_after_its_review_date_fails(tmp_path: Path) -> None:
    report = _report(("PYSEC-1", "cache", ["CVE-1"], []))
    entry = _entry(review=datetime.date(2026, 11, 15))
    assert _problems(report, [entry], tmp_path) == [
        "PYSEC-1 (cache): its review date 2026-11-15 has passed"
    ]


def test_an_exception_without_its_test_fails(tmp_path: Path) -> None:
    report = _report(("PYSEC-1", "cache", ["CVE-1"], []))
    entry = _entry(guard="tests/test_missing.py")
    assert _problems(report, [entry], tmp_path) == [
        "PYSEC-1 (cache): its test tests/test_missing.py is missing"
    ]


def test_an_exception_for_another_package_fails(tmp_path: Path) -> None:
    report = _report(("PYSEC-1", "other", ["CVE-1"], []))
    assert _problems(report, [_entry()], tmp_path) == [
        "PYSEC-1: its exception names cache, not other"
    ]


def test_an_advisory_with_a_fixed_version_is_never_accepted(tmp_path: Path) -> None:
    report = _report(("PYSEC-1", "cache", ["CVE-1"], ["1.1"]))
    assert _problems(report, [_entry()], tmp_path) == [
        "PYSEC-1 (cache) is fixed in 1.1; update instead"
    ]


def test_an_exception_pip_audit_no_longer_reports_fails_so_that_the_list_stays_true(
    tmp_path: Path,
) -> None:
    assert _problems(_report(), [_entry()], tmp_path) == [
        "CVE-1: no longer reported; remove its exception"
    ]


def test_every_python_exception_names_its_reason_test_and_review_date() -> None:
    text = python_audit.EXCEPTIONS.read_text(encoding="utf-8")
    listed = tomllib.loads(text)["python_exception"]
    for entry in listed:
        assert set(entry) == {"id", "package", "reason", "guard", "review"}, entry
        assert isinstance(entry["review"], datetime.date), entry
        assert entry["reason"].strip(), entry
        assert entry["guard"].startswith("tests/"), entry


def test_self_provided_packages_are_read_from_lock_and_stripped_from_export(tmp_path: Path) -> None:
    lock = tmp_path / "uv.lock"
    lock.write_text(
        '[[package]]\nname = "a"\nversion = "1.0"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        '[[package]]\nname = "b"\nversion = "2.0"\n'
        'source = { path = "toolchain/wheels/b.whl" }\n',
        encoding="utf-8",
    )
    assert python_audit.self_provided_packages(lock) == [("b", "2.0")]
    exported = (
        "a==1.0 \\\n"
        "    --hash=sha256:111\n"
        "./toolchain/wheels/b-2.0-py3-none-any.whl \\\n"
        "    --hash=sha256:222\n"
        "c @ file:///app/toolchain/wheels/c.whl\n"
    )
    assert python_audit.strip_local_requirements(exported) == "a==1.0 \\\n    --hash=sha256:111\n"
