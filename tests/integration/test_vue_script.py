"""scripts/vue.py installs from the toolchain only when needed and passes npm's result on."""

import signal
import subprocess
from pathlib import Path

import pytest

import vue


@pytest.fixture
def npm_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    """Records every npm call instead of running npm; `ci` creates node_modules as npm would."""
    calls: list[tuple[str, ...]] = []

    def fake(frontend: Path, *arguments: str) -> None:
        calls.append(arguments)
        if arguments[0] == "ci":
            (frontend / "node_modules").mkdir(exist_ok=True)

    monkeypatch.setattr(vue, "npm", fake)
    return calls


@pytest.fixture
def frontend(tmp_path: Path) -> Path:
    folder = tmp_path / "frontend"
    folder.mkdir()
    (folder / "package-lock.json").write_text('{"lockfileVersion": 3}', encoding="utf-8")
    packages = tmp_path / "npm"
    packages.mkdir()
    (packages / "vue-3.5.44.tgz").write_bytes(b"tarball")
    return folder


def _main(frontend: Path, *arguments: str) -> int:
    return vue.main(
        [*arguments, "--frontend", str(frontend), "--packages", str(frontend.parent / "npm")]
    )


def test_the_packages_are_installed_once_per_lock_file(
    frontend: Path, npm_calls: list[tuple[str, ...]]
) -> None:
    assert _main(frontend, "check") == 0
    assert [call[0] for call in npm_calls] == ["cache", "ci", "run", "run"]
    assert str(frontend.parent / "npm" / "vue-3.5.44.tgz") in npm_calls[0]
    assert "--offline" in npm_calls[1]
    assert "--ignore-scripts" in npm_calls[1]
    npm_calls.clear()
    assert _main(frontend, "test") == 0
    assert npm_calls == [("run", "test")]  # node_modules matches the lock file
    (frontend / "package-lock.json").write_text('{"lockfileVersion": 3, "x": 1}', encoding="utf-8")
    npm_calls.clear()
    _main(frontend, "test")
    assert [call[0] for call in npm_calls] == ["cache", "ci", "run"]


def test_only_build_gets_the_output_folder(
    frontend: Path, npm_calls: list[tuple[str, ...]], tmp_path: Path
) -> None:
    out = tmp_path / "out"
    _main(frontend, "build", "--out", str(out))
    assert npm_calls[-1] == ("run", "build", "--", "--outDir", str(out.resolve()))
    _main(frontend, "check", "--out", str(out))
    assert npm_calls[-2:] == [("run", "lint"), ("run", "typecheck")]


def test_without_packages_in_the_toolchain_it_stops_with_the_remedy(
    frontend: Path, npm_calls: list[tuple[str, ...]]
) -> None:
    (frontend.parent / "npm" / "vue-3.5.44.tgz").unlink()
    with pytest.raises(SystemExit, match="scripts/update_toolchain fetch"):
        _main(frontend, "build")
    assert npm_calls == []


def test_a_failing_npm_ends_with_its_exit_code(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as ended:
        vue.npm(tmp_path, "--no-such-option-for-npm-or-a-missing-npm")
    assert ended.value.code != 0


class _Serve:
    """A `serve` that records the signal it gets."""

    def __init__(self, command: list[str], **_options: object) -> None:
        self.command = command
        self.signals: list[int] = []
        self.waited = False

    def poll(self) -> int | None:
        return None

    def send_signal(self, number: int) -> None:
        self.signals.append(number)

    def wait(self, _timeout: float) -> int:
        self.waited = True
        return 0


@pytest.mark.parametrize(("ended", "code"), [(3, 3), (KeyboardInterrupt(), 130)])
def test_dev_runs_serve_behind_the_dev_server_and_stops_it_when_that_ends(
    frontend: Path,
    npm_calls: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
    ended: int | KeyboardInterrupt,
    code: int,
) -> None:
    started: list[_Serve] = []
    runs: list[list[str]] = []

    def popen(command: list[str], **options: object) -> _Serve:
        started.append(_Serve(command, **options))
        return started[-1]

    def run(command: list[str], **_options: object) -> subprocess.CompletedProcess[bytes]:
        runs.append(command)
        if isinstance(ended, KeyboardInterrupt):
            raise ended
        return subprocess.CompletedProcess(command, ended)

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(subprocess, "run", run)
    assert _main(frontend, "dev") == code
    assert [call[0] for call in npm_calls] == ["cache", "ci"]  # installed first
    assert started[0].command[1:] == ["-m", "app", "serve"]
    assert runs == [["npm", "run", "dev"]]
    assert started[0].signals == [signal.SIGTERM]
    assert started[0].waited
