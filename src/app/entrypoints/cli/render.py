"""Human output of each command's result; labels and phrases come from i18n (UI-15).

Every command that is no session has one renderer here; a structural test checks that none is
missing.
"""

import math
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.kernel.settings import Source
from app.modules.example import FileEntry, FileList  # aquarium:block example
from app.modules.system import HealthReport, SettingsView, StatusReport
from app.platform.i18n import Translator

type Renderer = Callable[[Any, Translator], list[str]]

_UNITS = ("B", "KB", "MB", "GB", "TB")


def render_settings(view: SettingsView, t: Translator) -> list[str]:
    """`set`: one line per setting, with the source where it is not the default.

    Args:
        view: The result of `set`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    width = max((len(entry.key) for entry in view.entries), default=0)
    lines = []
    for entry in view.entries:
        line = f"{entry.key.ljust(width)}  {entry.value}"
        if entry.source is not Source.DEFAULT:
            line += "  " + t.text(f"settings.source.{entry.source}", default=entry.default)
        lines.append(line)
    if view.changed:
        lines.append(t.text("settings.saved"))
    return lines


def render_health(report: HealthReport, t: Translator) -> list[str]:
    """`health`: one short line (CLI-04).

    Args:
        report: The result of `health`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if report.healthy:
        return [t.text("health.healthy")]
    return [t.text("health.unhealthy", checks=", ".join(report.failed))]


def render_status(report: StatusReport, t: Translator) -> list[str]:
    """`status`: the overview.

    Args:
        report: The result of `status`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = [
        f"{report.program} {report.version}",
        t.text("status.platform", python=report.python, architecture=report.architecture),
        t.text("status.language", language=report.language),
        t.text("status.log_files_on" if report.log_files else "status.log_files_off"),
    ]
    for volume in report.volumes:
        free = "?" if volume.free_bytes is None else _size(volume.free_bytes)
        state = t.text("status.writable" if volume.writable else "status.not_writable")
        lines.append(
            t.text("status.volume", name=volume.name, path=volume.path, free=free, state=state)
        )
    return lines


# aquarium:begin block example
def render_file_list(files: FileList, t: Translator) -> list[str]:
    """`dir file`: one line per entry, folders marked with a slash.

    Args:
        files: The result of `dir file`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not files.entries:
        return [t.text("example.folder_empty", path=files.folder)]
    return [_file_line(entry) for entry in files.entries]


def render_file(entry: FileEntry, t: Translator) -> list[str]:
    """`type file`: every field on its own line.

    Args:
        entry: The result of `type file`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    kind = t.text("example.kind_folder" if entry.folder else "example.kind_file")
    return [
        t.text("example.path", path=entry.path),
        t.text("example.kind", kind=kind),
        t.text("example.size", size=_size(entry.size)),
        t.text("example.modified", modified=_time(entry.modified)),
    ]


# aquarium:end block example


RENDERERS: dict[str, Renderer] = {
    "set": render_settings,
    "health": render_health,
    "status": render_status,
    "dir_file": render_file_list,  # aquarium:block example
    "type_file": render_file,  # aquarium:block example
}


# aquarium:begin block example
def _file_line(entry: FileEntry) -> str:
    name = entry.path.name + ("/" if entry.folder else "")
    return f"{_time(entry.modified)}  {_size(entry.size):>10}  {name}"


# aquarium:end block example


def _time(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M")


def _size(size: int) -> str:
    """Decimal units, as file managers on NAS systems show them."""
    exponent = min(int(math.log10(size)) // 3, len(_UNITS) - 1) if size >= 1000 else 0  # noqa: PLR2004
    return f"{size} B" if exponent == 0 else f"{size / 1000**exponent:.1f} {_UNITS[exponent]}"
