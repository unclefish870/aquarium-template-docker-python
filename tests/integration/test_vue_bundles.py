"""What each build of the frontend holds and what its pages load first (UI-10, UI-12, SEC-13).

Vite builds twice, as the dev container does and as the image's stage `frontend` does. The image's
build has no workbench and none of its development packages; in the dev container's build the
workbench is a chunk that only its view loads. No entry loads a package up front that only some
views need, and the service worker takes every file of the app offline, none above Workbox's limit.
Every built file has a content hash in its name and is in the manifest, and none grows past its
limit unnoticed.
"""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from fnmatch import fnmatch
from pathlib import Path

import pytest

from app.entrypoints.web.assets import BASE_PLACEHOLDER
from conftest import ROOT

FRONTEND = ROOT / "frontend"
BUILDS = ("dev", "image")
ENTRIES = ("index.html", "src/islands/main.ts", "src/pages/main.ts")
# The workbench's own chunks and those of the packages only it uses.
WORKBENCH = ("workbench-*", "WorkbenchView-*", "vendor~WorkbenchView-*")
# Chunks only some views load, on use.
ON_USE = (
    *WORKBENCH,
    "editor-*",
    "charts-*",
    "swagger-*",  # aquarium:block external-access
)
# Built files without a content hash: the app's page, which Django serves without caching, and the
# service worker, whose address has to stay.
UNHASHED = ("index.html", "sw.js")
_HASHED = re.compile(r"-[\w-]{8}\.(?:js|css|svg|woff2|png|jpg|gif|webp)$")
# The largest a built file may be, in bytes, by its name; the first pattern that matches counts. A
# file that grows past its limit is looked at in `scripts/vue.py treemap` before the limit moves.
SIZE_LIMITS = (
    ("swagger-*.js", 1_700_000),  # aquarium:block external-access - Swagger UI, only on its page
    ("vendor~index-*.js", 1_000_000),  # the dictionaries of the password strength, loaded on use
    ("editor-*.js", 800_000),  # CodeMirror, only with an editor
    ("charts-*.js", 650_000),  # ECharts, only with a chart
    ("workbench-faker-*.js", 560_000),  # Faker, only in the workbench
    ("site-*.css", 640_000),  # Tabler's and Bootstrap's styles
    ("*.js", 400_000),
    ("*.css", 200_000),
    ("*", 100_000),
)
# Strings only Faker and Color.js have, development packages of the workbench.
DEVELOPMENT_PACKAGES = {"Faker": "@faker-js", "Color.js": "chromatic-adaptation-start"}

