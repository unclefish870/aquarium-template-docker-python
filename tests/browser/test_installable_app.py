"""The installable app in a real browser (block installable-app, UI-05): its service worker.

Chromium counts 127.0.0.1 as a secure context, so the app registers its service worker there as it
does over HTTPS. The worker holds only the app below /app/: the built files ahead, the app's page
from the network first and from its cache when there is none; never the API or the sign-in. A new
build is offered and taken only on a click; without the block /app/sw.js removes itself. The tests
of the new version and of the removal change the built sw.js for a moment and put it back.
"""

import subprocess
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

# Any (QUA-02): a fixture that only has to run; its value is not used.
from typing import Any
from urllib.parse import urlparse

import pytest
from playwright.sync_api import Browser, Page, expect

import https_proxy
from browsing import ROOT, Running, serving, set_up, stop_the_clock, watched
from conftest import PROGRAM_NAME
from ports import free_port

pytestmark = pytest.mark.serial  # changes the built sw.js, which every serve shares, for a moment

WORKER = ROOT / "src" / "app" / "entrypoints" / "web" / "static" / "build" / "vue" / "sw.js"
# Every address the worker's caches hold.
_CACHED = """async () => {
  const addresses = [];
  for (const name of await caches.keys()) {
    for (const request of await (await caches.open(name)).keys()) {
      addresses.push(request.url);
    }
  }
  return addresses;
}"""
_READY = "async () => (await navigator.serviceWorker.ready).active !== null"
_CONTROLLED = "() => navigator.serviceWorker.controller !== null"
_NONCE = "document.querySelector('meta[name=csp-nonce]').content"
_REGISTERED = """async () => {
  await navigator.serviceWorker.register("/app/sw.js", { scope: "/app/" });
}"""


@pytest.fixture
def installed(browser: Browser, server: Running, signed_in: Any) -> Iterator[Page]:
    """The app with its service worker active and in control, the page kept once."""
    pages = watched(
        browser,
        server,
        # Offline the browser reports what it could not load; the app says so itself.
        expected=r"ERR_INTERNET_DISCONNECTED|Failed to fetch",
        storage_state=signed_in,
    )
    page = next(pages)
    page.goto("/app/")
    expect(page.locator("main h1")).to_have_text("Status")
    page.wait_for_function(_READY)
    page.wait_for_function(_CONTROLLED)
    page.reload()  # through the worker, which keeps the page now
    expect(page.locator("main h1")).to_have_text("Status")
    # The reloaded app registers its worker again once workbox-window has loaded; a test that
    # changes sw.js while that registration still runs would race it. Registrations of a scope run
    # one after the other: once this one is done, so is the app's.
    page.wait_for_load_state("networkidle")
    page.evaluate(_REGISTERED)
    yield page
    next(pages, None)


def _paths(addresses: list[str]) -> list[str]:
    return [urlparse(address).path for address in addresses]


def test_the_service_worker_holds_the_app_and_never_the_api_or_the_sign_in(
    installed: Page, server: Running
) -> None:
    """UI-05, SEC-08: scope /app/, the CSP allows the worker, the built files are kept ahead."""
    scope = installed.evaluate("async () => (await navigator.serviceWorker.ready).scope")
    assert scope == f"{server.base}/app/"
    policy = installed.request.get("/app/").headers["content-security-policy"]
    assert "worker-src 'self'" in policy
    cached = _paths(installed.evaluate(_CACHED))
    assert [path for path in cached if path.startswith("/static/build/vue/")]
    assert "/app/" in cached
    never = ("/api/", "/login", "/setup", "/logged-out", "/health", "/llms.txt")
    assert [path for path in cached if path.startswith(never)] == []
    stop_the_clock(installed)  # the page signed out stays
    installed.goto("/logged-out?reason=password")
    expect(installed.locator("#island .card h1")).to_be_visible()
    assert installed.evaluate("navigator.serviceWorker.controller === null")


def test_the_app_comes_from_the_network_first_and_offline_from_its_cache(installed: Page) -> None:
    """UI-05: online every load is the server's, with a nonce of its own; offline the page kept
    last, whose app says that the program cannot be reached, and goes on once it can."""
    first = installed.evaluate(_NONCE)
    installed.reload()
    expect(installed.locator("main h1")).to_have_text("Status")
    second = installed.evaluate(_NONCE)
    assert second != first
    installed.context.set_offline(True)
    try:
        installed.reload()
        notice = installed.get_by_text("No connection to the program")
        expect(notice).to_be_visible()
        assert installed.evaluate(_NONCE) == second
    finally:
        installed.context.set_offline(False)
    expect(notice).to_be_hidden(timeout=30_000)


# A click on a notification the worker showed, handed to its listener as the browser hands it
# over; only a click of the user lets the worker bring a window forward, so that step alone fails
# here.
_CLICKED = """async (url) => {
  let done = Promise.resolve();
  let closed = false;
  const click = new Event("notificationclick");
  Object.defineProperties(click, {
    notification: { value: { data: { url }, close: () => { closed = true; } } },
    waitUntil: { value: (promise) => { done = promise; } },
  });
  self.dispatchEvent(click);
  await done.catch(() => undefined);
  return closed;
}"""


