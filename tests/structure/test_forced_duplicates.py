"""Forced duplicates stay equal to their source (PRI-13): targets.toml, Vite, ui.json."""

import hashlib
import re
import tomllib
from pathlib import Path
from typing import Any

from app.entrypoints.web.assets import DEV_SERVER_HEADER
from app.entrypoints.web.theme import load_theme

ROOT = Path(__file__).resolve().parents[2]


def _toml(name: str) -> dict[str, Any]:
    return tomllib.loads((ROOT / name).read_text(encoding="utf-8"))


def test_dockerfile_base_image_is_the_pinned_one() -> None:
    base = _toml("config/build/targets.toml")["base_image"]
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    match = re.search(r"^ARG BASE_IMAGE=(\S+)$", dockerfile, re.MULTILINE)
    assert match is not None
    assert match.group(1) == f"{base['name']}:{base['release']}@{base['index_digest']}"


def test_python_version_in_pyproject_follows_targets() -> None:
    major, minor, _ = _toml("config/build/targets.toml")["python"]["version"].split(".")
    pyproject = _toml("pyproject.toml")
    assert pyproject["project"]["requires-python"] == f"=={major}.{minor}.*"
    assert pyproject["tool"]["ruff"]["target-version"] == f"py{major}{minor}"
    assert pyproject["tool"]["mypy"]["python_version"] == f"{major}.{minor}"


def test_vendored_files_are_the_ones_targets_names() -> None:
    """UI-03: a browser library is committed as its vendor ships it, with version and checksum."""
    vendored = _toml("config/build/targets.toml").get("vendored", {})
    for name, entry in vendored.items():
        path = ROOT / entry["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], name
        assert entry["version"] in entry["source"], name
        assert entry["license"], name


def test_the_dev_servers_header_is_the_one_its_proxy_sets() -> None:
    config = (ROOT / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    assert f'const DEV_SERVER_HEADER = "{DEV_SERVER_HEADER}";' in config


def test_the_dev_server_serves_the_app_at_the_address_django_does() -> None:
    config = (ROOT / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    assert 'const APP = "/app/";' in config
    assert 'path("app/", vue_app_views.page' in (
        ROOT / "src" / "app" / "entrypoints" / "web" / "urls.py"
    ).read_text(encoding="utf-8")


def test_the_program_icon_has_only_colours_of_ui_json() -> None:
    """UI-11: an icon cannot read the tokens, so it repeats them."""
    theme = load_theme(ROOT / "config" / "frontend" / "ui.json")
    colours = {value.lower() for value in theme.tokens.values() if value.startswith("#")}
    icon = (ROOT / "config" / "frontend" / "icon.svg").read_text(encoding="utf-8")
    used = {found.lower() for found in re.findall(r"#[0-9a-fA-F]{3,8}\b", icon)}
    assert used
    assert used <= colours, used - colours
