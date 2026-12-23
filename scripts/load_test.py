"""Load test of a running program (QUA-14): correctness under load, times per kind.

    python3 load_test.py <base-url> --code <setup code> [--users 16] [--seconds 30]
                         [--limits x86_64=1.0,aarch64=2.0] [--report <file>]

`scripts/gates verify` and `full` run it in a container next to the image's `serve`
(tests/e2e/serve), so it uses the standard library only. Every virtual user signs in and then, until
the time is up, does what the Vue app does: polls the events with `after` and ETag, reads the status
and the job list, changes a setting with the version it read (`If-Match`) and now and then starts a
backup.

Checked strictly: no answer is 5xx, every answer is one of the expected ones (412 when another
user changed the setting first), no job ran twice or failed, no event was lost (one
`backup_created` per backup job), and `/metrics` counted exactly the requests sent. The times are
checked against generous limits per architecture: the 95th percentile of every kind, three times the
limit for the kinds that change the core database. A kind with fewer than `SAMPLES` requests has no
meaningful 95th percentile of its own (it would be its slowest request): a rare changing kind, the
backup, counts only in `changes`, all changing requests together. The table of the measurements
goes to stdout and, with `--report`, into a file for docs/operations.md.
"""

import argparse
import http.client
import json
import math
import platform
import random
import re
import sys
import threading
import time
import urllib.parse
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

# Any (QUA-02): the program's JSON answers as they arrive.
from typing import Any

PASSWORD = "load test passphrase 1"  # noqa: S105 - a throwaway account of the test
# How long the processes take at most to write their counters (platform/metrics.py), plus a margin.
METRICS_SECONDS = 7.0
# What each kind of request may answer; anything else is an error of the program.
EXPECTED = {
    "events": {200, 304},
    "status": {200},
    "jobs": {200},
    "read setting": {200},
    "change setting": {200, 412},
    "backup": {202},
    "job": {200, 304},
}
DEFAULT_LIMITS = "x86_64=1.0,aarch64=2.0"
# The kinds that change the core database, and how many times the limit they get. Each runs as one
# transaction with its answer (DAT-11, entrypoints/web/once.py), and changes at the same time run
# one after the other, each for its whole request: every user here changes the same setting.
CHANGING = frozenset({"change setting", "backup"})
CHANGING_FACTOR = 3.0
# The fewest requests of a kind whose 95th percentile is checked on its own; a rarer changing kind
# counts only in `CHANGES`, the changing kinds together.
SAMPLES = 50
CHANGES = "changes"


@dataclass(frozen=True, slots=True)
class Answer:
    """One answer of the program.

    Attributes:
        headers: By lowercase name; Granian sends them lowercase, HTTP ignores the case.
    """

    status: int
    headers: Mapping[str, str]
    body: bytes

    def json(self) -> Any:
        """The body as JSON."""
        return json.loads(self.body)


