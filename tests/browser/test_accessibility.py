"""Accessibility in a real browser (UI-14): axe-core on every page, the focus ring as drawn.

axe-core checks every page of the app and of the islands against WCAG 2.2 AA and its best
practices, in light and dark and on a phone; it comes through `with_axe`, outside the pages' CSP.
The focus ring is measured in pixels: Tab goes through the workbench, and every stop is drawn with
and without its focus; the pixels the focus changes by at least 3:1 must cover the area of a 2px
line around the control (WCAG 2.2, 2.4.13). Disabled controls are exempt from the
contrast of texts (WCAG); they are measured here to stay readable at all.
"""

import io
from collections.abc import Iterator

# Any (QUA-02): fixtures that only have to run; their value is not used.
from typing import Any, Literal, cast

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import Browser, Page, expect

from browsing import (
    APP_PATHS,
    ISLAND_PATHS,
    Running,
    accessibility_violations,
    stop_the_clock,
    watched,
    with_axe,
)

pytestmark = pytest.mark.heavy  # its own serve and browser, with waits that count

# Rules left out on one page, each for its reason.
_WITHOUT: dict[str, tuple[str, ...]] = {
    # aquarium:begin block external-access
    # Swagger UI's layout renders its operations in a `main` element of its own, inside the app's
    # `main`; no role may replace that of `main`, and changing it would mean copying the layout.
    "/app/admin/api": (
        "landmark-main-is-top-level",
        "landmark-no-duplicate-main",
        "landmark-unique",
    ),
    # aquarium:end block external-access
}
# Phone and desktop.
PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 900}


def _axe_page(
    browser: Browser, server: Running, signed_in: Any, scheme: str, viewport: dict[str, int]
) -> Iterator[Page]:
    pages = watched(
        browser,
        server,
        storage_state=signed_in,
        color_scheme=scheme,
        viewport=viewport,
        reduced_motion="reduce",
    )
    yield with_axe(next(pages))
    next(pages, None)


@pytest.mark.parametrize(
    ("scheme", "viewport"),
    [("light", DESKTOP), ("dark", DESKTOP), ("light", PHONE)],
    ids=["light", "dark", "phone"],
)
def test_axe_finds_nothing_on_any_page_of_the_app(
    browser: Browser, server: Running, signed_in: Any, scheme: str, viewport: dict[str, int]
) -> None:
    """UI-14: every view, once its data is there, against WCAG 2.2 AA and best practices."""
    pages = _axe_page(browser, server, signed_in, scheme, viewport)
    page = next(pages)
    found: dict[str, list[str]] = {}
    for path in APP_PATHS:
        page.goto(path)
        expect(page.locator("main h1").first).to_be_visible()
        page.wait_for_load_state("networkidle")
        violations = accessibility_violations(page, without=_WITHOUT.get(path, ()))
        if violations:
            found[path] = violations
    next(pages, None)
    assert found == {}


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("path", ISLAND_PATHS)
def test_axe_finds_nothing_on_the_islands(
    browser: Browser,
    server: Running,
    signed_in: Any,  # noqa: ARG001 - the setup is done
    scheme: Literal["light", "dark"],
    path: str,
) -> None:
    """UI-03, UI-14: the sign-in and the page signed out, as a visitor sees them."""
    pages = watched(browser, server, color_scheme=scheme, reduced_motion="reduce")
    page = with_axe(next(pages))
    stop_the_clock(page)  # the page signed out would go on to the sign-in
    page.goto(path)
    expect(page.locator("#island .card h1")).to_be_visible()
    page.keyboard.press("Shift")  # any key stops the countdown (WCAG 2.2.1) ...
    page.clock.resume()  # ... so the time may run again, which axe needs for its own timers
    assert accessibility_violations(page) == []
    next(pages, None)


