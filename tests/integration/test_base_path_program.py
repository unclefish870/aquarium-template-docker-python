"""The program below a reverse proxy's path (SEC-07): `web.base_path`, through the WSGI wrapper.

Django's test client never sets the script prefix of `reverse()`, a WSGI server's handler does;
so these requests go through the wrapper to Django's WSGI application, as Granian hands them on.
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from pathlib import Path

# Any (QUA-02): a WSGI environ and what start_response gets.
from typing import Any
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

import pytest
from django.urls import set_script_prefix

from app.entrypoints.web.assets import BASE_PLACEHOLDER, Assets
from app.entrypoints.web.base_path import wsgi_under_base_path
from app.entrypoints.web.startup import application as web_application
from app.entrypoints.web.wsgi import wsgi_application
from app.kernel.errors import SettingsError
from web_client import PASSWORD, Web, WebFactory

BASE = "/aquarium"
HOST = "nas.example.org"


@dataclass
class Answer:
    status: int
    headers: list[tuple[str, str]]
    body: bytes

    def header(self, name: str) -> str:
        return next(value for key, value in self.headers if key.lower() == name.lower())

    def cookies(self) -> SimpleCookie:
        jar: SimpleCookie = SimpleCookie()
        for key, value in self.headers:
            if key.lower() == "set-cookie":
                jar.load(value)
        return jar

    def json(self) -> Any:
        return json.loads(self.body)

    def text(self) -> str:
        return self.body.decode()


@dataclass
class Browser:
    """A browser in front of the WSGI application; it keeps its cookies, whatever their path."""

    web: Web
    cookies: dict[str, str] = field(default_factory=dict)

    def request(self, method: str, path: str, body: object = None, **headers: str) -> Answer:
        application = wsgi_under_base_path(wsgi_application(self.web.site), self.web.site.base_path)
        environ: dict[str, Any] = {}
        setup_testing_defaults(environ)
        target, _, query = path.partition("?")
        content = b"" if body is None else json.dumps(body).encode()
        environ.update(
            REQUEST_METHOD=method,
            PATH_INFO=target,
            QUERY_STRING=query,
            HTTP_HOST=HOST,
            CONTENT_LENGTH=str(len(content)),
            CONTENT_TYPE="application/json",
        )
        environ["wsgi.input"].write(content)
        environ["wsgi.input"].seek(0)
        if self.cookies:
            environ["HTTP_COOKIE"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        environ.update(
            {f"HTTP_{name.upper().replace('-', '_')}": value for name, value in headers.items()}
        )
        started: list[Any] = []

        def start_response(status: str, given: list[tuple[str, str]], *_: object) -> None:
            started.extend((int(status.split(maxsplit=1)[0]), given))

        answer: Iterable[bytes] = application(environ, start_response)  # type: ignore[arg-type]  # the test's `start_response`
        try:
            content = b"".join(answer)
        finally:
            answer.close()  # type: ignore[attr-defined]  # Django's response ends the request
            set_script_prefix(
                "/"
            )  # the handler kept this request's; Django's test client never sets it
        found = Answer(started[0], started[1], content)
        for name, morsel in found.cookies().items():
            if morsel["max-age"] == "0":
                self.cookies.pop(name, None)
            else:
                self.cookies[name] = morsel.value
        return found

    def get(self, path: str, **headers: str) -> Answer:
        return self.request("GET", path, **headers)

    def call(self, path: str, body: object) -> Answer:
        """A JSON call of the API, with the CSRF token of the cookie."""
        csrf = self.cookies[f"{self.web.site.app.program.name}_csrf"]
        return self.request("POST", path, body, X_CSRFTOKEN=csrf)


def _signed_in(browser: Browser) -> Browser:
    browser.get(f"{BASE}/login")
    answer = browser.call(f"{BASE}/api/v1/sign-in", {"username": "anna", "password": PASSWORD})
    assert answer.status == 200, answer.body
    return browser


@pytest.fixture
def below(web: WebFactory) -> Browser:
    return Browser(web(base_path=BASE, allowed_hosts=HOST))


def test_the_start_page_leads_to_the_app_below_the_base_path(below: Browser) -> None:
    assert below.get(f"{BASE}/").header("Location") == f"{BASE}/login?next=%2F"
    _signed_in(below)
    answer = below.get(f"{BASE}/")
    assert (answer.status, answer.header("Location")) == (302, f"{BASE}/app/")
    assert below.get(BASE).header("Location") == f"{BASE}/app/"


def test_directly_at_the_container_everything_stays_without_the_base_path(below: Browser) -> None:
    """Docker's health check and the home network reach the program without the proxy."""
    assert below.get("/health").status == 200
    assert below.get("/").header("Location") == "/login?next=%2F"
    page = below.get("/login").text()
    assert '<meta name="aquarium-base" content="/">' in page
    for morsel in below.get("/login").cookies().values():
        assert morsel["path"] == "/"


