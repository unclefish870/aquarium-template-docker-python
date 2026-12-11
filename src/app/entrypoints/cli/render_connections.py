"""Human output of the connection and webhook commands (UI-20)."""

from app.entrypoints.cli.units import time_text
from app.modules.connections import (
    ConnectionCheck,
    ConnectionList,
    ConnectionReport,
    ConnectionSummary,
    DeliverySummary,
    WebhookDetails,
    WebhookList,
    WebhookReport,
    WebhookSummary,
)
from app.platform.i18n import Translator


def render_connection_list(connections: ConnectionList, t: Translator) -> list[str]:
    """`dir connection`: one line per connection, then any `multiple` needs; never a secret."""
    if (
        not connections.connections
        and not connections.offer.needs
        and not connections.offer.orphaned
    ):
        return [t.text("connections.none")]
    lines = [_connection_line(c, t) for c in connections.connections] or [
        t.text("connections.none_set_up")
    ]
    if connections.offer.needs:
        names = ", ".join(need.name for need in connections.offer.needs)
        lines.append(t.text("connections.offered_needs", needs=names))
    if connections.offer.orphaned:
        names = ", ".join(connections.offer.orphaned)
        lines.append(t.text("connections.orphaned", connections=names))
    return lines


def render_connection_check(check: ConnectionCheck, t: Translator) -> list[str]:
    """`type connection`: the need, its values and ways to sign in, and whether it answers now."""
    c = check.connection
    ways = ", ".join(t.text(f"connections.auth.{a}") for a in c.auth_offered)
    offered = "  " + t.text("connections.offered", ways=ways)
    lines = [_connection_line(c, t), "  " + c.purpose, offered]
    if check.reachable is None:
        lines.append(t.text("connections.not_ready"))
    elif check.reachable:
        lines.append(t.text("connections.reachable", status=check.status, ms=check.ms))
    else:
        lines.append(
            t.text("connections.unreachable", status=check.status or "-", reason=_reason(check, t))
        )
    return lines


def render_connection(report: ConnectionReport, t: Translator, action: str) -> list[str]:
    """`new/edit/del connection`, `edit connection-secret`: what was done, or would be."""
    kind = "deleted_instance" if action == "deleted" and report.connection.multiple else action
    key = f"connections.{kind}" if report.changed else f"connections.would_{kind}"
    return [t.text(key, connection=report.connection.name), _connection_line(report.connection, t)]


def render_webhook_list(webhooks: WebhookList, t: Translator) -> list[str]:
    """`dir webhook`: one line per webhook, then the events a new one may get."""
    lines = [_webhook_line(w, t) for w in webhooks.webhooks] or [t.text("webhooks.none")]
    lines.append(t.text("webhooks.offered", events=", ".join(webhooks.offer.events)))
    return lines


def render_webhook_details(details: WebhookDetails, t: Translator) -> list[str]:
    """`type webhook`: the webhook and its newest deliveries."""
    lines = [_webhook_line(details.webhook, t)]
    lines += ["  " + _delivery_line(d, t) for d in details.deliveries] or [
        "  " + t.text("webhooks.no_deliveries")
    ]
    return lines


def render_webhook(report: WebhookReport, t: Translator, action: str) -> list[str]:
    """`new webhook`, `del webhook`, `run webhook`: what was done, and the secret once."""
    key = f"webhooks.{action}" if report.changed else f"webhooks.would_{action}"
    lines = [t.text(key, webhook=report.webhook.name), _webhook_line(report.webhook, t)]
    if report.secret is not None:
        lines += [t.text("webhooks.once"), "  " + report.secret, t.text("webhooks.verify")]
    if report.delivery is not None:
        lines.append(t.text("webhooks.delivery", delivery=report.delivery))
    return lines


def _connection_line(c: ConnectionSummary, t: Translator) -> str:
    title = f"{c.name} ({c.need})" if c.multiple else c.name
    if not c.set_up:
        return f"{title}  {t.text('connections.not_set_up')}"
    parts = [title, c.base_url or "", t.text(f"connections.auth.{c.auth}")]
    if c.header:
        parts.append(c.header)
    parts.append(t.text(f"connections.secret.{c.secret}"))
    if c.without_tls:
        parts.append(t.text("connections.without_tls"))
    if c.kind == "sftp" and c.host_key is None:
        parts.append(t.text("connections.host_key_missing"))
    return "  ".join(parts)


def _webhook_line(w: WebhookSummary, t: Translator) -> str:
    parts = [w.name, w.url, ", ".join(w.events)]
    if w.without_tls:
        parts.append(t.text("connections.without_tls"))
    parts.append(t.text("webhooks.counts", waiting=w.waiting, failed=w.failed))
    if w.last_delivered is not None:
        parts.append(t.text("webhooks.last", time=time_text(w.last_delivered)))
    return "  ".join(parts)


def _delivery_line(d: DeliverySummary, t: Translator) -> str:
    parts = [time_text(d.created), d.event, t.text(f"webhooks.state.{d.state}")]
    parts.append(t.text("webhooks.attempts", attempts=d.attempts))
    if d.status is not None:
        parts.append(f"HTTP {d.status}")
    if d.next_try is not None:
        parts.append(t.text("webhooks.next", time=time_text(d.next_try)))
    return "  ".join(parts)


def _reason(check: ConnectionCheck, t: Translator) -> str:
    """Why the service did not answer as expected, in the words of its error."""
    key = f"error.{check.error}"
    if not check.error or not t.has(key):
        return ""
    given = {"connection": check.connection.name, "status": check.status or "-", "reason": ""}
    return t.text(key, **given, address="", most="")