# The focused element: whether the keyboard left the view, its section, a short form of it, a key
# that tells controls of the same kind apart, and the box its ring is drawn around (on a CodeMirror
# field the field's wrapper). Two frames after it came, as CodeMirror marks its focus in the next;
# one too near the window's edge for its ring is moved to the middle first.
_STOP = """async (around) => {
  const frames = async () => {
    for (let frame = 0; frame < 2; frame += 1) {
      await new Promise(resolve => requestAnimationFrame(resolve));
    }
  };
  await frames();
  const element = document.activeElement;
  const ringed = element.closest(".code-editor") ?? element;
  let box = ringed.getBoundingClientRect();
  if (box.top < around || box.left < around || box.bottom > innerHeight - around
      || box.right > innerWidth - around) {
    ringed.scrollIntoView({ block: "center", inline: "center" });
    await frames();
    box = ringed.getBoundingClientRect();
  }
  const section = element.closest("main section.card[id]");
  const scheme = element.closest("[data-bs-theme]")?.getAttribute("data-bs-theme") ?? "page";
  return {
    inMain: element.closest("main") !== null,
    section: section?.id ?? null,
    what: element.outerHTML.slice(0, 80),
    kind: [section?.id, scheme, element.localName, element.type ?? "",
      [...element.classList].sort().join(".")].join(" "),
    box: [box.left, box.top, box.width, box.height],
  };
}"""
# Room around the box for the ring: the outline's width and offset, or the shadow's spread.
_AROUND = 8
# How much of the area of a 2px perimeter the ring must reach: rounded corners cut it a little, and
# so does the marker of an active entry, drawn in the focus color already.
_SHARE = 0.85


def _luminance(color: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        share = value / 255
        return share / 12.92 if share <= 0.04045 else ((share + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(value) for value in color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    """WCAG 2's contrast ratio of two colors."""
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def ring_area(focused: bytes, plain: bytes) -> int:
    """How many pixels the focus changes by at least 3:1, the same pixel with and without it."""
    with Image.open(io.BytesIO(focused)) as after, Image.open(io.BytesIO(plain)) as before:
        now, then = after.convert("RGB"), before.convert("RGB")
        changed = ImageChops.difference(now, then).getbbox()
        if changed is None:
            return 0
        pairs = zip(_pixels(now.crop(changed)), _pixels(then.crop(changed)), strict=True)
        return sum(1 for one, other in pairs if one != other and contrast(one, other) >= 3)


def _pixels(image: Image.Image) -> list[tuple[int, int, int]]:
    """The pixels of an RGB image, row by row."""
    return cast("list[tuple[int, int, int]]", list(image.get_flattened_data()))


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_every_focus_ring_of_the_workbench_changes_a_two_pixel_perimeter_by_three_to_one(
    browser: Browser, server: Running, signed_in: Any, scheme: Literal["light", "dark"]
) -> None:
    """UI-14, WCAG 2.2 2.4.13: Tab reaches each control; the pixels its focus changes by at least
    3:1, as drawn, cover at least the area of a 2px line around it. Once per kind of control,
    section and scheme of its pane."""
    pages = watched(
        browser,
        server,
        storage_state=signed_in,
        color_scheme=scheme,
        viewport=DESKTOP,
        reduced_motion="reduce",
    )
    page = next(pages)
    page.goto("/app/styleguide")
    expect(page.locator("#tokens tbody tr").first).to_be_visible()
    page.wait_for_load_state("networkidle")
    page.get_by_label("Find a section").focus()
    measured: dict[str, float] = {}
    for _ in range(1000):
        page.keyboard.press("Tab")
        stop = page.evaluate(_STOP, _AROUND)
        if not stop["inMain"]:
            break
        _, _, width, height = stop["box"]
        if stop["kind"] in measured or width < 1 or height < 1:
            continue
        focused = page.screenshot(animations="disabled", caret="hide")
        page.evaluate("() => { window.focusedBefore = document.activeElement; }")
        page.evaluate("() => document.activeElement.blur()")
        plain = page.screenshot(animations="disabled", caret="hide")
        page.evaluate("() => window.focusedBefore.focus({ preventScroll: true })")
        measured[stop["kind"]] = ring_area(focused, plain) / (2 * 2 * (width + height))
    else:
        pytest.fail("the focus never left the workbench")
    next(pages, None)
    assert len(measured) > 20
    weak = {kind: round(share, 2) for kind, share in measured.items() if share < _SHARE}
    assert weak == {}
