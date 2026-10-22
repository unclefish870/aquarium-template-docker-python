"""The tool runner: absolute paths, timeout, clean environment, errors (SEC-02, LOG-06)."""

from pathlib import Path

import pytest

from app.kernel.errors import ToolExecutionError, ToolNotFoundError
from app.kernel.events import Event
from app.platform.tools import STDERR_LIMIT, ToolRunner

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
