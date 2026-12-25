"""The kept results among the documents (DAT-18): never the reason of an error."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.errors import AdapterError
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Changeset
from app.platform.document_writer import DocumentFiles
from app.platform.results import FILE, KeptResults
from kept_results import results_in


def test_a_value_comes_back_and_the_last_one_counts(tmp_path: Path) -> None:
    results = results_in(tmp_path)
    assert results.get("a") is None
    results.set("a", {"sound": True, "files": [1, 2]})
    results.set("b", None)
    assert results_in(tmp_path).get("a") == {"sound": True, "files": [1, 2]}  # another process
    results.set("a", 3)
    assert (results.get("a"), results.get("b"), results.get("c")) == (3, None, None)


def test_a_result_under_the_number_of_another_key_is_no_hit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.platform.results._number", lambda _key: 7)
    results = results_in(tmp_path)
    results.set("a", 1)
    assert (results.get("a"), results.get("b")) == (1, None)


def test_a_damaged_file_is_no_error_and_goes_with_the_next_write(tmp_path: Path) -> None:
    results = results_in(tmp_path)
    results.set("a", 1)
    (tmp_path / FILE).write_bytes(b"\x80 not json")
    assert results.get("a") is None
    assert results.prune() == 0
    results.set("b", 2)
    assert (results.get("a"), results.get("b")) == (None, 2)


def test_a_file_another_process_wrote_anew_is_not_discarded(tmp_path: Path) -> None:
    results = results_in(tmp_path)
    results.set("a", 1)
    own = DocumentFiles(tmp_path / "documents", ConfigFiles(tmp_path), tmp_path / "locks")
    own.discard_damaged("results")
    assert results.get("a") == 1


@pytest.mark.parametrize("error", [AdapterError("config_volume_full"), OSError("read-only")])
def test_a_result_that_cannot_be_written_is_left_out(tmp_path: Path, error: Exception) -> None:
    def refuses(_group: str, _changes: Changeset) -> None:
        raise error

    results = results_in(tmp_path, write=refuses)
    results.set("a", 1)
    assert results.get("a") is None
    for number in range(6):
        results_in(tmp_path).set(f"entry-{number}", "x" * 300_000)
    assert results.prune() == 0  # the rest of the clean-up goes on


def test_the_clean_up_keeps_the_limit_and_removes_the_oldest_first(tmp_path: Path) -> None:
    moments = iter(datetime(2026, 12, 25, tzinfo=UTC) - timedelta(days=n) for n in range(6))
    results: KeptResults = results_in(tmp_path, now=lambda: next(moments))
    for number in range(6):  # the last one written has the oldest time
        results.set(f"entry-{number}", "x" * 300_000)
    assert results.prune() == 3
    assert [results.get(f"entry-{n}") is not None for n in range(6)] == [True] * 3 + [False] * 3
    assert (tmp_path / FILE).stat().st_size <= 1024 * 1024
    assert results.prune() == 0
