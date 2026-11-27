"""Use cases `type layout`, `edit layout` and `del layout`, and the layouts in preference documents.

Block `dashboard` (UI-14). The view stores where the user put the tiles of a dashboard: every
account its own (`--user <itself>`), administrators and the terminal any account's. A change names
the version it was made on, which the API takes from `If-Match`; one made on an older reading is
refused (`ChangedMeanwhileError`), so that two tabs never overwrite each other unseen. The CLI may
leave the version out. Every change is in the audit log, as every changing command (LOG-14).

The layouts travel with the account's preferences (FMT-07): `export preference` writes them into
the document, `import preference` replaces them, and deleting the account removes them
(`AccountLayouts`).
"""

from collections.abc import Callable, Mapping

from app.kernel.errors import (
    ChangedMeanwhileError,
    DomainError,
    InvocationError,
    NotAllowedError,
    NotFoundError,
)
from app.kernel.requester import Requester
from app.modules.dashboard.application.ports.layout_store import LayoutStore
from app.modules.dashboard.domain.layout import (
    Dashboard,
    LayoutReport,
    Layouts,
    as_json,
    dashboard_name,
    dashboards_of,
    places_of,
)


class ShowLayout:
    """`type layout [--user <account>]`: the layouts of an account's dashboards, with their version.

    Args:
        store: The layouts.
        exists: Whether an account of this name exists.
    """

    def __init__(self, store: LayoutStore, exists: Callable[[str], bool]) -> None:
        self._store = store
        self._exists = exists

    def __call__(self, *, user: str | None = None, requester: Requester) -> LayoutReport:
        """Returns the layouts.

        Raises:
            NotAllowedError: An account that is no administrator names another one.
            InvocationError: The terminal names no account.
            NotFoundError: There is no such account.
        """
        account = _account(user, requester, self._exists)
        return LayoutReport.of(self._store.layouts(account))


class EditLayout:
    """`edit layout <dashboard> <places> [--user <account>]`: where one dashboard's tiles stand.

    Args:
        store: The layouts.
        exists: Whether an account of this name exists.
        read_json: Reads the places' JSON (FMT-12).
    """

    def __init__(
        self,
        store: LayoutStore,
        exists: Callable[[str], bool],
        read_json: Callable[[str], object],
    ) -> None:
        self._store = store
        self._exists = exists
        self._read_json = read_json

    def __call__(  # noqa: PLR0913 - the command's arguments
        self,
        dashboard: str,
        places: str,
        *,
        user: str | None = None,
        version: int | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> LayoutReport:
        """Sets the layout of one dashboard; the others stay as they are.

        Args:
            dashboard: The dashboard's name.
            places: The places as JSON: a list of `{"id", "x", "y", "w", "h"}`.
            user: Whose layout; the account that asks without one.
            version: The version the caller read; `None` for none (the CLI).
            requester: Who asks.
            dry_run: Check only.

        Raises:
            DomainError: `layout_invalid` or `layout_name_invalid`, with what is wrong.
            ChangedMeanwhileError: The layouts have another version than `version`.
            NotAllowedError: An account that is no administrator names another one.
            InvocationError: The terminal names no account.
            NotFoundError: There is no such account.
        """
        name = dashboard_name(dashboard)
        try:
            given = self._read_json(places)
        except ValueError as error:
            raise _no_json(str(error)) from error
        layout = Dashboard(name, places_of(given))
        account = _account(user, requester, self._exists)
        now = _current(self._store.layouts(account), version)
        if now.of(name) == layout or dry_run:
            return LayoutReport.of(now)
        kept = self._store.keep(account, now.with_dashboard(layout), now.version)
        return LayoutReport.of(kept, changed=True)


class DeleteLayout:
    """`del layout <dashboard> [--user <account>]`: the tiles of one dashboard in their order again.

    Args:
        store: The layouts.
        exists: Whether an account of this name exists.
    """

    def __init__(self, store: LayoutStore, exists: Callable[[str], bool]) -> None:
        self._store = store
        self._exists = exists

    def __call__(
        self,
        dashboard: str,
        *,
        user: str | None = None,
        version: int | None = None,
        requester: Requester,
        dry_run: bool = False,
    ) -> LayoutReport:
        """Removes the layout of one dashboard; one without a layout is fine.

        Raises:
            DomainError: `layout_name_invalid`.
            ChangedMeanwhileError: The layouts have another version than `version`.
            NotAllowedError: An account that is no administrator names another one.
            InvocationError: The terminal names no account.
            NotFoundError: There is no such account.
        """
        name = dashboard_name(dashboard)
        account = _account(user, requester, self._exists)
        now = _current(self._store.layouts(account), version)
        if now.of(name) is None or dry_run:
            return LayoutReport.of(now)
        kept = self._store.keep(account, now.without(name), now.version)
        return LayoutReport.of(kept, changed=True)


class AccountLayouts:
    """The layouts as a document of an account's preferences (FMT-07), and gone with the account.

    The section `layouts` of a preference document holds them as `as_json` writes them.

    Args:
        store: The layouts.
    """

    section = "layouts"

    def __init__(self, store: LayoutStore) -> None:
        self._store = store

    def exported(self, account: str) -> Mapping[str, object] | None:
        """The account's layouts for its document; `None` while it keeps none."""
        layouts = self._store.layouts(account)
        return as_json(layouts.dashboards) if layouts.dashboards else None

    def check(self, given: object) -> None:
        """Refuses a document's layouts that this version cannot keep.

        Raises:
            DomainError: `layout_invalid` or `layout_name_invalid`, with what is wrong.
        """
        dashboards_of(given)

    def replace(self, account: str, given: object) -> bool:
        """Replaces the account's layouts with a document's; whether they changed.

        Raises:
            DomainError: `layout_invalid` or `layout_name_invalid`, with what is wrong.
        """
        dashboards = dashboards_of(given)
        now = self._store.layouts(account)
        if now.dashboards == dashboards:
            return False
        self._store.keep(account, dashboards, now.version)
        return True

    def forget(self, account: str) -> None:
        """Removes the account's layouts, when it is deleted."""
        self._store.forget(account)


def _account(user: str | None, requester: Requester, exists: Callable[[str], bool]) -> str:
    """Whose layouts: the account named, or the one that asks.

    Raises:
        InvocationError: The terminal names none.
        NotAllowedError: An account that is no administrator names another one.
        NotFoundError: There is no such account.
    """
    if user is None:
        if requester.account is None:
            raise InvocationError("layout_needs_user")
        return requester.account
    if not requester.admin and user != requester.account:
        raise NotAllowedError("not_allowed")
    if user != requester.account and not exists(user):
        raise NotFoundError("account_unknown", user=user)
    return user


def _current(layouts: Layouts, version: int | None) -> Layouts:
    """The layouts, once the version the caller read is theirs.

    Raises:
        ChangedMeanwhileError: It is another.
    """
    if version is not None and version != layouts.version:
        raise ChangedMeanwhileError("changed_meanwhile", version=version, current=layouts.version)
    return layouts


def _no_json(detail: str) -> DomainError:
    return DomainError("layout_invalid", detail=f"no JSON: {detail}"[:200])
