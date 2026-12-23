"""Whole ways through the interface in a real browser (UI-05, UI-07, module `transfer`).

A settings document and an account's preferences go up, show what they change and are taken over;
an upload pauses and continues where it stopped; a changed preference reaches the other tab and
its message undoes it, in dark and on a phone; the timeline and the week hold many jobs and
schedules; the cards of the program's facts and tools fit on every width.
"""

import json
import re
import time
from collections.abc import Iterator
from pathlib import Path

# Any (QUA-02): JSON of the API and of the page.
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, ViewportSize, expect

from browsing import Running, backup, watched
from conftest import PROGRAM_NAME, longer_backup

pytestmark = pytest.mark.heavy  # its own serve and browser, with waits that count

PHONE: ViewportSize = {"width": 390, "height": 844}
DESKTOP: ViewportSize = {"width": 1280, "height": 900}
# Whether the page is no wider than the window: nothing scrolls sideways.
_FITS = "document.documentElement.scrollWidth <= window.innerWidth"


def _call(
    page: Page, path: str, body: dict[str, Any], method: str = "POST", version: int | None = None
) -> Any:
    """A call of the API as the app makes it, with the session's CSRF token; a change of a record
    with the version it was read at."""
    token = next(c["value"] for c in page.context.cookies() if c["name"] == f"{PROGRAM_NAME}_csrf")
    headers = {"X-CSRFToken": token, "Content-Type": "application/json"}
    if version is not None:
        headers["If-Match"] = f'"{version}"'
    if method == "DELETE":  # its arguments go in the query, as for GET
        answer = page.request.fetch(path, method=method, params=body, headers=headers)
    else:
        answer = page.request.fetch(path, method=method, data=json.dumps(body), headers=headers)
    assert answer.ok, answer.text()
    return answer.json()


def _card(page: Page, heading: str) -> Any:
    return page.locator("section.card", has=page.get_by_role("heading", name=heading, exact=True))


def test_a_settings_document_goes_up_shows_its_changes_and_is_taken_over(
    page: Page, tmp_path: Path
) -> None:
    """FMT-07, module `transfer`: exported, changed, dropped on the page, previewed, imported."""
    page.goto("/app/settings")
    card = _card(page, "Settings document")
    with page.expect_download() as waiting:
        card.get_by_role("button", name="Export").click()
    document = json.loads(Path(waiting.value.path()).read_text(encoding="utf-8"))
    assert document["format"] == "aquarium-settings"
    document.setdefault("system", {})["transfer.max_upload_gb"] = 11
    changed = tmp_path / "settings-from-elsewhere.json"
    changed.write_text(json.dumps(document), encoding="utf-8")
    card.locator(".upload-zone input[type=file]").set_input_files(changed)
    dialog = page.get_by_role("dialog", name="Import settings")
    expect(dialog).to_contain_text("transfer.max_upload_gb", timeout=15_000)
    dialog.get_by_role("button", name="Import").click()
    expect(page.locator(".toast", has_text="Took over")).to_be_visible()
    field = page.locator(
        ".setting-field", has=page.locator("code", has_text="transfer.max_upload_gb")
    )
    value = field.get_by_label("Largest upload in gigabytes")
    expect(value).to_have_value("11")
    field.get_by_role("button", name="Back to the default").click()
    expect(value).to_have_value("10")


def test_preferences_go_up_show_their_changes_and_are_taken_over(
    page: Page, tmp_path: Path
) -> None:
    """Module `transfer`: an account's own preferences, as another installation would take them."""
    page.goto("/app/account")
    card = _card(page, "Preferences as a file")
    root = page.locator("html")
    try:
        with page.expect_download() as waiting:
            card.get_by_role("button", name="Export").click()
        document = json.loads(Path(waiting.value.path()).read_text(encoding="utf-8"))
        document.setdefault("users", {}).setdefault("admin", {})["ui.theme"] = "dark"
        changed = tmp_path / "my-preferences.json"
        changed.write_text(json.dumps(document), encoding="utf-8")
        card.locator(".upload-zone input[type=file]").set_input_files(changed)
        dialog = page.get_by_role("dialog", name="Import preferences")
        expect(dialog).to_contain_text("ui.theme", timeout=15_000)
        dialog.get_by_role("button", name="Import").click()
        expect(page.locator(".toast", has_text="Took over")).to_be_visible()
        expect(root).to_have_attribute("data-bs-theme", "dark")
    finally:
        page.goto("/app/account")
        page.get_by_role("button", name=re.compile("^Theme")).click()
        page.get_by_role("menuitemradio", name="As the device is set").click()
        expect(root).not_to_have_attribute("data-bs-theme", re.compile(".*"))


