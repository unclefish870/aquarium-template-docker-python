"""The command catalog (CLI-02): every command of the program, defined once.

Parser, shell, MCP tools, `--help`, `--help --json` and docs/cli.md are generated from it. A new
command follows CLI-10; its texts go to config/frontend/i18n/ under `command.<key>`.
"""

import typing

from app.catalog.model import Argument, Command, Grant, Kind, Level
from app.kernel.exit_codes import ExitCode
from app.modules.accounts import AccountList, AccountReport, RoleList, RoleReport

# aquarium:begin block two-factor
from app.modules.accounts.two_factor import TwoFactorReport, TwoFactorSetup

# aquarium:end block two-factor
from app.modules.backup import (
    BackupList,
    BackupReport,
    RestoreReport,
    VerifyReport,
)

# aquarium:begin block example
from app.modules.example import (
    ChecksumRunList,  # aquarium:block example-db
    ExclusionList,
    ExclusionReport,
    FileEntry,
    FileList,
    SortKey,
)

# aquarium:end block example
from app.modules.jobs import (
    JobDetails,
    JobList,
    JobReport,
    JobState,
    JobSummary,
)
from app.modules.protection import UndoReport
from app.modules.schedules import ScheduleList, ScheduleReport
from app.modules.system import (
    AuditList,
    AuditWay,
    ExternalMigrationReport,  # aquarium:block external-db
    HealthReport,
    MetricList,
    MetricName,
    PreferencesExport,
    SettingsExport,
    SettingsImport,
    SettingsView,
    StatusReport,
)
from app.modules.transfer import ExportReport

# Every command can end with these: the start reads configuration and user settings (ARC-11).
_COMMON = (
    ExitCode.SUCCESS,
    ExitCode.UNEXPECTED,
    ExitCode.USAGE,
    ExitCode.CONFIGURATION,
    ExitCode.VERSION,
)
# Every `dir` lists in pages: `next` of one page is `--after` of the next.
_AFTER = Argument("after", Kind.TEXT)
_LIMIT = Argument("limit", Kind.INTEGER)
# How long an export may run before it is stopped (DAT-10): a very long list on a share.
_EXPORT_MINUTES = 60


def export_of(listing: Command, *examples: str) -> Command:
    """`export <object>`: every row of `dir <object>`, with its filters, as a CSV file (DAT-06).

    Every list of the catalog has one, defined right after it; a structural test keeps it so. It
    runs as a job (DAT-10) and writes the file for the account that asks, which downloads it
    through `transfer` (purpose `export`); the CLI writes it to stdout.

    Args:
        listing: The `dir` command.
        examples: The examples; without, `export <object>` and its dry run.
    """
    obj = listing.object
    return Command(
        verb="export",
        object=obj,
        arguments=tuple(a for a in listing.arguments if a not in {_LIMIT, _AFTER}),
        examples=examples or (f"export {obj}", f"export {obj} --dry-run"),
        result=ExportReport,
        exit_codes=tuple(dict.fromkeys((*listing.exit_codes, ExitCode.TOOL))),
        level=listing.level,
        grant=listing.grant,
        changes_data=True,  # writes a file: never a `GET`, always in the audit log
        prepares_data=listing.prepares_data,
        requester=True,
        calls_per_minute=listing.calls_per_minute,
        queued=True,
        time_limit=_EXPORT_MINUTES,
        repeatable=True,
        exports=listing.key,
    )


SET = Command(
    verb="set",
    object=None,
    arguments=(
        Argument("key", Kind.TEXT, positional=True),
        Argument("value", Kind.TEXT, positional=True),
        Argument("reset", Kind.FLAG),
        Argument("user", Kind.TEXT),
        Argument("role", Kind.TEXT),
    ),
    examples=(
        "set",
        "set log.level",
        "set log.level debug",
        "set log.level --reset",
        "set ui.language de --role operate",
        "set ui.theme --user anna",
        "set ui.theme dark --user anna",
        "set ui.theme --reset --user anna",
    ),
    result=SettingsView,
    exit_codes=_COMMON,
    # Every account changes its own preferences (`change="owner"`) with `--user <itself>`; every
    # other change is for administrators, which the use case checks (requester).
    level=Level.READ,
    grant=Grant.OWN,
    changes_data=True,
    versioned=True,
    requester=True,
    reads_without=("value", "reset"),
)

