"""What the browser fetches without a session, and the account's theme (UI-05, UI-08, UI-11).

The icon and the service worker always; with the block `installable-app` the manifest and its
icons. Every answer is public and carries an `ETag` with `no-cache`.
"""

import re
from pathlib import Path

from django.template.loader import render_to_string

from app.entrypoints.web.assets import Assets
from app.entrypoints.web.vue_app_views import REMOVAL
from web_client import Web, WebFactory


def test_the_icon_is_public_and_asked_for_again_each_time(web: WebFactory) -> None:
    browser = web()
    icon = browser.client.get("/icon.svg")
    assert icon.status_code == 200
    assert icon["Content-Type"] == "image/svg+xml"
    assert icon["Cache-Control"] == "no-cache"
    assert icon.content.startswith(b"<svg")
    same = browser.client.get("/icon.svg", headers={"If-None-Match": icon["ETag"]})
    assert same.status_code == 304
    assert '<link rel="icon" href="/icon.svg" type="image/svg+xml">' in browser.text("/login")


def test_the_alert_icon_is_the_icon_with_a_dot_of_the_error_colour(web: WebFactory) -> None:
    """The tab's icon after a failed job (signals, STK-02): public, drawn from icon.svg."""
    browser = web()
    icon = browser.client.get("/icon.svg").content.decode()
    alert = browser.client.get("/icon-alert.svg")
    assert alert.status_code == 200
    assert alert["Content-Type"] == "image/svg+xml"
    assert alert["Cache-Control"] == "no-cache"
    drawn = alert.content.decode()
    assert drawn.startswith(icon.rpartition("</svg>")[0])
    assert drawn.rstrip().endswith("</svg>")
    assert f'fill="{browser.site.theme.tokens["color-error"]}"' in drawn
    same = browser.client.get("/icon-alert.svg", headers={"If-None-Match": alert["ETag"]})
    assert same.status_code == 304


def test_the_service_worker_is_the_built_one_or_one_that_removes_itself(
    web: WebFactory, tmp_path: Path
) -> None:
    """Its address /app/sw.js gives it the scope /app/; without a build it removes itself."""
    browser = web()
    browser.site.assets = Assets(tmp_path)
    removal = browser.client.get("/app/sw.js")
    assert (removal.status_code, removal.content) == (200, REMOVAL)
    assert removal["Content-Type"] == "text/javascript; charset=utf-8"
    assert removal["Cache-Control"] == "no-cache"
    assert b"unregister()" in removal.content
    build = tmp_path / "build" / "vue"
    build.mkdir(parents=True)
    (build / "sw.js").write_text("self.precached = [];", encoding="utf-8")
    assert browser.client.get("/app/sw.js").content == b"self.precached = [];"


def test_the_policy_names_worker_and_manifest(web: WebFactory) -> None:
    policy = web().client.get("/login")["Content-Security-Policy"]
    assert "worker-src 'self'" in policy
    assert "manifest-src 'self'" in policy


def _base_page(browser: Web) -> str:
    """The base template as a Django page a program adds renders it for the signed-in account."""
    return render_to_string("pages/base.html", request=browser.client.get("/app/").wsgi_request)


def test_the_pages_follow_the_accounts_theme(web: WebFactory) -> None:
    """UI-11: an account's choice goes on <html>; without one the device decides."""
    browser = web()
    assert "data-bs-theme" not in browser.text("/login")
    browser.sign_in()
    assert "data-bs-theme" not in _base_page(browser)
    version = browser.client.get("/api/v1/set", {"key": "ui.theme", "user": "anna"})["ETag"]
    sent = browser.client.post(
        "/api/v1/set",
        {"key": "ui.theme", "value": "dark", "user": "anna"},
        content_type="application/json",
        headers={"X-CSRFToken": browser.token(), "If-Match": version},
    )
    assert sent.status_code == 200, sent.content
    assert sent.json()["entries"][0]["value"] == "dark"
    assert re.search(r'<html lang="\w+" data-bs-theme="dark">', _base_page(browser))
    assert browser.client.get("/api/v1/session").json()["account"]["theme"] == "dark"
    other = browser.browser()
    other.sign_in("anna")
    assert other.client.get("/api/v1/session").json()["account"]["theme"] == "dark"


# aquarium:begin block installable-app
def test_the_manifest_is_public_and_names_the_app(web: WebFactory) -> None:
    browser = web()
    answer = browser.client.get("/manifest.webmanifest")
    assert answer.status_code == 200
    assert answer["Content-Type"] == "application/manifest+json"
    assert answer["Cache-Control"] == "no-cache"
    manifest = answer.json()
    program = browser.site.app.program
    tokens = browser.site.theme.tokens
    assert manifest["name"] == program.name
    assert (manifest["id"], manifest["start_url"], manifest["scope"]) == ("/app/",) * 3
    assert manifest["display"] == "standalone"
    assert manifest["background_color"] == tokens["color-background"]
    assert manifest["description"] == browser.site.translator.text("program.description")
    assert [icon["purpose"] for icon in manifest["icons"]] == ["any", "any", "maskable"]
    shortcuts = [(shortcut["name"], shortcut["url"]) for shortcut in manifest["shortcuts"]]
    assert shortcuts == [
        ("Status", "/app/"),
        ("Jobs", "/app/jobs"),
        ("Schedules", "/app/schedules"),
        ("My account", "/app/account"),
    ]  # every account may open them; none of the administration
    for icon in manifest["icons"]:
        png = browser.client.get(icon["src"])
        assert (png.status_code, png["Content-Type"]) == (200, "image/png"), icon["src"]
        side = int(icon["sizes"].split("x")[0])
        width, height = int.from_bytes(png.content[16:20]), int.from_bytes(png.content[20:24])
        assert (width, height) == (side, side), icon["src"]


def test_only_the_known_icons_are_served(web: WebFactory) -> None:
    browser = web()
    touch = browser.client.get("/app-icons/apple-touch-icon.png")
    assert touch.status_code == 200
    assert int.from_bytes(touch.content[16:20]) == 180
    browser.sign_in()
    assert browser.client.get("/app-icons/..%2Fui.json").status_code == 404
    assert browser.client.get("/app-icons/other.png").status_code == 404


# aquarium:end block installable-app
