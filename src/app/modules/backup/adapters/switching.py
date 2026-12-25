"""Adapter: where a prepared restore is switched, through the handover in the run folder (BAK-04).

See platform/restore_handover.py for the two halves of a restore. Outside a job, as the way back
after a failed update (`docker compose run --rm app restore …`), the restore switches at once in
its own process.
"""

import contextlib
import dataclasses
import logging
import os
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import cast

from app.kernel import background
from app.modules.backup.application.ports.backup_ports import PendingRestore
from app.modules.backup.domain.archive import (
    ExternalPart,
    ManifestFile,
    RestoreFinding,
    RestoreReport,
)
from app.platform import database_engine, locks, restore_handover
from app.platform.restore_handover import CALLER, SERVE, Handover

# How long the switch waits for processes that still close a database.
CLOSE_SECONDS = 30.0
# How often a job that handed its restore to `serve` looks whether it is ended yet.
_WAIT_SECONDS = 1.0


class RestoreSwitching:
    """`Switching` through the handover file (platform/restore_handover.py).

    Args:
        config: The config volume, where the staging folders are.
        run: The run folder, where the handover is.
        instance_lock: `serve`'s lock: held while it runs.
        databases: The databases the switch replaces, which stay closed meanwhile.
        close: Closes this process's connections to them.
        encode: The job's exit code and result as JSON text, from the report.
        decode: The report again from that JSON text.
        job: The job this process runs, `None` outside a job.
        sleep: Waits while `serve` is to end this process.
        held: Lock files the switch holds exclusively once the databases are closed: the writers
            of the documents hold theirs shared while they write (platform/document_writer.py).
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        config: Path,
        run: Path,
        instance_lock: Path,
        databases: Sequence[Path],
        *,
        close: Callable[[], None],
        encode: Callable[[RestoreReport], tuple[int, str]],
        decode: Callable[[str], RestoreReport],
        job: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
        held: Sequence[Path] = (),
    ) -> None:
        self._config = config
        self._run = run
        self._instance_lock = instance_lock
        self._databases = tuple(databases)
        self._close = close
        self._encode = encode
        self._decode = decode
        self._job = job
        self._sleep = sleep
        self._held = tuple(held)

    def hand_over(self, pending: PendingRestore, report: RestoreReport) -> bool:
        """Writes the handover for `serve` or the job's caller; outside a job, switches here.

        A job of `serve` waits here until `serve` ends it with the other processes: its process
        has the databases open, and so must end before the switch.
        """
        if self._job is None:
            return True
        exit_code, result = self._encode(report)
        # From the handover on the event table waits (maintenance): what the job logged so far
        # goes in now, or its process would wait for it at its end.
        for handler in logging.getLogger().handlers:
            handler.flush()
        serve = locks.is_held(self._instance_lock)
        restore_handover.write(
            self._run,
            Handover(
                by=SERVE if serve else CALLER,
                pid=0 if serve else os.getppid(),
                job=self._job,
                name=pending.name,
                folder=pending.folder.name,
                loaded=None if pending.loaded is None else pending.loaded.name,
                part=None if pending.part is None else _part_document(pending.part),
                files=pending.files,
                safety=pending.safety,
                exit_code=exit_code,
                result=result,
                started="" if serve else restore_handover.start_time(os.getppid()),
            ),
        )
        if not serve:
            return False
        while True:  # SIGTERM from the worker process, which `serve` ends first
            self._sleep(_WAIT_SECONDS)

    def taken(self, by: str) -> PendingRestore | None:
        """The restore handed over to this process: `serve`'s switch, or the job's caller."""
        handover = restore_handover.read(self._run)
        if handover is None or handover.by != by:
            return None
        if by == CALLER and handover.pid != os.getpid():
            return None
        return PendingRestore(
            handover.name,
            self._config / handover.folder,
            None if handover.loaded is None else self._config / handover.loaded,
            None if handover.part is None else _part(handover.part),
            handover.files,
            handover.safety,
            handover.result,
        )

    def checked(self, result: str, checks: tuple[RestoreFinding, ...]) -> str:
        """The job's result as it handed it over, with what the checks found once switched."""
        report = dataclasses.replace(self._decode(result), checks=checks)
        return self._encode(report)[1]

    @contextlib.contextmanager
    def closed(self) -> Iterator[None]:
        """No process has a database open while the block runs: this one's are closed first.

        The locks of `held` follow the databases, never come before them: a process that waits for
        one of them while it has a database open would keep the switch from closing it.
        """
        self._close()
        background.nudge()  # this process's writers, paused now, close theirs
        with (
            database_engine.exclusive(self._databases, wait=CLOSE_SECONDS, again=self._close),
            contextlib.ExitStack() as held,
        ):
            for lock in self._held:
                held.enter_context(locks.held(lock))
            yield

    def done(self) -> None:
        """Forgets the handover; outside a job there is none."""
        if self._job is None and restore_handover.read(self._run) is None:
            return
        restore_handover.remove(self._run)

    def handed_over(self) -> frozenset[str]:
        """The staging folders of a pending handover, which a recovery leaves alone."""
        handover = restore_handover.pending(self._run, self._instance_lock)
        if handover is None:
            return frozenset()
        return frozenset(n for n in (handover.folder, handover.loaded) if n is not None)


def _part_document(part: ExternalPart) -> dict[str, object]:
    return {
        "format": part.format,
        "revisions": list(part.revisions),
        "files": [[f.path, f.size, f.sha256] for f in part.files],
    }


def _part(document: dict[str, object]) -> ExternalPart:
    """The external part as `_part_document` wrote it into the handover."""
    revisions = cast("list[str]", document["revisions"])
    files = cast("list[list[object]]", document["files"])
    return ExternalPart(
        tuple(str(revision) for revision in revisions),
        tuple(ManifestFile(str(f[0]), int(cast("int", f[1])), str(f[2])) for f in files),
        int(cast("int", document["format"])),
    )