# Settings as a JSON document in /data/exports (FMT-07): the values in effect of every subject,
# for another installation or another Aquarium variant. Administrators download it through
# `transfer` (purpose `setting`) and upload one there to import it.
EXPORT_SETTING = Command(
    verb="export",
    object="setting",
    arguments=(
        Argument("scope", Kind.CHOICE, choices=("system", "role", "user")),
        Argument("name", Kind.TEXT),
    ),
    examples=("export setting", "export setting --scope user", "export setting --name nas.json"),
    result=SettingsExport,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.ADMIN,
    changes_data=True,
)

IMPORT_SETTING = Command(
    verb="import",
    object="setting",
    arguments=(Argument("name", Kind.TEXT, positional=True, required=True),),
    examples=("import setting nas.json --dry-run", "import setting nas.json --yes"),
    result=SettingsImport,
    exit_codes=(*_COMMON, ExitCode.INPUT),
    level=Level.ADMIN,
    changes_data=True,
    deletes_data=True,
    confirm=True,
)

# The preferences of one account as a JSON document (FMT-07), never kept: every account exports
# its own and downloads it through `transfer` (purpose `export`), and uploads one (purpose
# `preference`) to import it. Administrators and the terminal name any account with --user; the
# terminal writes the document to stdout and reads one from stdin with `-`.
EXPORT_PREFERENCE = Command(
    verb="export",
    object="preference",
    arguments=(Argument("user", Kind.TEXT),),
    examples=("export preference --user anna", "export preference --user anna --dry-run"),
    result=PreferencesExport,
    exit_codes=_COMMON,
    level=Level.READ,
    grant=Grant.OWN,
    changes_data=True,  # writes a file: never a `GET`, always in the audit log
    requester=True,
)

IMPORT_PREFERENCE = Command(
    verb="import",
    object="preference",
    arguments=(
        Argument("name", Kind.TEXT, positional=True, required=True),
        Argument("user", Kind.TEXT),
    ),
    examples=(
        "import preference - --user anna --dry-run",
        "import preference - --user anna --yes",
    ),
    result=SettingsImport,
    exit_codes=(*_COMMON, ExitCode.INPUT),
    level=Level.READ,
    grant=Grant.OWN,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    requester=True,
)

# What the program recorded about itself, for administrators: the audit log (LOG-14) and the
# counted series of /metrics (LOG-13), as the administration pages show them.
DIR_AUDIT = Command(
    verb="dir",
    object="audit",
    arguments=(
        Argument("command", Kind.TEXT),
        Argument("user", Kind.TEXT),
        Argument("via", Kind.CHOICE, choices=typing.get_args(AuditWay.__value__)),
        _LIMIT,
        _AFTER,
    ),
    examples=(
        "dir audit",
        'dir audit --command "del user"',
        "dir audit --user anna --via api",
        "dir audit --limit 20 --json",
    ),
    result=AuditList,
    exit_codes=_COMMON,
    level=Level.ADMIN,
)

EXPORT_AUDIT = export_of(DIR_AUDIT, "export audit", "export audit --user anna --via api")

DIR_METRIC = Command(
    verb="dir",
    object="metric",
    arguments=(
        Argument("name", Kind.CHOICE, choices=typing.get_args(MetricName.__value__)),
        _LIMIT,
        _AFTER,
    ),
    examples=("dir metric", "dir metric --name web_vital", "dir metric --json"),
    result=MetricList,
    exit_codes=_COMMON,
    level=Level.ADMIN,
)

EXPORT_METRIC = export_of(DIR_METRIC, "export metric", "export metric --name web_vital --json")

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
    checks_volume=False,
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

# Time limits of queued jobs (DAT-10): generous, they catch a job that hangs, not a slow one.
_ARCHIVE_MINUTES = 6 * 60
_ITEM_MINUTES = 24 * 60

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
    queued=True,
    time_limit=_ARCHIVE_MINUTES,
    repeatable=True,
    retries=2,
    schedulable=True,
)

DIR_BACKUP = Command(
    verb="dir",
    object="backup",
    arguments=(Argument("reverse", Kind.FLAG), _LIMIT, _AFTER),
    examples=("dir backup", "dir backup --limit 3 --json"),
    result=BackupList,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.ADMIN,
    prepares_data=False,
)

