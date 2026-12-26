"""Uploads in pieces and downloads through the use cases, on a folder of the config volume."""

import io
import json
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

import pytest

from app.kernel.errors import AdapterError, NotFoundError
from app.kernel.events import Event
from app.modules.transfer import (
    SETUP,
    Access,
    AppendToUpload,
    Caller,
    CancelUpload,
    Download,
    DownloadPurpose,
    OpenDownload,
    PurposeNotAllowedError,
    PurposeNotFoundError,
    Purposes,
    RangeNotSatisfiableError,
    ShowUpload,
    StartUpload,
    TakenFile,
    TidyUploads,
    UploadBusyError,
    UploadInvalidError,
    UploadNotFoundError,
    UploadOffsetError,
    UploadPurpose,
    UploadTooLargeError,
)
from app.modules.transfer.adapters.config_uploads import FOLDER, ConfigUploads
from app.modules.transfer.adapters.django_uploads import DjangoUploadRecords
from app.platform import once
from app.platform.config_files import ConfigFiles
from conftest import logged
from databases import core_database

MOMENT = datetime(2026, 11, 8, 12, tzinfo=UTC)
ANN = Caller("ann", admin=True)
BEN = Caller("ben")


class Taker:
    """A purpose's `take` that keeps what it got, or refuses."""

    def __init__(self, refuse: bool = False) -> None:
        self.taken: list[tuple[TakenFile, bytes, str]] = []
        self.refuse = refuse
        self.ends = False  # its worker ends right after it moved the file

    def __call__(self, file: TakenFile) -> Mapping[str, str]:
        if self.refuse:
            raise UploadInvalidError("upload_type_refused", name=file.name, allowed="x")
        if self.ends:
            file.path.unlink()  # renamed into the inbox, then the worker ended
            raise KeyboardInterrupt  # as SIGKILL would: no answer, nothing finished
        self.taken.append((file, file.path.read_bytes(), file.sha256()))
        file.path.unlink()  # moved away, as a backup is renamed into the inbox
        return {"backup": f"got-{file.name}"}


class Uploads:
    """The use cases on one store, with the purposes `backup` (admin, setup) and `notes` (any)."""

    def __init__(self, folder: Path, taker: Taker, *, most: int = 1000) -> None:
        self.files = ConfigFiles(folder).below(FOLDER)
        core_database(folder / "core.sqlite", folder / "locks")
        self.records = DjangoUploadRecords(lambda: None)
        self.store = ConfigUploads(self.files, self.records, lambda: self.now)
        self.now = MOMENT
        purposes = Purposes(
            [
                UploadPurpose("backup", Access.ADMIN, taker, suffixes=(".tar.gz",), setup=True),
                UploadPurpose("notes", Access.ACCOUNT, taker, max_bytes=10),
            ],
            [DownloadPurpose("notes", Access.ACCOUNT, _note)],
        )
        self.start = StartUpload(self.store, purposes, lambda: most, lambda: self.now)
        self.show = ShowUpload(self.store)
        self.append = AppendToUpload(self.store, self.store.holding, purposes)
        self.cancel = CancelUpload(self.store, self.store.holding)
        self.tidy = TidyUploads(self.store, 24, lambda: self.now)
        self.download = OpenDownload(purposes)


NOTE = b"0123456789abcdef"


@contextmanager
def _at(start: int) -> Iterator[BinaryIO]:
    stream = io.BytesIO(NOTE)
    stream.seek(start)
    yield stream


def _note(key: str, _caller: Caller) -> Download:
    if key != "n.txt":
        raise NotFoundError("file_missing", path=key)
    return Download("n.txt", len(NOTE), MOMENT, lambda start, _end: _at(start))


@pytest.fixture
def taker() -> Taker:
    return Taker()


@pytest.fixture
def uploads(tmp_path: Path, taker: Taker) -> Uploads:
    return Uploads(tmp_path, taker)


