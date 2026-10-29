"""scripts/vue.py: serve ends with the dev server; the npm audit with its exceptions (SEC-13)."""

import datetime
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest

import vue


class _Serve:
    """A `serve` that ignores SIGTERM: waiting for it runs out until it is killed."""

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        self.killed = False
        self.signals: list[int] = []

    def poll(self) -> int | None:
        return -9 if self.killed else None

    def send_signal(self, number: int) -> None:
        self.signals.append(number)

    def wait(self, timeout: float | None = None) -> int:
        if not self.killed:
            raise subprocess.TimeoutExpired("serve", timeout or 0)
        return -9

    def kill(self) -> None:
        self.killed = True


def test_a_serve_that_does_not_stop_is_killed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    started: list[_Serve] = []

    def popen(*args: object, **kwargs: object) -> _Serve:
        started.append(_Serve(*args, **kwargs))
        return started[-1]

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(
        subprocess, "run", lambda *_args, **_kwargs: subprocess.CompletedProcess([], 0)
    )
    assert vue.dev(tmp_path) == 0
    assert started[0].signals
    assert started[0].killed


TODAY = datetime.date(2026, 10, 29)
DEEPMERGE = "GHSA-gcqx-w48m-w2h4"


def _report(severity: str = "low", advisory: str = DEEPMERGE) -> dict[str, Any]:
    """An `npm audit --json` report as npm 11 writes it: the advisory and what it comes through."""
    return {
        "auditReportVersion": 2,
        "vulnerabilities": {
            "deepmerge": {
                "severity": severity,
                "via": [
                    {
                        "name": "deepmerge",
                        "url": f"https://github.com/advisories/{advisory}",
                        "severity": severity,
                        "title": "prototype poisoning",
                    }
                ],
            },
            "workbox-build": {"severity": severity, "via": ["@rollup/plugin-node-resolve"]},
        },
    }


def _exception(review: datetime.date = TODAY) -> dict[str, Any]:
    return {"id": DEEPMERGE, "package": "deepmerge", "reason": "build only", "review": review}


def test_an_advisory_counts_once_with_its_id_whatever_it_comes_through() -> None:
    assert vue.advisories(_report()) == {DEEPMERGE: ("deepmerge", "low", "prototype poisoning")}


def test_a_low_advisory_with_an_exception_until_its_review_date_passes() -> None:
    assert vue.audit_problems(_report(), [_exception()], TODAY) == []


def test_an_advisory_without_an_exception_fails() -> None:
    other = "GHSA-aaaa-bbbb-cccc"
    problems = vue.audit_problems(_report(advisory=other), [], TODAY)
    assert problems == [f"{other} (deepmerge, low): prototype poisoning"]


def test_an_exception_never_covers_more_than_low() -> None:
    problems = vue.audit_problems(_report("moderate"), [_exception()], TODAY)
    assert problems == [f"{DEEPMERGE} (deepmerge) is moderate; an exception covers only low"]


def test_an_exception_after_its_review_date_fails() -> None:
    late = vue.audit_problems(_report(), [_exception(TODAY - datetime.timedelta(days=1))], TODAY)
    assert late == [f"{DEEPMERGE} (deepmerge): its review date 2026-10-28 has passed"]


def test_an_exception_npm_no_longer_reports_fails_so_that_the_list_stays_true() -> None:
    problems = vue.audit_problems({"vulnerabilities": {}}, [_exception()], TODAY)
    assert problems == [f"{DEEPMERGE}: no longer reported; remove its exception"]


def test_every_shipped_exception_names_its_reason_and_review_date() -> None:
    listed = tomllib.loads(vue.EXCEPTIONS.read_text(encoding="utf-8"))["exception"]
    for entry in listed:
        assert set(entry) == {"id", "package", "reason", "review"}, entry
        assert isinstance(entry["review"], datetime.date), entry
        assert entry["reason"].strip(), entry