EXPORT_BACKUP = export_of(DIR_BACKUP)

VERIFY = Command(
    verb="verify",
    object=None,
    arguments=(_BACKUP,),
    examples=(f"verify {_BACKUP_EXAMPLE}",),
    result=VerifyReport,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.ADMIN,
    prepares_data=False,
    queued=True,
    time_limit=_ARCHIVE_MINUTES,
    repeatable=True,
    retries=2,
    schedulable=True,
)

RESTORE = Command(
    verb="restore",
    object=None,
    arguments=(
        Argument("name", Kind.TEXT, positional=True),
        Argument("from", Kind.PATH),
        Argument("signed-by", Kind.TEXT),
        Argument("internal-only", Kind.FLAG),  # aquarium:block external-db
    ),
    examples=(
        f"restore {_BACKUP_EXAMPLE} --dry-run",
        f"restore {_BACKUP_EXAMPLE} --yes",
        f"restore {_BACKUP_EXAMPLE} --yes --signed-by 3f2a91bc…",
        f"restore {_BACKUP_EXAMPLE} --yes --internal-only",  # aquarium:block external-db
        f"restore --from /data/files/{_BACKUP_EXAMPLE} --dry-run",
        "restore - --yes",
    ),
    result=RestoreReport,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT, ExitCode.BLOCKED),
    level=Level.ADMIN,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    prepares_data=False,
    queued=True,
    time_limit=_ARCHIVE_MINUTES,
    replaces_data=True,
    exclusive=True,
)

_JOB = Argument("job", Kind.INTEGER, positional=True, required=True)
# A job that ran ends with 0, 130 when it was stopped, or the code of its worst failed item.
_JOB_RUN_CODES = (*_COMMON, ExitCode.TOOL, ExitCode.INPUT, ExitCode.BLOCKED, ExitCode.ABORTED)

DIR_JOB = Command(
    verb="dir",
    object="job",
    arguments=(
        Argument("status", Kind.CHOICE, choices=tuple(state.value for state in JobState)),
        Argument("schedule", Kind.TEXT),
        Argument("reverse", Kind.FLAG),
        _LIMIT,
        _AFTER,
        Argument("ended-after", Kind.TEXT),
        Argument("ended-before", Kind.TEXT),
    ),
    examples=(
        "dir job",
        "dir job --status failed",
        "dir job --status failed --ended-after 2026-10-29T13:00 --ended-before 2026-10-29T14:00",
        "dir job --limit 5 --json",
        "dir job --limit 5 --after aQAAAAI0Mg",
        "dir job --schedule backup",
    ),
    result=JobList,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.READ,
)

EXPORT_JOB = export_of(DIR_JOB, "export job", "export job --status failed", "export job --dry-run")

TYPE_JOB = Command(
    verb="type",
    object="job",
    arguments=(_JOB, Argument("output", Kind.FLAG)),
    examples=("type job 3", "type job 3 --output", "type job 3 --json"),
    result=JobDetails,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.READ,
    requester=True,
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
    requester=True,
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
    queued=True,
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
    queued=True,
)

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
    queued=True,
    time_limit=_ITEM_MINUTES,
    repeatable=True,
)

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
        _LIMIT,
        _AFTER,
    ),
    examples=(
        "dir file /data",
        "dir file /data --sort size --limit 10",
        "dir file /data --json",
    ),
    result=FileList,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.READ,
    # Reads a whole folder, which may lie on a network share.
    calls_per_minute=60,
)

EXPORT_FILE = export_of(DIR_FILE, "export file /data", "export file /data --sort size --dry-run")

TYPE_FILE = Command(
    verb="type",
    object="file",
    arguments=(Argument("path", Kind.PATH, positional=True, required=True),),
    examples=("type file /config/program.version",),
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
    queued=True,
    time_limit=_ITEM_MINUTES,
    repeatable=True,
    schedulable=True,
)

# The example's own data in the program database (DAT-03): patterns `run checksum` leaves out.
_EXCLUSION = Argument("name", Kind.TEXT, positional=True, required=True)
_EXCLUSION_CODES = (*_COMMON, ExitCode.INPUT)

