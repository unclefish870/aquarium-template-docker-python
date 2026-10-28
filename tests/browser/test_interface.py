"""The interface in a real browser (UI-12, UI-14, SEC-08): Playwright against `serve`.

`serve` runs as its own process, with Granian and the worker process, on a free port; the first
account is set up through its page with the one-time code `serve` wrote.
Every page must load without a console error, which includes every violation of the CSP.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pytest
from playwright.sync_api import (
    Browser,
    Page,
    expect,
    sync_playwright,
)

from app.entrypoints.web.serve import PATHS_VARIABLE
from app.entrypoints.web.theme import Theme, load_theme
from conftest import ROOT

PASSWORD = "a browser test phrase"


@dataclass(frozen=True)
class Running:
    """The interface, served on a free port.

    Attributes:
        base: The address of the interface.
        data: The data folder, where `serve` writes the one-time code.
        theme: The tokens of ui.json the pages must show.
    """

    base: str
    data: Path
    theme: Theme


@pytest.fixture(scope="module", autouse=True)
def vue_build() -> None:
    """The app, built as the image has it, so every page runs with it."""
    subprocess.run([sys.executable, str(ROOT / "scripts" / "vue.py"), "build"], check=True)  # noqa: S603


def _wait_until_it_answers(base: str, serving: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 60
    while True:
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=2):  # noqa: S310 - local
                return
        except OSError:
            if serving.poll() is not None or time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Running]:
    root = tmp_path_factory.mktemp("web")
    for name in ("data", "backups", "secrets", "storage"):
        (root / name).mkdir()
    port = _free_port()
    folders = {
        "program": ROOT,
        "data": root / "data",
        "backups": root / "backups",
        "storage": root / "storage",
    }
    environ = {
        **os.environ,
        PATHS_VARIABLE: json.dumps(
            {**{k: str(v) for k, v in folders.items()}, "secrets": str(root / "secrets")}
        ),
    }
    command = [sys.executable, str(ROOT / "tests" / "serving.py"), str(port)]
    serving = subprocess.Popen(command, env=environ)  # noqa: S603 - the test's own script
    base = f"http://127.0.0.1:{port}"
    _wait_until_it_answers(base, serving)
    yield Running(base, root / "data", load_theme(ROOT / "config" / "frontend" / "ui.json"))
    serving.send_signal(signal.SIGTERM)
    serving.wait(60)


@pytest.fixture(scope="module")
def browser(server: Running) -> Iterator[Browser]:  # noqa: ARG001 - the server starts first
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


def _set_up(page: Page, server: Running) -> None:
    """Creates the first administrator account on the setup page, with the one-time code."""
    page.goto("/setup")
    page.locator("#code").fill((server.data / "web" / "setup_code").read_text(encoding="ascii"))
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


def _paths() -> list[str]:
    paths = ["/status", "/settings", "/styleguide"]
    paths.append("/backup")
    paths += ["/app/", "/app/events"]
    return paths


def test_every_page_loads_without_a_console_error_or_csp_violation(
    page: Page,
    server: Running,  # noqa: ARG001 - starts the server
) -> None:
    for path in _paths():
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


def test_signing_in_works_with_the_keyboard_alone(visitor: Page) -> None:
    visitor.goto("/login")
    visitor.keyboard.press("Tab")  # the skip link
    visitor.keyboard.press("Tab")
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


def test_every_button_and_link_has_a_name(
    page: Page,
    server: Running,  # noqa: ARG001 - starts the server
) -> None:
    for path in _paths():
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
    theme = server.theme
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
    for name in server.theme.tokens:
        assert page.get_by_text(f"--{name}", exact=True).count() == 1, name
    assert page.locator("tr.error code").count() == 0
    shot = tmp_path / "styleguide.png"
    page.screenshot(path=shot, full_page=True)
    assert shot.read_bytes().startswith(b"\x89PNG")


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


# aquarium:begin block api-docs
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_api_reference_renders_under_the_csp_on_the_tokens(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """Swagger UI on the administration page, in both schemes, without a console error (UI-18)."""
    expected = server.theme.dark if scheme == "dark" else server.theme.tokens
    pages = _page(browser, server, storage_state=signed_in, color_scheme=scheme)
    page = next(pages)
    page.goto("/app/")
    page.locator("[data-vue-app]").get_by_role("link", name="API").click()
    page.wait_for_url("**/app/admin/api")
    expect(page.locator("[data-vue-app] h2")).to_have_text("API reference")
    reference = page.locator(".api-reference")
    expect(reference).to_have_attribute("lang", "en")
    expect(reference.locator(".opblock").first).to_be_visible(timeout=15_000)
    expect(reference.get_by_text("/api/v1/dir/job", exact=True)).to_be_visible()
    method = reference.locator(".opblock-get .opblock-summary-method").first
    background = method.evaluate("element => getComputedStyle(element).backgroundColor")
    assert background == _rgb(expected["color-accent"])
    # The server runs from a Git checkout, in development mode: "Try it out" is there.
    reference.locator(".opblock-summary").first.click()
    expect(reference.get_by_role("button", name="Try it out")).to_be_visible()
    next(pages, None)  # closes the browser and checks the console


# aquarium:end block api-docs