def test_an_upload_in_pieces_ends_with_the_purposes_result(
    uploads: Uploads, taker: Taker, events: pytest.LogCaptureFixture
) -> None:
    upload = uploads.start(ANN, "backup", "C:\\Users\\ann\\b.tar.gz", 10)
    assert (upload.name, upload.length, upload.owner) == ("b.tar.gz", 10, "ann")
    assert logged(events, Event.UPLOAD_STARTED)["size"] == 10
    state = uploads.append(ANN, upload.id, 0, io.BytesIO(b"01234"), 5)
    assert (state.offset, state.result) == (5, None)
    assert uploads.show(ANN, upload.id).offset == 5
    state = uploads.append(ANN, upload.id, 5, io.BytesIO(b"56789"), 5)
    assert state.result == {"backup": "got-b.tar.gz"}
    ((taken, content, digest),) = taker.taken
    assert (content, taken.size, taken.owner) == (b"0123456789", 10, "ann")
    assert digest == "84d89877f0d4041efb6bf91a16f0248f2fd573e6af05c19f96bedb9f882f7882"
    assert uploads.show(ANN, upload.id).result == {"backup": "got-b.tar.gz"}
    finished = logged(events, Event.UPLOAD_FINISHED)
    assert finished["purpose"] == "backup"
    assert "sha256" not in finished  # only a purpose that wrote the file knows it
    # A repeated last piece changes nothing and does not take the file again.
    assert uploads.append(ANN, upload.id, 10, io.BytesIO(b""), 0).result is not None
    assert len(taker.taken) == 1
    assert not uploads.files.path(f"{upload.id}.part").exists()


def test_the_last_piece_sent_again_after_its_worker_ended_in_the_purpose_takes_the_file(
    uploads: Uploads, taker: Taker
) -> None:
    """DAT-11: the steward sends the request again; the part stays until the purpose answered."""
    upload = uploads.start(ANN, "backup", "b.tar.gz", 10)
    uploads.append(ANN, upload.id, 0, io.BytesIO(b"01234"), 5)
    taker.ends = True
    with pytest.raises(KeyboardInterrupt):
        uploads.append(ANN, upload.id, 5, io.BytesIO(b"56789"), 5)
    taker.ends = False
    shown = uploads.show(ANN, upload.id)
    assert (shown.offset, shown.result) == (10, None)  # complete, not taken yet
    again = uploads.append(ANN, upload.id, 5, io.BytesIO(b"56789"), 5)  # the same request
    assert again.result == {"backup": "got-b.tar.gz"}
    assert taker.taken[0][1] == b"0123456789"
    assert list(uploads.files.root.iterdir()) == []


def test_a_request_whose_commit_lost_finds_the_upload_as_it_was(
    uploads: Uploads, taker: Taker
) -> None:
    """DAT-11: the purpose's change went with the commit, so the file must be there again."""
    upload = uploads.start(ANN, "backup", "b.tar.gz", 3)
    with once.scope(1):  # lost: nothing follows
        assert uploads.append(ANN, upload.id, 0, io.BytesIO(b"abc"), 3).result is not None
    assert uploads.show(ANN, upload.id).result is None
    with once.scope(1) as current:
        assert uploads.append(ANN, upload.id, 0, io.BytesIO(b"abc"), 3).result is not None
        once.follow(current)
    assert uploads.show(ANN, upload.id).result == {"backup": "got-b.tar.gz"}
    assert len(taker.taken) == 2
    assert list(uploads.files.root.iterdir()) == []


def test_no_other_request_gets_an_upload_before_its_result_is_stored(
    uploads: Uploads, taker: Taker
) -> None:
    """DAT-11: the lock stays until the commit and what follows it, or the file is taken twice."""
    upload = uploads.start(ANN, "backup", "b.tar.gz", 3)
    with once.scope(1) as current:
        uploads.append(ANN, upload.id, 0, io.BytesIO(b"abc"), 3)
        with pytest.raises(UploadBusyError):
            uploads.append(ANN, upload.id, 3, io.BytesIO(b""), 0)
        with pytest.raises(UploadBusyError):
            uploads.cancel(ANN, upload.id)
        once.follow(current)
    assert uploads.append(ANN, upload.id, 3, io.BytesIO(b""), 0).result is not None
    assert len(taker.taken) == 1