DIR_EXCLUSION = Command(
    verb="dir",
    object="exclusion",
    arguments=(_LIMIT, _AFTER),
    examples=("dir exclusion", "dir exclusion --json"),
    result=ExclusionList,
    exit_codes=_COMMON,
    level=Level.READ,
)

EXPORT_EXCLUSION = export_of(DIR_EXCLUSION)

NEW_EXCLUSION = Command(
    verb="new",
    object="exclusion",
    arguments=(_EXCLUSION, Argument("pattern", Kind.TEXT, positional=True, required=True)),
    examples=('new exclusion raw "*.raw"', 'new exclusion thumbnails "**/.thumbnails/**"'),
    result=ExclusionReport,
    exit_codes=_EXCLUSION_CODES,
    level=Level.OPERATE,
    changes_data=True,
    requester=True,
)

DEL_EXCLUSION = Command(
    verb="del",
    object="exclusion",
    arguments=(_EXCLUSION,),
    examples=("del exclusion raw --dry-run", "del exclusion raw --yes"),
    result=ExclusionReport,
    exit_codes=_EXCLUSION_CODES,
    level=Level.OPERATE,
    changes_data=True,
    deletes_data=True,
    confirm=True,
)


# aquarium:end block example
# aquarium:begin block example-db
# The example's own table in the external database (DAT-13): the kept runs of `run checksum`.
DIR_CHECKSUM_RUN = Command(
    verb="dir",
    object="checksum-run",
    arguments=(_LIMIT, _AFTER),
    examples=("dir checksum-run", "dir checksum-run --limit 10 --json"),
    result=ChecksumRunList,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.READ,
)

EXPORT_CHECKSUM_RUN = export_of(DIR_CHECKSUM_RUN)
# aquarium:end block example-db
# Accounts (SEC-09): passwords are secret arguments, never on the command line; in the web
# interface and the API the account confirms its own password first; the terminal counts as
# an administrator.
_PASSWORD = Argument("password", Kind.SECRET, required=True)
_ACCOUNT_CODES = (*_COMMON, ExitCode.INPUT)

DIR_USER = Command(
    verb="dir",
    object="user",
    arguments=(_LIMIT, _AFTER),
    examples=("dir user", "dir user --limit 20 --json"),
    result=AccountList,
    exit_codes=_COMMON,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
)

EXPORT_USER = export_of(DIR_USER)

