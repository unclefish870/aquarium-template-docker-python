"""The program below a path of a host name it shares, behind a reverse proxy with HTTPS (SEC-07).

`serve` runs with `web.base_path` `/aquarium`, a proxy of the test (tests/support/https_proxy.py)
serves it only there and answers every other address as another program's. Through it the whole
interface works: the setup, the sign-in and `next`, the app with its fonts, a reload of a deep
address, the sign-out, an upload and a download, and the service worker in the scope below the path.
"""

import re
import subprocess
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect

import https_proxy
from browsing import PASSWORD, Running, backup, serving
from conftest import PROGRAM_NAME, secrets_in
from ports import free_port

BASE = "/aquarium"
# A certificate of one day for localhost, made by openssl of the dev container.
_OPENSSL = (
    "openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1"
    " -subj /CN=localhost -addext subjectAltName=DNS:localhost"
)
_FONTS = """async () => {
  await document.fonts.ready;
  return [...document.fonts].filter((face) => face.status === "loaded").map((face) => face.family);
}"""
# aquarium:begin block installable-app
_SCOPE = "async () => (await navigator.serviceWorker.ready).scope"
# aquarium:end block installable-app


def _certificate(folder: Path) -> tuple[str, str]:
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(  # noqa: S603 - fixed arguments
        [*_OPENSSL.split(), "-keyout", str(key), "-out", str(cert)],
        check=True,
        capture_output=True,
    )
    return str(cert), str(key)


def _set_up(page: Page, config: Path) -> None:
    """The first administrator on the setup island below the base path."""
    page.goto(f"{BASE}/setup")
    code = (config / "web" / "setup_code").read_text(encoding="ascii")
    page.get_by_label("One-time code").fill(code)
    page.get_by_role("button", name="Check the code").click()
    page.get_by_label("User name").fill("admin")
    page.get_by_label("New password", exact=True).fill(PASSWORD)
    page.get_by_label("Repeat the new password").fill(PASSWORD)
    page.get_by_role("button", name="Create the user").click()
    page.wait_for_url(f"**{BASE}/app/")


def _the_app_below_the_path(page: Page) -> None:
    """The app with its fonts, the service worker in the scope below the path, a deep reload."""
    expect(page.locator("main h1")).to_have_text("Status")
    base = page.evaluate("document.querySelector('meta[name=aquarium-base]').content")
    assert base == f"{BASE}/"
    assert "Geist Variable" in page.evaluate(_FONTS)  # relative to the stylesheet
    # aquarium:begin block installable-app
    assert page.evaluate(_SCOPE) == page.evaluate("location.origin") + f"{BASE}/app/"
    # aquarium:end block installable-app
    cookies = {cookie["name"]: cookie for cookie in page.context.cookies()}
    assert cookies[f"{PROGRAM_NAME}_session"]["path"] == f"{BASE}/"
    page.get_by_role("link", name="Jobs").first.click()
    page.wait_for_url(f"**{BASE}/app/jobs")
    page.reload()  # a deep address of the app, through the proxy and the worker
    expect(page.locator("main h1")).to_have_text("Jobs")


def _files_up_and_down(page: Page, server: Running, folder: Path) -> None:
    """A backup goes up in pieces below the path and comes down as a link."""
    name, archive = backup(server)
    copy = folder / "from-another-computer.tar.gz"
    copy.write_bytes(archive.read_bytes())
    page.goto(f"{BASE}/app/backups")
    page.locator(".upload-zone input[type=file]").set_input_files(copy)
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text(name, timeout=30_000)
    dialog.get_by_role("button", name="Cancel").click()
    row = page.get_by_role("row", name=re.compile(re.escape(name)))
    with page.expect_download() as waiting:
        row.get_by_role("link", name="Download").click()
    assert Path(waiting.value.path()).read_bytes() == archive.read_bytes()


def _signed_out_and_back(page: Page) -> None:
    """Signing out, and in again through `next`, which carries the address without the path."""
    page.goto(f"{BASE}/app/jobs")
    page.get_by_role("button", name="Signed in as admin").click()
    page.get_by_role("button", name="Sign out").click()
    page.wait_for_url(re.compile(rf"{BASE}/logged-out$"))
    page.goto(f"{BASE}/app/schedules")
    page.wait_for_url(re.compile(rf"{BASE}/login\?next=%2Fapp%2Fschedules$"))
    page.get_by_label("User name").fill("admin")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_url(f"**{BASE}/app/schedules")
    expect(page.locator("main h1")).to_have_text("Schedules")


@pytest.mark.heavy  # its own serve and proxy
def test_below_a_base_path_the_whole_interface_works_through_the_proxy(
    browser: Browser,
    tmp_path: Path,
    vue_build: None,  # noqa: ARG001 - the interface is built first
) -> None:
    for name in ("config", "data"):
        (tmp_path / name).mkdir()
    secrets_in(tmp_path / "secrets")
    port = free_port()
    variables = {
        "WEB_TRUSTED_PROXIES": "127.0.0.1",
        "WEB_ALLOWED_HOSTS": f"localhost:{port}",
        "WEB_BASE_PATH": BASE,
    }
    with serving(tmp_path / "config", tmp_path / "data", variables=variables) as direct:
        cert, key = _certificate(tmp_path)
        target = direct.base.removeprefix("http://")
        front = https_proxy.start(cert, key, port, target, base=BASE)
        # Chromium fetches no service worker over a certificate it does not trust.
        trusting = browser.browser_type.launch(args=["--ignore-certificate-errors"])
        try:
            context = trusting.new_context(
                base_url=f"https://localhost:{port}", ignore_https_errors=True
            )
            page = context.new_page()
            errors: list[str] = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda error: errors.append(str(error)))
            assert page.request.get("/login").status == 404  # another program's address

            _set_up(page, direct.config)
            _the_app_below_the_path(page)
            _files_up_and_down(page, direct, tmp_path)
            _signed_out_and_back(page)
            assert errors == []
        finally:
            trusting.close()
            front.shutdown()
            front.server_close()