def test_a_click_on_a_notification_of_the_worker_opens_what_it_names(
    installed: Page, server: Running
) -> None:
    """UI-05: Chrome on Android shows the app's notifications through the worker; a click there
    has the app's window open the address the notification names, without loading anew."""
    workers = [one for one in installed.context.service_workers if one.url.endswith("/app/sw.js")]
    installed.evaluate("window.loadedBefore = true")
    assert workers[-1].evaluate(_CLICKED, f"{server.base}/app/jobs") is True
    expect(installed.locator("main h1")).to_have_text("Jobs")
    assert urlparse(installed.url).path == "/app/jobs"
    assert installed.evaluate("window.loadedBefore") is True


def _changed(worker: Path, content: bytes | None) -> None:
    """Writes the built worker anew, or takes it away with `None`."""
    if content is None:
        worker.unlink()
    else:
        worker.write_bytes(content)


def test_a_new_version_is_offered_and_taken_only_on_a_click(installed: Page) -> None:
    """UI-05: the new worker waits; the notice offers the reload, which lets it take over."""
    original = WORKER.read_bytes()
    try:
        _changed(WORKER, original + b"\n// a new version\n")
        installed.evaluate("async () => { await (await navigator.serviceWorker.ready).update(); }")
        notice = installed.get_by_text("A new version of the program is running.")
        expect(notice).to_be_visible(timeout=15_000)
        installed.evaluate("window.loadedBefore = true")
        installed.wait_for_timeout(1_000)
        assert installed.evaluate("window.loadedBefore") is True  # never reloads by itself
        installed.get_by_role("button", name="Reload").click()
        installed.wait_for_function("() => window.loadedBefore === undefined")
        expect(installed.locator("main h1")).to_have_text("Status")
        waiting = "async () => (await navigator.serviceWorker.ready).waiting"
        assert installed.evaluate(waiting) is None
        expect(notice).to_be_hidden()
    finally:
        _changed(WORKER, original)


def test_without_the_block_the_worker_removes_itself_and_its_caches(installed: Page) -> None:
    """UI-05: /app/sw.js without a build is the worker that removes itself; the app then comes
    from the server again."""
    original = WORKER.read_bytes()
    try:
        _changed(WORKER, None)
        installed.evaluate("async () => { await (await navigator.serviceWorker.ready).update(); }")
        installed.wait_for_function(
            "async () => (await navigator.serviceWorker.getRegistrations()).length === 0"
        )
        installed.wait_for_function("async () => (await caches.keys()).length === 0")
        installed.wait_for_function("() => navigator.serviceWorker.controller === null")
        expect(installed.locator("main h1")).to_have_text("Status")
    finally:
        _changed(WORKER, original)


# A certificate of one day for localhost, made by openssl of the dev container.
_OPENSSL = (
    "openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1"
    " -subj /CN=localhost -addext subjectAltName=DNS:localhost"
)


def _certificate(folder: Path) -> tuple[str, str]:
    """A self-signed certificate for `localhost`, as a test's reverse proxy uses it."""
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(  # noqa: S603 - fixed arguments
        [*_OPENSSL.split(), "-keyout", str(key), "-out", str(cert)],
        check=True,
        capture_output=True,
    )
    return str(cert), str(key)


@pytest.mark.heavy  # its own serve and proxy
def test_over_https_through_a_trusted_proxy_chrome_installs_the_app(
    browser: Browser,
    tmp_path: Path,
    vue_build: None,  # noqa: ARG001 - the interface is built first
) -> None:
    """UI-05, SEC-07: behind a reverse proxy with HTTPS the program is a secure context, its worker
    runs, Chrome finds nothing that keeps it from installing the app, and the program sees HTTPS."""
    for name in ("config", "secrets", "data"):
        (tmp_path / name).mkdir()
    port = free_port()
    variables = {"WEB_TRUSTED_PROXIES": "127.0.0.1", "WEB_ALLOWED_HOSTS": f"localhost:{port}"}
    with serving(tmp_path / "config", tmp_path / "data", variables=variables) as direct:
        cert, key = _certificate(tmp_path)
        front = https_proxy.start(cert, key, port, direct.base.removeprefix("http://"))
        try:
            through = replace(direct, base=f"https://localhost:{port}")
            # Chromium fetches no service worker over a certificate it does not trust, whatever the
            # context says; this browser trusts the test's own.
            trusting = browser.browser_type.launch(args=["--ignore-certificate-errors"])
            context = trusting.new_context(base_url=through.base, ignore_https_errors=True)
            page = context.new_page()
            set_up(page, through)
            expect(page.locator("main h1")).to_have_text("Status")
            assert page.evaluate("window.isSecureContext") is True
            page.wait_for_function(_READY)
            session = context.new_cdp_session(page)
            errors = session.send("Page.getInstallabilityErrors")["installabilityErrors"]
            assert errors == []
            assert page.request.get("/api/v1/session").json()["https"] is True
            expect(
                page.get_by_text("its reverse proxy is not in web.trusted_proxies")
            ).to_have_count(0)
            cookies = {cookie["name"]: cookie for cookie in context.cookies()}
            assert cookies[f"{PROGRAM_NAME}_session"]["secure"] is True
            trusting.close()
        finally:
            front.shutdown()
            front.server_close()
