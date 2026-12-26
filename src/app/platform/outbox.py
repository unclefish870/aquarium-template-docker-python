"""The outbox: files the program hands to the data volume, made whole on `/config` first (DAT-01).

A backup or an export is written whole, checked and signed in `/config/outbox/<kind>/` before it
touches the data volume, which is often a NAS share. Then the file gateway copies it to its folder
there and reads the copy back; only when the checksums agree does it count as delivered. A file
waits in `outbox/<kind>/` until then: if `/data` cannot be reached, the program says so and the
worker delivers it later (`deliver_waiting`, from its clean-up round). A delivered file moves to
`outbox/<kind>/sent/`, where the newest `keep_sent` stay as the local copy, for a restore while
`/data` is away; the others are removed. One delivery runs at a time per kind (the lock file
`outbox/.<kind>.lock`): the job that wrote a file and the worker's round may both try it.

The outbox is never backed up (backup/adapters/local_data.py leaves it out).
"""

import hashlib
import logging
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import IO, BinaryIO

from app.kernel.errors import AdapterError
from app.kernel.events import Event
from app.kernel.files import FileArea, FileExistsAlreadyError, FileInfo, FileMissingError
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.gateways.file_gateway import copy_between
from app.platform.gateways.file_gateway.area import LocalArea

logger = logging.getLogger(__name__)

OUTBOX = "outbox"
SENT = "sent"
_CHUNK = 1 << 20


class Outbox:
    """The outbox of one kind of file, such as `backups`, with its target on the data volume.

    Args:
        files: The writer of the config volume.
        kind: The kind, also the folder below `outbox/`.
        target: The folder of the file gateway the files go to, such as `data.below("backups")`.
        keep_sent: How many delivered files stay as local copies; 0 removes each once delivered.
    """

    def __init__(self, files: ConfigFiles, kind: str, target: FileArea, *, keep_sent: int) -> None:
        self._volume = files
        self._folder = f"{OUTBOX}/{kind}"
        self._files = files.below(self._folder)
        self._kind = kind
        self._target = target
        self._keep_sent = keep_sent

    @property
    def target(self) -> FileArea:
        """The folder of the file gateway the files go to."""
        return self._target

    @contextmanager
    def writing(self, name: str, *, size: int = 0) -> Iterator[IO[bytes]]:
        """A new file in the outbox, written atomically; never over one that is there.

        Raises:
            FileExistsError: A file of the name waits or was sent and kept.
            AdapterError: `config_volume_full`, it does not fit beside the reserve.
        """
        if self.local(name) is not None:
            raise FileExistsError(name)
        with self._files.writing(name, exclusive=True, size=size) as file:
            yield file

    def deliver(self, name: str) -> bool:
        """Copies a waiting file to its target, reads it back and moves it to `sent/`.

        Returns:
            Whether it was delivered, also by another process meanwhile; `False` when the target
            cannot be reached, refuses the write or holds other content, so that the file waits for
            the next round.
        """
        with locks.held(self._volume.path(f"{OUTBOX}/.{self._kind}.lock")):
            if not self._files.path(name).is_file():
                return True  # delivered meanwhile by the other one
            return self._deliver(name)

    def _deliver(self, name: str) -> bool:
        local = self._area()
        try:
            copy_between(local, name, self._target, name, new_only=True)
        except FileExistsAlreadyError:
            pass  # delivered before by a round that stopped before the move: the check decides
        except (AdapterError, OSError) as error:
            self._waits(name, getattr(error, "message_key", None) or str(error))
            return False
        try:
            same = _sha256(self._target, name) == _sha256(local, name)
        except (AdapterError, FileMissingError, OSError) as error:
            self._waits(name, getattr(error, "message_key", None) or str(error))
            return False
        if not same:  # a different file of the name: never replaced, the copy here waits
            self._waits(name, "another file of the name is there")
            return False
        self._files.move(name, f"{SENT}/{name}")
        self._prune_sent()
        logger.info(Event.OUTBOX_DELIVERED, extra={"kind": self._kind, "file": name})
        return True

    def deliver_waiting(self) -> tuple[str, ...]:
        """Delivers every waiting file, oldest first; returns those delivered."""
        return tuple(name for name in self.waiting() if self.deliver(name))

    def waiting(self) -> tuple[str, ...]:
        """The files not delivered yet, oldest first."""
        return tuple(entry.path.name for entry in _files(self._area()))

    def sent(self) -> tuple[str, ...]:
        """The delivered files kept as local copies, oldest first."""
        return tuple(entry.path.name for entry in _files(self._area().below(SENT)))

    def local(self, name: str) -> Path | None:
        """The local file of a name, waiting or sent; `None` if there is none."""
        found = self.found(name)
        return None if found is None else found[0]

    def found(self, name: str) -> tuple[Path, os.stat_result] | None:
        """The local file of a name with its size and times; `None` if there is none.

        A delivery in another process moves a waiting file to `sent/`: looked for in that order,
        it is found before or after.
        """
        for relative in (name, f"{SENT}/{name}"):
            status = self._files.status(relative)
            if status is not None:
                return self._files.path(relative), status
        return None

    @contextmanager
    def reading(self, name: str, *, start: int = 0) -> Iterator[BinaryIO]:
        """A file of the outbox opened at `start`; one delivered meanwhile, wherever it is now.

        Raises:
            FileMissingError: It is neither here nor at its target.
        """
        with ExitStack() as stack:
            yield self._opened(stack, name, start)

    def _opened(self, stack: ExitStack, name: str, start: int) -> BinaryIO:
        area = self._area()
        for place in (area, area.below(SENT)):  # in the order of a delivery
            with suppress(FileMissingError):
                return stack.enter_context(place.read(name, start=start))
        return stack.enter_context(self._target.read(name, start=start))

    def discard(self, name: str) -> None:
        """Removes the local file of a name, waiting or sent."""
        self._files.remove(name)
        self._files.remove(f"{SENT}/{name}")

    def _prune_sent(self) -> None:
        sent = self.sent()
        for name in sent[: max(len(sent) - self._keep_sent, 0)]:
            self._files.remove(f"{SENT}/{name}")

    def _waits(self, name: str, detail: str) -> None:
        logger.warning(
            Event.OUTBOX_WAITING, extra={"kind": self._kind, "file": name, "detail": detail}
        )

    def _area(self) -> LocalArea:
        """The outbox as an area of the file gateway, read-only, for the copy and the checks."""
        self._volume.make_folder(self._folder)
        return LocalArea(f"outbox:{self._kind}", self._files.root, own=True, writable=False)


def _files(area: FileArea) -> list[FileInfo]:
    """The files of a folder, oldest first; part files and folders left out."""
    try:
        entries = area.children()
    except FileMissingError:
        return []
    found = [e for e in entries if not e.folder and not e.path.name.startswith(".")]
    return sorted(found, key=lambda entry: (entry.modified, entry.path.name))


def _sha256(area: FileArea, name: str) -> str:
    digest = hashlib.sha256()
    with area.read(name) as file:
        while piece := file.read(_CHUNK):
            digest.update(piece)
    return digest.hexdigest()