def test_a_refused_file_goes_once_the_request_ended(uploads: Uploads, taker: Taker) -> None:
    taker.refuse = True
    upload = uploads.start(ANN, "backup", "b.tar.gz", 3)
    with once.scope(1) as current:
        with pytest.raises(UploadInvalidError):
            uploads.append(ANN, upload.id, 0, io.BytesIO(b"abc"), 3)
        assert uploads.show(ANN, upload.id).offset == 3
        once.end(current)
    with pytest.raises(UploadNotFoundError):
        uploads.show(ANN, upload.id)
    assert list(uploads.files.root.iterdir()) == []


def test_an_empty_upload_is_complete_at_once(uploads: Uploads, taker: Taker) -> None:
    upload = uploads.start(BEN, "notes", "empty.txt", 0)
    assert uploads.append(BEN, upload.id, 0, io.BytesIO(b""), 0).result is not None
    assert taker.taken[0][1] == b""


def test_a_piece_at_the_wrong_offset_keeps_nothing(uploads: Uploads) -> None:
    upload = uploads.start(ANN, "backup", "b.tar.gz", 10)
    uploads.append(ANN, upload.id, 0, io.BytesIO(b"012"), 3)
    with pytest.raises(UploadOffsetError) as raised:
        uploads.append(ANN, upload.id, 0, io.BytesIO(b"012"), 3)
    assert raised.value.params == {"offset": 3}
    with pytest.raises(UploadTooLargeError):
        uploads.append(ANN, upload.id, 3, io.BytesIO(b"x" * 8), 8)
    assert uploads.show(ANN, upload.id).offset == 3


def test_a_piece_that_ends_early_is_not_kept(uploads: Uploads) -> None:
    upload = uploads.start(ANN, "backup", "b.tar.gz", 10)
    with pytest.raises(UploadOffsetError):
        uploads.append(ANN, upload.id, 0, io.BytesIO(b"012"), 5)  # the connection broke
    assert uploads.show(ANN, upload.id).offset == 0
    assert uploads.files.path(f"{upload.id}.part").read_bytes() == b""


def test_another_account_never_sees_an_upload(uploads: Uploads) -> None:
    upload = uploads.start(BEN, "notes", "n.txt", 4)
    for call in (
        lambda: uploads.show(ANN, upload.id),
        lambda: uploads.append(ANN, upload.id, 0, io.BytesIO(b"abcd"), 4),
        lambda: uploads.cancel(ANN, upload.id),
        lambda: uploads.show(BEN, "f" * 32),
        lambda: uploads.show(BEN, "../../etc"),
    ):
        with pytest.raises(UploadNotFoundError):
            call()
    assert uploads.show(BEN, upload.id).offset == 0


def test_purposes_check_who_may_use_them(uploads: Uploads) -> None:
    with pytest.raises(PurposeNotAllowedError):
        uploads.start(BEN, "backup", "b.tar.gz", 1)  # administrators only
    with pytest.raises(PurposeNotAllowedError):
        uploads.start(Caller(SETUP), "notes", "n.txt", 1)  # not for the setup
    with pytest.raises(PurposeNotFoundError):
        uploads.start(ANN, "photos", "p.jpg", 1)
    assert uploads.start(Caller(SETUP), "backup", "b.tar.gz", 1).owner == SETUP
    assert uploads.start(ANN, "notes", "n.txt", 1).owner == "ann"


def test_a_download_of_administrators_opens_to_the_right_of_its_command() -> None:
    purposes = Purposes(
        [UploadPurpose("backup", Access.ADMIN, Taker())],
        [DownloadPurpose("backup", Access.ADMIN, _note, command="dir_backup")],
    )
    allowed = Caller("ben", granted=frozenset({"dir_backup"}))
    assert purposes.download("backup", allowed).name == "backup"
    assert purposes.download("backup", ANN).name == "backup"
    for refused in (BEN, Caller("ben", granted=frozenset({"backup"})), Caller(SETUP)):
        with pytest.raises(PurposeNotAllowedError):
            purposes.download("backup", refused)
    with pytest.raises(PurposeNotAllowedError):
        purposes.upload("backup", allowed)  # an upload keeps to `admin`


