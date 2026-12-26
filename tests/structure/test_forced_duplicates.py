"""Forced duplicates stay equal to their source (PRI-13): targets.toml, Vite, ui.json."""

import hashlib
import re
import tomllib
from pathlib import Path

# Any (QUA-02): TOML as tomllib reads it.
from typing import Any

from app.entrypoints.cli.output import ACCENT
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


def test_dockerfile_uv_image_is_the_pinned_one() -> None:
    uv = _toml("config/build/targets.toml")["uv"]
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    match = re.search(r"^ARG UV_IMAGE=(\S+)$", dockerfile, re.MULTILINE)
    assert match is not None
    assert match.group(1) == f"{uv['image']}:{uv['version']}@{uv['index_digest']}"


# aquarium:begin block external-db
# aquarium:begin part database-servers
def test_the_database_images_of_compose_are_the_pinned_ones() -> None:
    targets = _toml("config/build/targets.toml")
    compose = (ROOT / "compose.database.yaml").read_text(encoding="utf-8")
    images = re.findall(r"^    image: (\S+)$", compose, re.MULTILINE)
    assert images == [
        f"{pinned['image']}:{pinned['version']}@{pinned['index_digest']}"
        for pinned in (targets["postgres"], targets["mariadb"], targets["mysql"])
    ]


# aquarium:end part database-servers
# aquarium:end block external-db
def test_the_lock_file_covers_exactly_the_architectures_of_targets() -> None:
    """PLN-02: uv.lock is resolved, with wheels, for exactly the architectures the build makes."""
    chosen = _toml("config/build/targets.toml")["toolchain"]["architectures"]
    expected = [
        f"sys_platform == 'linux' and platform_machine == '{arch}'"
        " and platform_python_implementation == 'CPython'"
        for arch in chosen
    ]
    uv = _toml("pyproject.toml")["tool"]["uv"]
    assert uv["environments"] == expected
    assert uv["required-environments"] == expected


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


def test_the_program_icon_has_only_colors_of_ui_json() -> None:
    """UI-11: an icon cannot read the tokens, so it repeats them."""
    theme = load_theme(ROOT / "config" / "frontend" / "ui.json")
    colors = {value.lower() for value in theme.tokens.values() if value.startswith("#")}
    icon = (ROOT / "config" / "frontend" / "icon.svg").read_text(encoding="utf-8")
    used = {found.lower() for found in re.findall(r"#[0-9a-fA-F]{3,8}\b", icon)}
    assert used
    assert used <= colors, used - colors


def test_the_accent_color_of_the_cli_is_the_dark_accent_of_ui_json() -> None:
    """CLI-12: a terminal is dark by default, so the banner, commands and prompt use that value."""
    theme = load_theme(ROOT / "config" / "frontend" / "ui.json")
    assert theme.dark["color-accent"].lower() == ACCENT.lower()
