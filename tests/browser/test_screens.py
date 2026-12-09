"""The interface as it looks (UI-14): screenshots against reference images, compared with Pillow.

Each machine's architecture has its references in tests/browser/screenshots/<architecture>/, as
Chromium draws text a little differently on each. A missing reference is written and fails once,
so that someone looks at it before it is committed; `--update-screenshots` writes all anew after a
change that is meant. Only what stays the same is taken: no clock, no numbers of this machine, no
live data; the app's content beside its frame is covered.
"""

import io
from collections.abc import Iterator

# Any (QUA-02): fixtures that only have to run, and options passed on to Playwright.
from typing import Any, Literal

import pytest
from PIL import Image
from playwright.sync_api import Browser, Page, expect

from browsing import ISLAND_PATHS, Running, Screenshots, stop_the_clock, watched
from conftest import PROGRAM_NAME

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


# The name the references show: a program of another name is drawn under it, since the width and
# height of the name would move what lies below it by a fraction of a pixel.
REFERENCE_NAME = "aquarium"
_RENAMED = """([name, shown]) => {
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    text.nodeValue = text.nodeValue.replaceAll(name, shown);
  }
}"""


def _still(page: Page) -> None:
    """Waits for the fonts and for the network, shows the program under the name of the
    references, and puts the pointer where it hovers nothing."""
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready.then(() => true)")
    if PROGRAM_NAME != REFERENCE_NAME:
        page.evaluate(_RENAMED, [PROGRAM_NAME, REFERENCE_NAME])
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
    stop_the_clock(page)  # the countdown of the page signed out stands still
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


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_sidebar_reaches_the_end_of_a_page_longer_than_the_window(
    browser: Browser,
    server: Running,
    signed_in: Any,
    scheme: Literal["light", "dark"],
) -> None:
    """In an image of the whole page the sidebar runs down to its end, not one window high; while
    the page scrolls it stays where it is in the window."""
    pages = _browsing(browser, server, scheme, DESKTOP, storage_state=signed_in)
    page = next(pages)
    page.goto("/app/about")
    expect(page.locator("main h1")).to_have_text("About")
    page.locator("main").evaluate("main => { main.style.minHeight = '3000px'; }")
    _still(page)
    sidebar = page.locator("aside.navbar-vertical")
    width = round((sidebar.bounding_box() or {"width": 0})["width"])
    shot = page.screenshot(full_page=True, animations="disabled", caret="hide")
    assert page.evaluate("() => { window.scrollTo(0, 2000); return window.scrollY; }") == 2000
    scrolled = sidebar.bounding_box()
    next(pages, None)
    assert scrolled is not None
    assert (scrolled["y"], scrolled["height"]) == (0, DESKTOP["height"])  # fixed as before
    with Image.open(io.BytesIO(shot)) as image:
        drawn = image.convert("RGB")
    assert drawn.height > 3000
    # In the window the sidebar itself, below it only what the page draws behind it.
    top, end = DESKTOP["height"] - 20, drawn.height - 2
    assert drawn.getpixel((width // 2, end)) == drawn.getpixel((width // 2, top))
    assert drawn.getpixel((width - 1, end)) == drawn.getpixel((width - 1, top))  # its border
    if scheme == "light":  # the sample design's sidebar in a gray of its own beside the light page
        assert drawn.getpixel((width + 40, end)) != drawn.getpixel((width // 2, end))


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
