"""Settings that apply at once in every process: read again when their version moved (ARC-01)."""

import copy
from dataclasses import dataclass, replace

from app.kernel.settings import ModuleSettings, Settings
from app.platform.database import DatabaseError
from app.platform.live_settings import LiveSettings, SettingsOf
from conftest import shipped_config

START = shipped_config().defaults


class Stored:
    """The stored settings as another process changes them."""

    def __init__(self) -> None:
        self.number = 0
        self.language = "en"
        self.reads = 0
        self.failing = False

    def version(self) -> int:
        if self.failing:
            raise DatabaseError("database_failed", file="core.sqlite", detail="locked")
        return self.number

    def settings(self) -> Settings:
        self.reads += 1
        return replace(START, ui=replace(START.ui, language=self.language))  # type: ignore[arg-type]  # a language of the program as a plain `str`

    def change(self, language: str) -> None:
        self.language = language
        self.number += 1


def test_a_change_in_another_process_applies_at_the_next_look() -> None:
    stored = Stored()
    live = LiveSettings(stored.version, stored.settings, START, 0)
    assert live.current().ui.language == "en"
    assert stored.reads == 0  # unchanged: nothing read again
    stored.change("de")  # as `set` in another worker
    assert live.current().ui.language == "de"
    assert live.current().ui.language == "de"
    assert stored.reads == 1


def test_settings_that_cannot_be_read_keep_the_last_ones() -> None:
    stored = Stored()
    live = LiveSettings(stored.version, stored.settings, START, 0)
    stored.change("de")
    assert live.current().ui.language == "de"
    stored.failing = True
    assert live.current().ui.language == "de"


def test_a_start_before_the_settings_existed_reads_them_once_they_do() -> None:
    stored = Stored()
    stored.change("de")
    live = LiveSettings(stored.version, stored.settings, START, -1)  # read before the migration
    assert live.current().ui.language == "de"


def test_settings_read_inside_a_transaction_apply_to_it_alone() -> None:
    """A change that rolls back after it read its own settings must leave the process's as they
    were: the transaction reads them for itself, and the next look outside reads them anew."""
    stored = Stored()
    inside = [False]
    live = LiveSettings(stored.version, stored.settings, START, 0, pending=lambda: inside[0])
    inside[0] = True
    stored.change("de")  # the transaction's own change, not committed yet
    assert live.current().ui.language == "de"
    stored.language, stored.number = "en", 0  # it rolled back
    inside[0] = False
    assert live.current().ui.language == "en"
    assert stored.reads == 1  # the version stayed: what the process kept was never replaced


def test_inside_a_transaction_the_kept_settings_serve_while_their_version_holds() -> None:
    stored = Stored()
    live = LiveSettings(stored.version, stored.settings, START, 0, pending=lambda: True)
    assert live.current().ui.language == "en"
    assert stored.reads == 0


@dataclass(frozen=True, slots=True)
class DemoSettings:
    """A module's settings."""

    share: float


def test_a_module_reads_its_settings_now_and_a_worker_process_those_it_was_handed() -> None:
    values = {"share": 0.5}

    def settings() -> Settings:
        return replace(START, modules=ModuleSettings({"demo": DemoSettings(values["share"])}))

    number = [0]
    live = LiveSettings(lambda: number[0], settings, settings(), 0)
    demo = SettingsOf(live, DemoSettings)
    assert demo() == DemoSettings(0.5)
    # A copy goes through __getstate__ and __setstate__, as a task pickled for a worker process.
    handed = copy.deepcopy(demo)
    values["share"], number[0] = 0.75, 1
    assert demo() == DemoSettings(0.75)  # read again: the version moved
    assert handed() == DemoSettings(0.5)
