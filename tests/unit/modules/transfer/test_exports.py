"""Lists as CSV files (DAT-06, FMT-08): format by language, formulas defused, fetched once."""

import io
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

# Any (QUA-02): a stand-in for a method.
from typing import Any

import pytest

from app.catalog.table import columns, page, rows_field
from app.kernel.errors import AdapterError, NotFoundError
from app.kernel.requester import TERMINAL, Requester
from app.modules.transfer import ExportList, ExportReport, Page, TidyExports
from app.modules.transfer.adapters.config_exports import ConfigExports
from app.modules.transfer.domain.exports import (
    DECIMAL_COMMA,
    DECIMAL_POINT,
    Dialect,
    cell,
    defused,
    dialect,
)
from app.platform.config_files import ConfigFiles

MOMENT = datetime(2026, 11, 10, 17, 30, 5, tzinfo=UTC)
ANNA = Requester("anna", "operate", frozenset())


@dataclass(frozen=True, slots=True)
class Counts:
    done: int
    failed: int


@dataclass(frozen=True, slots=True)
class Row:
    id: int
    name: str
    share: float
    counts: Counts | None
    tags: tuple[str, ...]
    ended: datetime | None = None


@dataclass(frozen=True, slots=True)
class RowList:
    rows: tuple[Row, ...]
    next: str | None = None


def _rows(*names: str) -> tuple[Row, ...]:
    return tuple(
        Row(n, name, n / 2, Counts(n, 0) if n % 2 else None, ("a", "b"), MOMENT)
        for n, name in enumerate(names, start=1)
    )


def _export(tmp_path: Path, pages: list[RowList], decimal: str = ".") -> ExportList:
    def read(_filters: Mapping[str, object], after: str | None, _by: Requester) -> Page:
        index = 0 if after is None else int(after)
        return page(pages[index])

    store = ConfigExports(ConfigFiles(tmp_path))
    return ExportList(
        "row", columns(RowList), read, store, lambda _account: decimal, "myprog", lambda: MOMENT
    )


def _file(tmp_path: Path, owner: str | None, report: ExportReport) -> bytes:
    assert report.file is not None
    with ConfigExports(ConfigFiles(tmp_path)).take(owner, report.file) as file:
        return file.read()


def test_the_columns_come_from_the_type_of_a_row_with_nested_fields() -> None:
    assert rows_field(RowList) == "rows"
    assert columns(RowList) == (
        "id",
        "name",
        "share",
        "counts.done",
        "counts.failed",
        "tags",
        "ended",
    )


def test_a_result_without_one_tuple_of_rows_is_no_list() -> None:
    @dataclass(frozen=True)
    class Report:
        rows: int

    with pytest.raises(TypeError):
        rows_field(Report)


@pytest.mark.parametrize(
    ("value", "english", "german"),
    [
        (None, "", ""),
        (True, "true", "true"),
        (12, "12", "12"),
        (-3, "-3", "-3"),
        (2.5, "2.5", "2,5"),
        ("=1+1", "'=1+1", "'=1+1"),
        ("@SUM(A1)", "'@SUM(A1)", "'@SUM(A1)"),
        ("+49 30", "'+49 30", "'+49 30"),
        ("-x", "'-x", "'-x"),
        ("\tx", "'\tx", "'\tx"),
        ("plain", "plain", "plain"),
        (["a", "b"], '["a","b"]', '["a","b"]'),
    ],
)
def test_a_cell_follows_the_language_and_never_runs_a_formula(
    value: object, english: str, german: str
) -> None:
    assert cell(value, DECIMAL_POINT) == english
    assert cell(value, DECIMAL_COMMA) == german


def test_a_decimal_comma_writes_semicolons_every_other_mark_commas() -> None:
    """FMT-08: the decimal mark is a text of each language, so an added language has its own."""
    assert dialect(",") is DECIMAL_COMMA
    assert dialect(".") is DECIMAL_POINT
    assert dialect("\u066b") == Dialect(delimiter=",", decimal="\u066b")
    assert defused("=cmd|' /C calc'!A0") == "'=cmd|' /C calc'!A0"


