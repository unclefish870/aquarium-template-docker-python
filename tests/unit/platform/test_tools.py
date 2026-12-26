"""The tool runner: absolute paths, timeout, clean environment, errors (SEC-02, LOG-06).

And what the start finds out about a tool for the tool directory (DAT-07, DAT-18).
"""

import hashlib
import os
from pathlib import Path

import pytest
import stamina

from app.kernel.errors import AdapterError, ToolExecutionError, ToolNotFoundError
from app.kernel.events import Event
from app.platform.results import KeptResults
from app.platform.tools import STDERR_LIMIT, MeasuredTool, ToolFacts, ToolRunner, measure
from kept_results import results_in

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

SH = Path("/bin/sh")


def test_a_tool_runs_with_its_arguments_and_returns_its_output() -> None:
    result = ToolRunner(10).run(SH, ["-c", 'printf "%s|%s" "$1" "$2"', "sh", "a b", "ä"])
    assert result.stdout == "a b|ä"


@pytest.mark.parametrize("tool", [Path("sh"), Path("/nonexistent/tool"), Path("/usr/bin")])
def test_a_tool_must_be_an_executable_file_at_an_absolute_path(tool: Path) -> None:
    with pytest.raises(ToolNotFoundError):
        ToolRunner(10).run(tool, [])


def test_a_failing_tool_is_reported_with_shortened_stderr(
    events: pytest.LogCaptureFixture,
) -> None:
    script = 'printf "%0900d" 0 >&2; exit 3'
    with pytest.raises(ToolExecutionError) as raised:
        ToolRunner(10).run(SH, ["-c", script], item="/data/photo.jpg")
    assert (raised.value.message_key, raised.value.returncode) == ("tool_failed", 3)
    assert len(raised.value.stderr) == STDERR_LIMIT
    record = next(r for r in events.records if r.msg is Event.TOOL_FAILED)
    assert (vars(record)["returncode"], vars(record)["item"]) == (3, "/data/photo.jpg")
    assert len(vars(record)["stderr"]) == STDERR_LIMIT


def test_a_tool_that_runs_too_long_is_stopped(events: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ToolExecutionError) as raised:
        ToolRunner(10).run(SH, ["-c", "sleep 5"], timeout=0.2)
    assert raised.value.message_key == "tool_timeout"
    assert Event.TOOL_FAILED in [r.msg for r in events.records]


def test_a_tool_sees_no_secret_from_the_environment() -> None:
    environ = {"API_TOKEN": "s3cret", "TZ": "Europe/Berlin", "PATH": "/opt/evil"}
    result = ToolRunner(10, environ).run(SH, ["-c", "env"])
    variables = dict(line.split("=", 1) for line in result.stdout.splitlines())
    assert "API_TOKEN" not in variables
    assert (variables["TZ"], variables["PATH"]) == ("Europe/Berlin", "/usr/bin:/bin")


def test_invalid_bytes_in_the_output_are_replaced() -> None:
    result = ToolRunner(10).run(SH, ["-c", r"printf 'a\377b'"])
    assert result.stdout == "a�b"


