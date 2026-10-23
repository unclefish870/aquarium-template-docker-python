"""The interface in a real browser (UI-12, UI-14, SEC-08): Playwright against Waitress.

Each framework serves from a thread on a free port; the first account is set up through its page.
Every page must load without a console error, which includes every violation of the CSP.
"""

import logging
import re  # aquarium:block vue
import subprocess  # aquarium:block vue
import sys  # aquarium:block vue
import threading
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

import pytest
from playwright.sync_api import (
    Browser,
    Page,
    expect,  # aquarium:block vue
    sync_playwright,
)
from waitress.server import create_server

from app.bootstrap import Bootstrap
from app.entrypoints.application import StartOptions
from app.entrypoints.web.serve import WebServer
from app.entrypoints.web.site import Site
from app.entrypoints.web_django.interface import DjangoInterface  # aquarium:block web-django
from app.kernel.events import Event  # aquarium:block vue
from app.kernel.paths import AppPaths
from app.platform.log import RingBufferHandler
from conftest import ROOT

PASSWORD = "a browser test phrase"

FRAMEWORKS = [
    "flask",  # aquarium:block web-flask
    "django",  # aquarium:block web-django
]


@dataclass(frozen=True)
class Running:
    """One interface, served on a free port."""

    framework: str
    base: str
    site: Site


# aquarium:begin block vue
@pytest.fixture(scope="module", autouse=True)
def vue_build() -> None:
    """The islands and the app, built as the image has them, so every page runs with them."""
    subprocess.run([sys.executable, str(ROOT / "scripts" / "vue.py"), "build"], check=True)  # noqa: S603


# aquarium:end block vue
@pytest.fixture(
    scope="module",
    params=FRAMEWORKS,
)
def server(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Running]:
    framework = request.param
    root = tmp_path_factory.mktemp(framework)
    for name in ("data", "backups", "secrets"):
        (root / name).mkdir()
    paths = AppPaths(ROOT, root / "data", root / "backups", root / "secrets")
    app = Bootstrap(paths, {}).start(StartOptions(None, logging.WARNING))
    web = replace(app.settings.web, password_setup="first_visit")
    app = replace(app, settings=replace(app.settings, web=web))
    serve = app.sessions["serve"]
    assert isinstance(serve, WebServer)
    interface: Any = serve.interface
    if framework == "django":  # aquarium:block web-django
        interface = DjangoInterface()  # aquarium:block web-django
    site = WebServer(serve.parts, interface).site(app, RingBufferHandler(50))
    waitress = create_server(interface.application(site), host="127.0.0.1", port=0, ident="")
    threading.Thread(target=waitress.run, name=f"browser-{framework}", daemon=True).start()
    yield Running(framework, f"http://127.0.0.1:{waitress.effective_port}", site)
    waitress.close()


@pytest.fixture(scope="module")
def browser(server: Running) -> Iterator[Browser]:  # noqa: ARG001 - the server starts first
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


def _set_up(page: Page, server: Running) -> None:
    """Creates the first password or administrator account on the setup page."""
    page.goto("/setup")
    if server.framework == "django":
        page.get_by_label("User name").fill("admin")
    page.locator("#password").fill(PASSWORD)
    page.locator("#repeat").fill(PASSWORD)
    page.locator("main button[type=submit]").click()
    page.wait_for_url("**/status")


@pytest.fixture(scope="module")
def signed_in(browser: Browser, server: Running) -> Any:
    """The cookies of a browser signed in as the first account."""
    context = browser.new_context(base_url=server.base)
    _set_up(context.new_page(), server)
    state = context.storage_state()
    context.close()
    return state


def _page(browser: Browser, server: Running, **options: Any) -> Iterator[Page]:
    context = browser.new_context(base_url=server.base, **options)
    page = context.new_page()
    errors: list[str] = []
    page.on(
        "console", lambda message: errors.append(message.text) if message.type == "error" else None
    )
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    context.close()
    assert errors == []