class Browser:
    """Cookies and the CSRF token of one signed-in account, a new connection per request.

    A new connection each time spreads the requests over Granian's workers, as many browsers do.

    Args:
        base: The program's address, for example `http://127.0.0.1:8080`.
        count: Called with the kind and seconds of every request, for the measurements.
    """

    def __init__(self, base: str, count: Any = None) -> None:
        address = urllib.parse.urlsplit(base)
        self._host = address.hostname or "127.0.0.1"
        self._port = address.port or 80
        self._cookies: dict[str, str] = {}
        self._count = count
        self.sent = 0

    def request(  # noqa: PLR0913 - the parts of a request
        self,
        method: str,
        path: str,
        *,
        kind: str = "",
        body: object = None,
        form: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Answer:
        """Sends one request and keeps the cookies it sets."""
        sent = {"Host": "localhost", **(headers or {})}
        if self._cookies:
            sent["Cookie"] = "; ".join(f"{name}={value}" for name, value in self._cookies.items())
        data: bytes | None = None
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            sent["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode()
            sent["Content-Type"] = "application/json"
        if method not in {"GET", "HEAD"}:
            sent["X-CSRFToken"] = self.csrf()
        connection = http.client.HTTPConnection(self._host, self._port, timeout=60)
        started = time.monotonic()
        try:
            connection.request(method, path, data, sent)
            response = connection.getresponse()
            received = {name.lower(): value for name, value in response.getheaders()}
            answer = Answer(response.status, received, response.read())
        finally:
            connection.close()
        self.sent += 1
        if self._count is not None and kind:
            self._count(kind, time.monotonic() - started, answer.status)
        for name, value in response.getheaders():
            if name.lower() == "set-cookie":
                cookie, _, _ = value.partition(";")
                key, _, content = cookie.partition("=")
                self._cookies[key.strip()] = content.strip()
        return answer

    def cookies(self) -> str:
        """The `Cookie` header of the signed-in account, for a request of its own."""
        return "; ".join(f"{name}={value}" for name, value in self._cookies.items())

    def csrf(self) -> str:
        """The CSRF token from its cookie; empty before a page set it."""
        return next((v for k, v in self._cookies.items() if k.endswith("_csrf")), "")

    def set_up(self, code: str, name: str = "admin") -> None:
        """Creates the first account with the one-time code, as the setup page does, signed in."""
        self.request("GET", "/setup")  # sets the CSRF cookie
        body = {"code": code, "username": name, "password": PASSWORD}
        answer = self.request("POST", "/api/v1/setup", body=body)
        if answer.status != 200:  # noqa: PLR2004 - signed in
            raise SystemExit(f"setup failed: {answer.status} {answer.body[:200]!r}")

    def sign_in(self, name: str = "admin", password: str = PASSWORD) -> Answer:
        """Signs in as the sign-in page does; returns the answer of its first step."""
        if not self.csrf():
            self.request("GET", "/login")
        return self.request(
            "POST", "/api/v1/sign-in", body={"username": name, "password": password}
        )


@dataclass
class Results:
    """What every virtual user measured; any thread may add to it."""

    times: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    statuses: dict[str, Counter[int]] = field(default_factory=lambda: defaultdict(Counter))
    jobs: set[int] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def count(self, kind: str, seconds: float, status: int) -> None:
        """Counts one request."""
        with self.lock:
            self.times[kind].append(seconds)
            self.statuses[kind][status] += 1
            if status >= 500 or status not in EXPECTED.get(kind, {status}):  # noqa: PLR2004 - HTTP server errors
                self.errors.append(f"{kind}: unexpected status {status}")


def _user(browser: Browser, results: Results, deadline: float, seed: int) -> None:
    """One virtual user, until the deadline."""
    chance = random.Random(seed)  # noqa: S311 - a test pattern, no secret
    after, etag = 0, ""
    while time.monotonic() < deadline:
        headers = {"If-None-Match": etag} if etag else {}
        answer = browser.request(
            "GET", f"/api/v1/events?after={after}", kind="events", headers=headers
        )
        if answer.status == 200:  # noqa: PLR2004 - 200 OK
            after, etag = answer.json()["last"], answer.headers.get("etag", "")
        browser.request("GET", "/api/v1/status", kind="status")
        browser.request("GET", "/api/v1/dir/job?limit=20", kind="jobs")
        if chance.random() < 0.3:  # noqa: PLR2004 - three in ten rounds change a setting
            _change_setting(browser, chance)
        if chance.random() < 0.02:  # noqa: PLR2004 - now and then a backup
            _start_backup(browser, results)


def _start_backup(browser: Browser, results: Results) -> None:
    started = browser.request("POST", "/api/v1/backup", kind="backup", body={})
    if started.status == 202:  # noqa: PLR2004 - 202 Accepted
        with results.lock:
            results.jobs.add(started.json()["job"])


def _change_setting(browser: Browser, chance: random.Random) -> None:
    read = browser.request("GET", "/api/v1/set?key=ui.theme", kind="read setting")
    value = chance.choice(["light", "dark"])  # a setting of every program, whatever its languages
    browser.request(
        "POST",
        "/api/v1/set",
        kind="change setting",
        body={"key": "ui.theme", "value": value},
        headers={"If-Match": read.headers.get("etag", "")},
    )


def _wait_for_jobs(browser: Browser, results: Results, seconds: float = 300) -> None:
    """Waits until every job ended; each must have finished in its first attempt."""
    deadline = time.monotonic() + seconds
    for job in sorted(results.jobs):
        while True:
            answer = browser.request("GET", f"/api/v1/jobs/{job}", kind="job")
            state = answer.json()["job"] if answer.status == 200 else {}  # noqa: PLR2004 - 200 OK
            if state.get("state") in {"finished", "failed", "stopped", "interrupted"}:
                break
            if time.monotonic() > deadline:
                results.errors.append(f"job {job} did not end")
                return
            time.sleep(0.5)
        if state["state"] != "finished" or state.get("attempt") != 1:
            results.errors.append(f"job {job}: {state['state']}, attempt {state.get('attempt')}")


def _events(browser: Browser) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    after = 0
    while True:
        page = browser.request("GET", f"/api/v1/events?after={after}&limit=1000").json()
        found += page["events"]
        if page["last"] == after:
            return found
        after = page["last"]


# The program's counter of answered requests, `<prefix>_requests_total`; the stewards count what
# they took as `<prefix>_steward_requests_total`, which is no answer of the program.
_REQUESTS = r"^(?!\w*_steward_requests_total)(\w+)_requests_total"


def _counted_requests(text: str) -> int:
    """The sum of every `<prefix>_requests_total` sample of `/metrics`; not the stewards' own."""
    return sum(
        int(match.group(2))
        for match in re.finditer(_REQUESTS + r"\{[^}]*\} (\d+)$", text, re.MULTILINE)
    )


def check(base: str, code: str, users: int, seconds: float) -> tuple[Results, dict[str, float]]:
    """Runs the load and checks the program; returns the measurements and what the server saw."""
    results = Results()
    admin = Browser(base, results.count)
    admin.set_up(code)
    browsers = [Browser(base, results.count) for _ in range(users)]
    for browser in browsers:
        answer = browser.sign_in()
        if answer.status != 200:  # noqa: PLR2004 - signed in
            raise SystemExit(f"sign-in failed: {answer.status}")
    deadline = time.monotonic() + seconds
    threads = [
        threading.Thread(target=_user, args=(browser, results, deadline, number))
        for number, browser in enumerate(browsers)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    _wait_for_jobs(admin, results)
    backups = [e for e in _events(admin) if e["event"] == "backup_created"]
    if len(backups) != len(results.jobs):
        results.errors.append(f"{len(results.jobs)} backup jobs, {len(backups)} backup_created")
    time.sleep(METRICS_SECONDS)
    sent = admin.sent + sum(browser.sent for browser in browsers)
    metrics = admin.request("GET", "/metrics")
    if metrics.status != 200:  # noqa: PLR2004 - 200 OK
        results.errors.append(f"/metrics answered {metrics.status}")
        return results, {}
    text = metrics.body.decode()
    counted = _counted_requests(text)
    if counted != sent:
        results.errors.append(f"/metrics counted {counted} requests, {sent} were sent")
    samples = dict(re.findall(r"^(\w+) (\S+)$", text, re.MULTILINE))
    prefix = next(iter(re.findall(_REQUESTS + r"\{", text, re.MULTILINE)), "")
    server = {
        name: float(samples[f"{prefix}_{name}"])
        for name in ("cores", "web_workers", "web_threads", "memory_stage")
        if f"{prefix}_{name}" in samples
    }
    return results, server


def percentile(values: list[float], share: float) -> float:
    """The value below which `share` of the values lie (nearest rank)."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)] if ordered else 0.0


def report(results: Results, server: Mapping[str, float], users: int, seconds: float) -> str:
    """The table of the measurements, in Markdown."""
    machine = platform.machine()
    total = sum(len(times) for times in results.times.values())
    lines = [
        f"Load test on {machine}: {users} users for {seconds:.0f} s, {total} requests "
        f"({total / seconds:.0f} per second); server: "
        + ", ".join(f"{name} {value:g}" for name, value in sorted(server.items())),
        "",
        "| Kind | Requests | Statuses | p50 ms | p95 ms | max ms |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for kind in EXPECTED:
        times = results.times.get(kind, [])
        if not times:
            continue
        statuses = ", ".join(f"{s}: {n}" for s, n in sorted(results.statuses[kind].items()))
        lines.append(
            f"| {kind} | {len(times)} | {statuses} | {percentile(times, 0.5) * 1000:.0f} "
            f"| {percentile(times, 0.95) * 1000:.0f} | {max(times) * 1000:.0f} |"
        )
    return "\n".join(lines) + "\n"


def _limit_of(kind: str, limit: float) -> float:
    """The p95 limit of a kind: the architecture's, or `CHANGING_FACTOR` times it."""
    return limit * CHANGING_FACTOR if kind in CHANGING or kind == CHANGES else limit


def checked(times: Mapping[str, list[float]]) -> dict[str, list[float]]:
    """The groups whose 95th percentile is checked, by name.

    Every kind on its own, except a changing kind with fewer than `SAMPLES` requests; the changing
    kinds together as `CHANGES`.
    """
    groups = {
        kind: values
        for kind, values in times.items()
        if kind not in CHANGING or len(values) >= SAMPLES
    }
    changes = [value for kind, values in times.items() if kind in CHANGING for value in values]
    if changes:
        groups[CHANGES] = changes
    return groups


def _limits(text: str) -> dict[str, float]:
    return {name: float(value) for name, value in (part.split("=") for part in text.split(","))}


def main() -> int:
    """Runs the load test; exit code 1 when a check fails."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base", help="the program's address, for example http://127.0.0.1:8080")
    parser.add_argument("--code", required=True, help="the one-time code of the first setup")
    parser.add_argument("--users", type=int, default=16)
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--limits", default=DEFAULT_LIMITS, help="p95 seconds per architecture")
    parser.add_argument("--report", help="also write the table into this file")
    arguments = parser.parse_args()
    results, server = check(arguments.base, arguments.code, arguments.users, arguments.seconds)
    table = report(results, server, arguments.users, arguments.seconds)
    sys.stdout.write(table)
    if arguments.report:
        Path(arguments.report).write_text(table, encoding="utf-8")
    limits = _limits(arguments.limits)
    limit = limits.get(platform.machine(), max(limits.values()))
    slow = [
        f"{kind}: p95 {percentile(times, 0.95):.2f} s above {_limit_of(kind, limit)} s"
        for kind, times in checked(results.times).items()
        if percentile(times, 0.95) > _limit_of(kind, limit)
    ]
    for error in [*results.errors[:20], *slow]:
        sys.stderr.write(f"FAIL  {error}\n")
    return 1 if results.errors or slow else 0


if __name__ == "__main__":
    sys.exit(main())
