"""Public interface of the accesses from outside (ARC-04, UI-18, block `external-access`).

A file of its own, so that removing the block removes it whole and the core interface in
`__init__.py` names nothing of it.
"""

from app.modules.accounts.application.ports.access_store import AccessStore
from app.modules.accounts.application.use_cases.manage_accesses import (
    ClientConsent,
    ConnectClient,
    CreateAccess,
    ListAccesses,
    RevokeAccess,
)
from app.modules.accounts.domain.access import (
    CREATED_BY_COMMAND,
    DEFAULT_DAYS,
    MAX_DAYS,
    Access,
    AccessKind,
    AccessList,
    AccessOffer,
    AccessReport,
    AccessRole,
    AccessSummary,
    CreatedAccess,
    Door,
    Refusal,
)

__all__ = [
    "CREATED_BY_COMMAND",
    "DEFAULT_DAYS",
    "MAX_DAYS",
    "Access",
    "AccessKind",
    "AccessList",
    "AccessOffer",
    "AccessReport",
    "AccessRole",
    "AccessStore",
    "AccessSummary",
    "ClientConsent",
    "ConnectClient",
    "CreateAccess",
    "CreatedAccess",
    "Door",
    "ListAccesses",
    "Refusal",
    "RevokeAccess",
]
