"""Human output of the user-secret commands (block `user-secrets`, SEC-05): never a secret."""

from app.entrypoints.cli.units import time_text
from app.modules.vault import UserSecretList, UserSecretReport, UserSecretSummary
from app.platform.i18n import Translator


def render_user_secret_list(secrets: UserSecretList, t: Translator) -> list[str]:
    """`dir user-secret`: one line per entry.

    Args:
        secrets: The result of `dir user-secret`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    return [_line(secret, t) for secret in secrets.secrets] or [t.text("user_secrets.none")]


def render_user_secret(report: UserSecretReport, t: Translator, action: str) -> list[str]:
    """`edit user-secret`, `del user-secret`: what was done, or would be.

    Args:
        report: The result.
        t: The texts.
        action: `stored` or `removed`.

    Returns:
        The lines for stdout.
    """
    key = f"user_secrets.{action}" if report.changed else f"user_secrets.would_{action}"
    return [t.text(key, name=report.secret.name, user=report.user), _line(report.secret, t)]


def _line(secret: UserSecretSummary, t: Translator) -> str:
    """Name, what it is for, state, login name and when it was stored."""
    key = f"user_secrets.name.{secret.name}"
    parts = [secret.name]
    if t.has(key):
        parts.append(t.text(key))
    parts.append(t.text(f"user_secrets.state.{secret.state}"))
    if secret.login is not None:
        parts.append(t.text("user_secrets.login", login=secret.login))
    if secret.changed is not None:
        parts.append(t.text("user_secrets.changed", time=time_text(secret.changed)))
    return "  ".join(parts)
