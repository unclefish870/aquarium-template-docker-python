"""What the browser tests share (UI-10, UI-14, SEC-08): `serve`, a browser, a signed-in account.

`serve` runs as its own process, with Granian and the worker process, on a free port, once for all
browser tests of a run; the interface is built for it first, as the image has it. The first account
is set up through its page with the one-time code `serve` wrote. Every page a test opens through
`watched` fails the test with a console error, which includes every violation of the CSP. Loaded by
tests/conftest.py as a plugin; nothing starts until a test asks for it.
"""

import fcntl
import io
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import Browser, Page, expect, sync_playwright

from app.entrypoints.web.theme import Theme, load_theme
from app.kernel.paths import PATHS_VARIABLE
from conftest import secrets_in
from ports import free_port
from project_pages import PROJECT_PAGES

ROOT = Path(__file__).resolve().parents[2]
# axe-core from npm (frontend/package.json), only for the tests.
AXE = ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js"
# The rules axe checks: WCAG 2.0 to 2.2 at levels A and AA, and its best practices. Contrast is
# not axe's: the interface tests measure it in the pixels drawn, through tints, glass and edges,
# where axe guesses the background from the boxes (UI-14).
AXE_TAGS = ("wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice")
AXE_LEFT_OUT = ("color-contrast",)
PASSWORD = "a browser test phrase"
# The reference images of the visual comparison, one folder per architecture: Chromium draws text
# a little differently on each. The images that differ go to the reports, never committed.
SCREENSHOTS = ROOT / "tests" / "browser" / "screenshots" / platform.machine()
DIFFERENCES = ROOT / "frontend" / "reports" / "screenshots" / platform.machine()
# A pixel counts as changed when one of its channels moved by more than this (of 255), and an image
# as changed when more than this share of its pixels did: anti-aliasing stays below both.
PIXEL_TOLERANCE = 24
SHARE_TOLERANCE = 0.001
# How far before the present `stop_the_clock` starts the page's clock: more than a slow machine
# needs between two calls of Playwright.
_CLOCK_LEAD_SECONDS = 10
# Every view of the app; the workbench first, which loads the most.
APP_PATHS = (
    "/app/styleguide",
    "/app/",
    "/app/jobs",
    "/app/schedules",
    "/app/backups",
    "/app/settings",
    "/app/admin",
    "/app/admin/users",
    "/app/admin/roles",
    "/app/admin/audit",
    "/app/admin/events",
    "/app/admin/metrics",
    # aquarium:begin block external-access
    "/app/admin/accesses",
    "/app/admin/api",
    # aquarium:end block external-access
    "/app/admin/connections",
    "/app/account",
    "/app/account/accesses",  # aquarium:block external-access
    "/app/account/access-data",  # aquarium:block user-secrets
    "/app/about",
    *PROJECT_PAGES,  # the program's own pages, from tests/support/project_pages.py
)
# The pages of the islands a visitor sees (UI-03).
ISLAND_PATHS = ("/login", "/logged-out?reason=expired&next=%2Fapp%2Fjobs")
# A command of the program on the given volumes, as `docker exec … app <command>` runs it.
COMMAND = (
    "import os, sys; from app.bootstrap import Bootstrap, paths_from; "
    "from app.entrypoints.cli.run import main; "
    "sys.exit(main(sys.argv[1:], Bootstrap(paths_from(os.environ))))"
)


@dataclass(frozen=True)
class Running:
    """The interface, served on a free port.

    Attributes:
        base: The address of the interface.
        config: The config folder, where `serve` writes the one-time code.
        theme: The tokens of ui.json the pages must show.
        variables: What the environment of `serve` and of its commands has besides, such as the
            place of an external database.
    """

    base: str
    config: Path
    theme: Theme
    variables: Mapping[str, str] = field(default_factory=dict)

    @property
    def data(self) -> Path:
        """The data folder beside the config folder."""
        return self.config.parent / "data"


