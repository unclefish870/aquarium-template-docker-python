"""The interface in a real browser (UI-10, UI-12, UI-14, SEC-08): Playwright against `serve`.

`serve` runs as its own process, with Granian and the worker process, on a free port; the first
account is set up through its page with the one-time code `serve` wrote. Vite's dev server runs in
front of it for the tests of `scripts/vue.py dev`.
Every page must load without a console error, which includes every violation of the CSP.
"""

import json
import os
import re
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
    """Creates the first administrator account on the setup page, the one-time code first.

    htmx swaps the steps in without a page load, and shows the password rules while typing (UI-03).
    """
    page.goto("/setup")
    page.locator("#code").fill((server.data / "web" / "setup_code").read_text(encoding="ascii"))
    page.get_by_role("button", name="Check the code").click()
    # htmx focuses the new step's `autofocus` field once it settled, when it removes `htmx-added`;
    # typing before that could end up in that field.
    expect(page.locator("#setup.htmx-added, #setup .htmx-added")).to_have_count(0)
    expect(page.locator("#username")).to_be_focused()
    page.get_by_label("User name").fill("admin")
    page.locator("#password").fill("123")
    expect(page.locator("#rules li")).to_have_count(3)
    page.locator("#password").fill(PASSWORD)
    page.locator("#repeat").fill(PASSWORD)
    expect(page.locator("#rules")).to_contain_text("The password meets the rules.")
    page.locator("main button[type=submit]").click()
    page.wait_for_url("**/app/")


@pytest.fixture(scope="module")
def signed_in(browser: Browser, server: Running) -> Any:
    """The cookies of a browser signed in as the first account."""
    context = browser.new_context(base_url=server.base)
    _set_up(context.new_page(), server)
    state = context.storage_state()
    context.close()
    return state


def _page(
    browser: Browser, server: Running, expected: str | None = None, **options: Any
) -> Iterator[Page]:
    """A page whose console errors fail the test, except those matching `expected`."""
    context = browser.new_context(base_url=server.base, **options)
    page = context.new_page()
    errors: list[str] = []
    page.on(
        "console", lambda message: errors.append(message.text) if message.type == "error" else None
    )
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    context.close()
    assert [error for error in errors if expected is None or not re.search(expected, error)] == []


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
        expect(page.locator("h1").first).to_be_visible()  # the app's after its first calls


def test_every_page_links_the_one_hashed_stylesheet_which_browsers_keep(page: Page) -> None:
    """UI-06, UI-10: one stylesheet from the build; its name changes with its content."""
    page.goto("/status")
    links = page.locator("link[rel=stylesheet]").evaluate_all("links => links.map(l => l.href)")
    assert len(links) == 1
    assert re.search(r"/static/build/vue/site-[\w-]{8}\.css$", links[0])
    assert "immutable" in page.request.get(links[0]).headers["cache-control"]
    htmx = page.request.get("/static/vendor/htmx.min.js")
    assert "immutable" not in htmx.headers.get("cache-control", "")


def test_the_icons_of_the_pages_come_from_icons_svg(page: Page) -> None:
    """UI-03, UI-14: a Lucide icon from the build's icons.svg, hidden from screen readers."""
    page.goto("/styleguide")
    icon = page.locator("svg.icon").first
    expect(icon).to_have_attribute("aria-hidden", "true")
    href = icon.locator("use").get_attribute("href")
    assert href is not None
    assert href.endswith("#circle-check")
    sprite = page.request.get(href.split("#")[0])
    assert '<symbol id="circle-check"' in sprite.text()
    assert "immutable" in sprite.headers["cache-control"]
    box = icon.bounding_box()
    assert box is not None
    assert box["width"] > 0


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
    visitor.wait_for_url("**/app/")


