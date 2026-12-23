"""The wiring of the program's own modules: a file of the project, not of Aquarium Core (QUA-14).

`bootstrap.py` builds Aquarium Core and then calls each function of `WIRINGS` with the
`ProjectParts`: a module's commands go into `parts.actions` under their catalog keys, its tasks,
uploads, downloads, tool wrappers, account cleanups, restore checks and clean-ups into their
registers. Its settings class goes into `SETTINGS`, its Django app into `DJANGO_APPS`, the model
file of its tables in the external database into `EXTERNAL_MODELS`. One function per module, named
`wire_<module>`.
"""

from __future__ import annotations

from collections.abc import Callable

# aquarium:begin block example
from app.modules.example import (
    ENDED_KEEP,
    CheckAfterRestore,
    CheckFile,
    ChecksumFiles,
    CreateExclusion,
    DeleteExclusion,
    ExampleSettings,
    FileToSend,
    ForgetAccountExclusions,
    ForgetAccountRuns,  # aquarium:block example-db
    ListChecksumRuns,  # aquarium:block example-db
    ListExclusions,
    ListFiles,
    MoveFileToArchive,
    OpenFile,
    RecordChecksumRun,  # aquarium:block example-db
    SaveFile,
    ShowFile,
)
from app.modules.example.adapters.area_files import AreaFileStore
from app.modules.example.adapters.django_approvals import DjangoApprovalStore
from app.modules.example.adapters.django_exclusions import DjangoExclusionStore
from app.modules.example.adapters.django_fingerprints import DjangoFingerprintStore
from app.modules.example.adapters.sha256sum import Sha256sumTool
from app.modules.example.adapters.sql_run_history import SqlRunHistory  # aquarium:block example-db
from app.modules.jobs import RunJob
from app.modules.system import RequireTools
from app.modules.transfer import Access, Caller, Download, DownloadPurpose, TakenFile, UploadPurpose
from app.platform.data_volume import MARKER
from app.platform.live_settings import SettingsOf

# aquarium:end block example
from app.project_parts import ProjectParts

# aquarium:begin block example


def wire_example(parts: ProjectParts) -> None:
    """The reference module (ARC-08): files of /data, exclusions, approvals and `run checksum`."""
    actions = parts.actions
    files = AreaFileStore(parts.areas, parts.paths.data, parts.tool_files)
    actions |= {"dir_file": ListFiles(files), "type_file": ShowFile(files)}
    fingerprints = DjangoFingerprintStore()
    actions["check_file"] = CheckFile(files, fingerprints)
    shared = parts.paths.data / "files"
    actions["archive_file"] = MoveFileToArchive(files, fingerprints, shared, shared / "archive")
    parts.restore_checks.append(
        CheckAfterRestore(files, fingerprints, shared, ignored=[shared / MARKER])
    )
    exclusions = DjangoExclusionStore()
    parts.account_cleanups.append(ForgetAccountExclusions(exclusions))
    actions |= {
        "dir_exclusion": ListExclusions(exclusions),
        "new_exclusion": CreateExclusion(exclusions, parts.now),
        "del_exclusion": DeleteExclusion(exclusions),
    }
    save = SaveFile(files, shared, fingerprints, parts.now)
    parts.uploads.append(UploadPurpose("files", Access.ADMIN, _saved(save)))
    parts.downloads.append(DownloadPurpose("files", Access.ADMIN, _sent(OpenFile(files, shared))))
    sha256sum = Sha256sumTool(parts.tools)
    parts.wrappers.append(sha256sum)
    checksum = ChecksumFiles(
        files, sha256sum, parts.protect, exclusions, SettingsOf(parts.live, ExampleSettings)
    )
    parts.tasks[checksum.name] = parts.runs["run_checksum"] = checksum
    parts.starts[checksum.name] = RequireTools(parts.directory, [sha256sum.name])
    actions["run_checksum"] = RunJob(checksum, parts.jobs, parts.runner)
    # aquarium:end block example
    # aquarium:begin block example-db
    history = SqlRunHistory(parts.external_db)  # keeps nothing without an external database
    parts.account_cleanups.append(ForgetAccountRuns(history))
    parts.endings[checksum.name] = RecordChecksumRun(history)
    actions["dir_checksum-run"] = ListChecksumRuns(history)
    # aquarium:end block example-db
    # aquarium:begin block example
    parts.cleanups["approvals"] = _ended_approvals(DjangoApprovalStore(), parts)


def _saved(save: SaveFile) -> Callable[[TakenFile], dict[str, str]]:
    """The purpose `files` takes an upload: a new file of that name in /data/files.

    The browser learns the file and its SHA-256, which the file gateway computed while writing.
    """

    def take(taken: TakenFile) -> dict[str, str]:
        with taken.path.open("rb") as source:
            saved = save(taken.name, source, taken.size)
        return {"file": str(saved.entry.path), "sha256": saved.sha256}

    return take


def _sent(open_file: OpenFile) -> Callable[[str, Caller], Download]:
    """The purpose `files` gives a file of /data/files, by its path below that folder."""

    def sent(key: str, _by: Caller) -> Download:
        found: FileToSend = open_file(key)
        entry = found.entry
        return Download(
            entry.path.name, entry.size, entry.modified, lambda start, _end: found.read(start)
        )

    return sent


def _ended_approvals(approvals: DjangoApprovalStore, parts: ProjectParts) -> Callable[[], int]:
    """The requests of the example module that ended, at each clean-up (DAT-10, DAT-17).

    Waiting requests whose time is over are marked expired; ended ones go `ENDED_KEEP` after
    their time; one in `sending` stays until a person resolves it.
    """

    def cleaned() -> int:
        now = parts.now()
        approvals.expire_waiting(now)
        return approvals.forget_ended(now - ENDED_KEEP)

    return cleaned


# aquarium:end block example
# Each module's wiring, in the order its commands and registers should appear.
WIRINGS: tuple[Callable[[ProjectParts], None], ...] = (
    wire_example,  # aquarium:block example
)
# Each module's settings class (FMT-07), by module name: its group in settings.xml has that name.
SETTINGS: dict[str, type] = {
    "example": ExampleSettings,  # aquarium:block example
}
# The Django app of each module with tables (DAT-03).
DJANGO_APPS: tuple[str, ...] = (
    "app.modules.example.adapters.apps.ExampleConfig",  # aquarium:block example
)
# aquarium:begin block external-db
# The model file of each module's tables in the external database (DAT-13).
EXTERNAL_MODELS: tuple[str, ...] = (
    "app.modules.example.adapters.sql_models",  # aquarium:block example-db
)
# aquarium:end block external-db
