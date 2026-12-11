"""The settings of the connections (FMT-05): section `connections` of app_config.yaml."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from app.kernel.settings import Positive


@dataclass(frozen=True, slots=True)
class NeedSettings:
    """A service the program calls, as the agent wrote it when building the program (UI-20).

    Attributes:
        purpose: What the program does with it, in one sentence.
        auth: The ways it may sign in: `none`, `bearer`, `header`, `basic`; for SFTP
            `password`, `key`.
        probe: The path below the base address that tells whether it answers.
        multiple: Whether administrators may create several named connections for this need
            (`new connection <name> --need <need>`); `False` for one fixed service.
        kind: `http` for a service with an HTTP API; `webdav` or `sftp` for a file server the
            file gateway reaches (an entry of `external_paths` names it); a file server is never
            `multiple`, and SFTP signs in with `password` or `key`.
    """

    purpose: str
    auth: tuple[str, ...]
    probe: str
    multiple: bool = False
    kind: Literal["http", "webdav", "sftp"] = "http"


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