def test_a_wrong_password_shows_its_error_and_the_wait_without_a_page_load(
    browser: Browser,
    server: Running,
    signed_in: Any,  # noqa: ARG001 - the account exists
) -> None:
    """UI-03, SEC-09: htmx swaps the message in; the page's script counts the wait down."""
    context = browser.new_context(base_url=server.base)
    page = context.new_page()
    problems: list[str] = []
    page.on(
        "console",
        lambda message: (
            problems.append(message.text) if "Content Security Policy" in message.text else None
        ),
    )
    page.goto("/login?next=/settings")
    loads = page.evaluate("performance.getEntriesByType('navigation').length")
    page.get_by_label("User name").fill("admin")
    page.locator("#password").fill("wrong")
    page.locator("#password").press("Enter")
    expect(page.locator(".alert-danger")).to_have_text("Wrong user name or password.")
    page.locator("#password").fill(PASSWORD)
    page.locator("#password").press("Enter")  # within the wait: refused unchecked
    expect(page.locator("[data-countdown]")).to_be_visible()
    expect(page.locator("button[type=submit]")).to_be_disabled()
    expect(page.locator("[data-countdown]")).to_have_text("You can try again now.", timeout=5000)
    expect(page.locator("button[type=submit]")).to_be_enabled()
    assert page.evaluate("performance.getEntriesByType('navigation').length") == loads
    page.locator("#password").fill(PASSWORD)
    page.locator("#password").press("Enter")
    page.wait_for_url("**/settings")
    context.close()
    assert problems == []  # no CSP violation


@pytest.mark.parametrize("path", ["/settings", "/styleguide", "/login"])
def test_every_field_has_a_label(page: Page, visitor: Page, path: str) -> None:
    page = visitor if path == "/login" else page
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
    heading = page.locator("main h1")
    expect(heading).to_have_text("Overview")
    expect(page).to_have_title(re.compile(r"^Overview · "))
    assert page.evaluate("document.documentElement.lang") == "en"
    page.evaluate("window.loaded = true")
    navigation = page.get_by_role("navigation")
    navigation.get_by_role("link", name="Events").click()
    page.wait_for_url("**/app/events")
    expect(heading).to_have_text("Events")
    assert page.evaluate("window.loaded") is True  # the router, not a new page
    page.reload()
    expect(heading).to_have_text("Events")
    expect(navigation.locator("a[aria-current=page]")).to_have_text("Events")
    expect(page.locator("tbody tr").first).to_be_visible()


