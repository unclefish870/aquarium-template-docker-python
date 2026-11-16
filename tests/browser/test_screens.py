"""The interface as it looks (UI-14): screenshots against reference images, compared with Pillow.

Each machine's architecture has its references in tests/browser/screenshots/<architecture>/, as
Chromium draws text a little differently on each. A missing reference is written and fails once,
so that someone looks at it before it is committed; `--update-screenshots` writes all anew after a
change that is meant. Only what stays the same is taken: no clock, no numbers of this machine, no
live data; the app's content beside its frame is covered.
"""

from collections.abc import Iterator
from typing import Any, Literal

import pytest
from playwright.sync_api import Browser, Page, expect

from browsing import ISLAND_PATHS, Running, Screenshots, watched

pytestmark = pytest.mark.heavy  # its own serve and browser, with waits that count

DESKTOP = {"width": 1280, "height": 900}
PHONE = {"width": 390, "height": 844}
# Sections of the workbench that show the same every time: no time, no measured values.
STILL_SECTIONS = (
    "typography",
    "icons",
    "focus",
    "frame",
    "buttons",
    "alerts",
    "status",
    "cards",
    "avatars",
    "empty",
    "steps",
    "forms",
    "inputs",
    "table",
)


def _still(page: Page) -> None:
    """Waits for the fonts and for the network, and puts the pointer where it hovers nothing."""
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready.then(() => true)")
    page.mouse.move(0, 0)


def _browsing(
    browser: Browser,
    server: Running,
    scheme: Literal["light", "dark"],
    viewport: dict[str, int],
    **options: Any,
) -> Iterator[Page]:
    yield from watched(
        browser,
        server,
        color_scheme=scheme,
        viewport=viewport,
        reduced_motion="reduce",
        timezone_id="UTC",  # the times of the examples, whatever the machine is set to
        locale="en-US",
        **options,
    )


# Light and dark on a desktop, light on a phone.
LOOKS: list[tuple[Literal["light", "dark"], dict[str, int], str]] = [
    ("light", DESKTOP, "light"),
    ("dark", DESKTOP, "dark"),
    ("light", PHONE, "phone"),
]


@pytest.mark.parametrize(
    ("path", "look"),
    [(path, look) for path in ISLAND_PATHS for look in LOOKS],
    ids=[f"{name}-{look[2]}" for name in ("login", "logged-out") for look in LOOKS],
)
@pytest.mark.usefixtures("signed_in")  # the setup is done
def test_the_islands_look_as_before(
    browser: Browser,
    server: Running,
    screenshots: Screenshots,
    path: str,
    look: tuple[Literal["light", "dark"], dict[str, int], str],
) -> None:
    scheme, viewport, name = look
    pages = _browsing(browser, server, scheme, viewport)
    page = next(pages)
    page.clock.install()  # the countdown of the page signed out stands still
    page.goto(path)
    expect(page.locator("#island .card h1")).to_be_visible()
    _still(page)
    shot = page.screenshot(full_page=True, animations="disabled", caret="hide")
    next(pages, None)
    island = "login" if path == "/login" else "logged-out"
    screenshots.check(shot, f"island-{island}-{name}")


@pytest.mark.parametrize("look", LOOKS, ids=[look[2] for look in LOOKS])
def test_the_frame_of_the_app_looks_as_before(
    browser: Browser,
    server: Running,
    signed_in: Any,
    screenshots: Screenshots,
    look: tuple[Literal["light", "dark"], dict[str, int], str],
) -> None:
    """The bar and the sidebar, the view itself covered; on a phone the panel of the views."""
    scheme, viewport, name = look
    pages = _browsing(browser, server, scheme, viewport, storage_state=signed_in)
    page = next(pages)
    page.goto("/app/about")
    expect(page.locator("main h1")).to_have_text("About")
    if viewport == PHONE:
        page.get_by_role("button", name="Menu").click()
        panel = page.locator(".app-menu")
        expect(panel).to_be_visible()
        _still(page)
        shot = panel.screenshot(animations="disabled", caret="hide")
    else:
        _still(page)
        shot = page.screenshot(animations="disabled", caret="hide", mask=[page.locator("main")])
    next(pages, None)
    screenshots.check(shot, f"frame-{name}")


@pytest.fixture(scope="module")
def workbench(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:
    """The workbench in a light page, once for all its sections; its panes show both schemes."""
    pages = _browsing(browser, server, "light", DESKTOP, storage_state=signed_in)
    page = next(pages)
    page.goto("/app/styleguide")
    expect(page.locator("#tokens tbody tr").first).to_be_visible()
    # The bar stays at the top of the window over whatever scrolled below it: not in the pictures.
    page.locator(".app-header").evaluate("bar => { bar.hidden = true; }")
    _still(page)
    yield page
    next(pages, None)


_ALONE = """(id) => {
  for (const section of document.querySelectorAll("main section.card")) {
    section.hidden = section.id !== id;
  }
}"""


@pytest.mark.parametrize("section", STILL_SECTIONS)
def test_the_sections_of_the_workbench_look_as_before(
    workbench: Page, screenshots: Screenshots, section: str
) -> None:
    # Alone on the page, so that a section above it (a longer table of tokens, a new section) does
    # not move it by a fraction of a pixel, which changes how its text is smoothed.
    workbench.evaluate(_ALONE, section)
    shown = workbench.locator(f"#{section}")
    shown.scroll_into_view_if_needed()
    workbench.mouse.move(0, 0)
    shot = shown.screenshot(animations="disabled", caret="hide")
    screenshots.check(shot, f"workbench-{section}")
