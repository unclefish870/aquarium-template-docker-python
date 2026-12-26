"""logfmt, error IDs, secret masking, shared rotation and setup of the log (LOG-02 to LOG-12)."""

import io
import logging
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError
from app.kernel.events import Event
from app.kernel.settings import LogSettings
from app.platform import log
from app.platform.secrets import SecretRegistry, secrets_of_call

ROOT = Path(__file__).resolve().parents[3]
LOGGING = yaml.safe_load((ROOT / "config" / "backend" / "logging.yaml").read_text(encoding="utf-8"))
# One pair after the other, a space between them: with an optional space a key and a value could
# split the same characters, and a line that does not match took exponential time.
_PAIR = r'\w+=(?:"(?:\\.|[^"\\])*"|[^ "=]+)'
LINE = re.compile(rf"^{_PAIR}(?: {_PAIR})* ?$")


def _record(
    msg: object, level: int = logging.INFO, args: tuple[object, ...] = (), **extra: object
) -> logging.LogRecord:
    record = logging.LogRecord("app.test", level, __file__, 1, msg, args, None)
    record.__dict__.update(extra)
    return record


def test_an_event_becomes_one_logfmt_line() -> None:
    record = _record(Event.RUN_FINISHED, exit_code=0, ms=45, file="IMG 0042.jpg")
    line = log.LogfmtFormatter().format(record)
    assert re.fullmatch(
        r'ts=\S+ level=info event=run_finished exit_code=0 ms=45 file="IMG 0042.jpg"', line
    )
    assert re.match(r"ts=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}[+-]\d\d:\d\d ", line)


def test_a_library_message_keeps_its_text() -> None:
    line = log.LogfmtFormatter().format(_record("connected to %s", args=("db",)))
    assert line.endswith('event=external_message logger=app.test msg="connected to db"')


@given(st.text())
def test_any_value_stays_on_one_parsable_line(value: str) -> None:
    line = log.LogfmtFormatter().format(
        _record(Event.RUN_STARTED, value=value, flag=True, nothing=None)
    )
    assert "\n" not in line
    assert LINE.match(line), line
    assert ' flag=true nothing=""' in line


def _exception_record() -> logging.LogRecord:
    try:
        raise ValueError("boom")
    except ValueError:
        return logging.LogRecord(
            "app.test", logging.ERROR, __file__, 1, Event.UNEXPECTED_ERROR, (), sys.exc_info()
        )


def test_a_traceback_is_one_field_on_the_console() -> None:
    line = log.LogfmtFormatter().format(_exception_record())
    assert "exc_type=ValueError" in line
    assert 'traceback="Traceback (most recent call last):\\n' in line
    assert "\n" not in line


def test_a_traceback_is_a_block_in_the_error_file() -> None:
    lines = log.LogfmtFormatter(traceback_block=True).format(_exception_record()).splitlines()
    assert "exc_type=ValueError" in lines[0]
    assert "traceback=" not in lines[0]
    assert lines[1] == "    Traceback (most recent call last):"
    assert lines[-1] == "    ValueError: boom"


def test_errors_get_an_error_id_unless_they_have_one() -> None:
    error, given_id, warning = (
        _record("x", logging.ERROR),
        _record("x", logging.CRITICAL, error_id="E-0001"),
        _record("x", logging.WARNING),
    )
    for record in (error, given_id, warning):
        assert log.ErrorIdFilter().filter(record) is True
    assert re.fullmatch(r"E-[0-9A-F]{4}", vars(error)["error_id"])
    assert vars(given_id)["error_id"] == "E-0001"
    assert not hasattr(warning, "error_id")


def test_secret_values_and_fields_are_masked() -> None:
    registry = SecretRegistry()
    registry.add("hunter2")
    record = _record(
        Event.RUN_STARTED,
        arguments="--password hunter2",
        api_key="abc",
        password="pw",
        user="anna",
    )
    assert log.SecretFilter(registry).filter(record) is True
    line = log.LogfmtFormatter().format(record)
    assert "hunter2" not in line
    assert "abc" not in line
    assert 'arguments="--password ***"' in line
    assert "api_key=*** password=*** user=anna" in line


