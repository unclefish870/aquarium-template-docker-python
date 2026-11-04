"""Shared test setup: Hypothesis profiles (QUA-12) and a program wired against temporary volumes."""

import io
import logging
import os
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from hypothesis import settings
from hypothesis import strategies as st

from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.run import main
from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.kernel.settings import LogSettings, Settings, UiSettings
from app.platform.config import AppConfig, load_app_config
from app.platform.log import context_fields
from app.platform.settings_definition import Definition, load_definition, load_schema
from web_client import WebFactory, web_factory

ROOT = Path(__file__).resolve().parents[1]

# `fast` in the fast gate, `full` in the full gate (scripts/gates sets HYPOTHESIS_PROFILE).
settings.register_profile("fast", max_examples=50, deadline=None)
settings.register_profile("full", max_examples=1000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "fast"))
st.register_type_strategy(Path, st.builds(Path, st.text(min_size=1).map(lambda text: "/" + text)))


def logged(caplog: pytest.LogCaptureFixture, event: Event) -> dict[str, object]:
    """The context fields of the one record of an event (LOG-06)."""
    (record,) = [record for record in caplog.records if record.msg is event]
    return context_fields(record)


def shipped_definition() -> Definition:
    """The shipped settings definition, config/settings/settings.xml."""
    folder = ROOT / "config" / "settings"
    return load_definition(folder / "settings.xml", load_schema(folder / "settings.xsd"))


def shipped_config() -> AppConfig:
    """The shipped configuration: app_config.yaml with the settings definition."""
    return load_app_config(ROOT / "config" / "backend" / "app_config.yaml", shipped_definition())


def settings_with(log: LogSettings, ui: UiSettings) -> Settings:
    """The shipped defaults with other log and UI settings."""
    return replace(shipped_config().defaults, log=log, ui=ui)


@dataclass(frozen=True)
class Run:
    """The outcome of one command line."""

    code: int
    stdout: str
    stderr: str


class Answer(io.StringIO):
    """Standard input that pretends to be a terminal, for confirmations (CLI-07)."""

    def isatty(self) -> bool:
        return True


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    """The program from this repository with empty volumes in a temporary folder."""
    for name in ("data", "secrets", "storage"):
        (tmp_path / name).mkdir()
    return AppPaths(ROOT, tmp_path / "data", tmp_path / "storage", tmp_path / "secrets")


@pytest.fixture
def cli(paths: AppPaths) -> Callable[..., Run]:
    """Runs a command line like the program does, against the temporary volumes."""

    def run(
        *argv: str, environ: Mapping[str, str] | None = None, stdin: str | io.StringIO = ""
    ) -> Run:
        stdout, stderr = io.StringIO(), io.StringIO()
        terminal = Terminal(io.StringIO(stdin) if isinstance(stdin, str) else stdin, stdout, stderr)
        code = main(list(argv), Bootstrap(paths, environ or {}), terminal)
        return Run(code, stdout.getvalue(), stderr.getvalue())

    return run


@pytest.fixture
def events(caplog: pytest.LogCaptureFixture) -> Iterator[pytest.LogCaptureFixture]:
    """Captures the program's log records, also after the program configured logging (LOG-12).

    The program replaces the root handlers when it configures logging, so the capture hangs at the
    `app` logger, which it leaves alone; the records stop there, so that none is captured twice.
    """
    logger = logging.getLogger("app")
    level, propagate = logger.level, logger.propagate
    logger.addHandler(caplog.handler)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    caplog.handler.setLevel(logging.DEBUG)
    try:
        yield caplog
    finally:
        logger.removeHandler(caplog.handler)
        logger.setLevel(level)
        logger.propagate = propagate


@pytest.fixture
def web(paths: AppPaths) -> WebFactory:
    """The Django interface of the wired program and a browser for it (web_client.py)."""
    return web_factory(paths)