NEW_USER = Command(
    verb="new",
    object="user",
    arguments=(
        Argument("name", Kind.TEXT, positional=True, required=True),
        _PASSWORD,
        Argument("role", Kind.TEXT, default="operate"),
    ),
    examples=("new user anna", "new user ben --role admin", "new user cleo --role auditor"),
    result=AccountReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

# Every account changes its own password; only administrators and the terminal name another.
EDIT_PASSWORD = Command(
    verb="edit",
    object="password",
    arguments=(Argument("user", Kind.TEXT, positional=True), _PASSWORD),
    examples=("edit password anna",),
    result=AccountReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.READ,
    grant=Grant.OWN,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

DEL_USER = Command(
    verb="del",
    object="user",
    arguments=(Argument("name", Kind.TEXT, positional=True, required=True),),
    examples=("del user anna --dry-run", "del user anna --yes"),
    result=AccountReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    requester=True,
    reauthenticate=True,
)

# Roles (UI-04): every account has exactly one; the fixed roles `read`, `operate` and `admin` follow
# the commands' levels, an own role grants the commands an administrator chose. Only the fixed
# role `admin` and the terminal manage roles and give accounts theirs (`Grant.MANAGE`).
EDIT_USER = Command(
    verb="edit",
    object="user",
    arguments=(
        Argument("name", Kind.TEXT, positional=True, required=True),
        Argument("role", Kind.TEXT, required=True),
    ),
    examples=("edit user anna --role read", "edit user ben --role auditor --dry-run"),
    result=AccountReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

_ROLE = Argument("name", Kind.TEXT, positional=True, required=True)
# A list of commands separated by commas, each as typed (`dir job`) or by its key (`dir_job`).
_ALLOW = Argument("allow", Kind.TEXT)

DIR_ROLE = Command(
    verb="dir",
    object="role",
    arguments=(_LIMIT, _AFTER),
    examples=("dir role", "dir role --json"),
    result=RoleList,
    exit_codes=_COMMON,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
)

EXPORT_ROLE = export_of(DIR_ROLE)

TYPE_ROLE = Command(
    verb="type",
    object="role",
    arguments=(_ROLE,),
    examples=("type role operate", "type role auditor --json"),
    result=RoleReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
)

NEW_ROLE = Command(
    verb="new",
    object="role",
    arguments=(_ROLE, Argument("like", Kind.TEXT), _ALLOW),
    examples=(
        "new role auditor --like read --allow 'dir audit,dir metric'",
        "new role backups --allow 'dir backup,export backup'",
    ),
    result=RoleReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

EDIT_ROLE = Command(
    verb="edit",
    object="role",
    arguments=(_ROLE, _ALLOW, Argument("deny", Kind.TEXT)),
    examples=("edit role auditor --allow 'export audit'", "edit role auditor --deny 'dir metric'"),
    result=RoleReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

REN_ROLE = Command(
    verb="ren",
    object="role",
    arguments=(_ROLE, Argument("new-name", Kind.TEXT, positional=True, required=True)),
    examples=("ren role auditor reviewer",),
    result=RoleReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

DEL_ROLE = Command(
    verb="del",
    object="role",
    arguments=(_ROLE,),
    examples=("del role auditor --dry-run", "del role auditor --yes"),
    result=RoleReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.ADMIN,
    grant=Grant.MANAGE,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    requester=True,
    reauthenticate=True,
)

# aquarium:begin block two-factor
# Two-factor sign-in (SEC-09): an account sets up its own in the web interface; the terminal
# and administrators only switch off another account's, for a lost device.
NEW_TWO_FACTOR = Command(
    verb="new",
    object="two-factor",
    arguments=(),
    examples=("new two-factor",),
    result=TwoFactorSetup,
    exit_codes=_ACCOUNT_CODES,
    level=Level.READ,
    grant=Grant.OWN,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

EDIT_TWO_FACTOR = Command(
    verb="edit",
    object="two-factor",
    arguments=(Argument("code", Kind.TEXT, required=True),),
    examples=("edit two-factor --code 123456",),
    result=TwoFactorReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.READ,
    grant=Grant.OWN,
    changes_data=True,
    requester=True,
    reauthenticate=True,
)

DEL_TWO_FACTOR = Command(
    verb="del",
    object="two-factor",
    arguments=(Argument("user", Kind.TEXT, positional=True),),
    examples=("del two-factor anna --yes",),
    result=TwoFactorReport,
    exit_codes=_ACCOUNT_CODES,
    level=Level.READ,
    grant=Grant.OWN,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    requester=True,
    reauthenticate=True,
)

# aquarium:end block two-factor
# Schedules (DAT-16): a command line of the catalog and when it runs. An account
# schedules what it may run itself and changes its own schedules; administrators and the terminal
# every one. A schedule of a deleting command asks first, with that command's dry run.
_SCHEDULE = Argument("name", Kind.TEXT, positional=True, required=True)
_SCHEDULE_CODES = (*_COMMON, ExitCode.INPUT)

DIR_SCHEDULE = Command(
    verb="dir",
    object="schedule",
    arguments=(_LIMIT, _AFTER),
    examples=("dir schedule", "dir schedule --json"),
    result=ScheduleList,
    exit_codes=_COMMON,
    level=Level.READ,
)

EXPORT_SCHEDULE = export_of(DIR_SCHEDULE)

NEW_SCHEDULE = Command(
    verb="new",
    object="schedule",
    arguments=(
        _SCHEDULE,
        Argument("when", Kind.TEXT, positional=True, required=True),
        Argument("command", Kind.TEXT, required=True),
        Argument("disabled", Kind.FLAG),
    ),
    examples=(
        "new schedule nightly @daily --command backup",
        # aquarium:begin block example
        'new schedule photos "30 2 * * *" --command "run checksum /data/photos"',
        # aquarium:end block example
        'new schedule often "every 15m" --command backup --disabled',
    ),
    result=ScheduleReport,
    exit_codes=_SCHEDULE_CODES,
    level=Level.OPERATE,
    changes_data=True,
    requester=True,
    confirm_target="command",
)

EDIT_SCHEDULE = Command(
    verb="edit",
    object="schedule",
    arguments=(
        _SCHEDULE,
        Argument("when", Kind.TEXT),
        Argument("command", Kind.TEXT),
        Argument("enabled", Kind.CHOICE, choices=("yes", "no")),
    ),
    examples=(
        "edit schedule backup --enabled yes",
        'edit schedule backup --when "0 4 * * *"',
    ),
    result=ScheduleReport,
    exit_codes=_SCHEDULE_CODES,
    level=Level.OPERATE,
    changes_data=True,
    requester=True,
    versioned=True,
    confirm_target="command",
)

DEL_SCHEDULE = Command(
    verb="del",
    object="schedule",
    arguments=(_SCHEDULE,),
    examples=("del schedule nightly --dry-run", "del schedule nightly --yes"),
    result=ScheduleReport,
    exit_codes=_SCHEDULE_CODES,
    level=Level.OPERATE,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    requester=True,
    versioned=True,
)

RUN_SCHEDULE = Command(
    verb="run",
    object="schedule",
    arguments=(_SCHEDULE,),
    examples=("run schedule backup",),
    result=ScheduleReport,
    exit_codes=_SCHEDULE_CODES,
    level=Level.OPERATE,
    requester=True,
    changes_data=True,  # it queues a job: never a `GET`, always in the audit log
)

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

# aquarium:begin block external-db
# The external database's revisions, when `external_db.migrate` is `command` or the database was
# away at the start (DAT-13); the start migrates it otherwise.
MIGRATE_EXTERNAL = Command(
    verb="migrate",
    object="external",
    arguments=(),
    examples=("migrate external --dry-run", "migrate external"),
    result=ExternalMigrationReport,
    exit_codes=(*_COMMON, ExitCode.TOOL),
    level=Level.ADMIN,
    changes_data=True,
)

# aquarium:end block external-db
MANAGE = Command(
    verb="manage",
    object=None,
    arguments=(Argument("arguments", Kind.REST),),
    examples=("manage check", "manage showmigrations", "manage clearsessions"),
    result=None,
    exit_codes=_COMMON,
    level=Level.ADMIN,
    session=True,
)


COMMANDS: tuple[Command, ...] = (
    SET,
    EXPORT_SETTING,
    IMPORT_SETTING,
    EXPORT_PREFERENCE,
    IMPORT_PREFERENCE,
    HEALTH,
    STATUS,
    DIR_AUDIT,
    EXPORT_AUDIT,
    DIR_METRIC,
    EXPORT_METRIC,
    SHELL,
    BACKUP,
    DIR_BACKUP,
    EXPORT_BACKUP,
    VERIFY,
    RESTORE,
    MIGRATE_EXTERNAL,  # aquarium:block external-db
    DIR_JOB,
    EXPORT_JOB,
    TYPE_JOB,
    STOP_JOB,
    RESUME_JOB,
    RETRY_JOB,
    UNDO_JOB,
    DIR_FILE,  # aquarium:block example
    EXPORT_FILE,  # aquarium:block example
    TYPE_FILE,  # aquarium:block example
    RUN_CHECKSUM,  # aquarium:block example
    DIR_EXCLUSION,  # aquarium:block example
    EXPORT_EXCLUSION,  # aquarium:block example
    NEW_EXCLUSION,  # aquarium:block example
    DEL_EXCLUSION,  # aquarium:block example
    DIR_CHECKSUM_RUN,  # aquarium:block example-db
    EXPORT_CHECKSUM_RUN,  # aquarium:block example-db
    DIR_USER,
    EXPORT_USER,
    NEW_USER,
    EDIT_PASSWORD,
    DEL_USER,
    EDIT_USER,
    DIR_ROLE,
    EXPORT_ROLE,
    TYPE_ROLE,
    NEW_ROLE,
    EDIT_ROLE,
    REN_ROLE,
    DEL_ROLE,
    NEW_TWO_FACTOR,  # aquarium:block two-factor
    EDIT_TWO_FACTOR,  # aquarium:block two-factor
    DEL_TWO_FACTOR,  # aquarium:block two-factor
    DIR_SCHEDULE,
    EXPORT_SCHEDULE,
    NEW_SCHEDULE,
    EDIT_SCHEDULE,
    DEL_SCHEDULE,
    RUN_SCHEDULE,
    SERVE,
    MANAGE,
)
