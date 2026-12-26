"""The interface in a real browser (UI-10, UI-12, UI-14, SEC-08): Playwright against `serve`.

The server, the browser and the signed-in account come from tests/support/browsing.py, shared by
every browser test. Vite's dev server runs in front of `serve` for the tests of `scripts/vue.py
dev`. Every page must load without a console error, which includes every violation of the CSP.
"""

import base64
import json
import os
import re
import signal
import subprocess
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

# Any (QUA-02): fixtures that only have to run, and JSON the page returns.
from typing import Any, Literal

import pytest
from playwright.sync_api import Browser, Page, expect

from browsing import (
    APP_PATHS,
    PASSWORD,
    Running,
    backup,
    rgb,
    run,
    serving,
    sign_in,
    stop_the_clock,
    watched,
)
from conftest import PROGRAM_NAME, ROOT, program_with, secrets_in
from ports import free_port

pytestmark = pytest.mark.heavy  # its own serve and browser, with waits that count


def test_every_page_loads_without_a_console_error_or_csp_violation(
    page: Page,
    server: Running,  # noqa: ARG001 - starts the server
) -> None:
    for path in APP_PATHS:
        response = page.goto(path)
        assert response is not None
        assert response.ok, path
        expect(page.locator("h1").first).to_be_visible()  # the app's after its first calls


def test_every_section_of_the_workbench_runs_under_the_csp(page: Page) -> None:
    """SEC-08, UI-12: each section brought into view, where some load their parts (the charts,
    the editor, the QR code), without a console error, which a CSP violation would be."""
    page.goto("/app/styleguide")
    expect(page.locator("#tokens tbody tr").first).to_be_visible()
    sections = page.locator("main section.card[id]").evaluate_all("all => all.map(s => s.id)")
    for section in sections:
        page.locator(f"#{section}").scroll_into_view_if_needed()
        page.wait_for_load_state("networkidle")
    assert len(sections) > 30


@pytest.mark.parametrize("path", ["/login", "/logged-out?reason=password", "/setup"])
def test_every_page_of_django_loads_under_the_csp(visitor: Page, path: str) -> None:
    """SEC-08, UI-03: the pages a visitor reaches, the setup page after the setup too."""
    stop_the_clock(visitor)  # the page signed out would go on to the sign-in
    response = visitor.goto(path)
    assert response is not None
    assert response.ok, path
    expect(visitor.locator("h1").first).to_be_visible()


def test_every_page_links_the_one_hashed_stylesheet_which_browsers_keep(visitor: Page) -> None:
    """UI-06, UI-10: one stylesheet from the build; its name changes with its content."""
    visitor.goto("/login")
    links = visitor.locator("link[rel=stylesheet]").evaluate_all("links => links.map(l => l.href)")
    assert len(links) == 1
    assert re.search(r"/static/build/vue/site-[\w-]{8}\.css$", links[0])
    assert "immutable" in visitor.request.get(links[0]).headers["cache-control"]
    htmx = visitor.request.get("/static/vendor/htmx.min.js")
    assert "immutable" not in htmx.headers.get("cache-control", "")


def test_the_built_files_come_compressed_as_the_browser_accepts_them(visitor: Page) -> None:
    """UI-10: the Brotli copy of the build to a browser that takes it, gzip to one that takes only
    that, the file itself to any other, each the same content."""
    visitor.goto("/login")
    stylesheet = visitor.locator("link[rel=stylesheet]").first.get_attribute("href") or ""
    sent = {
        accepted: visitor.request.get(stylesheet, headers={"Accept-Encoding": accepted})
        for accepted in ("gzip, deflate, br, zstd", "gzip", "identity")
    }
    encodings = [answer.headers.get("content-encoding") for answer in sent.values()]
    assert encodings == ["br", "gzip", None]
    assert all("Accept-Encoding" in answer.headers["vary"] for answer in sent.values())
    assert len({answer.body() for answer in sent.values()}) == 1