# The megabytes an upload's status line names as sent.
_SENT = re.compile(r"(?:Uploading|Paused at): ([\d.]+) of")


def test_an_upload_pauses_and_continues_where_it_stopped(
    page: Page, server: Running, tmp_path: Path
) -> None:
    """Module `transfer`: a slow line; paused after the first piece, nothing more goes; continued,
    the next piece starts at the offset the server has, not at the beginning."""
    name, archive = backup(server)
    large = tmp_path / "from-a-slow-line.tar.gz"
    large.write_bytes(
        longer_backup(archive, 20 * 1024 * 1024)
    )  # the same backup, three pieces long
    offsets: list[int] = []
    page.on(
        "request",
        lambda request: (
            offsets.append(int(request.headers.get("upload-offset", "-1")))
            if request.method == "PATCH"
            else None
        ),
    )
    line = page.context.new_cdp_session(page)
    line.send("Network.enable")
    slow = {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": 4 << 20}
    line.send("Network.emulateNetworkConditions", slow)
    page.goto("/app/backups")
    zone = page.locator(".upload-zone")
    zone.locator("input[type=file]").set_input_files(large)
    status = zone.get_by_role("status")
    expect(status).to_contain_text("Uploading")
    page.wait_for_function(
        "status => Number(/: ([\\d.]+) of/.exec(status.textContent)?.[1] ?? 0) > 9",
        arg=status.element_handle(),
        timeout=30_000,
    )
    zone.get_by_role("button", name="Pause").click()
    expect(status).to_contain_text("Paused at")
    paused = status.inner_text()
    sent_before = len(offsets)
    page.wait_for_timeout(1_500)
    assert status.inner_text() == paused
    assert len(offsets) == sent_before
    line.send("Network.emulateNetworkConditions", {**slow, "uploadThroughput": -1})
    zone.get_by_role("button", name="Continue").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text(name, timeout=30_000)  # the preview of the whole upload
    dialog.get_by_role("button", name="Cancel").click()
    resumed = offsets[sent_before:]
    assert resumed
    assert resumed[0] >= 8 << 20  # on from the piece the server has, not from the start


def _looking(
    browser: Browser, server: Running, signed_in: Any, scheme: str, viewport: ViewportSize
) -> Iterator[Page]:
    yield from watched(
        browser, server, storage_state=signed_in, color_scheme=scheme, viewport=viewport
    )


# Dark on a desktop and on a phone, where the messages and the notices need room.
DARK_LOOKS = [("dark", DESKTOP), ("dark", PHONE)]


@pytest.mark.parametrize(("scheme", "viewport"), DARK_LOOKS, ids=["desktop", "phone"])
def test_a_preference_reaches_the_other_tab_and_its_message_undoes_it(
    browser: Browser, server: Running, signed_in: Any, scheme: str, viewport: ViewportSize
) -> None:
    """UI-05, UI-07: the other tab follows at once; the message fits the window, and "Undo"
    brings both back."""
    pages = _looking(browser, server, signed_in, scheme, viewport)
    page = next(pages)
    page.goto("/app/account")
    other = page.context.new_page()
    other.goto("/app/jobs")
    expect(other.locator("main h1")).to_have_text("Jobs")
    theme = page.locator("main").get_by_label("Theme")
    expect(theme).to_be_enabled()
    before = theme.input_value()
    theme.select_option("light")
    expect(other.locator("html")).to_have_attribute("data-bs-theme", "light")
    note = page.locator(".toast", has_text="Preferences saved.")
    expect(note).to_be_visible()
    box = note.bounding_box()
    assert box is not None
    assert box["x"] >= 0
    assert box["x"] + box["width"] <= viewport["width"]
    assert page.evaluate(_FITS)
    note.get_by_role("button", name="Undo").click()
    expect(theme).to_have_value(before)
    expect(other.locator("html")).not_to_have_attribute("data-bs-theme", "light")
    next(pages, None)


@pytest.mark.parametrize(("scheme", "viewport"), DARK_LOOKS, ids=["desktop", "phone"])
def test_an_error_of_the_browser_shows_whole_in_dark_and_on_a_phone(
    browser: Browser, server: Running, signed_in: Any, scheme: str, viewport: ViewportSize
) -> None:
    """LOG-05, UI-07: the message with the error's ID lies inside the window."""
    pages = watched(
        browser,
        server,
        "broken on purpose",
        storage_state=signed_in,
        color_scheme=scheme,
        viewport=viewport,
    )
    page = next(pages)
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Status")
    page.evaluate("() => { Promise.reject(new Error('broken on purpose')); }")
    note = page.locator(".toast", has_text="Something went wrong on this page")
    expect(note).to_be_visible()
    expect(note).to_contain_text(re.compile(r"E-[0-9A-F]{4}"))
    box = note.bounding_box()
    assert box is not None
    assert box["x"] >= 0
    assert box["x"] + box["width"] <= viewport["width"]
    assert box["y"] + box["height"] <= viewport["height"]
    assert page.evaluate(_FITS)
    next(pages, None)


# The jobs of the timeline, and how long one may take.
JOBS = 30
_JOB_TIME = 30


def _wait_for(page: Page, job: int) -> None:
    """Waits until the job ended."""
    deadline = time.monotonic() + _JOB_TIME
    while page.request.get(f"/api/v1/jobs/{job}").json()["job"]["state"] in ("queued", "running"):
        assert time.monotonic() < deadline, f"job {job} did not end"
        page.wait_for_timeout(100)


# aquarium:begin block example
def _asks(page: Page, server: Running, name: str) -> tuple[int, Path]:
    """A job that waits for an approval to move the file `name`; its number and the file."""
    file = server.data / "files" / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"report")
    job = _call(page, "/api/v1/archive/file", {"path": str(file)})["job"]
    deadline = time.monotonic() + _JOB_TIME
    while page.request.get(f"/api/v1/jobs/{job}").json()["job"]["approval"] is None:
        assert time.monotonic() < deadline, f"job {job} did not ask"
        page.wait_for_timeout(100)
    return job, file


