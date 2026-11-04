"""The built frontend the pages link: Vite's manifest, the dev server, caching (UI-06, UI-10)."""

import json
import os
from pathlib import Path

import pytest

from app.entrypoints.web.assets import (
    DEV_SERVER_HEADER,
    Assets,
    Links,
    immutable,
    through_dev_server,
)

PREFIX = "/static/build/vue/"
MANIFEST = {
    "index.html": {
        "file": "app-1L5yz-Nl.js",
        "isEntry": True,
        "imports": ["_vendor-CLoSJFRD.js"],
        "css": ["site-BFSIaW3O.css"],
    },
    "_vendor-CLoSJFRD.js": {"file": "vendor-CLoSJFRD.js"},
    "src/styles/site.scss": {"file": "site-BFSIaW3O.css", "isEntry": True},
    "icons.svg": {"file": "icons-HLcjfWJ1.svg", "src": "icons.svg"},
    "src/pages/main.ts": {"file": "pages-Dup4adaS.js", "isEntry": True},
    "src/islands/main.ts": {"file": "islands-Bq9xW2mE.js", "isEntry": True},
}


APP_PAGE = '<!doctype html><script type="module" src="/static/build/vue/app-1L5yz-Nl.js"></script>'


def _build(static: Path, manifest: object, app: str | None = APP_PAGE) -> Path:
    path = static / "build" / "vue" / ".vite" / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    if app is not None:
        (static / "build" / "vue" / "index.html").write_text(app, encoding="utf-8")
    return path


def test_the_links_come_from_the_manifest_and_the_apps_page_from_the_build(
    tmp_path: Path,
) -> None:
    _build(tmp_path, MANIFEST)
    assert Assets(tmp_path).links() == Links(
        stylesheet=f"{PREFIX}site-BFSIaW3O.css",
        icons=f"{PREFIX}icons-HLcjfWJ1.svg",
        pages=f"{PREFIX}pages-Dup4adaS.js",
        islands=f"{PREFIX}islands-Bq9xW2mE.js",
        app=APP_PAGE,
    )


def test_a_build_without_the_apps_page_has_none(tmp_path: Path) -> None:
    _build(tmp_path, MANIFEST, app=None)
    assert Assets(tmp_path).links().app is None


def test_before_the_first_build_nothing_is_linked(tmp_path: Path) -> None:
    assert Assets(tmp_path).links() == Links()


def test_a_new_build_is_linked_at_once(tmp_path: Path) -> None:
    assets = Assets(tmp_path)
    assert assets.links().stylesheet is None
    path = _build(tmp_path, MANIFEST)
    assert assets.links().stylesheet == f"{PREFIX}site-BFSIaW3O.css"
    _build(tmp_path, {**MANIFEST, "src/styles/site.scss": {"file": "site-CCCCCCCC.css"}}, app="new")
    os.utime(path, ns=(1, 1))  # a new time of change, even within the clock's resolution
    assert assets.links().stylesheet == f"{PREFIX}site-CCCCCCCC.css"
    assert assets.links().app == "new"
    path.unlink()
    assert assets.links() == Links()


def test_the_apps_page_written_after_the_manifest_is_linked_as_well(tmp_path: Path) -> None:
    assets = Assets(tmp_path)
    _build(tmp_path, MANIFEST, app=None)
    assert assets.links().app is None
    page = tmp_path / "build" / "vue" / "index.html"
    page.write_text("later", encoding="utf-8")
    assert assets.links().app == "later"


def test_through_the_dev_server_the_pages_link_its_sources(tmp_path: Path) -> None:
    _build(tmp_path, MANIFEST)
    assert Assets(tmp_path).links(dev_server=True) == Links(
        stylesheet=f"{PREFIX}src/styles/site.scss",
        icons=f"{PREFIX}icons.svg",
        pages=f"{PREFIX}src/pages/main.ts",
        islands=f"{PREFIX}src/islands/main.ts",
        client=f"{PREFIX}@vite/client",
    )


@pytest.mark.parametrize(
    ("development", "headers", "through"),
    [
        (True, {DEV_SERVER_HEADER: "1"}, True),
        (True, {}, False),
        (True, {DEV_SERVER_HEADER: "yes"}, False),
        (False, {DEV_SERVER_HEADER: "1"}, False),  # the image: anyone could send the header
    ],
)
def test_only_development_mode_believes_the_dev_server_header(
    development: bool,
    headers: dict[str, str],
    through: bool,
) -> None:
    assert through_dev_server(development, headers) is through


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("/static/build/vue/site-BFSIaW3O.css", True),
        ("/static/build/vue/image--e6AapME.svg", True),
        ("/static/build/vue/vendor-DbxazhI-.js", True),
        ("/static/build/vue/.vite/manifest.json", False),
        ("/static/build/vue/site.css", False),
        ("/static/vendor/htmx.min.js", False),
        ("/static/other/site-BFSIaW3O.css", False),
    ],
)
def test_only_hashed_files_of_the_build_are_kept_for_good(url: str, kept: bool) -> None:
    assert immutable("", url) is kept