def test_every_page_goes_into_one_file_with_a_header_and_a_byte_order_mark(
    tmp_path: Path,
) -> None:
    export = _export(tmp_path, [RowList(_rows("a", "b"), next="1"), RowList(_rows("=c"))])
    report = export(requester=ANNA)
    assert report == ExportReport("row", 3, "myprog-row-2026-11-10T17-30-05Z.csv", report.size)
    content = _file(tmp_path, "anna", report)
    assert report.size == len(content)
    assert content.startswith(b"\xef\xbb\xbf")
    lines = content.decode("utf-8-sig").splitlines()
    assert lines[0] == "id,name,share,counts.done,counts.failed,tags,ended"
    assert lines[1] == '1,a,0.5,1,0,"[""a"",""b""]",2026-11-10T17:30:05+00:00'
    assert lines[2] == '2,b,1.0,,,"[""a"",""b""]",2026-11-10T17:30:05+00:00'
    assert lines[3].startswith("1,'=c,")
    assert len(lines) == 4


def test_with_a_decimal_comma_the_cells_are_separated_by_semicolons(tmp_path: Path) -> None:
    report = _export(tmp_path, [RowList(_rows("a"))], ",")(requester=TERMINAL)
    lines = _file(tmp_path, None, report).decode("utf-8-sig").splitlines()
    assert lines[0] == "id;name;share;counts.done;counts.failed;tags;ended"
    assert lines[1].startswith("1;a;0,5;1;0;")


def test_an_empty_list_still_has_its_header(tmp_path: Path) -> None:
    report = _export(tmp_path, [RowList(())])(requester=ANNA)
    assert report.rows == 0
    assert _file(tmp_path, "anna", report).decode("utf-8-sig") == (
        "id,name,share,counts.done,counts.failed,tags,ended\n"
    )


def test_a_dry_run_counts_the_rows_and_writes_nothing(tmp_path: Path) -> None:
    export = _export(tmp_path, [RowList(_rows("a"), next="1"), RowList(_rows("b", "c"))])
    assert export(requester=ANNA, dry_run=True) == ExportReport("row", 3, None, 0)
    assert not any(tmp_path.rglob("*.csv"))


def test_two_exports_in_the_same_second_get_two_files(tmp_path: Path) -> None:
    export = _export(tmp_path, [RowList(_rows("a"))])
    first, second = export(requester=ANNA), export(requester=ANNA)
    assert first.file != second.file
    assert second.file == "myprog-row-2026-11-10T17-30-05Z-2.csv"


def test_the_filters_reach_the_list_and_empty_ones_stay_out(tmp_path: Path) -> None:
    seen: list[Mapping[str, object]] = []

    def read(filters: Mapping[str, object], _after: str | None, _by: Requester) -> Page:
        seen.append(filters)
        return page(RowList(()))

    store = ConfigExports(ConfigFiles(tmp_path))
    export = ExportList("row", columns(RowList), read, store, lambda _: ".", "p", lambda: MOMENT)
    export(requester=ANNA, status="failed", schedule=None, reverse=False)
    assert seen == [{"status": "failed", "reverse": False}]


def test_only_the_account_that_exported_finds_the_file(tmp_path: Path) -> None:
    report = _export(tmp_path, [RowList(_rows("a"))])(requester=ANNA)
    assert report.file is not None
    store = ConfigExports(ConfigFiles(tmp_path))
    with pytest.raises(NotFoundError):
        store.download("ben", report.file)
    for name in ("../x.csv", ".hidden.csv", "x.txt", "a/b.csv"):
        with pytest.raises(NotFoundError):
            store.download("anna", name)
    assert store.download("anna", report.file).name == report.file


def test_a_file_sent_whole_is_removed_and_a_broken_one_waits(tmp_path: Path) -> None:
    report = _export(tmp_path, [RowList(_rows("a"))])(requester=ANNA)
    assert report.file is not None
    store = ConfigExports(ConfigFiles(tmp_path))
    download = store.download("anna", report.file)
    with download.read(0, None) as file:
        assert file.read().startswith(b"\xef\xbb\xbf")
    assert store.download("anna", report.file).name == report.file  # not sent yet: still there
    assert download.sent is not None
    download.sent()
    with pytest.raises(NotFoundError):
        store.download("anna", report.file)


def test_the_terminal_takes_its_file_once(tmp_path: Path) -> None:
    export = _export(tmp_path, [RowList(_rows("a"))])
    report = export(requester=TERMINAL)
    target = io.BytesIO()
    export.hand_over(report, target)
    assert target.getvalue().startswith(b"\xef\xbb\xbfid,")
    with pytest.raises(NotFoundError):
        export.hand_over(report, io.BytesIO())