@pytest.mark.parametrize(("scheme", "viewport"), DARK_LOOKS, ids=["desktop", "phone"])
def test_the_status_page_asks_for_the_approval_a_job_waits_for(
    browser: Browser, server: Running, signed_in: Any, scheme: str, viewport: ViewportSize
) -> None:
    """DAT-10: the question on the status page, a wrong answer asks again, the right one runs it."""
    pages = _looking(browser, server, signed_in, scheme, viewport)
    page = next(pages)
    job, file = _asks(page, server, f"report-{viewport['width']}.pdf")
    page.goto("/app/")
    entry = page.get_by_role("listitem").filter(has_text=f"Job {job}: archive file")
    entry = entry.filter(has=page.get_by_role("textbox", name="Input"))
    expect(entry).to_contain_text(f"Move {file.name} into the archive?")
    approve = entry.get_by_role("button", name="Approve")
    expect(approve).to_be_disabled()
    assert page.evaluate(_FITS)
    entry.get_by_role("textbox", name="Input").fill("another.pdf")
    approve.click()
    expect(page.locator(".toast", has_text=f"Job {job} is approved")).to_be_visible()
    # The job asks again: the field is empty once more, and nothing moved.
    expect(entry.get_by_role("textbox", name="Input")).to_have_value("", timeout=30_000)
    assert file.exists()
    entry.get_by_role("textbox", name="Input").fill(file.name)
    entry.get_by_role("textbox", name="Input").press("Enter")
    _wait_for(page, job)
    assert not file.exists()
    assert (file.parent / "archive" / file.name).read_bytes() == b"report"
    expect(entry).to_have_count(0, timeout=30_000)
    next(pages, None)


def test_the_page_of_a_waiting_job_takes_its_rejection(page: Page, server: Running) -> None:
    """DAT-10: rejected on the job's page, the job is stopped and nothing of it ran."""
    job, file = _asks(page, server, "kept.pdf")
    page.goto(f"/app/jobs/{job}")
    card = _card(page, "Waits for approval")
    expect(card).to_contain_text("Move kept.pdf into the archive?")
    expect(page.locator(".badge", has_text="waiting for approval")).to_be_visible()
    card.get_by_role("button", name="Reject").click()
    expect(card).to_have_count(0)
    expect(page.get_by_text("A person rejected the job; nothing of it ran.")).to_be_visible()
    assert file.exists()


