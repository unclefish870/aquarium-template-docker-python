"""The command catalog (CLI-02): every command of the program, defined once.

Parser, shell, MCP tools, `--help`, `--help --json` and docs/cli.md are generated from it. A new
command follows CLI-10; its texts go to config/frontend/i18n/ under `command.<key>`.
"""

from app.catalog.model import Argument, Command, Kind, Level
from app.kernel.exit_codes import ExitCode
from app.modules.example import FileEntry, FileList, SortKey  # aquarium:block example
from app.modules.system import HealthReport, SettingsView, StatusReport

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

# aquarium:end block example

COMMANDS: tuple[Command, ...] = (
    SET,
    HEALTH,
    STATUS,
    SHELL,
    DIR_FILE,  # aquarium:block example
    TYPE_FILE,  # aquarium:block example
)