def test_a_page_names_every_address_with_the_base_path(below: Browser) -> None:
    page = below.get(f"{BASE}/login")
    assert page.status == 200
    text = page.text()
    assert f'<meta name="aquarium-base" content="{BASE}/">' in text
    assert f'<link rel="icon" href="{BASE}/icon.svg"' in text
    assert 'href="/' not in text.replace(f'href="{BASE}/', "")
    error = _signed_in(below).get(f"{BASE}/no-such-page").text()  # with htmx (base.html)
    assert f'src="{BASE}/static/vendor/htmx.min.js"' in error


def test_the_static_files_come_below_the_base_path(below: Browser) -> None:
    answer = below.get(f"{BASE}/static/vendor/htmx.min.js")
    assert answer.status == 200
    assert answer.body.startswith(b"var htmx") or b"htmx" in answer.body[:200]


def test_a_signed_out_page_goes_to_the_login_and_comes_back_without_the_base_path_in_next(
    below: Browser,
) -> None:
    """`next` is an address in the program; the browser opens it below the base path."""
    answer = below.get(f"{BASE}/app/jobs?tab=1")
    assert answer.status == 302
    assert answer.header("Location") == f"{BASE}/login?" + urlencode({"next": "/app/jobs?tab=1"})


def test_signing_in_below_the_base_path_opens_the_page_there(below: Browser) -> None:
    """The sign-in's answer names the page with the base path; `next` came without it."""
    below.get(f"{BASE}/login?next=%2Fapp%2Fjobs")
    signed_in = below.call(
        f"{BASE}/api/v1/sign-in", {"username": "anna", "password": PASSWORD, "next": "/app/jobs"}
    )
    assert signed_in.status == 200, signed_in.body
    assert signed_in.json()["next"] == f"{BASE}/app/jobs"
    assert below.get(f"{BASE}/login").header("Location") == f"{BASE}/app/"


def test_the_cookies_below_the_base_path_are_limited_to_it(below: Browser) -> None:
    """Another program on the same host name never gets them; signing out deletes them there."""
    cookies = below.get(f"{BASE}/login").cookies()
    assert cookies, "the sign-in sets the CSRF cookie"
    signed_in = below.call(f"{BASE}/api/v1/sign-in", {"username": "anna", "password": PASSWORD})
    cookies.update(signed_in.cookies())
    name = below.web.site.app.program.name
    assert {cookies[f"{name}_csrf"]["path"], cookies[f"{name}_session"]["path"]} == {f"{BASE}/"}
    signed_out = below.request("POST", f"{BASE}/logout", X_CSRFTOKEN=below.cookies[f"{name}_csrf"])
    assert signed_out.header("Location") == f"{BASE}/logged-out"
    deleted = signed_out.cookies()[f"{name}_session"]
    assert (deleted["max-age"], deleted["path"]) == ("0", f"{BASE}/")


