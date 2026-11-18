"""The example module through the wired program (example block)."""

import hashlib
import json
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.example.adapters.sha256sum import SHA256SUM, Sha256sumTool
from conftest import Run
from databases import live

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


def test_the_start_records_the_checksum_tool_and_keeps_what_it_measured(
    cli: Cli, paths: AppPaths
) -> None:
    """DAT-07, DAT-18: the tool directory names the tool; its version and checksum are cached."""
    status = json.loads(cli("status", "--json").stdout)
    (tool,) = status["tools"]
    assert (tool["name"], tool["path"], tool["state"]) == ("sha256sum", str(SHA256SUM), "ok")
    assert tool["version"][:1].isdigit()
    assert tool["sha256"] == hashlib.sha256(SHA256SUM.read_bytes()).hexdigest()
    (kept,) = paths.file_cache.rglob("*.json")
    entry = json.loads(kept.read_text(encoding="utf-8"))
    assert entry["key"].startswith(f"tool:sha256sum:{SHA256SUM}:")
    assert entry["value"]["version"] == tool["version"]
    line = f"tool sha256sum  READY  {tool['version']} at {SHA256SUM}"
    rows = [row.removeprefix("\N{HEAVY CHECK MARK} ") for row in cli("status").stdout.splitlines()]
    assert any(" ".join(row.split()) == " ".join(line.split()) for row in rows)


def test_no_checksum_job_starts_while_its_tool_is_missing(
    cli: Cli, paths: AppPaths, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """SEC-02: the job checks the tool directory before it is queued, not at its first file."""
    missing = Path("/nonexistent/sha256sum")
    monkeypatch.setattr(Sha256sumTool, "path", property(lambda _tool: missing))
    first = cli("status")
    logged = "event=tool_unusable tool=sha256sum path=/nonexistent/sha256sum state=missing"
    assert logged in capfd.readouterr().err  # the start that records it says so
    row = f"tool sha256sum NOT READY ? at {missing} \N{MIDDLE DOT} MISSING"
    assert row in [" ".join(line.split()) for line in first.stdout.splitlines()]
    assert cli("status").code == ExitCode.SUCCESS
    assert capfd.readouterr().err == ""  # the next start finds the same
    folder = paths.data / "files"
    (folder / "a.txt").write_text("a", encoding="utf-8")
    run = cli("run", "checksum", str(folder), "--yes")
    assert run.code == ExitCode.TOOL
    assert f"The program {missing} is missing from the image." in run.stderr
    assert json.loads(cli("dir", "job", "--json").stdout)["jobs"] == []
    monkeypatch.undo()
    again = cli("run", "checksum", str(folder), "--yes")  # recorded anew, it runs
    assert again.code == ExitCode.SUCCESS, again.stderr
    assert (folder / "a.txt.sha256").is_file()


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
    with closing(live(paths.program_db)) as program:
        assert program.execute("SELECT name FROM exclude_pattern").fetchall() == [("raw",)]
    assert cli("del", "exclusion", "raw", "--yes").code == ExitCode.SUCCESS
    assert cli("del", "exclusion", "raw", "--yes").code == ExitCode.INPUT
    assert cli("dir", "exclusion").stdout == "There are no exclusions.\n"
