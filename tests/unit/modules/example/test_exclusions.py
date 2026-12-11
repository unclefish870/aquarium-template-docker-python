"""The exclusions of `run checksum`: rules, use cases and output (example module, DAT-03)."""

from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pytest

from app.entrypoints.cli import render_project as render
from app.kernel.changes import Change
from app.kernel.errors import InvocationError
from app.kernel.requester import TERMINAL, Requester
from app.modules.example import (
    CreateExclusion,
    DeleteExclusion,
    Exclusion,
    ExclusionExistsError,
    ExclusionList,
    ExclusionNotFoundError,
    ExclusionReport,
    ForgetAccountExclusions,
    ListExclusions,
)
from app.modules.example.domain.exclusion import check_name, check_pattern, excluded
from app.platform.i18n import Translator, load_texts
from fakes.exclusions import InMemoryExclusionStore

ROOT = Path(__file__).resolve().parents[4]
T = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
NOW = datetime(2026, 11, 8, 9, 30, 15, 123456, tzinfo=UTC)
ANNA = Requester("anna", "operate", frozenset())


@pytest.mark.parametrize(
    ("path", "pattern", "expected"),
    [
        ("a.raw", "*.raw", True),
        ("2026/raw/a.raw", "*.raw", True),  # a name pattern matches in every folder
        ("a.RAW", "*.raw", False),  # case counts
        ("a.raw.sha256", "*.raw", False),
        ("cache/a.jpg", "cache/**", True),
        ("cache/deep/a.jpg", "cache/**", True),
        ("photos/cache/a.jpg", "cache/**", False),  # a path pattern starts at the folder
        ("photos/cache/a.jpg", "**/cache/**", True),
        ("x/.thumbnails/a.jpg", "**/.thumbnails/**", True),
        ("a.jpg", "*.raw", False),
    ],
)
def test_a_pattern_matches_a_name_or_the_path_below_the_folder(
    path: str, pattern: str, expected: bool
) -> None:
    assert excluded(PurePosixPath(path), [pattern]) is expected


def test_no_pattern_leaves_nothing_out() -> None:
    assert not excluded(PurePosixPath("a.raw"), [])


@pytest.mark.parametrize("name", ["", "Raw", "-raw", "raw files", "a" * 65, "ra/w"])
def test_a_name_is_lower_case_letters_digits_and_dashes(name: str) -> None:
    with pytest.raises(InvocationError):
        check_name(name)


@pytest.mark.parametrize("pattern", ["", "  ", "/data/*.raw", "a\tb", "a\nb", "x" * 257])
def test_a_pattern_is_relative_printable_and_short(pattern: str) -> None:
    with pytest.raises(InvocationError):
        check_pattern(pattern)


def test_valid_names_and_patterns_pass() -> None:
    check_name("raw_2026-a")
    check_name("a" * 64)
    check_pattern("**/.thumbnails/**")
    check_pattern("Fotos mit Ä *.jpg")
    check_pattern("x" * 256)


def test_a_new_exclusion_keeps_who_made_it_and_when_to_the_second() -> None:
    store = InMemoryExclusionStore()
    report = CreateExclusion(store, lambda: NOW)("raw", "*.raw", requester=ANNA)
    made = Exclusion("raw", "*.raw", "anna", NOW.replace(microsecond=0))
    assert report == ExclusionReport(made, changed=True)
    assert store.get("raw") == made
    terminal = CreateExclusion(store, lambda: NOW)("cache", "cache/**", requester=TERMINAL)
    assert terminal.exclusion.owner is None


def test_a_new_exclusion_checks_its_name_and_pattern_first() -> None:
    store = InMemoryExclusionStore()
    create = CreateExclusion(store, lambda: NOW)
    with pytest.raises(InvocationError):
        create("Raw", "*.raw", requester=ANNA)
    with pytest.raises(InvocationError):
        create("raw", "/data/*.raw", requester=ANNA)
    assert store.page(None) == ()


def test_a_taken_name_is_refused_also_in_a_dry_run() -> None:
    store = InMemoryExclusionStore()
    create = CreateExclusion(store, lambda: NOW)
    create("raw", "*.raw", requester=ANNA)
    for dry_run in (True, False):
        with pytest.raises(ExclusionExistsError):
            create("raw", "*.cr3", requester=ANNA, dry_run=dry_run)