def test_a_file_nobody_fetched_goes_after_five_minutes(tmp_path: Path) -> None:
    export = _export(tmp_path, [RowList(_rows("a"))])
    old, new = export(requester=ANNA), export(requester=TERMINAL)
    assert old.file is not None
    store = ConfigExports(ConfigFiles(tmp_path))
    path = next(p for p in tmp_path.rglob(old.file) if p.parent.name != "terminal")
    then = (datetime.now(UTC) - timedelta(minutes=6)).timestamp()
    os.utime(path, (then, then))
    assert TidyExports(store, lambda: datetime.now(UTC))() == 1
    assert not path.exists()
    assert not path.parent.exists()  # the user's empty folder goes too
    assert _file(tmp_path, None, new)  # the newer one stays


def test_a_new_download_lets_the_file_wait_again(tmp_path: Path) -> None:
    report = _export(tmp_path, [RowList(_rows("a"))])(requester=ANNA)
    assert report.file is not None
    store = ConfigExports(ConfigFiles(tmp_path))
    path = next(tmp_path.rglob(report.file))
    then = (datetime.now(UTC) - timedelta(minutes=6)).timestamp()
    os.utime(path, (then, then))
    store.download("anna", report.file)  # the browser tries again
    assert TidyExports(store, lambda: datetime.now(UTC))() == 0
    assert path.exists()


def test_a_download_keeps_the_files_version_so_that_a_broken_one_continues(tmp_path: Path) -> None:
    report = _export(tmp_path, [RowList(_rows("a"))])(requester=ANNA)
    assert report.file is not None
    store = ConfigExports(ConfigFiles(tmp_path))
    path = next(tmp_path.rglob(report.file))
    then = (datetime.now(UTC) - timedelta(minutes=1)).timestamp()
    os.utime(path, (then, then))
    first = store.download("anna", report.file).modified
    assert store.download("anna", report.file).modified == first  # same `ETag`: `If-Range` fits


def test_an_export_keeps_the_reserve_of_config_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A fixed free space: tests in parallel free and fill the same disk.
    free = 1 << 40
    monkeypatch.setattr(ConfigFiles, "free", lambda _: free)
    files = ConfigFiles(tmp_path, reserve=free - 512 * 1024)
    export = ExportList(
        "row",
        columns(RowList),
        lambda _filters, _after, _by: page(RowList(_rows("a"))),
        ConfigExports(files),
        lambda _account: ".",
        "myprog",
        lambda: MOMENT,
    )
    with pytest.raises(AdapterError) as raised:
        export(requester=ANNA)
    assert raised.value.message_key == "config_volume_full"
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []  # nothing half written stays


def test_a_file_fetched_during_the_clean_up_is_no_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A web worker removes a file once it was sent whole, also while the worker process cleans."""
    store = ConfigExports(ConfigFiles(tmp_path))
    with store.writing("anna", "a.csv") as file:
        file.write(b"x")
    folder = next(entry for entry in tmp_path.iterdir() if entry.is_dir())
    os.utime(folder / "a.csv", (0, 0))
    with store.writing("anna", "fetched.csv") as file:
        file.write(b"x")
    looked = ConfigFiles.status

    def fetched_meanwhile(self: ConfigFiles, relative: PurePosixPath) -> os.stat_result | None:
        (folder / "fetched.csv").unlink(missing_ok=True)
        return looked(self, relative)

    monkeypatch.setattr(ConfigFiles, "status", fetched_meanwhile)
    assert store.older_than(MOMENT) == 1
    assert not folder.exists()


def test_a_file_begun_during_the_clean_up_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The clean-up removes a folder only while it is empty."""
    store = ConfigExports(ConfigFiles(tmp_path))
    with store.writing("anna", "old.csv") as file:
        file.write(b"x")
    folder = next(entry for entry in tmp_path.iterdir() if entry.is_dir())
    os.utime(folder / "old.csv", (0, 0))

    def begun_before(removes: Callable[[ConfigFiles, PurePosixPath], None]) -> Any:
        def after(self: ConfigFiles, relative: PurePosixPath) -> None:
            (folder / "new.csv").write_bytes(b"new")
            removes(self, relative)

        return after

    for removes in ("remove_tree", "remove_empty"):  # whichever way the folder goes
        monkeypatch.setattr(ConfigFiles, removes, begun_before(getattr(ConfigFiles, removes)))
    assert store.older_than(MOMENT) == 1
    assert (folder / "new.csv").read_bytes() == b"new"