def test_a_tool_runs_once_unless_its_adapter_asks_for_more(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    """A tool that reaches outside may fail for a moment: tried again with pauses (stamina)."""
    count = tmp_path / "count"
    script = f'echo x >> "{count}"; [ "$(wc -l < "{count}")" -ge 3 ]'
    with stamina.set_testing(True, attempts=3, cap=True):
        with pytest.raises(ToolExecutionError):
            ToolRunner(10).run(SH, ["-c", script])
        assert count.read_text(encoding="utf-8").count("x") == 1
        count.unlink()
        assert ToolRunner(10).run(SH, ["-c", script], attempts=3).stdout == ""
    assert count.read_text(encoding="utf-8").count("x") == 3
    failed = [r for r in events.records if r.msg is Event.TOOL_FAILED]
    assert len(failed) == 3  # once alone, twice before the third try worked


def test_a_missing_tool_is_never_tried_again(tmp_path: Path) -> None:
    with pytest.raises(ToolNotFoundError):
        ToolRunner(10).run(tmp_path / "missing", [], attempts=5)


class ScriptTool:
    """The wrapper of a shell script that names its version, as a tool's wrapper does."""

    name = "script"

    def __init__(self, path: Path, *, fits: bool = True) -> None:
        self.path = path
        self.asked = 0
        self._fits = fits

    def facts(self) -> ToolFacts:
        self.asked += 1
        answer = ToolRunner(10).run(self.path, ["--version"]).stdout.split()
        if len(answer) < 2:
            raise AdapterError("tool_output_invalid", tool=self.name)
        return ToolFacts(answer[1], tuple(answer[2:]), self._fits)


def _script(folder: Path, answer: str = "script 1.2 png jpeg") -> Path:
    path = folder / "script"
    path.write_text(f"#!/bin/sh\necho {answer}\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def _cache(folder: Path) -> KeptResults:
    return results_in(folder)


def test_a_tool_is_described_by_what_it_says_and_the_checksum_of_its_file(tmp_path: Path) -> None:
    path = _script(tmp_path)
    assert measure(ScriptTool(path)) == MeasuredTool(
        "script",
        path,
        "ok",
        "1.2",
        hashlib.sha256(path.read_bytes()).hexdigest(),
        ("jpeg", "png"),
    )


def test_an_unchanged_tool_is_not_asked_again(tmp_path: Path) -> None:
    tool, cache = ScriptTool(_script(tmp_path)), _cache(tmp_path)
    first = measure(tool, cache)
    assert measure(tool, cache) == first
    assert measure(ScriptTool(tool.path), _cache(tmp_path)) == first  # another start
    assert tool.asked == 1
    assert measure(tool) == first  # without a cache every time
    assert tool.asked == 2


def test_a_changed_tool_is_measured_again(tmp_path: Path) -> None:
    tool, cache = ScriptTool(_script(tmp_path)), _cache(tmp_path)
    measure(tool, cache)
    before = tool.path.stat()
    _script(tmp_path, "script 1.3")
    os.utime(tool.path, ns=(before.st_atime_ns, before.st_mtime_ns))  # only its size tells
    found = measure(tool, cache)
    assert (found.version, found.capabilities, tool.asked) == ("1.3", (), 2)
    assert found.sha256 == hashlib.sha256(tool.path.read_bytes()).hexdigest()


def test_a_cache_entry_of_another_form_is_measured_again(tmp_path: Path) -> None:
    tool, cache = ScriptTool(_script(tmp_path)), _cache(tmp_path)

    class Odd:
        def get(self, key: str) -> object | None:
            assert key.startswith("tool:script:")
            return {"sha256": "x", "version": 1, "capabilities": [], "fits": True}

        def set(self, key: str, value: object) -> None:
            cache.set(key, value)

    assert measure(tool, Odd()).version == "1.2"
    assert tool.asked == 1


@pytest.mark.parametrize("kind", ["absent", "folder", "not executable", "relative"])
def test_a_tool_that_is_not_an_executable_file_is_missing(tmp_path: Path, kind: str) -> None:
    path = tmp_path / "script"
    if kind == "folder":
        path.mkdir()
    elif kind == "not executable":
        _script(tmp_path).chmod(0o644)
    elif kind == "relative":
        path = Path("sh")
    tool = ScriptTool(path)
    assert measure(tool, _cache(tmp_path)) == MeasuredTool("script", path, "missing")
    assert tool.asked == 0


def test_a_tool_that_cannot_be_asked_failed_and_is_asked_again_at_the_next_start(
    tmp_path: Path,
) -> None:
    tool, cache = ScriptTool(_script(tmp_path, "nothing")), _cache(tmp_path)
    digest = hashlib.sha256(tool.path.read_bytes()).hexdigest()
    assert measure(tool, cache) == MeasuredTool("script", tool.path, "failed", sha256=digest)
    assert measure(tool, cache).state == "failed"
    assert tool.asked == 2
    failing = ScriptTool(_script(tmp_path, "x; exit 3"))
    assert measure(failing, cache).state == "failed"  # the runner's error counts the same


def test_a_tool_its_wrapper_cannot_work_with_is_unfit_and_stays_cached(tmp_path: Path) -> None:
    tool, cache = ScriptTool(_script(tmp_path), fits=False), _cache(tmp_path)
    assert (measure(tool, cache).state, measure(tool, cache).version) == ("unfit", "1.2")
    assert tool.asked == 1
