"""Human output of the user and role commands."""

from app.entrypoints.cli.units import time_text
from app.modules.accounts import AccountList, AccountReport, RoleList, RoleReport
from app.platform.i18n import Translator


def render_account_list(accounts: AccountList, t: Translator) -> list[str]:
    """`dir user`: one line per account.

    Args:
        accounts: The result of `dir user`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not accounts.accounts:
        return [t.text("accounts.none")]
    width = max(len(a.name) for a in accounts.accounts)
    lines = []
    for account in accounts.accounts:
        marks = [t.text("accounts.role", role=account.role)]
        if account.two_factor:
            marks.append(t.text("accounts.two_factor"))
        last = time_text(account.last_login) if account.last_login else t.text("accounts.never")
        line = f"{account.name.ljust(width)}  {t.text('accounts.last_login', time=last)}  "
        lines.append((line + " ".join(marks)).rstrip())
    return lines


def render_account(report: AccountReport, t: Translator, action: str) -> list[str]:
    """`new user`, `edit password`, `del user`: what was done, or would be.

    Args:
        report: The result.
        t: The texts.
        action: `created`, `password`, `deleted` or `role_changed`.

    Returns:
        The lines for stdout.
    """
    key = f"accounts.{action}" if report.changed else f"accounts.would_{action}"
    lines = [t.text(key, user=report.name, role=report.role)]
    if report.signed_out:
        lines.append(t.text("accounts.signed_out", count=report.signed_out))
    if report.cleanups_due:
        lines.append(t.text("accounts.cleanups_due", cleanups=", ".join(report.cleanups_due)))
    return lines


def render_role_list(roles: RoleList, t: Translator) -> list[str]:
    """`dir role`: one line per role, the fixed ones first.

    Args:
        roles: The result of `dir role`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not roles.roles:
        return [t.text("roles.none")]
    width = max(len(r.name) for r in roles.roles)
    lines = []
    for role in roles.roles:
        what = (
            t.text("roles.fixed")
            if role.fixed
            else t.text("roles.commands", count=len(role.commands))
        )
        accounts = t.text("roles.accounts", count=role.accounts)
        lines.append(f"{role.name.ljust(width)}  {accounts}  {what}")
    return lines


def render_role(report: RoleReport, t: Translator, action: str | None = None) -> list[str]:
    """`type role`, and what `new`, `edit`, `ren` and `del role` did, or would do.

    Args:
        report: The result.
        t: The texts.
        action: `created`, `changed`, `renamed` or `deleted`; `None` for `type role`.

    Returns:
        The lines for stdout.
    """
    if action is not None:
        key = f"roles.{action}" if report.changed else f"roles.would_{action}"
        return [t.text(key, role=report.name)]
    if not report.commands:
        return [t.text("roles.grants_nothing", role=report.name)]
    lines = [t.text("roles.grants", role=report.name)]
    lines += [f"  {key.replace('_', ' ')}" for key in report.commands]
    lines.append(t.text("roles.accounts", count=report.accounts))
    return lines
