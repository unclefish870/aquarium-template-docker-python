"""What `bootstrap.py` hands the project's wiring (`app.wiring`, ARC-03, QUA-14).

The program's own modules are wired in `src/app/wiring.py`, a file of the project: a new command,
task, upload, cleanup or module changes it and never `bootstrap.py`, which belongs to Aquarium Core.
`ProjectParts` is everything that file may use; it adds to the registers here and reads the rest.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.kernel.files import ToolFiles
from app.kernel.paths import AppPaths
from app.kernel.settings import Settings
from app.modules.accounts import AccountCleanup
from app.modules.backup import RestoreCheck
from app.modules.connections import Connections
from app.modules.jobs import JobEnding, JobRunner, JobStart, Task
from app.modules.jobs.adapters.django_jobs import DjangoJobStore
from app.modules.protection import ProtectChange
from app.modules.system import AccountDocuments
from app.modules.system.adapters.document_tool_directory import DocumentToolDirectory
from app.modules.transfer import DownloadPurpose, UploadPurpose
from app.modules.vault import SecretVault  # aquarium:block user-secrets
from app.platform.config_files import ConfigFiles
from app.platform.document_record import Write
from app.platform.gateways.file_gateway import Area
from app.platform.gateways.relational_gateway.connection import (  # aquarium:block external-db
    ExternalDatabase,  # aquarium:block external-db
)  # aquarium:block external-db
from app.platform.live_settings import LiveSettings
from app.platform.sealed import Sealer
from app.platform.secrets import SecretsReader
from app.platform.tools import ToolRunner, ToolWrapper


@dataclass(frozen=True, slots=True)
class ProjectParts:
    """The registers the project's modules add to, and the parts of Aquarium Core they use.

    Attributes:
        actions: The use case of every command, by the command's key (`catalog/commands.py`).
        tasks: Every task of a job, by its name.
        runs: The task of each `run` command, by the command's key.
        starts: What must hold before a job of a task starts, by the task's name.
        endings: What a task does once a job's items are through, by the task's name.
        uploads: What may be uploaded (module `transfer`, UI-19).
        downloads: What may be downloaded (module `transfer`, UI-19).
        wrappers: The wrappers of external programs, recorded in the tool directory (DAT-07).
        account_cleanups: What goes with a deleted account (DAT-03).
        restore_checks: What compares /data with the data a restore brought back (BAK-08).
        account_documents: What accounts keep beside their settings (FMT-07).
        cleanups: What the clean-up removes each round, by the name its count is shown under
            (DAT-17): each returns how many it removed.
        paths: The program's paths.
        areas: The file gateway: /data and the external paths (DAT-01).
        files: Writes the program's own files below /config, a module's in its folder
            (`files.below("program/<module>")`, DAT-05).
        settings: The settings as the process started with them.
        live: The settings as they apply now (`SettingsOf(live, <Module>Settings)`, FMT-07).
        secrets: Reads a Docker secret by its name (SEC-05).
        sealer: Seals secrets kept in a database, one purpose each (SEC-05).
        mask: Masks a secret in the log from now on, once it is opened (SEC-05).
        write_documents: Writes documents of /config (`Document…` stores, DAT-07).
        jobs: The store of the jobs, for `RunJob`.
        runner: Runs the items of a job, for `RunJob`.
        directory: The tool directory, for `RequireTools` (DAT-07).
        tools: Runs an external program with the time limit of `tools.timeout_seconds`.
        tool_files: Gives a wrapper the files of any area as local files, and takes its results
            into an area (SEC-02).
        protect: Keeps a file a job changes for `undo job` (DAT-12).
        now: The time now, in UTC.
        connections: Other services (UI-20).
        external_db: Its own external database (DAT-13).  # aquarium:block external-db
        vault: What a user signs in with elsewhere (SEC-05).  # aquarium:block user-secrets
    """

    actions: dict[str, Callable[..., object]]
    tasks: dict[str, Task]
    runs: dict[str, Task]
    starts: dict[str, JobStart]
    endings: dict[str, JobEnding]
    uploads: list[UploadPurpose]
    downloads: list[DownloadPurpose]
    wrappers: list[ToolWrapper]
    account_cleanups: list[AccountCleanup]
    restore_checks: list[RestoreCheck]
    account_documents: list[AccountDocuments]
    cleanups: dict[str, Callable[[], int]]
    paths: AppPaths
    areas: Mapping[Path, Area]
    files: ConfigFiles
    settings: Settings
    live: LiveSettings
    secrets: SecretsReader
    sealer: Callable[[str], Sealer]
    mask: Callable[[str], None]
    write_documents: Write
    jobs: DjangoJobStore
    runner: JobRunner
    directory: DocumentToolDirectory
    tools: ToolRunner
    tool_files: ToolFiles
    protect: ProtectChange
    now: Callable[[], datetime]
    connections: Connections
    external_db: ExternalDatabase  # aquarium:block external-db
    vault: SecretVault  # aquarium:block user-secrets