@pytest.fixture
def lost(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:
    """A signed-in browser at an address that does not exist: its 404 is expected."""
    yield from watched(browser, server, r"status of 404", storage_state=signed_in)


def test_the_icons_of_the_pages_come_from_icons_svg(lost: Page) -> None:
    """UI-03, UI-14: a Lucide icon from the build's icons.svg, hidden from screen readers."""
    page = lost
    page.goto("/no-such-page")
    icon = page.locator("main svg.icon").first
    expect(icon).to_have_attribute("aria-hidden", "true")
    href = icon.locator("use").get_attribute("href")
    assert href is not None
    assert href.endswith("#triangle-alert")
    sprite = page.request.get(href.split("#")[0])
    assert '<symbol id="triangle-alert"' in sprite.text()
    assert "immutable" in sprite.headers["cache-control"]
    box = icon.bounding_box()
    assert box is not None
    assert box["width"] > 0


@pytest.fixture
def refusing(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:
    """A signed-in browser whose CSP is expected to refuse one style element."""
    yield from watched(
        browser, server, r"Content Security Policy.*style-src", storage_state=signed_in
    )


def test_the_app_page_allows_a_style_element_only_with_the_nonce_of_its_answer(
    refusing: Page,
) -> None:
    """SEC-08: CodeMirror writes its base theme into a style element with the page's nonce."""
    refusing.goto("/app/")
    expect(refusing.locator("h1").first).to_be_visible()
    opacities = refusing.evaluate(
        """() => {
          const nonce = document.querySelector('meta[name="csp-nonce"]').content;
          const probe = (id, named) => {
            const style = document.createElement("style");
            if (named) style.setAttribute("nonce", nonce);
            style.textContent = `#${id} { opacity: 0.5 }`;
            document.head.append(style);
            const element = document.createElement("div");
            element.id = id;
            document.body.append(element);
            return getComputedStyle(element).opacity;
          };
          return [probe("named", true), probe("unnamed", false)];
        }"""
    )
    assert opacities == ["0.5", "1"]


def test_htmx_runs_under_the_csp(lost: Page) -> None:
    """UI-03: the Django pages but the islands have htmx, the maintenance page polls with it; a
    request from inside the page sends the token header that the body passes on (`:inherited`, as
    base.html writes it for a page a program adds; the error pages, without a session, have
    none)."""
    lost.goto("/no-such-page")
    assert lost.evaluate("typeof window.htmx") == "object"
    lost.evaluate(
        """document.body.setAttribute(
            'hx-headers:inherited', JSON.stringify({'X-CSRFToken': 'probe'}))"""
    )
    with lost.expect_request(lambda request: request.url.endswith("/health")) as asked:
        lost.evaluate("htmx.ajax('GET', '/health', {source: '#page', swap: 'none'})")
    headers = asked.value.headers
    assert (headers.get("hx-request"), headers.get("x-csrftoken")) == ("true", "probe")


def test_the_first_tab_reaches_the_skip_link_with_a_visible_focus(visitor: Page) -> None:
    visitor.goto("/login")
    visitor.keyboard.press("Tab")
    focused = visitor.evaluate("document.activeElement.className")
    assert focused == "skip-link visually-hidden-focusable"
    outline = visitor.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert outline == "solid"
    box = visitor.locator(".skip-link").bounding_box()
    assert box is not None
    assert box["x"] >= 0
    visitor.keyboard.press("Enter")
    assert visitor.evaluate("location.hash") == "#main"


def test_signing_in_works_with_the_keyboard_alone(visitor: Page) -> None:
    visitor.goto("/login")
    expect(visitor.get_by_label("User name")).to_be_visible()  # once the island is there
    visitor.keyboard.press("Tab")  # the skip link
    visitor.keyboard.press("Tab")
    assert visitor.evaluate("document.activeElement.autocomplete") == "username"
    visitor.keyboard.type("admin")
    visitor.keyboard.press("Tab")
    assert visitor.evaluate("document.activeElement.autocomplete") == "current-password"
    visitor.keyboard.type(PASSWORD)
    visitor.keyboard.press("Enter")
    visitor.wait_for_url("**/app/")


def test_a_wrong_password_shows_its_error_and_the_wait_without_a_page_load(
    browser: Browser,
    server: Running,
    signed_in: Any,  # noqa: ARG001 - the user exists
) -> None:
    """UI-03, SEC-09: the island shows the refusal in place and counts the wait down."""
    pages = watched(browser, server, expected=r"status of 40[19]|status of 429")
    page = next(pages)
    page.goto("/login?next=/app/settings")
    loads = page.evaluate("performance.getEntriesByType('navigation').length")
    password = page.get_by_label("Password", exact=True)
    page.get_by_label("User name").fill("admin")
    password.fill("wrong")
    password.press("Enter")
    expect(page.locator(".alert-danger")).to_have_text("Wrong user name or password.")
    password.fill(PASSWORD)
    password.press("Enter")  # within the wait: refused unchecked
    expect(page.locator(".alert-warning")).to_be_visible()
    expect(page.locator("button[type=submit]")).to_be_disabled()
    ready = page.get_by_role("status")
    expect(ready).to_have_text("You can try again now.", timeout=5000)
    expect(page.locator("button[type=submit]")).to_be_enabled()
    assert page.evaluate("performance.getEntriesByType('navigation').length") == loads
    password.press("Enter")
    page.wait_for_url("**/app/settings")
    next(pages, None)  # no other console error, no CSP violation


@pytest.mark.parametrize(
    "path", ["/app/settings", "/app/admin/audit", "/app/account", "/app/styleguide", "/login"]
)
def test_every_field_has_a_label(page: Page, visitor: Page, path: str) -> None:
    page = visitor if path == "/login" else page
    page.goto(path)
    if path.startswith("/app/"):
        expect(page.locator("select").first).to_be_visible()  # once the app has its data
    if path == "/login":
        expect(page.locator("input").first).to_be_visible()  # once the island is there
    unlabeled = page.evaluate(
        """[...document.querySelectorAll('input:not([type=hidden]), select, textarea')]
            .filter(field => field.labels.length === 0 && !field.getAttribute('aria-label'))
            .map(field => field.outerHTML)"""
    )
    assert unlabeled == []


def test_every_button_and_link_has_a_name(
    page: Page,
    server: Running,  # noqa: ARG001 - starts the server
) -> None:
    for path in APP_PATHS:
        page.goto(path)
        nameless = page.evaluate(
            """[...document.querySelectorAll('a[href], button')]
                .filter(element => !element.textContent.trim()
                    && !element.getAttribute('aria-label') && !element.getAttribute('title'))
                .map(element => element.outerHTML)"""
        )
        assert nameless == [], path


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
    page.goto("/app/styleguide")
    body = page.evaluate("getComputedStyle(document.body).backgroundColor")
    text = page.evaluate("getComputedStyle(document.body).color")
    context.close()
    assert (body, text) == (rgb(expected["color-background"]), rgb(expected["color-text"]))


_STYLE = "(element, name) => getComputedStyle(element)[name]"
# The color a custom property holds, as the browser computes it on an element of its own.
_PROPERTY = """(element, name) => {
  const probe = document.createElement("i");
  probe.style.color = getComputedStyle(element).getPropertyValue(name);
  element.append(probe);
  const color = getComputedStyle(probe).color;
  probe.remove();
  return color;
}"""
_IN_SIDEBAR = "() => document.activeElement?.closest('aside.navbar-vertical') !== null"


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_frame_takes_its_own_tokens_in_both_schemes(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """UI-11: the sidebar, the bar and the headings take `color-sidebar-*`,
    `color-header-background`, `color-heading` and `font-heading`; the sidebar has no color mode
    of its own, and the keyboard's focus in it shows `color-sidebar-focus`."""
    theme = server.theme
    values = {**theme.tokens, **theme.dark} if scheme == "dark" else dict(theme.tokens)
    pages = watched(
        browser,
        server,
        storage_state=signed_in,
        color_scheme=scheme,
        viewport={"width": 1280, "height": 900},
    )
    page = next(pages)
    page.goto("/app/styleguide")
    expect(page.locator("#frame .workbench-pane")).to_have_count(2)
    sidebar = page.locator("aside.navbar-vertical")
    assert sidebar.get_attribute("data-bs-theme") is None
    assert sidebar.evaluate(_STYLE, "backgroundColor") == rgb(values["color-sidebar-background"])
    assert rgb(values["color-sidebar-border"]) in sidebar.evaluate(_STYLE, "boxShadow")
    # The links fade to their colors (Bootstrap's transition): expect waits until they are there.
    brand = sidebar.locator(".navbar-brand")
    expect(brand).to_have_css("color", rgb(values["color-sidebar-active"]))
    active = sidebar.locator(".nav-link.active")
    expect(active).to_have_css("color", rgb(values["color-sidebar-active"]))
    expect(active).to_have_css("background-color", rgb(values["color-sidebar-active-background"]))
    other = sidebar.locator(".nav-link:not(.active)").first
    expect(other).to_have_css("color", rgb(values["color-sidebar-text"]))
    icon = other.locator(".nav-link-icon")
    expect(icon).to_have_css("color", rgb(values["color-sidebar-muted"]))
    header = page.locator(".app-header")
    surface = header.evaluate(_PROPERTY, "--bs-glass-surface")
    assert surface == rgb(values["color-header-background"])
    # The title of a view keeps the text color, as Tabler draws it; the other headings take
    # `color-heading`, here the one in the workbench's frame of this scheme.
    first = theme.tokens["font-heading"].split(",")[0].strip("'\" ")
    title = page.locator("main h1.page-title")
    assert title.evaluate(_STYLE, "fontFamily").startswith(f'"{first}"')
    preview = page.locator(f'#frame .workbench-pane[data-bs-theme="{scheme}"]')
    heading = preview.locator(".h3")
    assert heading.evaluate(_STYLE, "color") == rgb(values["color-heading"])
    small = preview.locator(".navbar-vertical")
    assert small.evaluate(_STYLE, "backgroundColor") == rgb(values["color-sidebar-background"])
    for _ in range(5):
        if page.evaluate(_IN_SIDEBAR):
            break
        page.keyboard.press("Tab")
    focused = page.evaluate_handle("document.activeElement").as_element()
    assert focused is not None
    assert page.evaluate(_IN_SIDEBAR)
    assert focused.evaluate(_STYLE, "outlineColor") == rgb(values["color-sidebar-focus"])
    next(pages, None)


def test_the_workbench_shows_every_token_and_only_sufficient_contrasts(
    page: Page, server: Running, tmp_path: Path
) -> None:
    """UI-12, UI-14: every token of ui.json; every checked pair passes in both schemes."""
    page.goto("/app/styleguide")
    tokens = page.locator("#tokens")
    expect(tokens.locator("tbody tr")).to_have_count(len(server.theme.tokens))
    for name in server.theme.tokens:
        assert tokens.get_by_text(f"--{name}", exact=True).count() == 1, name
    contrast = page.locator("#contrast")
    expect(contrast.locator(".bg-success-lt").first).to_be_visible()
    assert contrast.locator(".bg-danger-lt").count() == 0
    shot = tmp_path / "workbench.png"
    page.screenshot(path=shot, full_page=True)
    assert shot.read_bytes().startswith(b"\x89PNG")


def test_the_workbench_draws_an_example_in_both_schemes_and_finds_a_section(
    page: Page, server: Running
) -> None:
    """UI-12: light and dark side by side, whatever the page's own scheme; a search narrows."""
    page.goto("/app/styleguide")
    panes = page.locator("#buttons .workbench-pane")
    expect(panes).to_have_count(2)
    theme = server.theme
    backgrounds = panes.evaluate_all("panes => panes.map(p => getComputedStyle(p).backgroundColor)")
    assert backgrounds == [
        rgb(theme.tokens["color-background"]),
        rgb({**theme.tokens, **theme.dark}["color-background"]),
    ]
    sections = page.locator("main section.card")
    search = page.get_by_label("Find a section")
    search.fill("BButton")
    expect(sections).to_have_count(1)
    expect(sections.first).to_have_attribute("id", "buttons")
    search.fill("no such words")
    expect(sections).to_have_count(0)
    expect(page.get_by_text("No section has these words.")).to_be_visible()


_STYLES = "document.querySelectorAll('style').length"
# Whether the knob stands off the middle of its track.
_PULLED = "knob => /translateX\\((?!0px)/.test(knob.style.transform)"
# Clicks the button and gives the panel three frames; without reduced motion it is still 8px low
# then, its spring takes many more (the section's own `.card-body` is no `.card`).
_PANEL_AFTER_THREE_FRAMES = """async button => {
  button.click();
  for (let frame = 0; frame < 3; frame += 1) {
    await new Promise(resolve => requestAnimationFrame(resolve));
  }
  return document.querySelector("#spring .card.card-body")?.style.transform ?? null;
}"""


def test_the_workbench_moves_on_a_spring_under_the_csp_without_a_style_element(page: Page) -> None:
    """UI-12, SEC-08: motion-v springs a pulled knob back and lets a panel come and go."""
    page.goto("/app/styleguide#spring")
    section = page.locator("#spring")
    knob = section.get_by_text("Pull me sideways")
    expect(knob).to_be_visible()
    styles = page.evaluate(_STYLES)
    knob.scroll_into_view_if_needed()
    box = knob.bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2 + 120, box["y"] + box["height"] / 2, steps=8)
    page.wait_for_function(_PULLED, arg=knob.element_handle())
    page.mouse.up()
    page.wait_for_function(f"knob => !({_PULLED})(knob)", arg=knob.element_handle())
    section.get_by_role("button", name="Show the panel").click()
    panel = section.get_by_text("The panel comes from below and goes the same way.")
    expect(panel).to_be_visible()
    section.get_by_role("button", name="Hide the panel").click()
    expect(panel).to_have_count(0)
    assert page.evaluate(_STYLES) == styles  # a console error, a CSP violation too, fails the test


def test_the_modern_layer_presses_stacks_and_frosts(page: Page) -> None:
    """UI-11: a pressed button gives way, toasts stack newest in front and open under the pointer,
    and the bar is frosted glass over the view."""
    page.goto("/app/styleguide#modern")
    header = page.locator(".app-header")
    assert header.evaluate("e => getComputedStyle(e).position") == "sticky"
    assert "blur" in header.evaluate("e => getComputedStyle(e).backdropFilter")
    section = page.locator("#modern")
    press = section.get_by_role("button", name="Press me").first
    press.hover()
    page.mouse.down()
    page.wait_for_function(
        "button => getComputedStyle(button).transform.startsWith('matrix(0.98')",
        arg=press.element_handle(),
    )
    page.mouse.up()
    section.get_by_role("button", name="Three toasts").first.click()
    page.mouse.move(1, 1)
    toasts = page.locator(".feedback-toasts > .toast")
    expect(toasts).to_have_count(3)
    expect(toasts.last).to_contain_text("Toast 3 of three")
    layers = toasts.evaluate_all("toasts => toasts.map(t => getComputedStyle(t).zIndex)")
    assert layers == ["1", "2", "3"]
    behind = toasts.nth(1).element_handle()
    smaller = "toast => getComputedStyle(toast).transform.startsWith('matrix(0.95')"
    page.wait_for_function(smaller, arg=behind)
    page.locator(".feedback-toasts").hover()
    page.wait_for_function(
        "deck => [...deck.children].every(t => getComputedStyle(t).transform === 'none')",
        arg=page.locator(".feedback-toasts").element_handle(),
    )


def test_the_workbench_moves_nothing_with_reduced_motion(page: Page) -> None:
    """UI-12, UI-14: with the device's reduced motion a coming panel is in place at once and only
    fades, and a pressed button stays as it is."""
    page.emulate_media(reduced_motion="reduce")
    page.goto("/app/styleguide#spring")
    show = page.locator("#spring").get_by_role("button", name="Show the panel")
    moved = show.evaluate(_PANEL_AFTER_THREE_FRAMES)
    assert moved is not None
    assert moved in ("", "none") or re.fullmatch(r"translateY\(0(px)?\)", moved), moved
    press = page.locator("#modern").get_by_role("button", name="Press me").first
    press.hover()
    page.mouse.down()
    page.wait_for_timeout(100)
    assert press.evaluate("button => getComputedStyle(button).transform") == "none"
    page.mouse.up()


# Every text of the page with the color it is drawn in, the opacity of its ancestors taken in, and
# its box in the page. Hidden texts are left out; disabled ones, which WCAG exempts, are measured
# apart: only they, or all but them.
_TEXTS = """(disabled) => {
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = color => {
    probe.clearRect(0, 0, 1, 1);
    probe.fillStyle = color;
    probe.fillRect(0, 0, 1, 1);
    return [...probe.getImageData(0, 0, 1, 1).data];
  };
  const hidden = "[aria-hidden=true], .visually-hidden, .visually-hidden-focusable:not(:focus), "
    + "svg";
  const off = ":disabled, [aria-disabled=true]";
  const texts = [];
  const seen = new Set();
  // A text a scrolling or clipping box hides now is not drawn where it lies: those pixels are
  // another's.
  const clipped = (element, box) => {
    for (let e = element.parentElement; e && e !== document.body; e = e.parentElement) {
      const flow = getComputedStyle(e);
      if (flow.overflowX === "visible" && flow.overflowY === "visible") continue;
      const edge = e.getBoundingClientRect();
      if (box.left < edge.left - 1 || box.right > edge.right + 1
        || box.top < edge.top - 1 || box.bottom > edge.bottom + 1) return true;
    }
    return false;
  };
  const add = (element, text, box) => {
    if (clipped(element, box)) return;
    const style = getComputedStyle(element);
    let opacity = 1;
    for (let e = element; e; e = e.parentElement) opacity *= Number(getComputedStyle(e).opacity);
    const empty = box.width < 1 || box.height < 1;
    if (empty || style.visibility !== "visible" || opacity === 0) return;
    const [red, green, blue, alpha] = rgba(style.color);
    const size = parseFloat(style.fontSize);
    texts.push({
      where: element.closest("section.card[id]")?.id
        ?? element.closest("header, aside, main")?.localName,
      text: text.slice(0, 40),
      color: [red, green, blue, (alpha / 255) * opacity],
      minimum: size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5,
      box: [box.left + scrollX, box.top + scrollY, box.width, box.height],
    });
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const element = node.parentElement;
    if (!node.textContent.trim() || seen.has(element) || element.closest(hidden)
      || (element.closest(off) !== null) !== disabled) continue;
    seen.add(element);
    const range = document.createRange();
    range.selectNodeContents(node);
    add(element, node.textContent.trim(), range.getBoundingClientRect());
  }
  // A field's value is no text node: it is measured against the field it stands in.
  for (const field of document.querySelectorAll("input, select, textarea")) {
    const value = field.localName === "select" ? field.selectedOptions[0]?.text : field.value;
    const kinds = ["checkbox", "radio", "range", "color", "hidden", "file", "submit", "button"];
    if (!value?.trim() || kinds.includes(field.type) || field.closest(hidden)
      || (field.closest(off) !== null) !== disabled) continue;
    add(field, value.trim(), field.getBoundingClientRect());
  }
  return texts;
}"""
# The texts below their minimum: each against the color most of its box has in a screenshot of the
# page, as the eye sees it, with tints, glass and every layer below (WCAG 2, UI-14). The glyphs'
# own color does not count as the background: on a gradient every shade is rare, and the text's
# one color would win; only when the box holds nothing else is it measured against itself.
_TOO_FAINT = """async ([png, texts]) => {
  const bytes = Uint8Array.from(atob(png), c => c.charCodeAt(0));
  const image = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
  const canvas = document.createElement("canvas");
  canvas.width = image.width;
  canvas.height = image.height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.drawImage(image, 0, 0);
  const luminance = rgb => {
    const [r, g, b] = rgb.map(v => v / 255).map(v =>
      v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  return texts.flatMap(({ where, text, color, minimum, box }) => {
    const [x, y] = box.slice(0, 2).map(v => Math.max(0, Math.floor(v)));
    const width = Math.max(1, Math.min(Math.ceil(box[2]), canvas.width - x));
    const height = Math.max(1, Math.min(Math.ceil(box[3]), canvas.height - y));
    const pixels = context.getImageData(x, y, width, height).data;
    const counts = new Map();
    for (let i = 0; i < pixels.length; i += 4) {
      const key = (pixels[i] << 16) | (pixels[i + 1] << 8) | pixels[i + 2];
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    const near = key => Math.abs((key >> 16) - color[0]) + Math.abs(((key >> 8) & 255) - color[1])
      + Math.abs((key & 255) - color[2]) < 48;
    const behind = [...counts].filter(([key]) => !near(key));
    const most = (behind.length > 0 ? behind : [...counts])
      .reduce((a, b) => (b[1] > a[1] ? b : a))[0];
    const back = [most >> 16, (most >> 8) & 255, most & 255];
    const front = back.map((value, i) => color[i] * color[3] + value * (1 - color[3]));
    const [light, dark] = [luminance(front), luminance(back)].sort((a, b) => b - a);
    const ratio = (light + 0.05) / (dark + 0.05);
    return ratio >= minimum ? [] : [`${where}: ${text} ${ratio.toFixed(2)}:1 on rgb(${back})`];
  });
}"""


# aquarium:begin block external-access
def _every_operation_drawn(page: Page) -> None:
    """Gives the page its whole height as its window, so that Swagger UI draws every operation.

    From 150 groups and operations together Swagger UI draws only those in the window; a project
    reaches that soon (UI-14, UI-18). The count of the contract says that none is left out.
    """
    paths = page.request.get("/api/openapi.json").json()["paths"]
    operations = sum(
        isinstance(operation, dict) and "operationId" in operation
        for path in paths.values()
        for operation in path.values()
    )
    width = page.evaluate("innerWidth")
    for _ in range(5):  # each new height may draw more, which makes the page longer again
        height = page.evaluate("document.documentElement.scrollHeight")
        page.set_viewport_size({"width": width, "height": height})
        if page.evaluate("document.documentElement.scrollHeight") == height:
            break
    expect(page.locator(".swagger-ui .opblock")).to_have_count(operations)


def _scrolled_to_operation(page: Page, path: str) -> None:
    """Scrolls the reference until the operation is drawn, as a person reaches it in a long one."""
    shown = page.locator(".opblock-summary-path").get_by_text(path, exact=True)
    for _ in range(100):
        if shown.count():
            return
        page.evaluate("window.scrollBy(0, innerHeight / 2)")
        page.wait_for_timeout(100)
    pytest.fail(f"{path} is never drawn")


# aquarium:end block external-access
def _steady_texts_and_shot(
    page: Page, *, disabled: bool = False
) -> tuple[list[dict[str, Any]], bytes]:
    """The texts and a screenshot of the whole page, taken while nothing on it moves.

    A part that comes late, such as a chart or a QR code, moves everything below it; a text measured
    before and drawn after would be compared with whatever came to lie at its old place.
    """
    for _ in range(10):
        texts = page.evaluate(_TEXTS, disabled)
        shot = page.screenshot(full_page=True, animations="disabled")
        if page.evaluate(_TEXTS, disabled) == texts:
            return texts, shot
        page.wait_for_timeout(200)
    pytest.fail("the page kept moving")


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize(
    "shown",
    [
        ("/app/styleguide", "#tokens tbody tr"),
        ("/app/admin/api", ".swagger-ui .opblock"),  # aquarium:block external-access
    ],
)
def test_every_text_of_the_workbench_keeps_its_contrast_as_drawn(
    browser: Browser,
    server: Running,
    signed_in: Any,
    scheme: Literal["light", "dark"],
    shown: tuple[str, str],
) -> None:
    """UI-12, UI-14: every text of every section in both schemes, the bar and the sidebar on the
    glass of the modern layer too, and the API's reference below its page header, measured by the
    pixels of a screenshot of the whole page."""
    pages = watched(
        browser, server, storage_state=signed_in, color_scheme=scheme, reduced_motion="reduce"
    )
    page = next(pages)
    path, ready = shown
    page.goto(path)
    expect(page.locator(ready).first).to_be_visible()
    page.wait_for_load_state("networkidle")
    # aquarium:begin block external-access
    if path == "/app/admin/api":
        _every_operation_drawn(page)
    # aquarium:end block external-access
    page.evaluate("document.fonts.ready.then(() => true)")
    texts, shot = _steady_texts_and_shot(page)
    too_faint = page.evaluate(_TOO_FAINT, [base64.b64encode(shot).decode("ascii"), texts])
    next(pages, None)
    assert len(texts) > 100
    assert too_faint == []


# What a disabled text keeps at least against what is drawn behind it (UI-14): Bootstrap's dimmed
# colors left the white text of a primary button 1.3:1 on its paler blue; the template's own
# neutral look holds 3:1.
_DISABLED_FLOOR = 3


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_every_disabled_control_of_the_workbench_stays_readable(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """UI-14: WCAG exempts disabled controls from its contrast; measured as drawn, their texts
    still stand out from what is behind them."""
    pages = watched(
        browser, server, storage_state=signed_in, color_scheme=scheme, reduced_motion="reduce"
    )
    page = next(pages)
    page.goto("/app/styleguide")
    expect(page.locator("#tokens tbody tr").first).to_be_visible()
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready.then(() => true)")
    texts, shot = _steady_texts_and_shot(page, disabled=True)
    floored = [{**text, "minimum": _DISABLED_FLOOR} for text in texts]
    too_faint = page.evaluate(_TOO_FAINT, [base64.b64encode(shot).decode("ascii"), floored])
    next(pages, None)
    assert {"buttons", "forms", "setting"} <= {text["where"] for text in texts}
    assert too_faint == []


# The top border of each part of every combobox of the workbench, as drawn: its field and the
# button that opens its list.
_COMBOBOX_BORDERS = """() => [...document.querySelectorAll("#combobox .input-group")]
  .map(group => [...group.querySelectorAll(":scope > .btn, .form-control")]
    .map(part => getComputedStyle(part).borderTopColor))"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_button_of_a_combobox_has_the_border_of_its_field(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """UI-14: the button that opens a combobox's list belongs to its field and takes the field's
    border (3:1, WCAG 2.2 1.4.11), not the paler one of a button."""
    pages = watched(
        browser, server, storage_state=signed_in, color_scheme=scheme, reduced_motion="reduce"
    )
    page = next(pages)
    page.goto("/app/styleguide")
    expect(page.locator("#combobox .b-autocomplete").first).to_be_visible()
    borders = page.evaluate(_COMBOBOX_BORDERS)
    next(pages, None)
    assert borders and all(len(colors) == 2 for colors in borders)  # each one's field and button
    assert all(len(set(colors)) == 1 for colors in borders), borders


# Where the focus is, two frames after it came (CodeMirror marks its focus in the next one): its
# section, whether it shows (an outline or a ring on the element, on a CodeMirror field on the
# field's wrapper), and its name from aria-labelledby, aria-label, a label, its text, title or alt.
_FOCUS = """async () => {
  for (let frame = 0; frame < 2; frame += 1) {
    await new Promise(resolve => requestAnimationFrame(resolve));
  }
  const element = document.activeElement;
  const ring = e => {
    const style = getComputedStyle(e);
    return (style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0)
      || style.boxShadow !== "none";
  };
  const field = element.closest(".code-editor");
  const shown = ring(element) || (field !== null && ring(field));
  const labeledBy = (element.getAttribute("aria-labelledby") ?? "").split(/\\s+/)
    .map(id => document.getElementById(id)?.textContent ?? "").join(" ");
  const labels = [...(element.labels ?? [])].map(label => label.textContent).join(" ");
  const name = [labeledBy, element.getAttribute("aria-label"), labels, element.textContent,
    element.getAttribute("title"), element.getAttribute("alt")].find(text => text?.trim());
  return {
    section: element.closest("main section.card[id]")?.id ?? null,
    inMain: element.closest("main") !== null,
    what: element.outerHTML.slice(0, 80),
    shown,
    named: Boolean(name),
  };
}"""
# The sections with a control the keyboard can reach.
_SECTIONS_WITH_CONTROLS = """() => [...document.querySelectorAll("main section.card[id]")]
  .filter(section => [...section.querySelectorAll(
      "a[href], button, input, select, textarea, [tabindex], [contenteditable=true]")]
    .some(e => e.tabIndex >= 0 && !e.disabled && e.getClientRects().length > 0))
  .map(section => section.id)"""


def test_the_keyboard_goes_through_every_section_of_the_workbench_with_a_visible_focus(
    page: Page,
) -> None:
    """UI-12, UI-14: Tab goes from the search through every section and out of the view again, no
    example holds it; each stop shows its focus and has a name."""
    page.goto("/app/styleguide")
    expect(page.locator("#tokens tbody tr").first).to_be_visible()
    controls = page.evaluate(_SECTIONS_WITH_CONTROLS)
    page.get_by_label("Find a section").focus()
    stops = []
    for _ in range(1000):
        page.keyboard.press("Tab")
        stop = page.evaluate(_FOCUS)
        if not stop["inMain"]:
            break
        stops.append(stop)
    else:
        pytest.fail("the focus never left the workbench")
    reached = {stop["section"] for stop in stops}
    assert controls
    assert [section for section in controls if section not in reached] == []
    assert [(stop["section"], stop["what"]) for stop in stops if not stop["shown"]] == []
    assert [stop["what"] for stop in stops if not stop["named"]] == []


def test_the_code_editor_shows_its_focus_ring_the_moment_it_takes_the_focus(page: Page) -> None:
    """UI-14: the ring follows the browser's focus at once, not CodeMirror's class `cm-focused`,
    which comes in a timer after it and came too late on a busy machine."""
    page.goto("/app/styleguide")
    expect(page.locator("#tokens tbody tr").first).to_be_visible()
    page.locator("#diff .code-editor").first.scroll_into_view_if_needed()
    expect(page.locator("#diff .cm-content").first).to_be_visible()
    focused = page.evaluate(
        """() => {
          const content = document.querySelector('#diff .cm-content');
          content.focus();
          const field = content.closest('.code-editor');
          return [document.activeElement === content, getComputedStyle(field).outlineStyle];
        }"""
    )
    assert focused == [True, "solid"]


# aquarium:begin block sortable
_HANDLES = "list => [...list.querySelectorAll('.sortable-handle')].map(h => h.ariaLabel)"


def test_the_workbench_orders_a_list_by_pointer_and_by_keyboard_under_the_csp(page: Page) -> None:
    """UI-12, UI-14, SEC-08: SortableJS drags an entry by its handle without a style element; the
    keyboard picks one up, moves it and puts it down, and a live region says every step."""
    page.goto("/app/styleguide#sortable")
    pane = page.locator("#sortable .workbench-pane").first
    entries = pane.get_by_role("list")
    expect(entries.get_by_role("listitem")).to_have_count(5)
    styles = page.evaluate(_STYLES)
    before = entries.evaluate(_HANDLES)
    handles = entries.locator(".sortable-handle")
    handles.first.scroll_into_view_if_needed()
    handles.first.drag_to(entries.get_by_role("listitem").nth(3))
    page.wait_for_function(
        f"([list, first]) => ({_HANDLES})(list)[0] !== first",
        arg=[entries.element_handle(), before[0]],
    )
    after = entries.evaluate(_HANDLES)
    assert sorted(after) == sorted(before)
    assert after.index(before[0]) > 0
    live = pane.locator("[aria-live=assertive]")
    expect(live).to_have_text(re.compile(r" put down at position \d of 5\.$"))
    first = handles.first
    name = first.get_attribute("aria-label")
    first.focus()
    page.keyboard.press("Space")
    expect(first).to_have_attribute("aria-pressed", "true")
    expect(live).to_have_text(re.compile(r" picked up, position 1 of 5\.$"))
    page.keyboard.press("ArrowDown")
    expect(live).to_have_text(re.compile(r" at position 2 of 5\.$"))
    expect(page.locator(":focus")).to_have_attribute("aria-label", name or "")
    page.keyboard.press("Space")
    expect(live).to_have_text(re.compile(r" put down at position 2 of 5\.$"))
    assert entries.evaluate(_HANDLES)[1] == name
    assert page.evaluate(_STYLES) == styles  # a console error, a CSP violation too, fails the test


# aquarium:end block sortable
# aquarium:begin block dashboard
# The places of the dashboard's tiles as GridStack keeps them on their frames.
_TILES = """grid => Object.fromEntries([...grid.querySelectorAll('.grid-stack-item')]
  .map(frame => [frame.getAttribute('gs-id'), [frame.gridstackNode.x, frame.gridstackNode.y,
    frame.gridstackNode.w, frame.gridstackNode.h]]))"""


def test_the_workbench_arranges_tiles_by_pointer_and_keyboard_and_keeps_the_layout(
    page: Page,
) -> None:
    """UI-12, UI-14, SEC-08, STK-04: GridStack drags a tile by its handle through CSS variables, no
    style element; the keyboard moves and resizes one, every step announced; the layout is the
    account's on the server, there after a reload, and back to the tiles' order on request."""
    page.goto("/app/styleguide#dashboard")
    section = page.locator("#dashboard")
    grid = section.locator(".grid-stack")
    expect(grid.locator(".grid-stack-item")).to_have_count(4)
    reset = section.get_by_role("button", name="Back to the standard layout")
    reset.click()
    expect(reset).to_be_enabled()
    styles = page.evaluate(_STYLES)
    before = grid.evaluate(_TILES)
    assert before["jobs"][:2] == [0, 0]
    handle = section.get_by_role("button", name="Move or resize Jobs")
    handle.scroll_into_view_if_needed()
    box = section.locator(".grid-stack-item[gs-id=memory]").bounding_box()
    assert box is not None
    handle.hover()
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] + 40, steps=12)
    page.mouse.up()
    page.wait_for_function(
        "grid => grid.querySelector('[gs-id=jobs]').gridstackNode.y > 0", arg=grid.element_handle()
    )
    live = section.locator("[aria-live=assertive]")
    handle.focus()
    page.keyboard.press("Space")
    expect(handle).to_have_attribute("aria-pressed", "true")
    expect(live).to_have_text(re.compile(r"^Jobs picked up, column \d+, row \d+, 3 by 2 cells\.$"))
    page.keyboard.press("Shift+ArrowDown")
    expect(live).to_have_text("Jobs is 3 by 3 cells.")
    page.keyboard.press("Space")
    arranged = grid.evaluate(_TILES)
    assert arranged["jobs"][3] == 3
    # Stored a moment after the last change (SAVE_AFTER), then there after a reload.
    page.wait_for_timeout(1_500)
    page.reload()
    expect(grid.locator(".grid-stack-item")).to_have_count(4)
    expect(page.locator("#dashboard [gs-id=jobs]")).to_have_attribute("gs-h", "3")
    assert grid.evaluate(_TILES) == arranged
    reset.click()
    page.wait_for_function(
        "grid => grid.querySelector('[gs-id=jobs]').gridstackNode.h === 2",
        arg=grid.element_handle(),
    )
    assert grid.evaluate(_TILES) == before
    assert page.evaluate(_STYLES) == styles  # a console error, a CSP violation too, fails the test


# aquarium:end block dashboard
# aquarium:begin block panes
_FIRST_PANE = "split => split.querySelector('.splitpanes__pane').getBoundingClientRect().width"
# What moves in the next animation frame has moved after two.
_TWO_FRAMES = "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"


def test_the_workbench_splits_list_and_detail_by_pointer_and_keyboard(page: Page) -> None:
    """UI-12, UI-14, SEC-08: the splitter between the panes is dragged and moved with the arrow
    keys, says its value, and the sizes stay in the browser after a reload."""
    page.goto("/app/styleguide#panes")
    split = page.locator("#panes .splitpanes")
    splitter = split.get_by_role("separator", name="Between Names of the example and Details")
    expect(splitter).to_have_attribute("aria-valuenow", "35")
    styles = page.evaluate(_STYLES)
    width = split.evaluate(_FIRST_PANE)
    splitter.scroll_into_view_if_needed()
    box = splitter.bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + 80, box["y"] + box["height"] / 2, steps=8)
    page.mouse.up()
    # splitpanes moves the splitter in the next animation frame.
    page.wait_for_function(
        f"([split, width]) => ({_FIRST_PANE})(split) > width + 40",
        arg=[split.element_handle(), width],
    )
    page.evaluate(_TWO_FRAMES)
    dragged = split.evaluate(_FIRST_PANE)
    splitter.focus()
    page.keyboard.press("ArrowLeft")
    page.evaluate(_TWO_FRAMES)
    expect(splitter).not_to_have_attribute("aria-valuenow", "35")
    now = splitter.get_attribute("aria-valuenow")
    assert split.evaluate(_FIRST_PANE) < dragged
    page.reload()
    expect(page.locator("#panes .splitpanes__splitter")).to_have_attribute(
        "aria-valuenow", now or ""
    )
    assert page.evaluate(_STYLES) == styles


# aquarium:end block panes
def test_the_tab_icon_with_the_dot_loads_under_the_csp(page: Page) -> None:
    """UI-12, SEC-08, STK-02: the icon with the red dot is the program's own file, as the CSP wants
    it; the workbench shows both icons and what this browser can do of the signals."""
    page.goto("/app/styleguide#signals")
    section = page.locator("#signals")
    expect(section.locator("dl")).to_contain_text("Screen stays awake")
    styles = page.evaluate(_STYLES)
    for address in ("/icon.svg", "/icon-alert.svg"):
        picture = section.locator(f"img[src='{address}']")
        picture.scroll_into_view_if_needed()
        expect(picture).to_have_js_property("complete", True)
        assert picture.evaluate("img => img.naturalWidth") > 0
    assert page.evaluate(_STYLES) == styles


# aquarium:begin block feedback
def test_the_account_offers_the_three_cues(page: Page) -> None:
    """UI-12: the user's page offers the three cues, off by default; the workbench what this
    browser can do of them."""
    page.goto("/app/styleguide#cues")
    expect(page.locator("#cues dl")).to_contain_text("Tones (Web Audio)")
    page.goto("/app/account")
    cues = page.locator(
        "section.card", has=page.get_by_role("heading", name="Tones, speech and notifications")
    )
    for name in ("Sounds", "Speech", "Notifications"):
        expect(cues.get_by_label(name)).not_to_be_checked()


# aquarium:end block feedback


def test_the_app_switches_views_without_a_page_load_and_keeps_them_on_reload(page: Page) -> None:
    page.goto("/app/")
    heading = page.locator("main h1")
    expect(heading).to_have_text("Status")
    expect(page).to_have_title(re.compile(r"^Status · "))
    assert page.evaluate("document.documentElement.lang") == "en"
    page.evaluate("window.loaded = true")
    navigation = page.get_by_role("navigation")
    navigation.get_by_role("link", name="Administration").click()
    page.wait_for_url("**/app/admin")
    page.locator("main a.card", has_text="Events").click()
    page.wait_for_url("**/app/admin/events")
    expect(heading).to_have_text("Events")
    assert page.evaluate("window.loaded") is True  # the router, not a new page
    page.reload()
    expect(heading).to_have_text("Events")
    expect(navigation.locator("a.active")).to_have_text("Administration")
    expect(page.locator("tbody tr").first).to_be_visible()
    page.get_by_role("link", name="Back to the administration").click()
    page.wait_for_url("**/app/admin")
    expect(heading).to_have_text("Administration")


def test_on_a_narrow_screen_the_views_are_in_a_side_panel_that_closes_on_a_choice(
    page: Page,
) -> None:
    """UI-05: the sidebar gives way to a side panel behind the menu button."""
    page.set_viewport_size({"width": 420, "height": 800})
    page.goto("/app/")
    expect(page.locator("aside.navbar-vertical")).to_be_hidden()
    page.get_by_role("button", name="Menu").click()
    panel = page.locator(".app-menu")
    expect(panel).to_be_visible()
    panel.get_by_role("link", name="Jobs").click()
    page.wait_for_url("**/app/jobs")
    expect(page.locator("main h1")).to_have_text("Jobs")
    expect(panel).to_be_hidden()


@pytest.fixture
def leaving(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:  # noqa: ARG001 - a fixture that only has to run first
    """A browser that is not signed in and signs out again.

    Once signed out, the app's page may come from the browser, which keeps it for an installed
    app; the app then finds the session gone (`401`, which Chromium reports on the console) and
    goes to the sign-in itself (UI-05).
    """
    yield from watched(browser, server, expected=r"status of 401 \(Unauthorized\)")


def test_the_app_signs_out_through_the_server_and_comes_back_after_thesign_in(
    leaving: Page,
) -> None:
    """UI-03, UI-05: a session of its own, so that the other tests stay signed in."""
    leaving.goto("/app/admin/events")
    leaving.wait_for_url(re.compile(r"/login\?next=%2Fapp%2Fadmin%2Fevents$"))
    sign_in(leaving)
    leaving.wait_for_url("**/app/admin/events")
    leaving.get_by_role("button", name="Signed in as admin").click()
    leaving.get_by_role("button", name="Sign out").click()
    leaving.wait_for_url(re.compile(r"/logged-out$"))
    expect(leaving.get_by_role("status")).to_contain_text("You are signed out.")
    leaving.wait_for_url(re.compile(r"/login$"), timeout=10_000)  # after the countdown
    leaving.goto("/app/")
    leaving.wait_for_url(re.compile(r"/login\?next=%2Fapp%2F$"))


def test_signing_out_in_one_tab_signs_out_a_hidden_tab_at_once(leaving: Page) -> None:
    """UI-05: a hidden tab polls no more; the other tab's sign-out still reaches it."""
    leaving.goto("/login")
    sign_in(leaving)
    leaving.wait_for_url("**/app/")
    other = leaving.context.new_page()
    other.goto("/app/jobs")
    expect(other.locator("main h1")).to_have_text("Jobs")
    other.evaluate(
        """() => {
            Object.defineProperty(document, "visibilityState", { value: "hidden" });
            document.dispatchEvent(new Event("visibilitychange"));
        }"""
    )
    leaving.get_by_role("button", name="Signed in as admin").click()
    leaving.get_by_role("button", name="Sign out").click()
    leaving.wait_for_url(re.compile(r"/logged-out$"))
    other.wait_for_url(
        re.compile(r"/logged-out\?reason=signed-out&next=%2Fapp%2Fjobs$"), timeout=5_000
    )
    expect(other.get_by_role("status")).to_contain_text("You are signed out.")


def test_the_page_signed_out_waits_for_a_key_and_says_why(visitor: Page) -> None:
    """UI-03, WCAG 2.2.1: any key stops the countdown; "Sign in now" opens the sign-in at once."""
    stop_the_clock(visitor)
    visitor.goto("/logged-out?reason=expired&next=%2Fapp%2Fjobs")
    status = visitor.get_by_role("status")
    expect(status).to_contain_text("Your session has expired.")
    expect(status).to_contain_text("The sign-in opens in 5 s.")
    visitor.clock.run_for(2000)
    expect(status.locator("[aria-hidden=true]")).to_have_text("The sign-in opens in 3 s.")
    visitor.keyboard.press("Tab")
    visitor.clock.run_for(10_000)
    expect(visitor.get_by_text("The sign-in waits for you.")).to_be_visible()
    assert visitor.url.endswith("/logged-out?reason=expired&next=%2Fapp%2Fjobs")
    visitor.get_by_role("link", name="Sign in now").click()
    visitor.wait_for_url(re.compile(r"/login\?next=%2Fapp%2Fjobs$"))


# aquarium:begin block two-factor
def test_an_account_signs_in_with_its_second_factor_and_out_again(
    browser: Browser,
    server: Running,
    signed_in: Any,  # noqa: ARG001 - the setup is done
) -> None:
    """SEC-09, UI-03: set up on the user page; then the sign-in island asks for the code."""
    from app.modules.accounts.domain import two_factor as totp  # noqa: PLC0415 - block two-factor

    run(server, "new", "user", "dora", stdin=f"{PASSWORD}\n")
    pages = watched(browser, server, expected=r"status of 401 \(Unauthorized\)")
    page = next(pages)
    page.goto("/login")
    page.get_by_label("User name").fill("dora")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_url("**/app/")
    page.goto("/app/account")
    page.get_by_role("button", name="Set up").click()
    page.get_by_label("Your password").fill(PASSWORD)
    page.get_by_role("button", name="Continue").click()
    key = page.locator("main p", has_text="Or type in this key:").locator("code")
    secret = base64.b32decode(key.inner_text() + "=" * (-len(key.inner_text()) % 8))
    now = totp.step_of(time.time())
    page.get_by_label("The code the app shows now").fill(totp.code_at(secret, now))
    page.get_by_role("button", name="Switch on").click()
    page.get_by_role("button", name=re.compile(r"^Saved . continue$")).click()
    page.get_by_role("button", name="Signed in as dora").click()
    page.get_by_role("button", name="Sign out").click()
    page.wait_for_url(re.compile(r"/logged-out$"))
    page.get_by_role("link", name="Sign in now").click()
    page.wait_for_url(re.compile(r"/login$"))
    page.get_by_label("User name").fill("dora")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    code = page.get_by_label("Code", exact=True)
    expect(code).to_be_focused()
    code.fill(totp.code_at(secret, now + 1))  # the code that switched it on counts no more
    page.get_by_role("button", name="Confirm").click()
    page.wait_for_url("**/app/")
    expect(page.get_by_role("button", name="Signed in as dora")).to_be_visible()
    next(pages, None)


# aquarium:end block two-factor


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("path", ["/login", "/logged-out?reason=password"])
def test_the_islands_look_like_the_app_in_both_schemes_and_on_a_phone(
    browser: Browser,
    server: Running,
    signed_in: Any,  # noqa: ARG001 - the setup is done
    scheme: Literal["light", "dark"],
    path: str,
) -> None:
    """UI-03: the app's tokens and components, no CSP violation, no page wider than a phone."""
    expected = server.theme.dark if scheme == "dark" else server.theme.tokens
    pages = watched(browser, server, color_scheme=scheme, viewport={"width": 390, "height": 800})
    page = next(pages)
    page.goto(path)
    expect(page.locator("#island .card h1")).to_be_visible()
    body = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert body == rgb(expected["color-background"])
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert page.evaluate("typeof window.htmx") == "undefined"  # htmx and Vue never share a page
    next(pages, None)


def test_the_message_of_a_changed_preference_undoes_it(page: Page) -> None:
    """UI-07: "Undo" in the message gives the user its own or its inherited theme again."""
    page.goto("/app/account")
    theme = page.locator("main").get_by_label("Theme")
    expect(theme).to_be_enabled()
    before = theme.input_value()
    choice = "light" if before != "light" else "dark"
    theme.select_option(choice)
    note = page.locator(".toast", has_text="Preferences saved.")
    note.get_by_role("button", name="Undo").click()
    expect(page.locator(".toast", has_text="Your preferences are as before again.")).to_be_visible()
    expect(theme).to_have_value(before)
    expect(note).to_have_count(0)


@pytest.fixture(scope="module")
def dev_server(server: Running) -> Iterator[Running]:
    """`scripts/vue.py dev` on a free port: Vite's dev server in front of the test's `serve`."""
    port = free_port()
    variables = {**os.environ, "AQUARIUM_DEV_PORT": str(port), "AQUARIUM_DEV_TARGET": server.base}
    # Each worker of the parallel run starts a dev server of its own, on its own port: Vite's lock
    # of one dev process per project (since Vite 8.4) is meant for a person's terminal, not these.
    command = ["npm", "run", "dev", "--", "--bypass-lock"]
    process = subprocess.Popen(  # noqa: S603 - the project's own dev server
        command, cwd=ROOT / "frontend", env=variables, start_new_session=True
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 60
    while True:
        try:
            with urllib.request.urlopen(f"{base}/static/build/vue/@vite/client", timeout=2):  # noqa: S310 - the test's own local server
                break
        except OSError:
            if process.poll() is not None or time.monotonic() > deadline:
                raise
            time.sleep(0.2)
    yield Running(base, server.config, server.theme)
    os.killpg(process.pid, signal.SIGTERM)
    process.wait(30)


def test_through_the_dev_server_one_signs_in_as_in_production(
    browser: Browser,
    dev_server: Running,
    signed_in: Any,  # noqa: ARG001 - the user exists
) -> None:
    """UI-10: cookie, CSRF and addresses on the dev server's one origin, without a CSP error."""
    pages = watched(browser, dev_server)
    page = next(pages)
    page.goto("/login")
    scripts = page.locator("script[type=module]").evaluate_all("s => s.map(e => e.src)")
    assert f"{dev_server.base}/static/build/vue/src/islands/main.ts" in scripts
    sign_in(page)
    page.wait_for_url(f"{dev_server.base}/app/")
    expect(page.locator("h1")).to_be_visible()
    next(pages, None)


def test_through_the_dev_server_the_app_runs_from_its_sources_with_hot_reload(
    browser: Browser, dev_server: Running, signed_in: Any
) -> None:
    """UI-10: Vite's client, the sources and the Vue DevTools, under the dev server's CSP."""
    pages = watched(browser, dev_server, storage_state=signed_in)
    page = next(pages)
    messages: list[str] = []
    page.on("console", lambda message: messages.append(message.text))
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Status")
    scripts = page.locator("script[type=module]").evaluate_all("s => s.map(e => e.src)")
    assert f"{dev_server.base}/static/build/vue/src/app/main.ts" in scripts
    background = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert background == rgb(dev_server.theme.tokens["color-background"])
    page.wait_for_function("() => document.querySelector('#__vue-devtools-container__') !== null")
    deadline = time.monotonic() + 10
    while not any("[vite] connected" in text for text in messages):
        assert time.monotonic() < deadline, messages
        page.wait_for_timeout(100)
    next(pages, None)


# aquarium:begin block external-access
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_api_reference_renders_under_the_csp_on_the_tokens(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """Swagger UI on the administration page, in both schemes, without a console error (UI-18)."""
    expected = server.theme.dark if scheme == "dark" else server.theme.tokens
    pages = watched(browser, server, storage_state=signed_in, color_scheme=scheme)
    page = next(pages)
    page.goto("/app/admin")
    page.locator("main a.card", has_text="API reference").click()
    page.wait_for_url("**/app/admin/api")
    expect(page.locator("main h1")).to_have_text("API reference")
    reference = page.locator(".api-reference")
    expect(reference).to_have_attribute("lang", "en")
    expect(reference.locator(".opblock").first).to_be_visible(timeout=15_000)
    _scrolled_to_operation(page, "/api/v1/dir/job")
    exact = page.get_by_text("/api/v1/dir/job", exact=True)
    job = reference.locator(".opblock-get").filter(has=exact)
    expect(job.get_by_text("/api/v1/dir/job", exact=True)).to_be_visible()
    method = job.locator(".opblock-summary-method")
    background = method.evaluate("element => getComputedStyle(element).backgroundColor")
    assert background == rgb(expected["color-accent"])
    # The server runs from a Git checkout, in development mode: "Try it out" is there.
    job.locator(".opblock-summary").click()
    expect(job.get_by_role("button", name="Try it out")).to_be_visible()
    next(pages, None)  # closes the browser and checks the console


# The boxes of the texts an element shows, whole, in its visible part, as _TEXTS measures them.
_SHOWN = """(root) => {
  const view = root.getBoundingClientRect();
  const boxes = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const range = document.createRange();
    range.selectNodeContents(walker.currentNode);
    const box = range.getBoundingClientRect();
    if (box.top >= view.top && box.bottom <= view.bottom) {
      boxes.push([box.left + scrollX, box.top + scrollY, box.width, box.height].map(Math.round));
    }
  }
  return boxes;
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_authorize_names_the_ways_in_from_outside_and_keeps_its_contrast(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """UI-18, UI-14: the dialog "Authorize" names the bearer token and OAuth 2 with its token
    address, and every text in it keeps its contrast as drawn, in both schemes."""
    pages = watched(
        browser, server, storage_state=signed_in, color_scheme=scheme, reduced_motion="reduce"
    )
    page = next(pages)
    page.goto("/app/admin/api")
    reference = page.locator(".api-reference")
    expect(reference.locator(".opblock").first).to_be_visible(timeout=15_000)
    reference.locator(".scheme-container .btn.authorize").click()
    dialog = reference.locator(".dialog-ux .modal-ux")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("bearer (http, Bearer)")
    expect(dialog).to_contain_text("oauth2 (OAuth2, clientCredentials)")
    expect(dialog).to_contain_text("/o/token/")
    expect(dialog).not_to_contain_text("authorizationCode")  # MCP's, never the API's
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready.then(() => true)")
    # The dialog stays in the middle of the window and scrolls its content: measured in the window,
    # one view of the content at a time. Only its own texts count, as the page behind it lies under
    # Swagger UI's dark backdrop.
    content = dialog.locator(".modal-ux-content")
    page.evaluate("window.scrollTo(0, 0)")
    measured, too_faint = 0, []
    while True:
        texts = page.evaluate(_TEXTS, False)
        shot = page.screenshot(animations="disabled")
        shown = [*dialog.locator(".modal-ux-header").evaluate(_SHOWN), *content.evaluate(_SHOWN)]
        inside = [text for text in texts if [round(v) for v in text["box"]] in shown]
        measured += len(inside)
        too_faint += page.evaluate(_TOO_FAINT, [base64.b64encode(shot).decode("ascii"), inside])
        if content.evaluate("e => e.scrollTop + e.clientHeight >= e.scrollHeight - 1"):
            break
        content.evaluate("e => { e.scrollTop += e.clientHeight / 2; }")
    page.keyboard.press("Escape")
    next(pages, None)
    assert measured > 20
    assert too_faint == []


# aquarium:end block external-access


def test_the_theme_follows_the_account_across_pages_and_reloads(page: Page) -> None:
    """UI-11: the choice is stored on the server; the app, the browser's frame and the Django
    pages show it, after a reload too."""
    page.emulate_media(color_scheme="light")
    page.goto("/app/")
    root = page.locator("html")
    expect(root).not_to_have_attribute("data-bs-theme", re.compile(".*"))
    try:
        page.get_by_role("button", name=re.compile("^Theme")).click()
        page.get_by_role("menuitemradio", name="Dark").click()
        expect(root).to_have_attribute("data-bs-theme", "dark")
        background = page.evaluate("getComputedStyle(document.body).backgroundColor")
        assert background != rgb("#fafafa")
        # aquarium:begin block installable-app
        # The browser's frame takes the chosen background, whatever the device is set to.
        frame = page.evaluate(
            "[...document.querySelectorAll('meta[name=theme-color]')].map((meta) => meta.content)"
        )
        assert frame == ["#171717", "#171717"]
        # aquarium:end block installable-app
        page.reload()
        expect(root).to_have_attribute("data-bs-theme", "dark")
        # aquarium:begin block installable-app
        assert page.evaluate(
            "[...document.querySelectorAll('meta[name=theme-color]')].map((meta) => meta.content)"
        ) == ["#171717", "#171717"]
        # aquarium:end block installable-app
        page.goto("/app/styleguide")
        expect(root).to_have_attribute("data-bs-theme", "dark")
    finally:
        page.goto("/app/")
        page.get_by_role("button", name=re.compile("^Theme")).click()
        page.get_by_role("menuitemradio", name="As the device is set").click()
        expect(root).not_to_have_attribute("data-bs-theme", re.compile(".*"))


def test_the_command_palette_opens_a_view_with_the_keyboard_alone(page: Page) -> None:
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Status")
    page.keyboard.press("Control+k")
    search = page.get_by_role("combobox", name="Search commands and views")
    expect(search).to_be_focused()
    search.fill("event")
    expect(page.get_by_role("option").first).to_contain_text("Events")
    page.keyboard.press("Enter")
    page.wait_for_url("**/app/admin/events")
    expect(page.locator("main h1")).to_have_text("Events")
    expect(page.get_by_role("dialog", name="Commands and views")).to_be_hidden()
    # The dialog gives the focus back once it has closed: a "?" in its field would be typed.
    expect(page.locator(".modal :focus")).to_have_count(0)
    page.keyboard.press("?")
    expect(page.get_by_role("dialog", name="Keyboard shortcuts")).to_be_visible()


def test_the_status_page_draws_its_charts_under_the_csp_with_their_tables(page: Page) -> None:
    """UI-13, UI-14, SEC-08: the worker process measured the first minute at its start; ECharts
    draws into canvases with aria, without an inline style; every chart has its data as a table."""
    page.goto("/app/")
    charts = page.locator("figure.chart-frame")
    expect(charts).to_have_count(3)
    for index in range(3):
        chart = charts.nth(index)
        expect(chart.locator("canvas").first).to_be_visible()
        # ECharts' aria describes the chart in words on its container.
        label = chart.locator("[aria-label]").first.get_attribute("aria-label") or ""
        assert len(label) > 20, label
    button = charts.first.locator("button[aria-expanded]")
    expect(button).to_have_text("Show the data as a table")
    button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    expect(button).to_have_text("Hide the table")
    expect(charts.first.locator("tbody tr").first).to_be_visible()
    # No HTML tooltip with inline styles: the tooltip is drawn into the canvas.
    box = charts.first.locator("canvas").first.bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + box["width"] - 10, box["y"] + box["height"] / 2)
    html_tooltip = "figure.chart-frame div[style*='position: absolute'][style*='z-index']"
    assert page.locator(html_tooltip).count() == 0


def test_a_backup_from_the_app_runs_as_a_job_whose_output_shows(page: Page) -> None:
    """BAK-01, DAT-10: the backups page queues a job; its page shows the lines its process wrote."""
    page.goto("/app/backups")
    page.get_by_role("button", name="Back up now").click()
    toast = page.locator(".toast", has_text="The backup runs as job")
    expect(toast).to_be_visible()
    number = re.search(r"job (\d+)", toast.inner_text())
    assert number is not None
    page.goto(f"/app/jobs/{number.group(1)}")
    expect(page.locator("main h1")).to_contain_text(f"Job {number.group(1)}: backup")
    expect(page.locator("main .datagrid .badge")).to_have_text("finished", timeout=30_000)
    log = page.get_by_role("log", name="Output")
    expect(log).to_be_visible()
    expect(log.locator(".log-line").first).to_be_visible()
    expect(log).to_contain_text("event=backup_created")
    log.focus()
    expect(log).to_be_focused()  # a scrolling region the keyboard reaches


def test_a_schedule_is_made_with_the_selection_fields(page: Page) -> None:
    """DAT-16: the fields write the cron string; the list says it in words, as the CLI does."""
    page.goto("/app/schedules")
    page.get_by_role("button", name="New schedule").click()
    page.get_by_label("Name").fill("browser-verify")
    page.get_by_label("Command line").fill("verify b.tar.gz")
    page.get_by_label("Repeat").select_option("week")
    page.get_by_label("Day of the week").select_option(label="Friday")
    page.get_by_label("Time").fill("22:15")
    expect(page.get_by_text("weekly on Friday at 22:15")).to_be_visible()
    page.get_by_role("button", name="Save").click()
    card = page.locator("main li", has_text="browser-verify")
    expect(card).to_contain_text("weekly on Friday at 22:15")
    card.get_by_role("button", name="Delete").click()
    dialog = page.get_by_role("dialog", name="Delete the schedule")
    dialog.get_by_role("button", name="Delete").click()
    expect(card).to_have_count(0)


# aquarium:begin block example
def test_a_list_of_a_module_is_changed_one_entry_per_line(page: Page) -> None:
    """FMT-10: `example.extensions` on the settings page, checked per entry, saved as for `set`."""
    page.goto("/app/settings")
    form = page.locator(".setting-field", has=page.locator("code", has_text="example.extensions"))
    entries = form.get_by_label("File extensions")
    expect(entries).to_be_editable()
    entries.fill("jpg\n.png")
    form.get_by_role("button", name="Save").click()
    expect(form.locator(".invalid-feedback")).to_have_text("The entry .png is not allowed.")
    entries.fill("jpg\n\n png ")
    form.get_by_role("button", name="Save").click()
    expect(page.locator(".toast", has_text="Saved: example.extensions.")).to_be_visible()
    page.reload()
    expect(entries).to_have_value("jpg\npng")
    form.get_by_role("button", name="Back to the default").click()
    expect(entries).to_have_value("")


# aquarium:end block example
def test_a_browser_reports_its_web_vitals_when_a_page_hides(page: Page) -> None:
    """LOG-13: `web-vitals` measures the app; leaving the page sends the values, kept alive."""
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Status")
    # The heading is in the page before the browser paints it; FCP exists only after that paint.
    page.wait_for_function(
        "() => performance.getEntriesByType('paint').some(e => e.name === 'first-contentful-paint')"
    )
    page.goto("/app/jobs")  # the status page hides: its values go
    expect(page.locator("main h1")).to_have_text("Jobs")

    def reported() -> set[str]:
        answer = page.request.get("/api/v1/dir/metric?name=web_vital").json()
        return {series["labels"]["name"] for series in answer["series"]}

    deadline = time.monotonic() + 20  # the web worker writes its counts every five seconds
    while not {"FCP", "TTFB"} <= reported() and time.monotonic() < deadline:
        page.wait_for_timeout(500)
    assert {"FCP", "TTFB"} <= reported()
    page.goto("/app/admin/metrics")
    expect(page.locator("main").get_by_text("First byte (TTFB)")).to_be_visible()


def test_an_error_no_view_caught_shows_its_error_id_which_the_log_has(
    browser: Browser, server: Running, signed_in: Any
) -> None:
    """LOG-05: a promise rejected without a handler goes to the log; the app shows its ID."""
    pages = watched(browser, server, "broken on purpose", storage_state=signed_in)
    page = next(pages)
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Status")
    page.evaluate("() => { Promise.reject(new Error('broken on purpose')); }")
    note = page.locator(".toast", has_text="Something went wrong on this page")
    expect(note).to_be_visible()
    found = re.search(r"E-[0-9A-F]{4}", note.inner_text())
    assert found is not None
    logged = page.request.get("/api/v1/events?limit=50").json()["events"]
    (event,) = [entry for entry in logged if entry["error_id"] == found.group()]
    assert event["event"] == "browser_error"
    assert event["fields"]["error"] == "Error: broken on purpose"
    assert (event["fields"]["kind"], event["fields"]["page"]) == ("rejection", "/app/")
    next(pages, None)


def test_a_new_event_shows_on_the_events_page_by_polling(
    page: Page, browser: Browser, server: Running, signed_in: Any
) -> None:
    """UI-02, LOG-09: the open page asks again and shows the event, without a page load."""
    page.goto("/app/admin/events")
    expect(page.locator("main h1")).to_have_text("Events")
    expect(page.locator("main tbody tr").first).to_be_visible()
    loads = page.evaluate("performance.getEntriesByType('navigation').length")
    others = watched(browser, server, "seen by polling", storage_state=signed_in)
    other = next(others)
    other.goto("/app/")
    expect(other.locator("main h1")).to_have_text("Status")
    other.evaluate("() => { Promise.reject(new Error('seen by polling')); }")
    note = other.locator(".toast", has_text="Something went wrong on this page")
    expect(note).to_be_visible()
    found = re.search(r"E-[0-9A-F]{4}", note.inner_text())
    assert found is not None
    next(others, None)
    row = page.locator("main tbody tr", has_text=found.group())
    expect(row).to_contain_text("browser_error", timeout=40_000)  # the slowest poll is 30 s
    assert page.evaluate("performance.getEntriesByType('navigation').length") == loads


@pytest.mark.parametrize(("scheme", "width"), [("light", 1280), ("dark", 1280), ("light", 360)])
def test_the_banner_heads_the_page_about_whole_on_every_width(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"], width: int
) -> None:
    """CLI-05: Geist Mono in the accent, scaled to the card; for the eyes only, no scrolling."""
    expected = server.theme.dark if scheme == "dark" else server.theme.tokens
    viewport = {"width": width, "height": 900}
    pages = watched(
        browser, server, storage_state=signed_in, color_scheme=scheme, viewport=viewport
    )
    page = next(pages)
    page.goto("/app/about")
    banner = page.locator(".about-banner pre")
    expect(banner).to_have_attribute("aria-hidden", "true")
    last = (ROOT / "src/app/banner.txt").read_text(encoding="ascii").rstrip("\n").split("\n")[-1]
    expect(banner).to_contain_text(last)
    expect(page.locator("main h2").first).to_have_text(PROGRAM_NAME)
    fits = banner.evaluate("element => element.scrollWidth <= element.clientWidth")
    assert fits, "the widest line is cut off"
    style = banner.evaluate(
        "element => [getComputedStyle(element).color, getComputedStyle(element).fontFamily]"
    )
    assert style[0] == rgb(expected["color-accent"])
    assert style[1].startswith('"Geist Mono')
    next(pages, None)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_audit_log_shows_a_long_change_in_codemirror_under_the_csp(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """LOG-14, SEC-08: the first page with CodeMirror; its merge view styles through the nonce."""
    longer = "verify aquarium-2026-10-29T02-00-00Z-before-the-update-of-the-program.tar.gz"
    run(server, "new", "schedule", f"audit-{scheme}", "@daily", "--command", "verify b.tar.gz")
    run(server, "edit", "schedule", f"audit-{scheme}", "--command", longer)
    pages = watched(browser, server, storage_state=signed_in, color_scheme=scheme)
    page = next(pages)
    try:
        page.goto("/app/admin")
        page.locator("main a.card", has_text="Audit log").click()
        page.wait_for_url("**/app/admin/audit")
        entry = page.locator("main .list-group-item", has_text=f"schedule audit-{scheme} command")
        expect(entry.first).to_contain_text("terminal · ")
        diff = entry.first.locator(".diff-view .cm-editor")
        expect(diff).to_be_visible()
        expect(diff.locator(".cm-deletedChunk, .cm-deletedLine").first).to_be_attached()
        expect(diff).to_contain_text("before-the-update")
        assert page.evaluate("document.querySelector('style[nonce]') !== null")
        next(pages, None)  # closes the browser and checks the console
    finally:
        run(server, "del", "schedule", f"audit-{scheme}", "--yes")


def test_a_new_installation_restores_a_backup_from_its_setup_page(
    browser: Browser, server: Running, signed_in: Any, tmp_path: Path
) -> None:
    # BAK-04: a fresh /config on the same /data offers the backups after the one-time code; the
    # restore runs as a job, and the page then leads to the sign-in of the restored account.
    del signed_in  # the first installation has its account
    name, _ = backup(server)
    (tmp_path / "config").mkdir()
    secrets_in(tmp_path / "secrets")
    with serving(tmp_path / "config", server.data) as fresh:
        context = browser.new_context(base_url=fresh.base)
        page = context.new_page()
        page.goto("/setup")
        code = (fresh.config / "web" / "setup_code").read_text(encoding="ascii")
        page.get_by_label("One-time code").fill(code)
        page.get_by_role("button", name="Check the code").click()
        page.get_by_label("Backup", exact=True).select_option(name)
        page.get_by_role("button", name="Restore the backup").click()
        expect(page.get_by_role("status")).to_contain_text("The backup is being restored")
        page.wait_for_url("**/login**", timeout=60_000)
        sign_in(page)
        page.wait_for_url("**/app/")
        context.close()


def test_a_backup_uploads_to_its_preview_and_downloads_whole_and_in_parts(
    page: Page, server: Running, tmp_path: Path
) -> None:
    # Module `transfer`: a backup from elsewhere is dropped on the backups page, goes up in pieces
    # under the CSP and comes to the restore's preview; each backup downloads as a plain link.
    name, archive = backup(server)
    copy = tmp_path / "from-another-computer.tar.gz"
    copy.write_bytes(archive.read_bytes())
    page.goto("/app/backups")
    page.locator(".upload-zone input[type=file]").set_input_files(copy)
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text(name, timeout=30_000)  # the preview of the uploaded backup
    dialog.get_by_role("button", name="Cancel").click()
    expect(dialog).to_be_hidden()
    row = page.get_by_role("row", name=re.compile(re.escape(name)))
    with page.expect_download() as waiting:
        row.get_by_role("link", name="Download").click()
    download = waiting.value
    assert download.suggested_filename == name
    assert Path(download.path()).read_bytes() == archive.read_bytes()
    address = f"/api/v1/downloads/backup/{name}"
    part = page.request.get(address, headers={"Range": "bytes=10-19"})
    assert (part.status, part.body()) == (206, archive.read_bytes()[10:20])


def test_a_list_exports_as_csv_through_the_browsers_own_download(page: Page) -> None:
    # DAT-06, module `transfer`: the button queues `export job`, waits for its job and hands the
    # file to the browser's download; once sent to its end, the server removes it.
    page.goto("/app/jobs")
    with page.expect_download(timeout=30_000) as waiting:
        page.get_by_role("button", name="Export CSV").click()
    download = waiting.value
    name = download.suggested_filename
    assert re.fullmatch(r".+-job-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\dZ(-\d+)?\.csv", name), name
    assert Path(download.path()).read_bytes().startswith(b"\xef\xbb\xbfid,command,task,state,")
    # As many rows as the list holds: one alone, when no other test queued a job before.
    expect(page.get_by_text(re.compile(r"^\d+ rows? exported as CSV\.$"))).to_be_visible()
    for _ in range(50):  # the server removes it right after the last byte went out
        if page.request.get(f"/api/v1/downloads/export/{name}").status == 404:
            break
        page.wait_for_timeout(100)
    else:
        raise AssertionError(f"{name} is still there after its download")


def test_a_new_installation_restores_an_uploaded_backup_from_its_setup_page(
    browser: Browser, server: Running, signed_in: Any, tmp_path: Path
) -> None:
    # BAK-04 with module `transfer`: a new computer, whose /data holds no backup, uploads one on
    # the setup page with the one-time code, restores it and signs in with its account. With
    # `backup.signature: strict` (BAK-03) the new installation's own key differs: the preview of
    # the upload shows the backup's fingerprint, and only a ticked box restores it.
    del signed_in  # the first installation has its account
    _, archive = backup(server)
    fingerprint = json.loads(run(server, "status", "--json"))["backup_key"]
    copy = tmp_path / "kept-elsewhere.tar.gz"
    copy.write_bytes(archive.read_bytes())
    paths = program_with(tmp_path / "new", "signature: soft", "signature: strict")
    with serving(paths.config, paths.data, paths.program) as fresh:
        context = browser.new_context(base_url=fresh.base)
        page = context.new_page()
        page.goto("/setup")
        code = (fresh.config / "web" / "setup_code").read_text(encoding="ascii")
        page.get_by_label("One-time code").fill(code)
        page.get_by_role("button", name="Check the code").click()
        expect(page.get_by_label("Backup", exact=True)).to_have_count(0)  # none in /data/backups
        page.locator(".upload-zone input[type=file]").set_input_files(copy)
        expect(page.locator("code", has_text=fingerprint)).to_be_visible(timeout=30_000)
        restore = page.get_by_role("button", name="Restore the backup")
        expect(restore).to_be_disabled()  # not without the confirmed fingerprint
        page.get_by_role("checkbox").check()
        restore.click()
        expect(page.get_by_role("status")).to_contain_text(
            "The backup is being restored", timeout=30_000
        )
        page.wait_for_url("**/login**", timeout=60_000)
        sign_in(page)
        page.wait_for_url("**/app/")
        context.close()