def test_the_page_signed_out_leads_to_the_login_below_the_base_path(below: Browser) -> None:
    page = below.get(f"{BASE}/logged-out?reason=expired&next=%2Fapp%2Fjobs").text()
    start = json.loads(page.split('id="island-start" type="application/json">')[1].split("<")[0])
    assert start["login"] == f"{BASE}/login?" + urlencode({"next": "/app/jobs"})


def test_the_app_s_page_names_the_base_path_where_the_build_left_it_open(
    below: Browser, tmp_path: Path
) -> None:
    built = tmp_path / "build" / "vue"
    (built / ".vite").mkdir(parents=True)
    (built / ".vite" / "manifest.json").write_text("{}", encoding="utf-8")
    page = (
        "<html><head>"
        f'<script type="module" src="{BASE_PLACEHOLDER}static/build/vue/app-AbCd1234.js"></script>'
        f'<link rel="icon" href="{BASE_PLACEHOLDER}icon.svg">'
        "</head><body></body></html>"
    )
    (built / "index.html").write_text(page, encoding="utf-8")
    below.web.site.assets = Assets(tmp_path)
    _signed_in(below)
    for path, base in ((f"{BASE}/app/jobs", f"{BASE}/"), ("/app/jobs", "/")):
        text = below.get(path).text()
        assert BASE_PLACEHOLDER not in text
        assert f'src="{base}static/build/vue/app-AbCd1234.js"' in text
        assert f'href="{base}icon.svg"' in text
        assert f'<meta name="aquarium-base" content="{base}">' in text


def test_the_addresses_the_api_answers_with_have_the_base_path(below: Browser) -> None:
    """A job's `Location`, and that of an upload, which the browser sends its pieces to."""
    _signed_in(below)
    queued = below.call(f"{BASE}/api/v1/backup", {})
    assert queued.status == 202, queued.body
    assert queued.header("Location") == f"{BASE}/api/v1/jobs/{queued.json()['job']}"
    csrf = below.cookies[f"{below.web.site.app.program.name}_csrf"]
    announced = below.request(
        "POST",
        f"{BASE}/api/v1/uploads",
        X_CSRFTOKEN=csrf,
        TUS_RESUMABLE="1.0.0",
        UPLOAD_LENGTH="3",
        UPLOAD_METADATA="purpose YmFja3Vw,filename Yi50YXIuZ3o=",
    )
    assert announced.status == 201, announced.body
    assert announced.header("Location").startswith(f"{BASE}/api/v1/uploads/")


def test_the_openapi_document_names_the_base_path_as_its_server(below: Browser) -> None:
    _signed_in(below)
    assert below.get(f"{BASE}/api/openapi.json").json()["servers"] == [{"url": BASE}]
    assert "servers" not in below.get("/api/openapi.json").json()


# aquarium:begin block installable-app
def test_the_manifest_names_the_app_below_the_base_path(below: Browser) -> None:
    manifest = below.get(f"{BASE}/manifest.webmanifest").json()
    assert (manifest["id"], manifest["start_url"], manifest["scope"]) == (f"{BASE}/app/",) * 3
    assert {icon["src"] for icon in manifest["icons"]} >= {f"{BASE}/app-icons/icon-192.png"}
    assert all(shortcut["url"].startswith(f"{BASE}/app/") for shortcut in manifest["shortcuts"])
    assert below.get("/manifest.webmanifest").json()["start_url"] == "/app/"


# aquarium:end block installable-app
@pytest.mark.parametrize(
    "taken",
    [
        "/app",
        "/api",
        "/static",
        "/health",
        "/.well-known",  # aquarium:block external-access
        "/login",
    ],
)
def test_a_base_path_that_begins_like_an_address_of_the_program_stops_the_start(
    web: WebFactory, taken: str
) -> None:
    site = web().site
    site.base_path = taken
    with pytest.raises(SettingsError) as raised:
        web_application(site)
    assert raised.value.message_key == "setting_invalid"


def test_a_base_path_with_another_character_stops_the_start(web: WebFactory) -> None:
    with pytest.raises(SettingsError) as raised:
        web(base_path="/a b")
    assert raised.value.message_key == "setting_invalid"
