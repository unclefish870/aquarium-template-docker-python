"""The consent page of an MCP client in a real browser (UI-03, UI-14, MCP-05, SEC-09).

Building block `external-access`. A client registers itself against the test's `serve`, as Claude
Code does; the signed-in user opens its consent page, which looks like the other islands, passes
axe, works by keyboard, asks for the password and then sends the browser back to the client, whose
address the browser reaches through the page's own policy (`form-action`). The client listens on
the user's computer on a port it takes at that moment (RFC 8252): the test answers there itself.
"""

import base64
import hashlib
import json
import secrets
import threading
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Any (QUA-02): fixtures that only have to run, and options passed on to Playwright.
from typing import Any, Literal
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from playwright.sync_api import Browser, Page, expect

from browsing import (
    PASSWORD,
    Running,
    accessibility_violations,
    rgb,
    run,
    watched,
    with_axe,
)

pytestmark = pytest.mark.heavy  # its own serve and browser, with waits that count

# Where the client registered to listen on the user's computer; it takes a free port each time.
CALLBACK = "http://127.0.0.1:33418/callback"


class _Client(BaseHTTPRequestHandler):
    """The client's address on the user's computer: it takes the code and says so."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"signed in")

    def log_message(self, *_args: object) -> None:
        pass


@pytest.fixture(scope="module")
def callback() -> Iterator[str]:
    """The client listening on a free port of the loopback address."""
    listening = ThreadingHTTPServer(("127.0.0.1", 0), _Client)
    thread = threading.Thread(target=listening.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{listening.server_port}/callback"
    listening.shutdown()
    listening.server_close()


@pytest.fixture(scope="module")
def client_id(server: Running, signed_in: Any) -> str:  # noqa: ARG001 - the setup is done
    """A client that registered itself, once an administrator allowed it."""
    run(server, "set", "mcp.open_registration", "true")
    body = json.dumps(
        {
            "client_name": "Claude Code",
            "redirect_uris": [CALLBACK],
            "token_endpoint_auth_method": "none",
        }
    ).encode()
    request = urllib.request.Request(  # noqa: S310 - the test's own server
        f"{server.base}/o/register/", body, {"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=10) as answer:  # noqa: S310 - the test's own local server
        registered: dict[str, str] = json.load(answer)
    return registered["client_id"]


def _consent(client_id: str, callback: str = CALLBACK) -> str:
    """The consent page's address, as the client opens it in the user's browser."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    query = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": callback,
        "code_challenge": challenge.rstrip(b"=").decode(),
        "code_challenge_method": "S256",
        "state": "s-1",
    }
    return f"/o/authorize/?{urlencode(query)}"


def _page(browser: Browser, server: Running, signed_in: Any, **options: Any) -> Iterator[Page]:
    """A signed-in page whose console errors fail the test."""
    pages = watched(browser, server, storage_state=signed_in, reduced_motion="reduce", **options)
    yield next(pages)
    next(pages, None)


def _back(page: Page, callback: str) -> dict[str, str]:
    """What the browser brought back to the client."""
    page.wait_for_url(f"{callback}?**")
    expect(page.locator("body")).to_have_text("signed in")
    found = urlsplit(page.url)
    return {key: values[0] for key, values in parse_qs(found.query).items()}


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_consent_page_looks_like_the_islands_and_passes_axe_on_a_phone(
    browser: Browser,
    server: Running,
    signed_in: Any,
    client_id: str,
    scheme: Literal["light", "dark"],
) -> None:
    """UI-03, UI-14: the app's tokens, no CSP violation, nothing wider than a phone, no finding."""
    expected = server.theme.dark if scheme == "dark" else server.theme.tokens
    viewport = {"width": 390, "height": 844}
    pages = _page(browser, server, signed_in, color_scheme=scheme, viewport=viewport)
    page = with_axe(next(pages))
    page.goto(_consent(client_id))
    expect(page.locator("#island .card h1")).to_have_text("Connect an AI client")
    expect(page.locator("[data-consent-host]")).to_have_text("127.0.0.1:33418")
    expect(page.get_by_label("Role of the connection")).to_have_value("read")
    options = page.get_by_label("Role of the connection").locator("option").all_text_contents()
    assert "admin" not in options
    body = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert body == rgb(expected["color-background"])
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert accessibility_violations(page) == []
    next(pages, None)


def test_by_keyboard_the_user_confirms_the_password_and_returns_to_the_client(
    browser: Browser, server: Running, signed_in: Any, client_id: str, callback: str
) -> None:
    """SEC-09: allowing asks for the own password first; then the browser goes back with a code."""
    pages = _page(browser, server, signed_in)
    page = next(pages)
    page.goto(_consent(client_id, callback))
    role = page.get_by_label("Role of the connection")
    role.focus()
    role.select_option("operate")
    page.keyboard.press("Tab")
    expect(page.get_by_label("Expires")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Allow")).to_be_focused()
    page.keyboard.press("Enter")
    password = page.get_by_label("Your password")
    expect(password).to_be_focused()
    password.fill(PASSWORD)  # a wrong one is the island's test: it slows the next try down
    page.keyboard.press("Enter")
    back = _back(page, callback)
    assert {"code", "state", "iss"} <= set(back)
    assert back["state"] == "s-1"
    listed = run(server, "dir", "access", "--user", "admin")
    assert "admin/claude-code" in listed
    assert "MCP connection" in listed
    next(pages, None)


def test_deny_sends_the_client_access_denied(
    browser: Browser, server: Running, signed_in: Any, client_id: str, callback: str
) -> None:
    pages = _page(browser, server, signed_in)
    page = next(pages)
    page.goto(_consent(client_id, callback))
    page.get_by_role("button", name="Deny").click()
    back = _back(page, callback)
    assert (back["error"], back["state"]) == ("access_denied", "s-1")
    next(pages, None)
