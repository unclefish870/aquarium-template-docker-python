"""The connections for changes: a thread's own beside Django's, closed with it (DAT-11)."""

from pathlib import Path

# Any (QUA-02): Django's connections.
from typing import Any

import pytest

from app.kernel import threads
from app.platform import change_connections
from app.platform.routers import CORE, PROGRAM
from databases import core_database


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite")


def _in_use() -> dict[str, Any]:
    from django.db import connections  # noqa: PLC0415 - Django is set up by the fixture

    return {alias: connections[alias] for alias in (CORE, PROGRAM)}


def _settings_version() -> int:
    from app.platform.models import Version  # noqa: PLC0415 - the model needs Django set up

    return Version.objects.get(name="settings").value


def _raise_settings_version() -> None:
    from django.db.models import F  # noqa: PLC0415 - Django is set up

    from app.platform.models import Version  # noqa: PLC0415 - the model needs Django set up

    Version.objects.filter(name="settings").update(value=F("value") + 1)


def test_the_block_runs_on_other_connections_and_gives_djangos_back() -> None:
    django = _in_use()
    with change_connections.active():
        own = _in_use()
    assert all(own[alias] is not django[alias] for alias in own)
    assert _in_use() == django


def test_the_connections_stay_open_for_the_next_change_of_the_thread() -> None:
    with change_connections.active():
        first = _in_use()
        _settings_version()
    with change_connections.active():
        assert _in_use() == first
        assert first[CORE].connection is not None


def test_a_change_on_them_is_in_the_same_file() -> None:
    before = _settings_version()
    with change_connections.active():
        _raise_settings_version()
    assert _settings_version() == before + 1


def test_close_closes_them_and_the_next_block_opens_new_ones() -> None:
    with change_connections.active():
        first = _in_use()
        _settings_version()
    change_connections.close()
    assert first[CORE].connection is None
    with change_connections.active():
        assert _in_use()[CORE] is not first[CORE]


def test_a_thread_has_its_own_and_closes_them_when_it_ends() -> None:
    seen: list[Any] = []

    def work() -> None:
        with change_connections.active():
            seen.append(_in_use()[CORE])
            _settings_version()

    with change_connections.active():
        mine = _in_use()[CORE]
    thread = threads.ProgramThread(target=work)
    thread.start()
    thread.join()
    assert seen[0] is not mine
    assert seen[0].connection is None


def test_a_new_program_moves_them_to_its_file(tmp_path: Path) -> None:
    with change_connections.active():
        _raise_settings_version()
    core_database(tmp_path / "other" / "core.sqlite")
    fresh = _settings_version()
    with change_connections.active():
        _raise_settings_version()
    assert _settings_version() == fresh + 1
