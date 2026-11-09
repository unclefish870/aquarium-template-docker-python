"""Paths, errors and exit codes of the kernel (ARC-09, ARC-11, ARC-12, SEC-03)."""

from pathlib import Path

import pytest

from app.kernel import errors
from app.kernel.errors import AppError, ToolExecutionError
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.settings import ExternalPath


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    for name in ("config", "data", "photos", "inbox", "outside"):
        (tmp_path / name).mkdir()
    external = {
        "photos": ExternalPath(tmp_path / "photos", read_only=True, purpose="photos"),
        "inbox": ExternalPath(tmp_path / "inbox", read_only=False, purpose="inbox"),
    }
    return AppPaths(
        Path("/app"),
        tmp_path / "config",
        tmp_path / "data",
        Path("/run/secrets"),
        external,
    )


def test_container_paths_are_fixed() -> None:
    paths = AppPaths.container()
    assert (paths.program, paths.config, paths.data, paths.secrets) == (
        Path("/app"),
        Path("/config"),
        Path("/data"),
        Path("/run/secrets"),
    )
    assert paths.backups == Path("/data/backups")
    assert paths.data_record == Path("/config/data.id")
    assert paths.shipped_config == Path("/app/config")
    assert paths.settings_definition == Path("/app/config/settings/settings.xml")
    assert paths.settings_schema == Path("/app/config/settings/settings.xsd")
    assert paths.logs == Path("/config/logs")
    assert dict(paths.external) == {}


def test_with_external_keeps_the_fixed_paths(paths: AppPaths) -> None:
    other = AppPaths.container().with_external(paths.external)
    assert other.config == Path("/config")
    assert other.external == paths.external


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (errors.AppError, ExitCode.UNEXPECTED),
        (errors.DomainError, ExitCode.INPUT),
        (errors.UnsupportedVersionError, ExitCode.VERSION),
        (errors.BlockedError, ExitCode.BLOCKED),
        (errors.PathNotAllowedError, ExitCode.INPUT),
        (errors.ConfigError, ExitCode.CONFIGURATION),
        (errors.SettingsError, ExitCode.CONFIGURATION),
        (errors.AdapterError, ExitCode.TOOL),
        (errors.ToolNotFoundError, ExitCode.TOOL),
    ],
)
def test_every_error_class_has_its_exit_code(error: type[AppError], code: ExitCode) -> None:
    assert error("x").exit_code is code


@pytest.mark.parametrize(
    ("error", "by_input"),
    [
        (errors.DomainError, True),
        (errors.SettingsError, True),
        (errors.ConfigError, False),
        (errors.AdapterError, False),
    ],
)
def test_errors_caused_by_input_are_marked(error: type[AppError], by_input: bool) -> None:
    assert error("x").caused_by_input is by_input


def test_an_error_keeps_message_key_and_params() -> None:
    error = AppError("file_missing", path="/data/x", key="also allowed")
    assert (error.message_key, error.params) == (
        "file_missing",
        {"path": "/data/x", "key": "also allowed"},
    )
    assert error.args == ("file_missing", {"path": "/data/x", "key": "also allowed"})


def test_a_tool_error_keeps_return_code_and_stderr() -> None:
    error = ToolExecutionError("tool_failed", returncode=2, stderr="boom", tool="exiftool")
    assert (error.message_key, error.returncode, error.stderr) == ("tool_failed", 2, "boom")
    assert error.params == {"returncode": 2, "tool": "exiftool"}
    assert error.exit_code is ExitCode.TOOL


def test_exit_codes_are_fixed() -> None:
    assert {code.name: code.value for code in ExitCode} == {
        "SUCCESS": 0,
        "UNEXPECTED": 1,
        "USAGE": 2,
        "CONFIGURATION": 3,
        "TOOL": 4,
        "INPUT": 5,
        "VERSION": 6,
        "BLOCKED": 7,
        "ABORTED": 130,
    }


def test_without_django_a_thread_and_its_rounds_do_nothing_more(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DAT-11: the hooks the platform installs; before that they do nothing, and raise nothing."""
    from app.kernel import threads  # noqa: PLC0415 - only this test

    monkeypatch.setattr(threads, "HOOKS", threads._Hooks())
    threads.unit()
    ran: list[str] = []
    thread = threads.ProgramThread(target=lambda: ran.append("work"))
    thread.start()
    thread.join()
    calls: list[str] = []
    threads.install(lambda: calls.append("unit"), lambda: calls.append("ending"))
    threads.unit()
    thread = threads.ProgramThread(target=lambda: ran.append("again"))
    thread.start()
    thread.join()
    assert (ran, calls) == (["work", "again"], ["unit", "ending"])