# aquarium:end block example
def test_the_timeline_and_the_week_hold_many_jobs_and_schedules(
    page: Page, server: Running
) -> None:
    """UI-13: thirty jobs of the last day and twenty schedules, drawn in their charts, every one in
    the table beside, on a desktop and on a phone without scrolling sideways."""
    name, _ = backup(server)
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Status")
    # One after the other: the queue takes the same command only once while it waits or runs.
    made = []
    for _ in range(JOBS):
        made.append(_call(page, "/api/v1/verify", {"name": name})["job"])
        _wait_for(page, made[-1])
    schedules = [f"week-{number:02}" for number in range(20)]
    try:
        for number, schedule in enumerate(schedules):
            when = f"{number % 60} {number % 24} * * *"
            command = f"verify {name}"
            _call(
                page, "/api/v1/new/schedule", {"name": schedule, "when": when, "command": command}
            )
        for path, title, at_least in (
            ("/app/jobs", "Jobs of the last 24 hours", JOBS),
            ("/app/schedules", "The next 7 days", 20),
        ):
            for viewport in (DESKTOP, PHONE):
                page.set_viewport_size(viewport)
                page.goto(path)
                chart = page.locator("figure.chart-frame", has_text=title)
                expect(chart.locator("canvas").first).to_be_visible(timeout=15_000)
                height = chart.locator(".chart").evaluate("chart => chart.offsetHeight")
                assert height >= 200, f"{path}: the chart is {height}px high"
                chart.get_by_role("button", name="Show the data as a table").click()
                expect(chart.locator("tbody tr").nth(at_least - 1)).to_be_attached()
                assert page.evaluate(_FITS), f"{path} at {viewport['width']}px"
    finally:
        page.set_viewport_size(DESKTOP)
        listed = page.request.get("/api/v1/dir/schedule").json()["schedules"]
        for found in [entry for entry in listed if entry["name"] in schedules]:
            arguments = {"name": found["name"], "confirm": "true"}
            _call(page, "/api/v1/del/schedule", arguments, "DELETE", found["version"])


@pytest.mark.parametrize(
    ("scheme", "viewport"),
    [("light", DESKTOP), ("dark", DESKTOP), ("light", PHONE)],
    ids=["light", "dark", "phone"],
)
def test_the_facts_and_tools_of_the_program_fit_their_cards(
    browser: Browser, server: Running, signed_in: Any, scheme: str, viewport: ViewportSize
) -> None:
    """UI-05: "System" and "Tools" on the "About" page, "Tools" on the status page; a long word,
    such as a checksum, breaks inside its card."""
    pages = _looking(browser, server, signed_in, scheme, viewport)
    page = next(pages)
    tools: tuple[str, ...] = ()  # the card lists the tools; a program without any has none
    tools = ("Tools",)  # aquarium:block example
    for path, headings in (("/app/about", ("System", *tools)), ("/app/", tools)):
        page.goto(path)
        for heading in headings:
            card = _card(page, heading)
            expect(card).to_be_visible()
            outside = card.evaluate(
                """card => {
                  const edge = card.getBoundingClientRect().right;
                  return [...card.querySelectorAll("code, dd, td")]
                    .filter(part => part.getBoundingClientRect().right > edge + 0.5)
                    .map(part => part.textContent.slice(0, 40));
                }"""
            )
            assert outside == [], f"{path} {heading}"
        assert page.evaluate(_FITS), path
    next(pages, None)


def test_the_workbench_shows_the_charts_and_the_log_under_data(page: Page) -> None:
    """UI-12: the group "Data" of the contents holds the charts and the log view."""
    page.goto("/app/styleguide")
    contents = page.get_by_role("navigation", name="Sections of the workbench")
    group = contents.locator("div", has=page.get_by_text("Data", exact=True))
    entries = group.get_by_role("link").all_inner_texts()
    assert {"Charts", "Log and output"} <= set(entries)
    group.get_by_role("link", name="Log and output").click()
    expect(page.locator("#logview .log-view")).to_be_in_viewport()
