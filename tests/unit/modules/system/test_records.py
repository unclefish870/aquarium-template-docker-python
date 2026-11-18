"""`dir audit` and `dir metric` against fakes: filters and pages (LOG-13, LOG-14, CLI-06)."""

from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from app.kernel.changes import Change
from app.kernel.errors import InvocationError
from app.modules.system import (
    AuditRecord,
    AuditWay,
    MetricName,
    MetricSeries,
    ShowAudit,
    ShowMetrics,
)

AT = datetime(2026, 11, 3, 18, tzinfo=UTC)


class ListedAudit:
    """The audit log as a list, oldest first."""

    def __init__(self, records: Sequence[AuditRecord]) -> None:
        self.records = list(records)
        self.asked: dict[str, object] = {}

    def entries(  # noqa: PLR0913 - as the port
        self,
        *,
        limit: int | None,
        before: int | None = None,
        command: str | None = None,
        actor: str | None = None,
        way: AuditWay | None = None,
        access: str | None = None,
    ) -> Sequence[AuditRecord]:
        self.asked = {"command": command, "actor": actor, "way": way, "access": access}
        found = [
            r
            for r in reversed(self.records)
            if (before is None or r.id < before)
            and command in {None, r.command}
            and actor in {None, r.actor}
            and way in {None, r.way}
            and access in {None, r.access}
        ]
        return found if limit is None else found[:limit]


def _record(number: int, command: str = "set", actor: str | None = "anna") -> AuditRecord:
    changes = (Change("log.level", "info", "debug"),) if command == "set" else ()
    return AuditRecord(number, AT, actor, "web", command, {"key": "log.level"}, 0, None, changes)


def test_dir_audit_shows_the_newest_first_in_pages() -> None:
    show = ShowAudit(ListedAudit([_record(n) for n in range(1, 6)]))
    first = show(limit=2)
    assert [e.id for e in first.entries] == [5, 4]
    second = show(limit=2, after=first.next)
    assert [e.id for e in second.entries] == [3, 2]
    last = show(limit=2, after=second.next)
    assert ([e.id for e in last.entries], last.next) == ([1], None)
    assert show().entries[-1].changes == (Change("log.level", "info", "debug"),)


def test_dir_audit_names_the_command_by_its_words_or_its_key() -> None:
    trail = ListedAudit([_record(1, "del_user"), _record(2, "new_two-factor", None)])
    show = ShowAudit(trail)
    assert [e.id for e in show(command="del user").entries] == [1]
    assert [e.id for e in show(command="new two-factor").entries] == [2]
    assert [e.id for e in show(command="del_user", user="anna", via="web").entries] == [1]
    assert trail.asked == {"command": "del_user", "actor": "anna", "way": "web", "access": None}
    assert show(access="n8n").entries == ()  # aquarium:block external-access
    assert trail.asked["access"] == "n8n"  # aquarium:block external-access


def test_dir_audit_refuses_a_cursor_of_another_list() -> None:
    with pytest.raises(InvocationError):
        ShowAudit(ListedAudit([]))(after="not a cursor")


class ListedMetrics:
    def __init__(self, series: Sequence[MetricSeries]) -> None:
        self._series = series

    def series(self) -> Sequence[MetricSeries]:
        return self._series


def _series(series: MetricName, **labels: str) -> MetricSeries:
    return MetricSeries(series, labels, 2, 30.0, 20.0)


def test_dir_metric_sorts_by_name_and_labels_and_pages() -> None:
    show = ShowMetrics(
        ListedMetrics(
            [
                _series("web_vital", name="LCP", rating="good"),
                _series("request", route="api/v1/status", method="GET", status="200"),
                _series("web_vital", name="CLS", rating="good"),
                _series("sqlite_commit", process="web"),
            ]
        )
    )
    first = show(limit=3)
    assert [(s.name, s.labels.get("name")) for s in first.series] == [
        ("request", None),
        ("sqlite_commit", None),
        ("web_vital", "CLS"),
    ]
    rest = show(limit=3, after=first.next)
    assert ([s.labels["name"] for s in rest.series], rest.next) == (["LCP"], None)
    assert [s.labels["name"] for s in show(name="web_vital").series] == ["CLS", "LCP"]
