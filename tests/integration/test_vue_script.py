"""scripts/vue.py installs the lock file only when needed and passes npm's result on."""

import gzip
import hashlib
import os
import signal
import subprocess
from pathlib import Path

import brotli  # type: ignore[import-untyped]  # brotli ships no types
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
    return folder


def _main(frontend: Path, *arguments: str) -> int:
    return vue.main([*arguments, "--frontend", str(frontend)])


def test_the_packages_are_installed_once_per_lock_file(
    frontend: Path, npm_calls: list[tuple[str, ...]]
) -> None:
    assert _main(frontend, "check") == 0
    assert [call[0] for call in npm_calls] == ["ci", *["run"] * len(vue.COMMANDS["check"])]
    assert "--ignore-scripts" in npm_calls[0]
    npm_calls.clear()
    assert _main(frontend, "test") == 0
    assert npm_calls == [("run", "test")]  # node_modules matches the lock file
    (frontend / "package-lock.json").write_text('{"lockfileVersion": 3, "x": 1}', encoding="utf-8")
    npm_calls.clear()
    _main(frontend, "test")
    assert [call[0] for call in npm_calls] == ["ci", "run"]


def test_only_build_gets_the_output_folder(
    frontend: Path, npm_calls: list[tuple[str, ...]], tmp_path: Path
) -> None:
    out = tmp_path / "out"
    _main(frontend, "build", "--out", str(out))
    assert npm_calls[-1] == ("run", "build", "--", "--outDir", str(out.resolve()))
    _main(frontend, "check", "--out", str(out))
    checks = ("lint", "lint:styles", "typecheck", "types", "unused", "imports")
    assert npm_calls[-len(checks) :] == [("run", name) for name in checks]


def test_node_modules_from_the_build_with_its_marker_is_not_installed_again(
    frontend: Path, npm_calls: list[tuple[str, ...]]
) -> None:
    """The fetch stage installs the lock file and writes the marker; the build only builds."""
    lock = hashlib.sha256((frontend / "package-lock.json").read_bytes()).hexdigest()
    (frontend / "node_modules").mkdir()
    (frontend / "node_modules" / ".aquarium-lock").write_text(lock, encoding="utf-8")
    _main(frontend, "build")
    assert npm_calls == [("run", "build")]


def test_mutation_runs_stryker_with_what_the_tests_read_beside_its_copies(
    frontend: Path, npm_calls: list[tuple[str, ...]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stryker tests a copy below .stryker-tmp/; `../config` there leads to the real folder."""
    for name in vue.BESIDE:
        (frontend.parent / name).mkdir()
    (frontend / vue.SANDBOXES / "left-over").mkdir(parents=True)
    beside: dict[str, Path] = {}

    def stryker(folder: Path, *arguments: str) -> None:
        npm_calls.append(arguments)
        (folder / "node_modules").mkdir(exist_ok=True)
        if arguments == ("run", "mutation"):
            beside.update({p.name: p.resolve() for p in (folder / vue.SANDBOXES).iterdir()})

    monkeypatch.setattr(vue, "npm", stryker)
    assert _main(frontend, "mutation") == 0
    assert npm_calls[-1] == ("run", "mutation")
    assert beside == {name: frontend.parent / name for name in vue.BESIDE}
    assert not (frontend / vue.SANDBOXES).exists()


def test_treemap_builds_into_a_folder_that_goes_and_names_the_picture(
    frontend: Path,
    npm_calls: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("AQUARIUM_TREEMAP", raising=False)
    assert _main(frontend, "treemap") == 0
    picture = frontend / "reports" / "treemap.html"
    assert os.environ["AQUARIUM_TREEMAP"] == str(picture)
    out = npm_calls[-1][4]
    assert npm_calls[-1] == ("run", "build", "--", "--outDir", out, "--emptyOutDir")
    assert not Path(out).exists()
    assert capsys.readouterr().out == f"vue: {picture}\n"
    monkeypatch.delenv("AQUARIUM_TREEMAP")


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
    assert [call[0] for call in npm_calls] == ["ci"]  # installed first
    assert started[0].command[1:] == ["-m", "app", "serve"]
    assert runs == [["npm", "run", "dev"]]
    assert started[0].signals == [signal.SIGTERM]
    assert started[0].waited


def test_the_build_is_compressed_beside_its_files(
    frontend: Path, npm_calls: list[tuple[str, ...]], tmp_path: Path
) -> None:
    """UI-10: Brotli and gzip copies that WhiteNoise serves; images and fonts stay as they are."""
    out = tmp_path / "out"
    (out / "assets").mkdir(parents=True)
    script = b"export const answer = 42;\n" * 200
    (out / "assets" / "app-1a2b3c4d.js").write_bytes(script)
    (out / "icon.png").write_bytes(b"\x89PNG" + bytes(range(256)) * 8)
    (out / "font.woff2").write_bytes(b"wOF2" + b"\0" * 2000)
    (out / "tiny.txt").write_bytes(b"x")
    assert _main(frontend, "build", "--out", str(out)) == 0
    assert npm_calls[-1][:2] == ("run", "build")
    built = out / "assets" / "app-1a2b3c4d.js"
    assert brotli.decompress((out / "assets" / "app-1a2b3c4d.js.br").read_bytes()) == script
    assert gzip.decompress(built.with_name(f"{built.name}.gz").read_bytes()) == script
    compressed = sorted(path.name for path in out.rglob("*.br")) + sorted(
        path.name for path in out.rglob("*.gz")
    )
    assert compressed == ["app-1a2b3c4d.js.br", "app-1a2b3c4d.js.gz"]


def test_the_build_without_out_is_compressed_where_vite_writes_it() -> None:
    config = (vue.FRONTEND / "vite.config.ts").read_text(encoding="utf-8")
    assert f'outDir: "{vue.BUILT.as_posix()}"' in config