@pytest.fixture
def page(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:
    """A signed-in browser; any console error, a CSP violation included, fails the test."""
    yield from _page(browser, server, storage_state=signed_in)


@pytest.fixture
def visitor(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:  # noqa: ARG001
    """A browser that is not signed in, once the setup is done."""
    yield from _page(browser, server)


def _paths(server: Running) -> list[str]:
    paths = ["/status", "/settings", "/styleguide"]
    paths.append("/backup")  # aquarium:block backup
    paths += ["/app/", "/app/events"]  # aquarium:block vue-app
    if server.framework == "django":
        paths += ["/admin/", "/admin/web/account/"]
        paths.append("/admin/web/mediatype/")  # aquarium:block reference-db
    return paths


def test_every_page_loads_without_a_console_error_or_csp_violation(
    page: Page, server: Running
) -> None:
    for path in _paths(server):
        response = page.goto(path)
        assert response is not None
        assert response.ok, path
        assert page.locator("h1").count() >= 1, path


def test_the_pages_link_the_theme_and_then_app_css(page: Page) -> None:
    page.goto("/status")
    links = page.locator("link[rel=stylesheet]").evaluate_all("links => links.map(l => l.href)")
    assert [link.rsplit("/", 1)[1] for link in links] == ["theme.css", "app.css"]


def test_htmx_runs_under_the_csp(page: Page) -> None:
    page.goto("/status")
    assert page.evaluate("typeof window.htmx") == "object"


def test_the_first_tab_reaches_the_skip_link_with_a_visible_focus(visitor: Page) -> None:
    visitor.goto("/login")
    visitor.keyboard.press("Tab")
    focused = visitor.evaluate("document.activeElement.className")
    assert focused == "skip"
    outline = visitor.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert outline == "solid"
    box = visitor.locator(".skip").bounding_box()
    assert box is not None
    assert box["x"] >= 0
    visitor.keyboard.press("Enter")
    assert visitor.evaluate("location.hash") == "#main"


def test_signing_in_works_with_the_keyboard_alone(visitor: Page, server: Running) -> None:
    visitor.goto("/login")
    visitor.keyboard.press("Tab")  # the skip link
    visitor.keyboard.press("Tab")
    if server.framework == "django":
        assert visitor.evaluate("document.activeElement.id") == "username"
        visitor.keyboard.type("admin")
        visitor.keyboard.press("Tab")
    assert visitor.evaluate("document.activeElement.id") == "password"
    visitor.keyboard.type(PASSWORD)
    visitor.keyboard.press("Enter")
    visitor.wait_for_url("**/status")


@pytest.mark.parametrize("path", ["/settings", "/styleguide"])
def test_every_field_has_a_label(page: Page, path: str) -> None:
    page.goto(path)
    unlabelled = page.evaluate(
        """[...document.querySelectorAll('input:not([type=hidden]), select, textarea')]
            .filter(field => field.labels.length === 0 && !field.getAttribute('aria-label'))
            .map(field => field.outerHTML)"""
    )
    assert unlabelled == []


def test_every_button_and_link_has_a_name(page: Page, server: Running) -> None:
    for path in _paths(server):
        page.goto(path)
        nameless = page.evaluate(
            """[...document.querySelectorAll('a[href], button')]
                .filter(element => !element.textContent.trim()
                    && !element.getAttribute('aria-label') && !element.getAttribute('title'))
                .map(element => element.outerHTML)"""
        )
        assert nameless == [], path


def _rgb(color: str) -> str:
    red, green, blue = (int(color[index : index + 2], 16) for index in (1, 3, 5))
    return f"rgb({red}, {green}, {blue})"


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_colors_come_from_ui_json_in_both_schemes(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    theme = server.site.theme
    expected = theme.dark if scheme == "dark" else theme.tokens
    context = browser.new_context(
        base_url=server.base, storage_state=signed_in, color_scheme=scheme
    )
    page = context.new_page()
    page.goto("/status")
    body = page.evaluate("getComputedStyle(document.body).backgroundColor")
    text = page.evaluate("getComputedStyle(document.body).color")
    context.close()
    assert (body, text) == (_rgb(expected["color-background"]), _rgb(expected["color-text"]))


def test_the_style_guide_shows_every_token_and_only_sufficient_contrasts(
    page: Page, server: Running, tmp_path: Path
) -> None:
    page.goto("/styleguide")
    for name in server.site.theme.tokens:
        assert page.get_by_text(f"--{name}", exact=True).count() == 1, name
    assert page.locator("tr.error code").count() == 0
    shot = tmp_path / f"styleguide-{server.framework}.png"
    page.screenshot(path=shot, full_page=True)
    assert shot.read_bytes().startswith(b"\x89PNG")


# aquarium:begin block vue
def _record(level: int, event: Event, **fields: object) -> logging.LogRecord:
    return logging.makeLogRecord(
        {"msg": event, "levelno": level, "levelname": logging.getLevelName(level), **fields}
    )


def test_the_events_island_filters_as_you_type(page: Page, server: Running) -> None:
    server.site.recent.handle(_record(logging.ERROR, Event.BACKUP_FAILED, reason="browser-disk"))
    server.site.recent.handle(
        _record(logging.WARNING, Event.REQUEST_REJECTED, reason="browser-host")
    )
    page.goto("/status")
    events = page.locator('[data-island="events"]')
    summary = events.get_by_role("status")
    expect(summary).to_have_text(re.compile(r"\d+ of \d+ events shown"))
    total = int(summary.inner_text().split()[2])
    search = events.get_by_label("Search the events")
    search.fill("reason=browser-")
    expect(summary).to_have_text(f"2 of {total} events shown")
    search.fill("browser-disk")
    expect(events.locator("tbody tr")).to_have_count(1)
    expect(events.locator("tbody tr")).to_contain_text("backup_failed")
    search.fill("reason=browser-")
    events.get_by_label(re.compile(r"^warning \(")).uncheck()
    expect(summary).to_have_text(f"1 of {total} events shown")


# aquarium:end block vue
# aquarium:begin block vue-app
def test_the_app_switches_views_without_a_page_load_and_keeps_them_on_reload(page: Page) -> None:
    page.goto("/app/")
    heading = page.locator("[data-vue-app] h2")
    expect(heading).to_have_text("Overview")
    page.evaluate("window.loaded = true")
    page.locator("[data-vue-app]").get_by_role("link", name="Events").click()
    page.wait_for_url("**/app/events")
    expect(heading).to_have_text("Events")
    assert page.evaluate("window.loaded") is True  # the router, not a new page
    page.reload()
    expect(heading).to_have_text("Events")
    current = page.locator("[data-vue-app] a[aria-current=page]")
    expect(current).to_have_text("Events")


# aquarium:end block vue-app