def test_an_announcement_is_checked_before_anything_is_written(uploads: Uploads) -> None:
    with pytest.raises(UploadInvalidError):
        uploads.start(ANN, "backup", "photo.jpg", 5)
    with pytest.raises(UploadInvalidError):
        uploads.start(ANN, "notes", "", 5)
    with pytest.raises(UploadInvalidError):
        uploads.start(ANN, "notes", "a\x00b", 5)
    with pytest.raises(UploadTooLargeError):
        uploads.start(ANN, "notes", "n.txt", 11)  # the purpose's limit
    with pytest.raises(UploadTooLargeError):
        uploads.start(ANN, "backup", "b.tar.gz", 1001)  # the setting's limit
    assert not uploads.files.root.exists() or not any(uploads.files.root.iterdir())


def test_an_upload_needs_room_for_all_of_it(tmp_path: Path, taker: Taker) -> None:
    free = os.statvfs(tmp_path).f_bavail * os.statvfs(tmp_path).f_frsize
    much = free * 2  # others may free some of the disk meanwhile
    uploads = Uploads(tmp_path, taker, most=much)
    with pytest.raises(AdapterError) as raised:
        uploads.start(ANN, "backup", "b.tar.gz", much)
    assert raised.value.message_key == "config_volume_full"


def test_a_refused_file_ends_the_upload(tmp_path: Path, events: pytest.LogCaptureFixture) -> None:
    uploads = Uploads(tmp_path, Taker(refuse=True))
    upload = uploads.start(ANN, "backup", "b.tar.gz", 3)
    with pytest.raises(UploadInvalidError):
        uploads.append(ANN, upload.id, 0, io.BytesIO(b"abc"), 3)
    assert logged(events, Event.UPLOAD_FAILED)["error"] == "upload_type_refused"
    with pytest.raises(UploadNotFoundError):
        uploads.show(ANN, upload.id)
    assert list(uploads.files.root.iterdir()) == []


def test_a_canceled_upload_is_gone(uploads: Uploads, events: pytest.LogCaptureFixture) -> None:
    upload = uploads.start(ANN, "backup", "b.tar.gz", 3)
    uploads.cancel(ANN, upload.id)
    assert logged(events, Event.UPLOAD_CANCELED)["reason"] == "canceled"
    with pytest.raises(UploadNotFoundError):
        uploads.show(ANN, upload.id)
    assert list(uploads.files.root.iterdir()) == []


def test_one_request_at_a_time_appends(uploads: Uploads) -> None:
    upload = uploads.start(ANN, "backup", "b.tar.gz", 3)
    with uploads.store.holding(upload.id):
        with pytest.raises(UploadBusyError):
            uploads.append(ANN, upload.id, 0, io.BytesIO(b"abc"), 3)
        with pytest.raises(UploadBusyError):
            uploads.cancel(ANN, upload.id)
    assert uploads.append(ANN, upload.id, 0, io.BytesIO(b"abc"), 3).result is not None


def test_the_clean_up_removes_resting_uploads_and_old_results(
    uploads: Uploads, events: pytest.LogCaptureFixture
) -> None:
    uploads.now = MOMENT - timedelta(hours=25)
    resting = uploads.start(ANN, "backup", "a.tar.gz", 3)
    done = uploads.start(ANN, "notes", "n.txt", 1)
    uploads.append(ANN, done.id, 0, io.BytesIO(b"x"), 1)
    uploads.now = MOMENT
    fresh = uploads.start(ANN, "backup", "c.tar.gz", 3)
    old = (MOMENT - timedelta(hours=25)).timestamp()
    for path in uploads.files.root.iterdir():
        if not path.name.startswith(fresh.id):
            os.utime(path, (old, old))
    assert uploads.tidy() == 2
    assert logged(events, Event.UPLOAD_CANCELED) == {
        "upload": resting.id,
        "purpose": "backup",
        "reason": "unfinished",
    }
    assert {p.name.split(".")[0] for p in uploads.files.root.iterdir()} == {fresh.id}
    assert uploads.tidy() == 0


