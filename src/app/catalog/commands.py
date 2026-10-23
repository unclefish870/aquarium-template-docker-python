"""The command catalog (CLI-02): every command of the program, defined once.

Parser, shell, MCP tools, `--help`, `--help --json` and docs/cli.md are generated from it. A new
command follows CLI-10; its texts go to config/frontend/i18n/ under `command.<key>`.
"""

from app.catalog.model import Argument, Command, Kind, Level
from app.kernel.exit_codes import ExitCode
from app.modules.access import PasswordReport  # aquarium:block web-flask
from app.modules.backup import (  # aquarium:block backup
    BackupList,  # aquarium:block backup
    BackupReport,  # aquarium:block backup
    RestoreReport,  # aquarium:block backup
    VerifyReport,  # aquarium:block backup
)  # aquarium:block backup
from app.modules.example import FileEntry, FileList, SortKey  # aquarium:block example
from app.modules.jobs import (  # aquarium:block jobs
    JobDetails,  # aquarium:block jobs
    JobList,  # aquarium:block jobs
    JobReport,  # aquarium:block jobs
    JobState,  # aquarium:block jobs
    JobSummary,  # aquarium:block jobs
)  # aquarium:block jobs
from app.modules.protection import UndoReport  # aquarium:block data-protection
from app.modules.system import (
    DumpReport,  # aquarium:block user-db
    HealthReport,
    SettingsView,
    StatusReport,
)

# Every command can end with these: the start reads configuration and user settings (ARC-11).
_COMMON = (
    ExitCode.SUCCESS,
    ExitCode.UNEXPECTED,
    ExitCode.USAGE,
    ExitCode.CONFIGURATION,
    ExitCode.VERSION,
)

SET = Command(
    verb="set",
    object=None,
    arguments=(
        Argument("key", Kind.TEXT, positional=True),
        Argument("value", Kind.TEXT, positional=True),
        Argument("reset", Kind.FLAG),
    ),
    examples=("set", "set log.level", "set log.level debug", "set log.level --reset"),
    result=SettingsView,
    exit_codes=_COMMON,
    level=Level.ADMIN,
    changes_data=True,
)

HEALTH = Command(
    verb="health",
    object=None,
    arguments=(),
    examples=("health",),
    result=HealthReport,
    # A failed start counts as unhealthy, because the health check knows only 0 and 1 (CTR-10).
    exit_codes=(ExitCode.SUCCESS, ExitCode.UNEXPECTED, ExitCode.USAGE),
    level=Level.READ,
    prepares_data=False,
)

STATUS = Command(
    verb="status",
    object=None,
    arguments=(),
    examples=("status", "status --json"),
    result=StatusReport,
    exit_codes=_COMMON,
    level=Level.READ,
)

SHELL = Command(
    verb="shell",
    object=None,
    arguments=(),
    examples=("shell",),
    result=None,
    exit_codes=_COMMON,
    level=Level.ADMIN,
    session=True,
)

# aquarium:begin block backup
_BACKUP = Argument("name", Kind.TEXT, positional=True, required=True)
_BACKUP_EXAMPLE = "myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz"

BACKUP = Command(
    verb="backup",
    object=None,
    arguments=(),
    examples=("backup", "backup --dry-run", "backup --json"),
    result=BackupReport,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.ADMIN,
    changes_data=True,
    deletes_data=True,
    prepares_data=False,
)

DIR_BACKUP = Command(
    verb="dir",
    object="backup",
    arguments=(Argument("reverse", Kind.FLAG), Argument("limit", Kind.INTEGER)),
    examples=("dir backup", "dir backup --limit 3 --json"),
    result=BackupList,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.ADMIN,
    prepares_data=False,
)

VERIFY = Command(
    verb="verify",
    object=None,
    arguments=(_BACKUP,),
    examples=(f"verify {_BACKUP_EXAMPLE}",),
    result=VerifyReport,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.ADMIN,
    prepares_data=False,
)

RESTORE = Command(
    verb="restore",
    object=None,
    arguments=(_BACKUP,),
    examples=(f"restore {_BACKUP_EXAMPLE} --dry-run", f"restore {_BACKUP_EXAMPLE} --yes"),
    result=RestoreReport,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT, ExitCode.BLOCKED),
    level=Level.ADMIN,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    prepares_data=False,
)

# aquarium:end block backup
# aquarium:begin block user-db
DUMP = Command(
    verb="dump",
    object=None,
    arguments=(
        Argument("reference", Kind.FLAG),  # aquarium:block reference-db
    ),
    examples=(
        "dump",
        "dump --dry-run",
        "dump --reference",  # aquarium:block reference-db
    ),
    result=DumpReport,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.BLOCKED),
    level=Level.ADMIN,
    changes_data=True,
)

# aquarium:end block user-db
# aquarium:begin block jobs
_JOB = Argument("job", Kind.INTEGER, positional=True, required=True)
# A job that ran ends with 0, 130 when it was stopped, or the code of its worst failed item.
_JOB_RUN_CODES = (*_COMMON, ExitCode.TOOL, ExitCode.INPUT, ExitCode.BLOCKED, ExitCode.ABORTED)

