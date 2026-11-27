"""The layouts of the dashboards: own account, versions, checks, the preference document (UI-14)."""

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import (
    ChangedMeanwhileError,
    DomainError,
    InvocationError,
    NotAllowedError,
    NotFoundError,
)
from app.kernel.requester import TERMINAL, Requester
from app.modules.dashboard import (
    AccountLayouts,
    Dashboard,
    DeleteLayout,
    EditLayout,
    LayoutReport,
    Place,
    ShowLayout,
)
from app.modules.dashboard.domain.layout import COLUMNS, MOST_TILES, dashboards_of, places_of
from fakes.dashboard import InMemoryLayouts

ADA = Requester("ada", "operate", frozenset())
ADMIN = Requester("root", "admin")
ACCOUNTS = {"ada", "bob", "root"}
JOBS = {"id": "jobs", "x": 0, "y": 0, "w": 6, "h": 2}
MEMORY = {"id": "memory", "x": 6, "y": 0, "w": 6, "h": 3}


@pytest.fixture
def store() -> InMemoryLayouts:
    return InMemoryLayouts()


def _edit(store: InMemoryLayouts) -> EditLayout:
    return EditLayout(store, ACCOUNTS.__contains__, json.loads)


def test_an_account_stores_and_reads_its_own_layout(store: InMemoryLayouts) -> None:
    report = _edit(store)("workbench", json.dumps([JOBS, MEMORY]), requester=ADA)
    workbench = Dashboard("workbench", (Place("jobs", 0, 0, 6, 2), Place("memory", 6, 0, 6, 3)))
    assert report == LayoutReport("ada", 1, (workbench,), changed=True)
    assert ShowLayout(store, ACCOUNTS.__contains__)(requester=ADA) == LayoutReport(
        "ada", 1, (workbench,)
    )


def test_one_dashboard_changes_and_the_others_stay(store: InMemoryLayouts) -> None:
    edit = _edit(store)
    edit("workbench", json.dumps([JOBS]), requester=ADA)
    edit("overview", json.dumps([MEMORY]), requester=ADA)
    report = edit("workbench", json.dumps([MEMORY]), requester=ADA)
    assert [(d.name, [p.id for p in d.places]) for d in report.dashboards] == [
        ("overview", ["memory"]),
        ("workbench", ["memory"]),
    ]
    assert report.version == 3


def test_the_same_layout_again_changes_nothing(store: InMemoryLayouts) -> None:
    edit = _edit(store)
    edit("workbench", json.dumps([JOBS]), requester=ADA)
    report = edit("workbench", json.dumps([JOBS]), requester=ADA, version=1)
    assert (report.version, report.changed) == (1, False)


def test_a_change_on_an_older_version_is_refused(store: InMemoryLayouts) -> None:
    edit = _edit(store)
    edit("workbench", json.dumps([JOBS]), requester=ADA, version=0)
    with pytest.raises(ChangedMeanwhileError) as raised:
        edit("workbench", json.dumps([MEMORY]), requester=ADA, version=0)
    assert raised.value.params == {"version": 0, "current": 1}
    with pytest.raises(ChangedMeanwhileError):
        DeleteLayout(store, ACCOUNTS.__contains__)("workbench", requester=ADA, version=0)


def test_a_dry_run_checks_and_keeps_nothing(store: InMemoryLayouts) -> None:
    report = _edit(store)("workbench", json.dumps([JOBS]), requester=ADA, dry_run=True)
    assert (report.version, report.dashboards, report.changed) == (0, (), False)
    with pytest.raises(DomainError):
        _edit(store)("workbench", "[{}]", requester=ADA, dry_run=True)


def test_del_puts_one_dashboard_back_and_the_last_one_removes_the_record(
    store: InMemoryLayouts,
) -> None:
    edit, delete = _edit(store), DeleteLayout(store, ACCOUNTS.__contains__)
    edit("workbench", json.dumps([JOBS]), requester=ADA)
    edit("overview", json.dumps([JOBS]), requester=ADA)
    report = delete("workbench", requester=ADA, version=2)
    assert ([d.name for d in report.dashboards], report.version, report.changed) == (
        ["overview"],
        3,
        True,
    )
    assert delete("workbench", requester=ADA).changed is False  # none there: fine
    assert delete("overview", requester=ADA) == LayoutReport("ada", 0, (), changed=True)
    assert store.kept == {}


def test_only_administrators_and_the_terminal_name_another_account(
    store: InMemoryLayouts,
) -> None:
    show = ShowLayout(store, ACCOUNTS.__contains__)
    with pytest.raises(NotAllowedError):
        show(user="bob", requester=ADA)
    assert show(user="ada", requester=ADA).account == "ada"
    assert show(user="bob", requester=ADMIN).account == "bob"
    assert _edit(store)("workbench", "[]", user="bob", requester=TERMINAL).account == "bob"
    with pytest.raises(NotFoundError):
        show(user="nobody", requester=ADMIN)
    with pytest.raises(InvocationError):
        show(requester=TERMINAL)