def test_secrets_in_library_messages_and_tracebacks_are_masked() -> None:
    registry = SecretRegistry()
    registry.add("boom")
    message = _record("token %s", args=("boom",))
    traceback = _exception_record()
    for record in (message, traceback):
        log.SecretFilter(registry).filter(record)
    assert log.LogfmtFormatter().format(message).endswith('msg="token ***"')
    assert "boom" not in log.LogfmtFormatter().format(traceback)


def test_a_library_message_with_wrong_arguments_is_kept() -> None:
    record = _record("%d items", args=("many",))
    log.SecretFilter().filter(record)
    assert record.msg == "%d items"


def test_what_one_user_entered_is_masked_only_while_their_call_runs() -> None:
    """LOG-11: in the lines of another call, a mask would confirm a guess of the secret."""
    registry = SecretRegistry()
    registry.add("hunter2")
    with secrets_of_call():
        registry.add_for_call("hers")
        assert registry.values() == {"hunter2", "hers"}
    with secrets_of_call():
        assert registry.values() == {"hunter2"}
    registry.add_for_call("a command's")  # its process ends with it
    assert registry.values() == {"hunter2", "a command's"}


def test_the_empty_secret_is_never_registered() -> None:
    registry = SecretRegistry()
    registry.add("")
    registry.add_for_call("")
    with secrets_of_call():
        registry.add_for_call("")
        assert registry.values() == frozenset()
    assert registry.values() == frozenset()


def test_reserved_record_names_are_renamed() -> None:
    assert log.as_fields({"name": "x", "path": "/data", "msg": "m"}) == {
        "name_": "x",
        "path": "/data",
        "msg_": "m",
    }


def _configure(tmp_path: Path, *, files: bool, stream: io.StringIO) -> None:
    config = {
        **LOGGING,
        "handlers": {
            **LOGGING["handlers"],
            "console": {**LOGGING["handlers"]["console"], "stream": stream},
        },
    }
    log.configure(
        config,
        console_level=logging.WARNING,
        settings=LogSettings("info", files, 10_000, 2, 30, 365, 100_000, 1_000_000),
        folder=tmp_path / "logs",
        registry=SecretRegistry(),
    )


@pytest.fixture
def console() -> io.StringIO:
    return io.StringIO()


def test_without_files_only_the_console_logs(tmp_path: Path, console: io.StringIO) -> None:
    _configure(tmp_path, files=False, stream=console)
    logging.getLogger("app.test").warning(Event.SETTINGS_KEY_IGNORED, extra={"key": "x"})
    logging.getLogger("app.test").info(Event.RUN_STARTED)
    assert console.getvalue().count("\n") == 1
    assert "event=settings_key_ignored key=x" in console.getvalue()
    assert not (tmp_path / "logs").exists()