def test_what_a_stop_or_a_restore_left_of_an_upload_is_no_upload_and_goes(
    uploads: Uploads,
) -> None:
    """The row and the part are two places: one without the other is cleaned up like a rest."""
    without_part = uploads.start(ANN, "backup", "a.tar.gz", 3)
    uploads.files.remove(f"{without_part.id}.part")
    without_row = uploads.start(ANN, "backup", "b.tar.gz", 3)
    uploads.records.remove(without_row.id)
    for upload in (without_part, without_row):
        with pytest.raises(UploadNotFoundError):
            uploads.show(ANN, upload.id)
    old = (MOMENT - timedelta(hours=25)).timestamp()
    os.utime(uploads.files.path(f"{without_row.id}.part"), (old, old))
    assert uploads.tidy() == 1  # the row is a new one
    uploads.now += timedelta(hours=25)
    assert uploads.tidy() == 1
    assert uploads.records.changed() == {}
    assert list(uploads.files.root.iterdir()) == []


def test_the_uploads_of_an_older_version_go_on_where_they_stood(
    uploads: Uploads, taker: Taker
) -> None:
    """Up to version 1.4.0 the row was a file beside the part."""
    old = {
        "purpose": "backup",
        "name": "b.tar.gz",
        "length": 10,
        "owner": "ann",
        "created": MOMENT.isoformat(),
    }
    running, done, broken, half = (letter * 32 for letter in "abcd")
    uploads.files.write(f"{running}.json", json.dumps(old).encode())
    uploads.files.write(f"{running}.part", b"01234")
    uploads.files.write(f"{done}.json", json.dumps({**old, "result": {"backup": "b"}}).encode())
    uploads.files.write(f"{broken}.json", b"{")
    uploads.files.write(f"{half}.json", b'{"purpose": "backup"}')
    assert uploads.store.take_over() == 2
    assert [p.name for p in uploads.files.root.iterdir()] == [f"{running}.part"]
    assert uploads.show(ANN, running).offset == 5
    assert uploads.append(ANN, running, 5, io.BytesIO(b"56789"), 5).result is not None
    assert taker.taken[0][1] == b"0123456789"
    assert uploads.show(ANN, done).result == {"backup": "b"}
    assert uploads.store.take_over() == 0


def test_a_download_names_its_range_and_tag(
    uploads: Uploads, events: pytest.LogCaptureFixture
) -> None:
    whole = uploads.download(BEN, "notes", "n.txt")
    assert (whole.part, whole.file.size) == (None, 16)
    part = uploads.download(BEN, "notes", "n.txt", wanted="bytes=10-")
    assert part.part is not None
    assert (part.part.start, part.part.end) == (10, 16)
    with part.file.read(10, 16) as stream:
        assert stream.read(6) == b"abcdef"
    started = [vars(r) for r in events.records if r.msg is Event.DOWNLOAD_STARTED]
    assert [(s["start"], s["size"], s["user"]) for s in started] == [
        (0, 16, "ben"),
        (10, 16, "ben"),
    ]
    # With another tag in If-Range the file changed: everything again.
    other = uploads.download(BEN, "notes", "n.txt", wanted="bytes=10-", if_range='"0-0"')
    assert other.part is None
    same = uploads.download(BEN, "notes", "n.txt", wanted="bytes=10-", if_range=whole.tag)
    assert same.part is not None
    with pytest.raises(RangeNotSatisfiableError):
        uploads.download(BEN, "notes", "n.txt", wanted="bytes=16-")
    with pytest.raises(NotFoundError):
        uploads.download(BEN, "notes", "other.txt")
    with pytest.raises(PurposeNotFoundError):
        uploads.download(BEN, "backup", "x")  # no download purpose of that name
    with pytest.raises(PurposeNotAllowedError):
        uploads.download(Caller(SETUP), "notes", "n.txt")