@pytest.fixture(scope="session")
def vue_build(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> None:
    """The app, built as the image has it, so every page runs with it: once per run. Parallel
    workers share the folder of the run's temporary files; the first one builds, the others wait
    for it."""
    build = [sys.executable, str(ROOT / "scripts" / "vue.py"), "build"]
    if worker_id == "master":
        subprocess.run(build, check=True)  # noqa: S603
        return
    shared = tmp_path_factory.getbasetemp().parent
    with (shared / "vue_build.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (shared / "vue_build.done").exists():
            subprocess.run(build, check=True)  # noqa: S603
            (shared / "vue_build.done").touch()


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


def environ(
    config: Path, data: Path, program: Path = ROOT, variables: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The environment of `serve` and of a command on the given volumes."""
    secrets = config.parent / "secrets"
    folders = {"program": program, "config": config, "data": data, "secrets": secrets}
    paths = json.dumps({k: str(v) for k, v in folders.items()})
    return {**os.environ, **(variables or {}), PATHS_VARIABLE: paths}


@contextmanager
def serving(
    config: Path, data: Path, program: Path = ROOT, variables: Mapping[str, str] | None = None
) -> Iterator[Running]:
    """`serve` on a free port with the given volumes, until the block ends.

    `program` is a copy of the program with other start settings (conftest.program_with);
    `variables` go into its environment besides.
    """
    port = free_port()
    command = [sys.executable, str(ROOT / "tests" / "support" / "serving.py"), str(port)]
    command.append(str(free_port()))  # aquarium:block external-access
    # The test's own script.
    process = subprocess.Popen(command, env=environ(config, data, program, variables))  # noqa: S603
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_until_it_answers(base, process)
        theme = load_theme(ROOT / "config" / "frontend" / "ui.json")
        yield Running(base, config, theme, dict(variables or {}))
    finally:
        process.send_signal(signal.SIGTERM)
        process.wait(60)


@pytest.fixture(scope="session")
def server(tmp_path_factory: pytest.TempPathFactory, vue_build: None) -> Iterator[Running]:  # noqa: ARG001
    root = tmp_path_factory.mktemp("web")
    for name in ("config", "data"):
        (root / name).mkdir()
    secrets_in(root / "secrets")
    with serving(root / "config", root / "data") as running:
        yield running


@pytest.fixture(scope="session")
def browser(server: Running) -> Iterator[Browser]:  # noqa: ARG001 - the server starts first
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


def stop_the_clock(page: Page) -> None:
    """Fakes the timers of the page and holds them at the present moment.

    `clock.install()` alone lets the time run on, as Playwright resumes the clock it installs: on a
    slow machine the page signed out would go on to the sign-in while the test looks at it. The
    clock starts a little before the present, as `pause_at()` only moves it forward: started at the
    present, the time it ran on before `pause_at()` put the present behind it ("Cannot fast-forward
    to the past"). Only `clock.run_for()` and the like move the time on after this.
    """
    now = time.time()
    page.clock.install(time=now - _CLOCK_LEAD_SECONDS)
    page.clock.pause_at(now)


def set_up(page: Page, server: Running) -> None:
    """Creates the first administrator account on the setup island, the one-time code first.

    The island shows the next step without a page load, and the password rules while typing (UI-03).
    """
    page.goto("/setup")
    page.get_by_label("One-time code").fill(
        (server.config / "web" / "setup_code").read_text(encoding="ascii")
    )
    page.get_by_role("button", name="Check the code").click()
    name = page.get_by_label("User name")
    expect(name).to_be_focused()
    name.fill("admin")
    password = page.get_by_label("New password", exact=True)
    password.fill("123")
    expect(page.locator("[id$='-rules'] li")).to_have_count(3)
    password.fill(PASSWORD)
    page.get_by_label("Repeat the new password").fill(PASSWORD)
    expect(page.locator("[id$='-rules']")).to_contain_text("The password meets the rules.")
    page.get_by_role("button", name="Create the user").click()
    page.wait_for_url("**/app/")


def sign_in(page: Page) -> None:
    """Signs in as the first account on the open sign-in island."""
    page.get_by_label("User name").fill("admin")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()


@pytest.fixture(scope="session")
def signed_in(browser: Browser, server: Running) -> Any:
    """The cookies of a browser signed in as the first account."""
    context = browser.new_context(base_url=server.base)
    set_up(context.new_page(), server)
    state = context.storage_state()
    context.close()
    return state


def watched(
    browser: Browser, server: Running, expected: str | None = None, **options: Any
) -> Iterator[Page]:
    """A page whose console errors fail the test, except those matching `expected`.

    A generator: the test takes the page with `next()` and checks the console with a second
    `next(…, None)`, or a fixture yields from it.
    """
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
    yield from watched(browser, server, storage_state=signed_in)


@pytest.fixture
def visitor(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:  # noqa: ARG001
    """A browser that is not signed in, once the setup is done."""
    yield from watched(browser, server)


def rgb(color: str) -> str:
    """A color of ui.json (`#rrggbb`) as the browser computes it."""
    red, green, blue = (int(color[index : index + 2], 16) for index in (1, 3, 5))
    return f"rgb({red}, {green}, {blue})"


def run(server: Running, *arguments: str, stdin: str | None = None) -> str:
    """Runs a command of the program on the server's volumes, as a terminal would; its output."""
    command = [sys.executable, "-c", COMMAND, *arguments]
    done = subprocess.run(  # noqa: S603 - the program itself
        command, env=environ(server.config, server.data, variables=server.variables), input=stdin,
        text=True, check=True,
        capture_output=True,
    )  # fmt: skip
    return done.stdout


def backup(server: Running) -> tuple[str, Path]:
    """A backup of the running program, made by its command; its name and its file."""
    name = json.loads(run(server, "backup", "--json"))["name"]
    return name, server.data / "backups" / name


def with_axe(page: Page) -> Page:
    """Loads axe-core into every document the page opens, outside the page's CSP (UI-14).

    The script comes through the browser's own channel for tests, not through the page, so the
    page's content security policy stays as it is and still applies to everything else.
    """
    page.add_init_script(path=AXE)
    return page


# axe on the whole document; each violation as "<rule> (<impact>): <targets> - <help>", a contrast
# with the colors axe found.
_AXE_RUN = """async ([tags, rules]) => {
  const found = await axe.run(document, {
    runOnly: { type: "tag", values: tags },
    rules: Object.fromEntries(rules.map(rule => [rule, { enabled: false }])),
    resultTypes: ["violations"],
  });
  const colors = node => {
    const data = node.any.find(check => check.data?.contrastRatio !== undefined)?.data;
    return data ? ` (${data.fgColor} on ${data.bgColor}, ${data.contrastRatio}:1)` : "";
  };
  return found.violations.map(v => `${v.id} (${v.impact}): `
    + v.nodes.slice(0, 5).map(n => n.target.join(" ") + colors(n)).join(", ") + ` - ${v.help}`);
}"""


def accessibility_violations(page: Page, *, without: tuple[str, ...] = ()) -> list[str]:
    """What axe-core finds on the open page against WCAG 2.2 AA and its best practices (UI-14).

    The page must come from a context prepared with `with_axe`. `without` names rules left out,
    each with its reason at the call.
    """
    page.wait_for_function("() => window.axe !== undefined")
    return list(page.evaluate(_AXE_RUN, [list(AXE_TAGS), [*AXE_LEFT_OUT, *without]]))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-screenshots",
        action="store_true",
        help="write the reference images of the visual comparison anew (tests/browser/screenshots)",
    )


def changed_share(
    shot: bytes, reference: bytes, pixel: int = PIXEL_TOLERANCE
) -> tuple[float, Image.Image]:
    """The share of pixels that changed by more than `pixel` in a channel, and the image of them.

    Images of different sizes count as changed whole.
    """
    with Image.open(io.BytesIO(shot)) as now, Image.open(io.BytesIO(reference)) as then:
        new, old = now.convert("RGB"), then.convert("RGB")
        if new.size != old.size:
            return 1.0, new
        red, green, blue = ImageChops.difference(new, old).split()
        largest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        mask = largest.point(lambda value: 255 if value > pixel else 0)
        count = mask.histogram()[255]
        marked = new.copy()
        marked.paste((255, 0, 0), mask=mask)
        return count / (new.width * new.height), marked


@dataclass(frozen=True)
class Screenshots:
    """The visual comparison (UI-14): a screenshot against its reference image with Pillow.

    Attributes:
        update: Whether the references are written anew (`--update-screenshots`).
    """

    update: bool

    def check(self, shot: bytes, name: str, *, share: float = SHARE_TOLERANCE) -> None:
        """Fails when more than `share` of the pixels differ from the reference of this machine.

        A missing reference is written and fails the test once, so that someone looks at it before
        it is committed; the differing image and a copy with the changes in red go to the reports.
        """
        reference = SCREENSHOTS / f"{name}.png"
        if self.update or not reference.exists():
            reference.parent.mkdir(parents=True, exist_ok=True)
            reference.write_bytes(shot)
            if not self.update:
                pytest.fail(f"{reference.relative_to(ROOT)} is new: look at it, then run again")
            return
        changed, marked = changed_share(shot, reference.read_bytes())
        if changed > share:
            DIFFERENCES.mkdir(parents=True, exist_ok=True)
            (DIFFERENCES / f"{name}.png").write_bytes(shot)
            marked.save(DIFFERENCES / f"{name}.changes.png")
            pytest.fail(
                f"{name}: {changed:.2%} of the pixels changed (at most {share:.2%}); "
                f"see {DIFFERENCES.relative_to(ROOT)}/{name}.changes.png"
            )


@pytest.fixture
def screenshots(request: pytest.FixtureRequest) -> Screenshots:
    """The visual comparison, writing the references anew with `--update-screenshots`."""
    return Screenshots(update=bool(request.config.getoption("--update-screenshots")))
