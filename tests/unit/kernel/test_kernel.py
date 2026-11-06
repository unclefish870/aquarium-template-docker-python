"""Paths, errors and exit codes of the kernel (ARC-09, ARC-11, ARC-12, SEC-03)."""

from pathlib import Path

import pytest

from app.kernel import errors
from app.kernel.errors import AppError, PathNotAllowedError, ToolExecutionError
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.settings import ExternalPath


@pytest.fixture
def paths(tmp_path: Path) -> AppPaths:
    for name in ("data", "storage", "photos", "inbox", "outside"):
        (tmp_path / name).mkdir()
    external = {
        "photos": ExternalPath(tmp_path / "photos", read_only=True, purpose="photos"),
        "inbox": ExternalPath(tmp_path / "inbox", read_only=False, purpose="inbox"),
    }
    return AppPaths(
        Path("/app"),
        tmp_path / "data",
        tmp_path / "storage",
        Path("/run/secrets"),
        external,
    )


def test_container_paths_are_fixed() -> None:
    paths = AppPaths.container()
    assert (paths.program, paths.data, paths.storage, paths.secrets) == (
        Path("/app"),
        Path("/data"),
        Path("/storage"),
        Path("/run/secrets"),
    )
    assert paths.backups == Path("/storage/backups")
    assert paths.storage_record == Path("/data/storage.id")
    assert paths.config == Path("/app/config")
    assert paths.settings_definition == Path("/app/config/settings/settings.xml")
    assert paths.settings_schema == Path("/app/config/settings/settings.xsd")
    assert paths.logs == Path("/data/logs")
    assert dict(paths.external) == {}


def test_with_external_keeps_the_fixed_paths(paths: AppPaths) -> None:
    other = AppPaths.container().with_external(paths.external)
    assert other.data == Path("/data")
    assert other.external == paths.external


def test_allowed_roots_for_reading_include_read_only_folders(
    paths: AppPaths, tmp_path: Path
) -> None:
    assert paths.allowed_roots(writable=False) == (
        tmp_path / "data",
        tmp_path / "storage",
        tmp_path / "photos",
        tmp_path / "inbox",
    )


def test_working_data_is_written_only_outside_the_program(paths: AppPaths, tmp_path: Path) -> None:
    # Never to /data or the backups, and never to read-only folders (DAT-01, SEC-03).
    assert paths.allowed_roots(writable=True) == (tmp_path / "storage", tmp_path / "inbox")
    with pytest.raises(PathNotAllowedError):
        paths.resolve_allowed(tmp_path / "data" / "note.txt", writable=True)


def test_the_backup_folder_is_readable_but_not_writable(paths: AppPaths, tmp_path: Path) -> None:
    backup = tmp_path / "storage" / "backups" / "x"
    assert paths.resolve_allowed(backup, writable=False) == backup
    with pytest.raises(PathNotAllowedError) as raised:
        paths.resolve_allowed(backup, writable=True)
    assert raised.value.message_key == "path_not_allowed"
    files = tmp_path / "storage" / "files" / "x"
    assert paths.resolve_allowed(files, writable=True) == files


def test_a_path_below_a_root_is_resolved(paths: AppPaths, tmp_path: Path) -> None:
    assert paths.resolve_allowed(tmp_path / "data" / "x" / ".." / "y") == tmp_path / "data" / "y"


def test_a_root_itself_is_allowed(paths: AppPaths, tmp_path: Path) -> None:
    assert paths.resolve_allowed(tmp_path / "photos") == tmp_path / "photos"


@pytest.mark.parametrize("path", ["relative/file", "/etc/passwd", "{root}/data/../outside/file"])
def test_paths_outside_the_roots_are_not_allowed(
    paths: AppPaths, tmp_path: Path, path: str
) -> None:
    with pytest.raises(PathNotAllowedError) as raised:
        paths.resolve_allowed(Path(path.format(root=tmp_path)))
    assert raised.value.message_key == "path_not_allowed"
    assert raised.value.params == {"path": path.format(root=tmp_path)}


def test_a_symbolic_link_out_of_a_root_is_not_allowed(paths: AppPaths, tmp_path: Path) -> None:
    (tmp_path / "data" / "link").symlink_to(tmp_path / "outside")
    with pytest.raises(PathNotAllowedError):
        paths.resolve_allowed(tmp_path / "data" / "link" / "file")


def test_writing_into_a_read_only_folder_is_not_allowed(paths: AppPaths, tmp_path: Path) -> None:
    assert paths.resolve_allowed(tmp_path / "photos" / "a.jpg") == tmp_path / "photos" / "a.jpg"
    with pytest.raises(PathNotAllowedError):
        paths.resolve_allowed(tmp_path / "photos" / "a.jpg", writable=True)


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
