"""Where the tiles of a dashboard stand, per account (block `dashboard`, UI-14).

A layout is the place and size of each tile on a grid of `COLUMNS` columns: column and row of its
top left corner, its width and height in cells. An account keeps the layouts of all dashboards of
the program by their names, in one record with a version, so that a change made on an older
reading never overwrites a newer one (`ChangedMeanwhileError`). The view decides which tiles there
are; a place of a tile that is gone is the view's to drop.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.kernel.errors import DomainError

# The columns of the grid; the view uses the same number.
COLUMNS = 12
# Bounds of what one account keeps: far beyond any real dashboard, so that no record grows without
# end (DAT-17).
MOST_DASHBOARDS = 50
MOST_TILES = 200
MOST_ROWS = 10_000
# A dashboard's name, as the view names it; a tile's ID.
DASHBOARD = re.compile(r"[a-z][a-z0-9_-]{0,63}")
TILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


@dataclass(frozen=True, slots=True)
class Place:
    """Where one tile stands.

    Attributes:
        id: The tile, as the view names it.
        x: The column of its left edge, from 0.
        y: The row of its top edge, from 0.
        w: Its width in columns.
        h: Its height in rows.
    """

    id: str
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True, slots=True)
class Dashboard:
    """The layout of one dashboard.

    Attributes:
        name: The dashboard, for example `workbench`.
        places: Its tiles' places, in the order the view gave them.
    """

    name: str
    places: tuple[Place, ...]


@dataclass(frozen=True, slots=True)
class Layouts:
    """What an account keeps: the layouts of its dashboards, and their version.

    Attributes:
        account: Whose layouts.
        version: Counts every change; 0 while the account keeps none.
        dashboards: The layouts, by the dashboards' names in order.
    """

    account: str
    version: int = 0
    dashboards: tuple[Dashboard, ...] = ()

    def of(self, name: str) -> Dashboard | None:
        """The layout of one dashboard; `None` without one."""
        return next((one for one in self.dashboards if one.name == name), None)

    def with_dashboard(self, dashboard: Dashboard) -> tuple[Dashboard, ...]:
        """The dashboards with this one set, the others as they are, ordered by name."""
        others = [one for one in self.dashboards if one.name != dashboard.name]
        return tuple(sorted([*others, dashboard], key=lambda one: one.name))

    def without(self, name: str) -> tuple[Dashboard, ...]:
        """The dashboards without this one."""
        return tuple(one for one in self.dashboards if one.name != name)


@dataclass(frozen=True, slots=True)
class LayoutReport:
    """The result of `type layout`, `edit layout` and `del layout`.

    Attributes:
        account: Whose layouts.
        version: Their version now, which a change names to keep a newer one (`If-Match`).
        dashboards: The layouts, by the dashboards' names in order.
        changed: Whether the command changed them; `False` for `type`, a dry run, or a change
            to what was there already.
    """

    account: str
    version: int
    dashboards: tuple[Dashboard, ...]
    changed: bool = False

    @classmethod
    def of(cls, layouts: Layouts, *, changed: bool = False) -> LayoutReport:
        """The report of an account's layouts."""
        return cls(layouts.account, layouts.version, layouts.dashboards, changed)


def dashboard_name(name: str) -> str:
    """A dashboard's name as it is kept.

    Raises:
        DomainError: `layout_name_invalid`, no lowercase name of up to 64 characters.
    """
    if not DASHBOARD.fullmatch(name):
        raise DomainError("layout_name_invalid", name=name)
    return name


def places_of(given: object) -> tuple[Place, ...]:
    """The places of a layout as JSON gives them: a list of objects with `id`, `x`, `y`, `w`, `h`.

    Every tile once, inside the grid, at most `MOST_TILES`; what the grid cannot hold is refused,
    never put in bounds, so that a layout is kept as the view sent it.

    Raises:
        DomainError: `layout_invalid`, with what is wrong.
    """
    if not isinstance(given, list) or len(given) > MOST_TILES:
        raise _invalid(f"no list of at most {MOST_TILES} places")
    places: list[Place] = []
    for entry in given:
        place = _place(entry)
        if any(other.id == place.id for other in places):
            raise _invalid(f"the tile {place.id} twice")
        places.append(place)
    return tuple(places)


def dashboards_of(given: object) -> tuple[Dashboard, ...]:
    """The layouts as JSON gives them: an object of dashboards' names to their places.

    Raises:
        DomainError: `layout_invalid` or `layout_name_invalid`, with what is wrong.
    """
    if not isinstance(given, Mapping) or len(given) > MOST_DASHBOARDS:
        raise _invalid(f"no object of at most {MOST_DASHBOARDS} dashboards")
    found: list[Dashboard] = []
    for name, places in sorted(given.items(), key=lambda item: str(item[0])):
        found.append(Dashboard(dashboard_name(str(name)), places_of(places)))
    return tuple(found)


def as_json(dashboards: Sequence[Dashboard]) -> dict[str, list[dict[str, object]]]:
    """The layouts as JSON: an object of dashboards' names to their places."""
    return {
        one.name: [{"id": p.id, "x": p.x, "y": p.y, "w": p.w, "h": p.h} for p in one.places]
        for one in dashboards
    }


def _place(entry: object) -> Place:
    if not isinstance(entry, Mapping) or set(entry) != {"id", "x", "y", "w", "h"}:
        raise _invalid("a place has id, x, y, w and h, no more")
    tile, numbers = entry["id"], [entry[name] for name in ("x", "y", "w", "h")]
    if not isinstance(tile, str) or not TILE.fullmatch(tile):
        raise _invalid(f"no tile ID: {tile!r}"[:120])
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in numbers):
        raise _invalid(f"the tile {tile} has no whole numbers")
    x, y, w, h = numbers
    if not (x >= 0 and w >= 1 and x + w <= COLUMNS and y >= 0 and 1 <= h <= MOST_ROWS - y):
        raise _invalid(f"the tile {tile} lies outside the grid")
    return Place(tile, x, y, w, h)


def _invalid(detail: str) -> DomainError:
    return DomainError("layout_invalid", detail=detail)