def test_a_dry_run_of_new_stores_nothing() -> None:
    store = InMemoryExclusionStore()
    report = CreateExclusion(store, lambda: NOW)("raw", "*.raw", requester=ANNA, dry_run=True)
    assert (report.changed, report.exclusion.pattern) == (False, "*.raw")
    assert store.page(None) == ()


def test_del_removes_the_exclusion_and_a_dry_run_keeps_it() -> None:
    store = InMemoryExclusionStore()
    CreateExclusion(store, lambda: NOW)("raw", "*.raw", requester=ANNA)
    delete = DeleteExclusion(store)
    preview = delete("raw", dry_run=True)
    assert (preview.changed, preview.removed) == (False, True)
    assert store.get("raw") is not None
    done = delete("raw")
    assert (done.changed, done.removed, done.exclusion.name) == (True, True, "raw")
    assert store.get("raw") is None
    with pytest.raises(ExclusionNotFoundError):
        delete("raw", dry_run=True)


def test_dir_lists_by_name_in_pages() -> None:
    store = InMemoryExclusionStore()
    create = CreateExclusion(store, lambda: NOW)
    for name in ("c", "a", "b"):
        create(name, f"*.{name}", requester=ANNA)
    listing = ListExclusions(store)
    first = listing(limit=2)
    assert [e.name for e in first.exclusions] == ["a", "b"]
    assert first.next is not None
    rest = listing(limit=2, after=first.next)
    assert ([e.name for e in rest.exclusions], rest.next) == (["c"], None)
    assert [e.name for e in listing().exclusions] == ["a", "b", "c"]
    assert (listing(limit=0).exclusions, listing(limit=0).next) == ((), None)  # an empty page
    with pytest.raises(InvocationError):
        listing(after="not a cursor")


def test_the_audit_log_gets_the_pattern_before_and_after() -> None:
    """LOG-14: `new` and `del exclusion` name the pattern they added or removed."""
    made = Exclusion("raw", "*.raw", "anna", NOW)
    assert ExclusionReport(made, changed=True).audit_changes() == (
        Change("exclusion raw pattern", None, "*.raw"),
    )
    assert ExclusionReport(made, changed=True, removed=True).audit_changes() == (
        Change("exclusion raw pattern", "*.raw", None),
    )
    assert ExclusionReport(made).audit_changes() == ()
    assert ExclusionReport(made, removed=True).audit_changes() == ()


def test_the_exclusions_are_listed_with_pattern_owner_and_time() -> None:
    listing = ExclusionList(
        (
            Exclusion("raw", "*.raw", "anna", NOW),
            Exclusion("thumbnails", "**/.thumbnails/**", None, NOW),
        )
    )
    assert render.render_exclusion_list(listing, T) == [
        "raw         *.raw  made by anna at 2026-11-08 09:30",
        "thumbnails  **/.thumbnails/**  made by the terminal at 2026-11-08 09:30",
    ]
    assert render.render_exclusion_list(ExclusionList(()), T) == ["There are no exclusions."]


@pytest.mark.parametrize(
    ("report", "first"),
    [
        (ExclusionReport(Exclusion("raw", "*.raw", "anna", NOW), changed=True), "was made"),
        (ExclusionReport(Exclusion("raw", "*.raw", "anna", NOW)), "would be made"),
        (
            ExclusionReport(Exclusion("raw", "*.raw", "anna", NOW), changed=True, removed=True),
            "was deleted",
        ),
        (ExclusionReport(Exclusion("raw", "*.raw", "anna", NOW), removed=True), "would be deleted"),
    ],
)
def test_new_and_del_say_what_was_done_or_would_be(report: ExclusionReport, first: str) -> None:
    lines = render.render_exclusion(report, T)
    assert lines == [
        f"The exclusion raw {first}.",
        "  raw  *.raw  made by anna at 2026-11-08 09:30",
    ]


def test_forgetting_a_deleted_account_clears_its_exclusions_owner() -> None:
    store = InMemoryExclusionStore()
    CreateExclusion(store, lambda: NOW)("raw", "*.raw", requester=ANNA)
    cleanup = ForgetAccountExclusions(store)
    assert cleanup.name == "example.exclusions"
    assert cleanup.forget_account("anna") == 1
    found = store.get("raw")
    assert found is not None
    assert found.owner is None
