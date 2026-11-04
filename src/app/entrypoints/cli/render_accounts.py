"""Human output of the user commands."""

from app.entrypoints.cli.units import time_text
from app.modules.accounts import AccountList, AccountReport, PreferencesReport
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
        marks = [t.text("accounts.admin")] if account.admin else []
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
        action: `created`, `password` or `deleted`.

    Returns:
        The lines for stdout.
    """
    key = f"accounts.{action}" if report.changed else f"accounts.would_{action}"
    lines = [t.text(key, user=report.name)]
    if report.signed_out:
        lines.append(t.text("accounts.signed_out", count=report.signed_out))
    return lines


def render_preferences(report: PreferencesReport, t: Translator) -> list[str]:
    """`edit preference`: the account's preferences after the command.

    Args:
        report: The result.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    theme = t.text(f"accounts.themes.{report.theme.value}")
    origin = {p: t.text(f"accounts.{'own' if p in report.own else 'inherited'}") for p in _CHOICES}
    return [
        t.text("accounts.theme", user=report.name, theme=theme) + " " + origin["theme"],
        t.text("accounts.language", user=report.name, language=report.language)
        + " "
        + origin["language"],
    ]


_CHOICES = ("theme", "language")
