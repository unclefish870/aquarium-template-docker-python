"""`dir event` and `type error` against a fake: times, levels, pages, unknown IDs (LOG-09)."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.entrypoints.cli.render_events import render_error, render_event_list
from app.kernel.errors import InvocationError, NotFoundError
from app.modules.system import ErrorDetails, EventEntry, EventList, ShowError, ShowEvents
from app.modules.system.domain.events import at_least, moment
from app.platform.i18n import Translator

NOW = datetime(2026, 11, 14, 12, tzinfo=UTC)


class ListedEvents:
    """The event table as a list, oldest first."""

    def __init__(self, entries: Sequence[EventEntry], tracebacks: dict[int, str] | None = None):
        self.entries_ = list(entries)
        self.tracebacks = tracebacks or {}
        self.asked: dict[str, object] = {}

    def entries(  # noqa: PLR0913 - as the port
        self,
        *,
        limit: int | None,
        before: int | None = None,
        levels: tuple[str, ...] | None = None,
        event: str | None = None,
        error_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Sequence[EventEntry]:
        self.asked = {"levels": levels, "since": since, "until": until, "error_id": error_id}
        found = [
            e
            for e in reversed(self.entries_)
            if (before is None or e.id < before)
            and (levels is None or e.level in levels)
            and event in {None, e.event}
            and (error_id is None or (e.error_id or "").upper() == error_id.upper())
            and (since is None or e.at >= since)
            and (until is None or e.at < until)
        ]
        return found if limit is None else found[:limit]

    def error(self, error_id: str) -> ErrorDetails | None:
        for e in reversed(self.entries_):
            if e.error_id is not None and e.error_id.upper() == error_id.upper():
                return ErrorDetails(
                    e.id, e.at, e.level, e.event, e.error_id, e.fields, self.tracebacks.get(e.id)
                )
        return None


def _entry(number: int, level: str = "warning", hours: int = 0, **fields: str) -> EventEntry:
    error_id = f"E-{number:04X}" if level in {"error", "critical"} else None
    return EventEntry(number, NOW - timedelta(hours=hours), level, "x_happened", error_id, fields)


def test_dir_event_shows_the_newest_first_in_pages() -> None:
    show = ShowEvents(ListedEvents([_entry(n) for n in range(1, 6)]), lambda: NOW)
    first = show(limit=2)
    assert [e.id for e in first.events] == [5, 4]
    second = show(limit=2, after=first.next)
    assert [e.id for e in second.events] == [3, 2]
    last = show(limit=2, after=second.next)
    assert ([e.id for e in last.events], last.next) == ([1], None)


def test_a_level_means_that_level_and_above() -> None:
    log = ListedEvents([_entry(1, "info"), _entry(2), _entry(3, "error"), _entry(4, "critical")])
    show = ShowEvents(log, lambda: NOW)
    assert [e.id for e in show(level="error").events] == [4, 3]
    assert log.asked["levels"] == ("error", "critical")
    assert [e.id for e in show(level="info").events] == [4, 3, 2, 1]
    assert at_least("warning") == ("warning", "error", "critical")


def test_since_and_until_take_a_span_back_or_a_time() -> None:
    log = ListedEvents([_entry(1, hours=30), _entry(2, hours=5), _entry(3, hours=1)])
    show = ShowEvents(log, lambda: NOW)
    assert [e.id for e in show(since="12h").events] == [3, 2]
    assert [e.id for e in show(since="2d", until="2h").events] == [2, 1]
    assert [e.id for e in show(since="2026-11-14T08:30+00:00").events] == [3]
    assert log.asked["since"] == datetime(2026, 11, 14, 8, 30, tzinfo=UTC)


def test_an_error_id_is_found_in_any_case() -> None:
    show = ShowEvents(ListedEvents([_entry(1, "error"), _entry(2, "error")]), lambda: NOW)
    assert [e.id for e in show(error_id=" e-0002 ").events] == [2]


@pytest.mark.parametrize("text", ["yesterday", "12", "h12", "12 hours", "-3d", "2026-13-01", ""])
def test_a_time_that_is_none_is_refused_with_its_option(text: str) -> None:
    show = ShowEvents(ListedEvents([]), lambda: NOW)
    with pytest.raises(InvocationError) as refused:
        show(until=text)
    assert refused.value.message_key == "since_invalid"
    assert refused.value.params == {"argument": "until", "time": text}


@given(st.integers(0, 10**9 - 1), st.sampled_from("mhd"))
def test_every_span_counts_back_from_now_or_is_refused(count: int, unit: str) -> None:
    span = {"m": timedelta(minutes=count), "h": timedelta(hours=count), "d": timedelta(days=count)}
    try:
        expected = NOW - span[unit]
    except OverflowError:  # farther back than any calendar
        with pytest.raises(InvocationError):
            moment(f"{count}{unit}", NOW, "since")
    else:
        assert moment(f"{count}{unit}", NOW, "since") == expected


@given(
    st.datetimes(min_value=datetime(1970, 1, 2), max_value=datetime(2999, 12, 31)),
    st.one_of(st.none(), st.integers(-14 * 60, 14 * 60)),
)
def test_every_iso_time_is_read_with_its_zone_or_as_local_time(
    when: datetime, minutes: int | None
) -> None:
    zone = None if minutes is None else timezone(timedelta(minutes=minutes))
    given_time = when.replace(tzinfo=zone)
    found = moment(given_time.isoformat(), NOW, "since")
    assert found.tzinfo is not None
    assert found == (given_time if zone is not None else given_time.astimezone())


def test_type_error_shows_the_error_with_its_traceback() -> None:
    log = ListedEvents(
        [_entry(1, "error", detail="disk full"), _entry(2)], {1: "Traceback ...\nOSError: x"}
    )
    found = ShowError(log)(" e-0001")
    assert (found.error_id, found.traceback) == ("E-0001", "Traceback ...\nOSError: x")
    assert found.fields == {"detail": "disk full"}


def test_type_error_of_an_unknown_id_is_not_found() -> None:
    with pytest.raises(NotFoundError) as refused:
        ShowError(ListedEvents([_entry(1)]))("E-FFFF")
    assert (refused.value.message_key, refused.value.params) == (
        "error_unknown",
        {"given": "E-FFFF"},
    )


def test_the_cli_shows_one_line_per_event_and_the_traceback_as_a_block() -> None:
    texts = {"events.none": "none", "events.traceback": "Traceback:", "events.no_traceback": "-"}
    t = Translator({"en": texts}, "en")
    entry = _entry(1, "error", detail="two\nlines")
    (line,) = render_event_list(EventList((entry,)), t)
    assert line.endswith("  error  x_happened  E-0001  detail=two\\nlines")
    assert render_event_list(EventList(()), t) == ["none"]
    details = ErrorDetails(1, NOW, "error", "x_happened", "E-0001", {"exc_type": "OSError"}, "A\nB")
    assert render_error(details, t)[1:] == ["    exc_type=OSError", "Traceback:", "    A", "    B"]
    assert render_error(ErrorDetails(1, NOW, "error", "x", "E-0001", {}), t)[-1] == "-"
