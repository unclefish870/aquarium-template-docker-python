"""The settings of the connections (FMT-05): section `connections` of app_config.yaml."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from app.kernel.settings import Positive


@dataclass(frozen=True, slots=True)
class NeedSettings:
    """A service the program calls, as the agent wrote it when building the program (UI-20).

    Attributes:
        purpose: What the program does with it, in one sentence.
        auth: The ways it may sign in: `none`, `bearer`, `header`, `basic`.
        probe: The path below the base address that tells whether it answers.
    """

    purpose: str
    auth: tuple[str, ...]
    probe: str


@dataclass(frozen=True, slots=True)
class ConnectionsSettings:
    """The services the program calls, and what its webhooks may send.

    Attributes:
        needs: The services, by name.
        webhook_events: The events a webhook may get; nothing else ever leaves through one.
        deliveries_keep_days: How long ended deliveries of webhooks stay (DAT-17).
    """

    needs: Mapping[str, NeedSettings] = field(hash=False)
    webhook_events: tuple[str, ...]
    deliveries_keep_days: Positive
