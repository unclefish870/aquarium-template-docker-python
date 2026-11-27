"""The waiting board of a web worker: its threads that wait outside, as the steward sees them."""

import os
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.platform import waiting_board
from app.platform.waiting_board import BoardView, board_path


@pytest.fixture(autouse=True)
def no_board(monkeypatch: pytest.MonkeyPatch) -> None:
    """No board before a test, and none after it: the process's board is the test's alone."""
    monkeypatch.setattr(waiting_board, "_board", None)
    monkeypatch.setattr(waiting_board, "_request_worker", False)


@pytest.fixture
def view(tmp_path: Path) -> Iterator[BoardView]:
    """The board of this process, as a web worker opens it, and the steward's view of it."""
    waiting_board.open_board(tmp_path)
    found = BoardView(board_path(tmp_path, os.getppid()))
    found.look()
    yield found
    found.close()


def test_outside_a_web_worker_a_wait_counts_nowhere() -> None:
    with waiting_board.outside():
        pass
    waiting_board.left()  # never entered: nothing to take back


def test_a_thread_waiting_outside_shows_on_the_board_once_also_through_two_gateways(
    view: BoardView,
) -> None:
    assert view.waiting() == 0
    with waiting_board.outside():
        assert view.waiting() == 1
        with waiting_board.outside():  # a statement inside a connection, for example
            assert view.waiting() == 1
        assert view.waiting() == 1
    assert view.waiting() == 0
    waiting_board.left()  # an error's second leave takes nothing back
    assert view.waiting() == 0


def test_each_waiting_thread_counts(view: BoardView) -> None:
    inside = threading.Barrier(4)
    out = threading.Event()

    def wait() -> None:
        with waiting_board.outside():
            inside.wait()
            out.wait()

    threads = [threading.Thread(target=wait) for _ in range(3)]
    for thread in threads:
        thread.start()
    inside.wait()
    assert view.waiting() == 3
    out.set()
    for thread in threads:
        thread.join()
    assert view.waiting() == 0


def test_a_worker_started_again_sets_its_board_back_and_the_steward_sees_it(
    tmp_path: Path, view: BoardView
) -> None:
    """Granian starts a killed worker again: the new one opens the same board, back at 0."""
    waiting_board.entered()
    assert view.waiting() == 1
    waiting_board.open_board(tmp_path)  # the new worker, under the same Granian
    assert view.waiting() == 0


def test_the_steward_sees_a_board_once_the_worker_made_it(tmp_path: Path) -> None:
    found = BoardView(board_path(tmp_path, os.getppid()))
    found.look()
    assert found.waiting() == 0  # no board yet: nothing waits
    waiting_board.open_board(tmp_path)
    try:
        waiting_board.entered()
        found.look()
        assert found.waiting() == 1
        waiting_board.left()
    finally:
        found.close()


def test_request_worker_flag_marks_web_and_mcp_workers(tmp_path: Path) -> None:
    assert not waiting_board.is_request_worker()
    waiting_board.mark_request_worker()
    assert waiting_board.is_request_worker()
    waiting_board._request_worker = False
    assert not waiting_board.is_request_worker()
    waiting_board.open_board(tmp_path)
    assert waiting_board.is_request_worker()
