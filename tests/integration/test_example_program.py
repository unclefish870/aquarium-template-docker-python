"""The example module through the wired program (example block)."""

import json
from collections.abc import Callable
from pathlib import Path

from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Run

type Cli = Callable[..., Run]


def test_the_example_lists_and_shows_files(cli: Cli, paths: AppPaths) -> None:
    folder = paths.data / "texts"
    (folder / "notes").mkdir(parents=True)
    (folder / "b.txt").write_text("bb", encoding="utf-8")
    (folder / "a.txt").write_text("a", encoding="utf-8")
    listing = json.loads(cli("dir", "file", str(folder), "--sort", "size", "--json").stdout)
    names = [Path(entry["path"]).name for entry in listing["entries"]]
    assert names == ["b.txt", "a.txt", "notes"]
    shown = cli("type", "file", str(folder / "a.txt"))
    assert shown.stdout.splitlines()[1:3] == ["Kind: file", "Size: 1 B"]


def test_a_path_outside_the_volumes_is_rejected_and_logged(cli: Cli, paths: AppPaths) -> None:
    cli("set", "log.files", "true")
    run = cli("type", "file", "/etc/passwd")
    assert run.code == ExitCode.INPUT
    app_log = (paths.logs / "app.log").read_text(encoding="utf-8")
    assert "event=command_rejected error=path_not_allowed path=/etc/passwd" in app_log
