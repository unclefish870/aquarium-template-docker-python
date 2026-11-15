"""Human output of the access commands (block `external-access`, UI-18)."""

from app.entrypoints.cli.units import time_text
from app.modules.accounts.accesses import AccessList, AccessReport, AccessSummary
from app.platform.i18n import Translator


def render_access_list(accesses: AccessList, t: Translator) -> list[str]:
    """`dir access`: one line per access, then the roles a new one may have.

    Args:
        accesses: The result of `dir access`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = [_line(a, t) for a in accesses.accesses] or [t.text("accesses.none")]
    roles = accesses.offer.roles
    if roles:
        lines.append(t.text("accesses.roles", roles=", ".join(r.name for r in roles)))
    else:
        lines.append(t.text("accesses.no_roles"))
    return lines


def render_access(report: AccessReport, t: Translator, action: str) -> list[str]:
    """`new access`, `del access`: what was done, or would be, and the token or secret once.

    Args:
        report: The result.
        t: The texts.
        action: `created` or `deleted`.

    Returns:
        The lines for stdout.
    """
    access = report.access
    key = f"accesses.{action}" if report.changed else f"accesses.would_{action}"
    lines = [t.text(key, access=access.name, user=access.user), _line(access, t)]
    if report.token is not None:
        lines += [t.text("accesses.once"), "  " + t.text("accesses.token_line", token=report.token)]
    if report.client_id is not None and report.secret is not None:
        lines += [
            t.text("accesses.once"),
            "  " + t.text("accesses.client_line", client_id=report.client_id),
            "  " + t.text("accesses.secret_line", secret=report.secret),
            t.text("accesses.token_url"),
        ]
    return lines


def _line(access: AccessSummary, t: Translator) -> str:
    """Name, user, kind, role, creation, last use and expiry; "never" written out (UI-18).

    An MCP connection names the address its client came by, if an administrator allowed it so.
    """
    if access.expires is None:
        expiry = t.text("accesses.never")
    elif access.expired:
        expiry = t.text("accesses.expired", time=time_text(access.expires))
    else:
        expiry = t.text("accesses.expires", time=time_text(access.expires))
    used = (
        t.text("accesses.used", time=time_text(access.last_used))
        if access.last_used is not None
        else t.text("accesses.unused")
    )
    parts = [
        f"{access.user}/{access.name}",
        t.text(f"accesses.{access.kind.value}"),
        *([] if access.origin is None else [t.text("accesses.origin", origin=access.origin)]),
        t.text("accesses.role", role=access.role),
        t.text("accesses.created_at", time=time_text(access.created)),
        used,
        expiry,
    ]
    return "  ".join(parts)