def test_with_files_app_and_error_log_are_written(tmp_path: Path, console: io.StringIO) -> None:
    _configure(tmp_path, files=True, stream=console)
    logger = logging.getLogger("app.test")
    logger.debug(Event.RUN_STARTED)
    logger.info(Event.RUN_FINISHED)
    try:
        raise RuntimeError("x")
    except RuntimeError:
        logger.critical(Event.UNEXPECTED_ERROR, exc_info=True)
    for handler in logging.getLogger().handlers:
        handler.flush()
    app_log = (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    error_log = (tmp_path / "logs" / "error.log").read_text(encoding="utf-8")
    assert "run_started" not in app_log
    assert "event=run_finished" in app_log
    assert "event=unexpected_error" in app_log
    assert "run_finished" not in error_log
    assert "    RuntimeError: x" in error_log
    assert re.search(r"error_id=E-[0-9A-F]{4}", error_log)


def test_the_console_level_changes_for_one_command(tmp_path: Path, console: io.StringIO) -> None:
    _configure(tmp_path, files=False, stream=console)
    logger = logging.getLogger("app.test")
    with log.console_level(logging.INFO):
        logger.info(Event.RUN_STARTED)
    logger.info(Event.RUN_FINISHED)
    with log.console_level(None):
        logger.info(Event.RUN_FINISHED)
    assert "run_started" in console.getvalue()
    assert "run_finished" not in console.getvalue()


def test_a_secret_containing_another_is_masked_whole() -> None:
    registry = SecretRegistry()
    for value in ("abc", "abcdef", "abcdefgh"):
        registry.add(value)
    record = _record(Event.RUN_STARTED, arguments="token abcdefgh and abcdef and abc")
    log.SecretFilter(registry).filter(record)
    assert vars(record)["arguments"] == "token *** and *** and ***"


def test_unwritable_log_files_fall_back_to_the_console(
    tmp_path: Path, console: io.StringIO
) -> None:
    blocker = tmp_path / "logs"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    _configure(tmp_path, files=True, stream=console)
    assert "event=log_files_unavailable" in console.getvalue()
    logging.getLogger("app.test").warning(Event.SETTINGS_KEY_IGNORED, extra={"key": "x"})
    assert "event=settings_key_ignored" in console.getvalue()


@pytest.mark.parametrize("missing", ["filters", "handlers", "root"])
def test_a_logging_file_without_its_parts_is_a_config_error(tmp_path: Path, missing: str) -> None:
    config = {key: value for key, value in LOGGING.items() if key != missing}
    with pytest.raises(ConfigError) as raised:
        log.configure(
            config,
            console_level=logging.WARNING,
            settings=LogSettings("info", False, 1, 1, 30, 365, 100_000, 1_000_000),
            folder=tmp_path,
            registry=SecretRegistry(),
        )
    assert raised.value.params["detail"] == "is missing"


def test_a_logging_file_dictconfig_rejects_is_a_config_error(tmp_path: Path) -> None:
    config = {**LOGGING, "formatters": {"logfmt": {"()": "app.platform.log.Missing"}}}
    with pytest.raises(ConfigError) as raised:
        log.configure(
            config,
            console_level=logging.WARNING,
            settings=LogSettings("info", False, 1, 1, 30, 365, 100_000, 1_000_000),
            folder=tmp_path,
            registry=SecretRegistry(),
        )
    assert raised.value.message_key == "config_invalid"


_WRITER = """
import logging, sys
from app.platform.log import SharedFileHandler
handler = SharedFileHandler(sys.argv[1], maxBytes=2000, backupCount=500, encoding="utf-8")
handler.setFormatter(logging.Formatter("%(message)s"))
logger = logging.getLogger("writer")
logger.addHandler(handler)
logger.setLevel(logging.INFO)
for number in range(400):
    logger.info("%s %04d %s", sys.argv[2], number, "x" * 30)
"""


@pytest.mark.texts
def test_several_processes_share_one_rotating_log_without_losing_a_line(tmp_path: Path) -> None:
    """The web workers, the worker process and the jobs write the same files (LOG-08, UI-02)."""
    log = tmp_path / "app.log"
    writers = [
        subprocess.Popen([sys.executable, "-c", _WRITER, str(log), name])  # noqa: S603 - a fixed command line of the test
        for name in ("a", "b", "c")
    ]
    assert [writer.wait(60) for writer in writers] == [0, 0, 0]
    files = sorted(tmp_path.glob("app.log*"))
    lines = [line for path in files for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(files) > 10  # it did rotate, many times
    assert sorted(lines) == sorted(
        f"{name} {number:04d} {'x' * 30}" for name in "abc" for number in range(400)
    )
    assert all(path.stat().st_size <= 2000 for path in files)