@pytest.mark.parametrize(
    "places",
    [
        "no json",
        "{}",
        json.dumps([{**JOBS, "x": 7}]),  # beyond the 12 columns
        json.dumps([{**JOBS, "w": 0}]),
        json.dumps([{**JOBS, "y": -1}]),
        json.dumps([{**JOBS, "h": 1.5}]),
        json.dumps([{**JOBS, "w": True}]),
        json.dumps([{**JOBS, "id": ""}]),
        json.dumps([{**JOBS, "id": "a b"}]),
        json.dumps([{**JOBS, "extra": 1}]),
        json.dumps([JOBS, JOBS]),
        json.dumps([{**JOBS, "id": f"t{n}"} for n in range(MOST_TILES + 1)]),
    ],
)
def test_a_layout_the_grid_cannot_hold_is_refused(store: InMemoryLayouts, places: str) -> None:
    with pytest.raises(DomainError) as raised:
        _edit(store)("workbench", places, requester=ADA)
    assert raised.value.message_key == "layout_invalid"
    assert store.kept == {}


@pytest.mark.parametrize("name", ["", "Workbench", "a b", "1st", "x" * 65])
def test_a_dashboard_needs_a_lowercase_name(store: InMemoryLayouts, name: str) -> None:
    with pytest.raises(DomainError) as raised:
        _edit(store)(name, "[]", requester=ADA)
    assert raised.value.message_key == "layout_name_invalid"


def test_the_places_keep_their_order_and_the_dashboards_go_by_name() -> None:
    assert [p.id for p in places_of([MEMORY, JOBS])] == ["memory", "jobs"]
    assert [d.name for d in dashboards_of({"b": [], "a": [JOBS]})] == ["a", "b"]


json_values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers(-3, 20)
    | st.floats(allow_nan=False)
    | st.text(max_size=4),
    lambda inner: (
        st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=3), inner, max_size=5)
    ),
    max_leaves=20,
)
place_like = st.fixed_dictionaries(
    {
        "id": st.text(max_size=5),
        "x": st.integers(-1, 13),
        "y": st.integers(-1, 3),
        "w": st.integers(-1, 13),
        "h": st.integers(-1, 3),
    }
)


@given(json_values | st.lists(place_like, max_size=4))
def test_any_json_is_kept_inside_the_grid_or_refused(given_places: object) -> None:
    """QUA-12: a layout from a document or the API is a valid one, or refused with its reason."""
    try:
        places = places_of(given_places)
    except DomainError as error:
        assert error.message_key == "layout_invalid"
        return
    assert len({p.id for p in places}) == len(places)
    for place in places:
        assert place.x >= 0 and place.w >= 1 and place.x + place.w <= COLUMNS
        assert place.y >= 0 and place.h >= 1


@given(st.dictionaries(st.text(max_size=4), json_values, max_size=3) | json_values)
def test_any_document_holds_valid_dashboards_or_is_refused(given_layouts: object) -> None:
    try:
        dashboards = dashboards_of(given_layouts)
    except DomainError as error:
        assert error.message_key in {"layout_invalid", "layout_name_invalid"}
        return
    assert [d.name for d in dashboards] == sorted(d.name for d in dashboards)


# -- with the account's preferences (FMT-07) ----------------------------------------------------


def test_the_layouts_travel_with_the_preferences(store: InMemoryLayouts) -> None:
    layouts = AccountLayouts(store)
    assert layouts.section == "layouts"
    assert layouts.exported("ada") is None
    _edit(store)("workbench", json.dumps([JOBS]), requester=ADA)
    exported = layouts.exported("ada")
    assert exported == {"workbench": [JOBS]}
    assert layouts.replace("bob", exported) is True
    assert layouts.replace("bob", exported) is False  # the same again
    assert store.layouts("bob").dashboards == store.layouts("ada").dashboards
    layouts.forget("ada")
    assert store.layouts("ada").version == 0


def test_layouts_a_document_cannot_hold_are_refused_before_anything_changes(
    store: InMemoryLayouts,
) -> None:
    layouts = AccountLayouts(store)
    wrongs: list[object] = [[JOBS], {"workbench": [{**JOBS, "x": 99}]}, {"Bad": []}]
    for wrong in wrongs:
        with pytest.raises(DomainError):
            layouts.check(wrong)
    layouts.check({"workbench": [JOBS]})
    assert store.kept == {}