DIR_JOB = Command(
    verb="dir",
    object="job",
    arguments=(
        Argument("status", Kind.CHOICE, choices=tuple(state.value for state in JobState)),
        Argument("reverse", Kind.FLAG),
        Argument("limit", Kind.INTEGER),
    ),
    examples=("dir job", "dir job --status failed", "dir job --limit 5 --json"),
    result=JobList,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.READ,
)

TYPE_JOB = Command(
    verb="type",
    object="job",
    arguments=(_JOB,),
    examples=("type job 3", "type job 3 --json"),
    result=JobDetails,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.READ,
)

STOP_JOB = Command(
    verb="stop",
    object="job",
    arguments=(_JOB,),
    examples=("stop job 3",),
    result=JobSummary,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.OPERATE,
    changes_data=True,
)

RESUME_JOB = Command(
    verb="resume",
    object="job",
    arguments=(_JOB,),
    examples=("resume job 3",),
    result=JobReport,
    exit_codes=_JOB_RUN_CODES,
    level=Level.OPERATE,
    changes_data=True,
    open_world=True,
)

RETRY_JOB = Command(
    verb="retry",
    object="job",
    arguments=(_JOB,),
    examples=("retry job 3",),
    result=JobReport,
    exit_codes=_JOB_RUN_CODES,
    level=Level.OPERATE,
    changes_data=True,
    open_world=True,
)

# aquarium:end block jobs
# aquarium:begin block data-protection
UNDO_JOB = Command(
    verb="undo",
    object="job",
    arguments=(_JOB,),
    examples=("undo job 3 --dry-run", "undo job 3"),
    result=UndoReport,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.BLOCKED),
    level=Level.OPERATE,
    changes_data=True,
    deletes_data=True,
    confirm=True,
)

# aquarium:end block data-protection
# aquarium:begin block example
_SORT = Argument(
    "sort", Kind.CHOICE, default=SortKey.NAME.value, choices=tuple(key.value for key in SortKey)
)

DIR_FILE = Command(
    verb="dir",
    object="file",
    arguments=(
        Argument("path", Kind.PATH, positional=True, required=True),
        _SORT,
        Argument("reverse", Kind.FLAG),
        Argument("limit", Kind.INTEGER),
    ),
    examples=("dir file /data", "dir file /data --sort size --limit 10", "dir file /data --json"),
    result=FileList,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.READ,
)

TYPE_FILE = Command(
    verb="type",
    object="file",
    arguments=(Argument("path", Kind.PATH, positional=True, required=True),),
    examples=("type file /data/settings/user_settings.xml",),
    result=FileEntry,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.READ,
)

RUN_CHECKSUM = Command(
    verb="run",
    object="checksum",
    arguments=(Argument("folder", Kind.PATH, positional=True, required=True),),
    examples=("run checksum /data/photos --dry-run", "run checksum /data/photos --yes"),
    result=JobReport,
    exit_codes=_JOB_RUN_CODES,
    level=Level.OPERATE,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    open_world=True,
)

# aquarium:end block example
# aquarium:begin block web
SERVE = Command(
    verb="serve",
    object=None,
    arguments=(),
    examples=("serve",),
    result=None,
    exit_codes=_COMMON,
    level=Level.ADMIN,
    session=True,
    service=True,
)

# aquarium:end block web
# aquarium:begin block web-flask
EDIT_PASSWORD = Command(
    verb="edit",
    object="password",
    arguments=(Argument("password", Kind.SECRET, required=True),),
    examples=("edit password", "edit password --dry-run"),
    result=PasswordReport,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.ADMIN,
    changes_data=True,
)

# aquarium:end block web-flask
# aquarium:begin block web-django
MANAGE = Command(
    verb="manage",
    object=None,
    arguments=(Argument("arguments", Kind.REST),),
    examples=("manage createsuperuser", "manage changepassword anna", "manage check"),
    result=None,
    exit_codes=_COMMON,
    level=Level.ADMIN,
    session=True,
)

# aquarium:end block web-django

COMMANDS: tuple[Command, ...] = (
    SET,
    HEALTH,
    STATUS,
    SHELL,
    BACKUP,  # aquarium:block backup
    DIR_BACKUP,  # aquarium:block backup
    VERIFY,  # aquarium:block backup
    RESTORE,  # aquarium:block backup
    DUMP,  # aquarium:block user-db
    DIR_JOB,  # aquarium:block jobs
    TYPE_JOB,  # aquarium:block jobs
    STOP_JOB,  # aquarium:block jobs
    RESUME_JOB,  # aquarium:block jobs
    RETRY_JOB,  # aquarium:block jobs
    UNDO_JOB,  # aquarium:block data-protection
    DIR_FILE,  # aquarium:block example
    TYPE_FILE,  # aquarium:block example
    RUN_CHECKSUM,  # aquarium:block example
    SERVE,  # aquarium:block web
    EDIT_PASSWORD,  # aquarium:block web-flask
    MANAGE,  # aquarium:block web-django
)