pytestmark = [
    pytest.mark.skipif(
        shutil.which("npx") is None or not (FRONTEND / "node_modules").is_dir(),
        reason="needs Node.js and the installed npm packages of the dev container",
    ),
    pytest.mark.serial,  # builds the interface, on every core and into the folder other tests read
]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Path]]:
    """The build of the dev container and that of the image, each in a folder of its own."""
    folders: dict[str, Path] = {}
    for name in BUILDS:
        folders[name] = tmp_path_factory.mktemp(name)
        environ = {k: v for k, v in os.environ.items() if k != "AQUARIUM_DEV_CONTAINER"}
        if name == "dev":
            environ["AQUARIUM_DEV_CONTAINER"] = "1"
        command = ["--no-install", "vite", "build", "--outDir", str(folders[name]), "--emptyOutDir"]
        done = subprocess.run(  # noqa: S603 - the dev container's npx, a list without shell
            [shutil.which("npx") or "npx", *command],
            cwd=FRONTEND,
            env=environ,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, f"{name}:\n{done.stdout}\n{done.stderr}"
    yield folders


def _manifest(folder: Path) -> dict[str, dict[str, object]]:
    manifest: dict[str, dict[str, object]] = json.loads(
        (folder / ".vite" / "manifest.json").read_text(encoding="utf-8")
    )
    return manifest


def _loaded_first(folder: Path, entry: str) -> set[str]:
    """The files an entry loads before it runs: its chunk, its static imports, their stylesheets."""
    manifest = _manifest(folder)
    keys: set[str] = set()
    pending = [entry]
    while pending:
        key = pending.pop()
        if key not in keys:
            keys.add(key)
            pending.extend(manifest[key].get("imports", []))  # type: ignore[arg-type]  # the manifest is JSON
    files = {str(manifest[key]["file"]) for key in keys}
    return files | {css for key in keys for css in manifest[key].get("css", [])}  # type: ignore[attr-defined]  # the manifest is JSON


def _matching(files: set[str] | list[str], patterns: tuple[str, ...]) -> list[str]:
    return sorted(name for name in files if any(fnmatch(name, pattern) for pattern in patterns))


@pytest.mark.parametrize("build", BUILDS)
def test_no_entry_loads_up_front_what_only_some_views_need(
    built: dict[str, Path], build: str
) -> None:
    """ECharts, CodeMirror, the large packages of blocks and the workbench come with the views
    that use them."""
    for entry in ENTRIES:
        assert _matching(_loaded_first(built[build], entry), ON_USE) == [], entry


def test_the_dev_containers_build_has_the_workbench_in_chunks_of_its_own(
    built: dict[str, Path],
) -> None:
    """UI-12: the view, its packages beside it, which the app loads only on the way there."""
    folder = built["dev"]
    names = [path.name for path in folder.iterdir()]
    assert _matching(names, ("workbench-faker-*", "WorkbenchView-*.js")) != []
    view = _manifest(folder)["src/workbench/WorkbenchView.vue"]
    assert view.get("isDynamicEntry") is True
    for package, mark in DEVELOPMENT_PACKAGES.items():
        holding = [p.name for p in folder.glob("*.js") if mark in p.read_text(encoding="utf-8")]
        assert _matching(holding, WORKBENCH) == holding != [], package


def test_the_images_build_has_no_workbench_and_no_development_package(
    built: dict[str, Path],
) -> None:
    """UI-12, SEC-13: neither the view nor Faker nor Color.js reach a shipped program."""
    folder = built["image"]
    assert _matching([path.name for path in folder.iterdir()], WORKBENCH) == []
    sources = [key for key in _manifest(folder) if re.search(r"(^|/)(workbench/|Workbench)", key)]
    assert sources == []
    for path in folder.glob("*.js"):
        text = path.read_text(encoding="utf-8")
        assert [p for p, mark in DEVELOPMENT_PACKAGES.items() if mark in text] == [], path.name


def _built_files(folder: Path) -> list[str]:
    """The files the browser can get: the build without compressed copies and the manifest."""
    return sorted(
        path.name
        for path in folder.iterdir()
        if path.is_file() and path.suffix not in (".br", ".gz")
    )


@pytest.mark.parametrize("build", BUILDS)
def test_every_built_file_has_a_hash_in_its_name_and_is_in_the_manifest(
    built: dict[str, Path], build: str
) -> None:
    """UI-10: the browser keeps a hashed file for good; a new build gives it a new name."""
    folder = built[build]
    named = {str(entry["file"]) for entry in _manifest(folder).values()}
    named |= {
        str(name)
        for entry in _manifest(folder).values()
        for kind in ("css", "assets")
        for name in entry.get(kind, [])  # type: ignore[attr-defined]  # the manifest is JSON
    }
    hashed = [name for name in _built_files(folder) if name not in UNHASHED]
    assert [name for name in hashed if not _HASHED.search(name)] == []
    page = (folder / "index.html").read_text(encoding="utf-8")
    linked = set(re.findall(rf'(?:src|href)="{BASE_PLACEHOLDER}static/build/vue/([^"]+)"', page))
    assert linked != set()
    assert linked - named == set()


@pytest.mark.parametrize("build", BUILDS)
def test_the_build_names_no_path_of_the_host(built: dict[str, Path], build: str) -> None:
    """SEC-07: one build below any base path; the app's page names the root by a placeholder."""
    folder = built[build]
    page = (folder / "index.html").read_text(encoding="utf-8")
    addresses = re.findall(r'(?:src|href)="(/[^"]*)"', page)
    assert addresses != []
    assert [a for a in addresses if not a.startswith(BASE_PLACEHOLDER)] == []
    for name in _built_files(folder):
        if name.endswith((".js", ".css")) and name not in UNHASHED:
            text = (folder / name).read_text(encoding="utf-8")
            assert "/static/build/vue/" not in text, name
    worker = folder / "sw.js"
    if worker.exists():  # the block installable-app: the build relative to the worker
        assert '"../static/build/vue/' in worker.read_text(encoding="utf-8")


def _limit(name: str) -> int:
    return next(limit for pattern, limit in SIZE_LIMITS if fnmatch(name, pattern))


@pytest.mark.parametrize("build", BUILDS)
def test_no_built_file_grows_past_its_limit(built: dict[str, Path], build: str) -> None:
    """UI-10: a package that lands in the wrong chunk, or a chunk that keeps growing, shows here."""
    folder = built[build]
    sizes = {name: (folder / name).stat().st_size for name in _built_files(folder)}
    assert {name: size for name, size in sizes.items() if size > _limit(name)} == {}


def test_the_limits_check_the_largest_files() -> None:
    assert _limit("editor-AbCd1234.js") == 800_000
    assert _limit("vendor~app-AbCd1234.js") == 400_000
    assert _limit("geist-latin-AbCd1234.woff2") == 100_000


# aquarium:begin block installable-app
# Workbox leaves a larger file out of the precache with no more than a warning.
WORKBOX_LIMIT = 2 * 1024 * 1024
# The files the service worker leaves to the network: frontend/build/installable-app.ts.
NOT_OFFLINE = (
    "pages-*",
    *WORKBENCH,
    "swagger-*",  # aquarium:block external-access
)


@pytest.mark.parametrize("build", BUILDS)
def test_the_service_worker_takes_every_file_of_the_app_offline_none_above_the_limit(
    built: dict[str, Path], build: str
) -> None:
    """UI-10: every script, stylesheet and image of the app is in the precache, not the
    workbench's; a file Workbox dropped for its size would be missing."""
    folder = built[build]
    worker = (folder / "sw.js").read_text(encoding="utf-8")
    precached = set(re.findall(r'url:"\.\./static/build/vue/([^"]+)"', worker))  # beside sw.js
    files = {path.name for path in folder.iterdir() if path.suffix in (".js", ".css", ".svg")}
    expected = files - {"sw.js"} - set(_matching(files, NOT_OFFLINE))
    assert precached == expected
    sizes = {name: (folder / name).stat().st_size for name in precached}
    assert {name: size for name, size in sizes.items() if size > WORKBOX_LIMIT} == {}


# aquarium:end block installable-app
