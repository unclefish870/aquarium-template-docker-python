"""scripts/vue.py installs from the toolchain only when needed and passes npm's result on."""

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


def test_only_build_and_watch_get_the_output_folder(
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
