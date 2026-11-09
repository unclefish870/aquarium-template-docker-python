"""The outbox (DAT-01): made on /config, delivered and read back, waiting while /data is away."""

import shutil
from pathlib import Path

import pytest

from app.kernel.events import Event
from app.platform.config_files import ConfigFiles
from app.platform.file_arm import LocalArea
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


def _write(outbox: Outbox, name: str, content: bytes) -> None:
    with outbox.writing(name) as file:
        file.write(content)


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
