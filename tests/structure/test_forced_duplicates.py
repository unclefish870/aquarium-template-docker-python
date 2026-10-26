"""Forced duplicates stay equal to their source in config/build/targets.toml (PRI-13)."""

import hashlib
import re
import tomllib
from pathlib import Path
from typing import Any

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
