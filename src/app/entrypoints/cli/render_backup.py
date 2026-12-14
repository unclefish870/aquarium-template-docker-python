"""Human output of the backup commands (building block `backup`)."""

from app.entrypoints.cli.units import size_text, time_text
from app.modules.backup import (
    BackupInfo,
    BackupList,
    BackupReport,
    RestoreFinding,
    RestoreReport,
    VerifyReport,
)
from app.platform.i18n import Translator

# How many file names a restore preview shows before it only counts the rest.
_SHOWN = 20


def render_backup(report: BackupReport, t: Translator) -> list[str]:
    """`backup`: the new archive and the old ones removed.

    Args:
        report: The result of `backup`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    key = "backup.created" if report.created else "backup.planned"
    lines = [t.text(key, name=report.name, files=report.files, size=size_text(report.size))]
    removed = "backup.removed" if report.created else "backup.would_remove"
    lines += [t.text(removed, name=name) for name in report.removed]
    if report.external_tables is not None:
        lines.append(t.text("backup.external_created", tables=report.external_tables))
    if report.waiting:
        lines.append(t.text("backup.waiting"))
    return lines


def render_backup_list(backups: BackupList, t: Translator) -> list[str]:
    """`dir backup`: one line per archive, and the same-disk warning (BAK-05).

    Args:
        backups: The result of `dir backup`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = [
        f"{time_text(info.created)}  {size_text(info.size):>10}  {info.name}  ({_checked(info, t)})"
        for info in backups.backups
    ] or [t.text("backup.none", folder=backups.folder)]
    if backups.same_device:
        lines.append(t.text("backup.same_device"))
    return lines


def _checked(info: BackupInfo, t: Translator) -> str:
    """The last check of the archive, kept in the file cache (DAT-18), or that there is none."""
    if info.waiting:
        return t.text("backup.waiting_marker")
    if info.checked is None:
        return t.text("backup.unchecked")
    key = "backup.checked_sound" if info.checked.sound else "backup.checked_damaged"
    checked = t.text(key, time=time_text(info.checked.at))
    return f"{checked}, {t.text('backup.other_key')}" if info.checked.other_key else checked


def render_verify(report: VerifyReport, t: Translator) -> list[str]:
    """`verify`: sound and whose key signed it, or every problem found.

    Args:
        report: The result of `verify`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if report.problems:
        return [t.text("backup.damaged", name=report.name)] + [
            f"  {problem}" for problem in report.problems
        ]
    lines = [t.text("backup.sound", name=report.name, files=report.files)]
    if report.own_key:
        lines.append(t.text("backup.signed_own"))
    elif report.signer is not None:
        lines.append(t.text("backup.signed_other", fingerprint=report.signer))
    return lines


def render_restore(report: RestoreReport, t: Translator) -> list[str]:
    """`restore`: the preview or what was done.

    Args:
        report: The result of `restore`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    created = time_text(report.created)
    if not report.restored:
        lines = [
            t.text(
                "backup.restore_preview", name=report.name, version=report.version, created=created
            )
        ]
        lines.append(t.text("backup.restore_files", count=len(report.files)))
        lines += [f"  {name}" for name in report.files[:_SHOWN]]
        if len(report.files) > _SHOWN:
            lines.append("  " + t.text("backup.more", count=len(report.files) - _SHOWN))
        lines.append(t.text("backup.restore_replaced", count=len(report.replaced)))
        lines += _external(report, t)
        if report.confirm_key:
            lines.append(t.text("backup.restore_other_key", fingerprint=report.signer))
        elif report.other_key:
            lines.append(t.text("backup.restore_other_key_soft", fingerprint=report.signer))
        return lines
    lines = [
        t.text("backup.restored", name=report.name, files=len(report.files)),
        t.text("backup.safety", name=report.safety_backup),
    ]
    if report.external_database is not None:
        lines.append(
            t.text(
                "backup.restored_external",
                database=report.external_database,
                count=len(report.external_tables),
            )
        )
    if report.other_key:
        lines.append(t.text("backup.restore_other_key_soft", fingerprint=report.signer))
    for finding in report.checks:
        lines += _restore_checked(finding, t)
    return lines


def _restore_checked(finding: RestoreFinding, t: Translator) -> list[str]:
    """What one module's check found on /data once the backup was restored (BAK-08)."""
    if finding.error_id is not None:
        return [t.text("backup.checked_failed", check=finding.check, error_id=finding.error_id)]
    if finding.matches:
        return [t.text("backup.checked_match", check=finding.check, count=finding.checked)]
    lines = [
        t.text(
            "backup.checked_differs",
            check=finding.check,
            missing=finding.missing,
            changed=finding.changed,
            unrecorded=finding.unrecorded,
            count=finding.checked,
        )
    ]
    lines += [f"  {path}" for path in finding.examples]
    if finding.command:
        lines.append(t.text("backup.checked_command", command=finding.command))
    return lines


def _external(report: RestoreReport, t: Translator) -> list[str]:
    """What a restore does with the external database: replace it, or leave it as it is."""
    if report.external_missing:
        return [t.text("backup.restore_external_missing")]
    if report.external_database is not None:
        count = len(report.external_tables)
        return [t.text("backup.restore_external", database=report.external_database, count=count)]
    return [t.text("backup.restore_external_kept")] if report.external else []