@pytest.fixture
def leaving(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:  # noqa: ARG001
    """A browser that is not signed in and signs out again.

    Once signed out, the app's page may come from the browser, which keeps it for an installed
    app; the app then finds the session gone (`401`, which Chromium reports on the console) and
    goes to the sign-in itself (UI-05).
    """
    yield from _page(browser, server, expected=r"status of 401 \(Unauthorized\)")


def test_the_app_signs_out_through_the_server_and_comes_back_after_the_sign_in(
    leaving: Page,
) -> None:
    """UI-05: a session of its own, so that the other tests stay signed in."""
    leaving.goto("/app/events")
    leaving.wait_for_url(re.compile(r"/login\?next=%2Fapp%2Fevents$"))
    leaving.get_by_label("User name").fill("admin")
    leaving.locator("#password").fill(PASSWORD)
    leaving.locator("main button[type=submit]").click()
    leaving.wait_for_url("**/app/events")
    leaving.get_by_role("button", name="Sign out").click()
    leaving.wait_for_url(re.compile(r"/login$"))
    leaving.goto("/app/")
    leaving.wait_for_url(re.compile(r"/login\?next=%2Fapp%2F$"))


@pytest.fixture(scope="module")
def dev_server(server: Running) -> Iterator[Running]:
    """`scripts/vue.py dev` on a free port: Vite's dev server in front of the test's `serve`."""
    port = _free_port()
    environ = {**os.environ, "AQUARIUM_DEV_PORT": str(port), "AQUARIUM_DEV_TARGET": server.base}
    command = ["npm", "run", "dev"]
    serving = subprocess.Popen(  # noqa: S603 - the project's own dev server
        command, cwd=ROOT / "frontend", env=environ, start_new_session=True
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 60
    while True:
        try:
            with urllib.request.urlopen(f"{base}/static/build/vue/@vite/client", timeout=2):  # noqa: S310
                break
        except OSError:
            if serving.poll() is not None or time.monotonic() > deadline:
                raise
            time.sleep(0.2)
    yield Running(base, server.data, server.theme)
    os.killpg(serving.pid, signal.SIGTERM)
    serving.wait(30)


def test_through_the_dev_server_one_signs_in_as_in_production(
    browser: Browser,
    dev_server: Running,
    signed_in: Any,  # noqa: ARG001 - the account exists
) -> None:
    """UI-10: cookie, CSRF and addresses on the dev server's one origin, without a CSP error."""
    pages = _page(browser, dev_server)
    page = next(pages)
    page.goto("/login")
    page.get_by_label("User name").fill("admin")
    page.locator("#password").fill(PASSWORD)
    page.locator("main button[type=submit]").click()
    page.wait_for_url(f"{dev_server.base}/app/")
    expect(page.locator("h1")).to_be_visible()
    next(pages, None)


def test_through_the_dev_server_the_app_runs_from_its_sources_with_hot_reload(
    browser: Browser, dev_server: Running, signed_in: Any
) -> None:
    """UI-10: Vite's client, the sources and the Vue DevTools, under the dev server's CSP."""
    pages = _page(browser, dev_server, storage_state=signed_in)
    page = next(pages)
    messages: list[str] = []
    page.on("console", lambda message: messages.append(message.text))
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Overview")
    scripts = page.locator("script[type=module]").evaluate_all("s => s.map(e => e.src)")
    assert f"{dev_server.base}/static/build/vue/src/app/main.ts" in scripts
    background = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert background == _rgb(dev_server.theme.tokens["color-background"])
    page.wait_for_function("() => document.querySelector('#__vue-devtools-container__') !== null")
    deadline = time.monotonic() + 10
    while not any("[vite] connected" in text for text in messages):
        assert time.monotonic() < deadline, messages
        page.wait_for_timeout(100)
    next(pages, None)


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
    page.get_by_role("navigation").get_by_role("link", name="API").click()
    page.wait_for_url("**/app/admin/api")
    expect(page.locator("main h1")).to_have_text("API reference")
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


def test_the_theme_follows_the_account_across_pages_and_reloads(page: Page) -> None:
    """UI-11: the choice is stored on the server; the app and the Django pages show it."""
    page.emulate_media(color_scheme="light")
    page.goto("/app/")
    root = page.locator("html")
    expect(root).not_to_have_attribute("data-bs-theme", re.compile(".*"))
    try:
        page.get_by_role("button", name=re.compile("^Theme")).click()
        page.get_by_role("menuitemradio", name="Dark").click()
        expect(root).to_have_attribute("data-bs-theme", "dark")
        background = page.evaluate("getComputedStyle(document.body).backgroundColor")
        assert background != _rgb("#ffffff")
        page.reload()
        expect(root).to_have_attribute("data-bs-theme", "dark")
        page.goto("/status")
        expect(root).to_have_attribute("data-bs-theme", "dark")
    finally:
        page.goto("/app/")
        page.get_by_role("button", name=re.compile("^Theme")).click()
        page.get_by_role("menuitemradio", name="As the device is set").click()
        expect(root).not_to_have_attribute("data-bs-theme", re.compile(".*"))


def test_the_command_palette_opens_a_view_with_the_keyboard_alone(page: Page) -> None:
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Overview")
    page.keyboard.press("Control+k")
    search = page.get_by_role("combobox", name="Search commands and views")
    expect(search).to_be_focused()
    search.fill("event")
    expect(page.get_by_role("option").first).to_contain_text("Events")
    page.keyboard.press("Enter")
    page.wait_for_url("**/app/events")
    expect(page.locator("main h1")).to_have_text("Events")
    expect(page.get_by_role("dialog", name="Commands and views")).to_be_hidden()
    page.keyboard.press("?")
    expect(page.get_by_role("dialog", name="Keyboard shortcuts")).to_be_visible()
