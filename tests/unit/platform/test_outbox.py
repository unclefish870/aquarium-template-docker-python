"""The outbox (DAT-01): made on /config, delivered and read back, waiting while /data is away."""

import os
import shutil
import threading
import time
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.kernel.files import FileMissingError
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.gateways.file_gateway import LocalArea
from app.platform.outbox import Outbox


@pytest.fixture
def config(tmp_path: Path) -> ConfigFiles:
    (tmp_path / "config").mkdir()
    return ConfigFiles(tmp_path / "config", reserve=0)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    (tmp_path / "data").mkdir()
    return tmp_path / "data"


def _outbox(config: ConfigFiles, data: Path, keep_sent: int = 1) -> Outbox:
    target = LocalArea("data", data, own=True, writable=True).below("backups")
    return Outbox(config, "backups", target, keep_sent=keep_sent)


_LAST_WRITTEN = [0]


def _write(outbox: Outbox, name: str, content: bytes) -> None:
    with outbox.writing(name) as file:
        file.write(content)
    # Each file newer than the one before, even when the host steps its clock back (WSL, NTP).
    _LAST_WRITTEN[0] = max(time.time_ns(), _LAST_WRITTEN[0] + 1_000_000_000)
    path = outbox.local(name)
    assert path is not None
    os.utime(path, ns=(_LAST_WRITTEN[0], _LAST_WRITTEN[0]))


def test_a_file_is_delivered_read_back_and_kept_as_the_one_local_copy(
    config: ConfigFiles, data: Path
) -> None:
    outbox = _outbox(config, data)
    _write(outbox, "a.tar.gz", b"first")
    assert outbox.waiting() == ("a.tar.gz",)
    assert outbox.deliver("a.tar.gz")
    assert (data / "backups" / "a.tar.gz").read_bytes() == b"first"
    assert (outbox.waiting(), outbox.sent()) == ((), ("a.tar.gz",))
    _write(outbox, "b.tar.gz", b"second")
    assert outbox.deliver_waiting() == ("b.tar.gz",)
    assert outbox.sent() == ("b.tar.gz",)  # exactly one local copy: the newest
    assert outbox.local("a.tar.gz") is None
    assert outbox.local("b.tar.gz") is not None


def test_a_file_is_read_wherever_its_delivery_has_brought_it(
    config: ConfigFiles, data: Path
) -> None:
    outbox = _outbox(config, data, keep_sent=0)
    _write(outbox, "a.tar.gz", b"first")
    with outbox.reading("a.tar.gz", start=2) as file:
        assert file.read() == b"rst"
    assert outbox.deliver("a.tar.gz")
    assert outbox.found("a.tar.gz") is None  # no local copy is kept: only its target has it
    with outbox.reading("a.tar.gz") as file:
        assert file.read() == b"first"
    kept = _outbox(config, data)
    _write(kept, "b.tar.gz", b"second")
    assert kept.deliver("b.tar.gz")
    (data / "backups" / "b.tar.gz").unlink()
    with kept.reading("b.tar.gz") as file:  # from `sent/`
        assert file.read() == b"second"
    with pytest.raises(FileMissingError), kept.reading("none.tar.gz"):
        pass


def test_while_the_data_volume_is_away_the_file_waits_and_is_delivered_later(
    config: ConfigFiles, data: Path, events: pytest.LogCaptureFixture
) -> None:
    outbox = _outbox(config, data)
    _write(outbox, "a.tar.gz", b"x")
    shutil.rmtree(data)
    data.mkdir()
    data.chmod(0o500)  # mounted, but the share refuses writes
    try:
        assert not outbox.deliver("a.tar.gz")
    finally:
        data.chmod(0o700)
    assert outbox.waiting() == ("a.tar.gz",)
    assert Event.OUTBOX_WAITING in [r.msg for r in events.records]
    assert outbox.deliver_waiting() == ("a.tar.gz",)
    assert (data / "backups" / "a.tar.gz").read_bytes() == b"x"


def test_another_file_of_the_name_on_the_data_volume_is_never_replaced(
    config: ConfigFiles, data: Path
) -> None:
    outbox = _outbox(config, data)
    (data / "backups").mkdir()
    (data / "backups" / "a.tar.gz").write_bytes(b"theirs")
    _write(outbox, "a.tar.gz", b"mine")
    assert not outbox.deliver("a.tar.gz")
    assert (data / "backups" / "a.tar.gz").read_bytes() == b"theirs"
    assert outbox.waiting() == ("a.tar.gz",)


def test_a_round_that_stopped_after_the_copy_is_finished_by_the_next(
    config: ConfigFiles, data: Path
) -> None:
    outbox = _outbox(config, data)
    _write(outbox, "a.tar.gz", b"same")
    (data / "backups").mkdir()
    (data / "backups" / "a.tar.gz").write_bytes(b"same")  # copied, but not yet moved to sent/
    assert outbox.deliver("a.tar.gz")
    assert outbox.sent() == ("a.tar.gz",)


def test_a_file_another_process_delivered_meanwhile_counts_as_delivered(
    config: ConfigFiles, data: Path
) -> None:
    job, worker = _outbox(config, data), _outbox(config, data)
    _write(job, "a.tar.gz", b"one")
    assert worker.waiting() == ("a.tar.gz",)
    assert job.deliver("a.tar.gz")
    assert worker.deliver("a.tar.gz")  # listed before, gone now: no error, delivered
    assert (data / "backups" / "a.tar.gz").read_bytes() == b"one"


def test_one_delivery_runs_at_a_time(config: ConfigFiles, data: Path) -> None:
    outbox = _outbox(config, data)
    _write(outbox, "a.tar.gz", b"one")
    lock = config.path("outbox/.backups.lock")
    with locks.held(lock):
        other = threading.Thread(target=outbox.deliver, args=("a.tar.gz",))
        other.start()
        other.join(0.3)
        assert other.is_alive()  # waits for the delivery under way
    other.join(5)
    assert outbox.sent() == ("a.tar.gz",)


def test_without_kept_copies_a_delivered_file_leaves_the_outbox(
    config: ConfigFiles, data: Path
) -> None:
    outbox = _outbox(config, data, keep_sent=0)
    _write(outbox, "export.xml", b"<x/>")
    assert outbox.deliver("export.xml")
    assert (outbox.waiting(), outbox.sent()) == ((), ())


def test_a_name_that_waits_or_was_kept_is_never_written_again(
    config: ConfigFiles, data: Path
) -> None:
    outbox = _outbox(config, data)
    _write(outbox, "a.tar.gz", b"x")
    with pytest.raises(FileExistsError):
        _write(outbox, "a.tar.gz", b"y")
    outbox.deliver("a.tar.gz")
    with pytest.raises(FileExistsError):
        _write(outbox, "a.tar.gz", b"y")
    outbox.discard("a.tar.gz")
    assert outbox.local("a.tar.gz") is None
