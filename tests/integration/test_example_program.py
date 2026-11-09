"""The example module through the wired program (example block)."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import Run

type Cli = Callable[..., Run]


def test_the_example_lists_and_shows_files(cli: Cli, paths: AppPaths) -> None:
    assert cli("status").code == ExitCode.SUCCESS  # the first start sets up the empty data volume
    folder = paths.data / "files" / "texts"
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


def test_the_exclusions_are_made_listed_and_deleted_in_the_program_database(
    cli: Cli, paths: AppPaths
) -> None:
    """DAT-03: the example's own data lies in `program.sqlite`, through the catalog's commands."""
    made = cli("new", "exclusion", "raw", "*.raw")
    assert made.code == ExitCode.SUCCESS, made.stderr
    assert made.stdout.splitlines()[0] == "The exclusion raw was made."
    assert cli("new", "exclusion", "cache", "cache/**", "--dry-run").code == ExitCode.SUCCESS
    assert cli("new", "exclusion", "raw", "*.cr3").code == ExitCode.INPUT
    assert cli("new", "exclusion", "abs", "/data/*.raw").code == ExitCode.USAGE
    listing = json.loads(cli("dir", "exclusion", "--json").stdout)
    assert [(e["name"], e["pattern"], e["owner"]) for e in listing["exclusions"]] == [
        ("raw", "*.raw", None)  # the terminal has no account
    ]
    with closing(sqlite3.connect(paths.program_db)) as program:
        assert program.execute("SELECT name FROM exclude_pattern").fetchall() == [("raw",)]
    assert cli("del", "exclusion", "raw", "--yes").code == ExitCode.SUCCESS
    assert cli("del", "exclusion", "raw", "--yes").code == ExitCode.INPUT
    assert cli("dir", "exclusion").stdout == "There are no exclusions.\n"
