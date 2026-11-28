"""Unit tests for scripts/licenses.py (LIC-01, LIC-02, LIC-05, QUA-14)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import licenses as license_tool
from blocks import ROOT, pruned, with_dependents


def test_classify_license_follows_lic_02_matrix() -> None:
    policy = license_tool.load_policy(ROOT)
    assert license_tool.classify_license("MIT", policy) == "permissive"
    assert license_tool.classify_license("Apache-2.0 OR BSD-3-Clause", policy) == "permissive"
    assert license_tool.classify_license("BSD 2-Clause License", policy) == "permissive"
    assert license_tool.classify_license("OFL-1.1", policy) == "font"
    assert license_tool.classify_license("MPL-2.0", policy) == "weak_copyleft"
    assert license_tool.classify_license("LGPL-3.0-or-later", policy) == "weak_copyleft"
    assert (
        license_tool.classify_license("MPL-2.0 AND (Apache-2.0 OR MIT)", policy) == "weak_copyleft"
    )
    assert license_tool.classify_license("GPL-3.0-only", policy) == "strong_copyleft"
    assert license_tool.classify_license("AGPL-3.0-only", policy) == "network_copyleft"
    assert license_tool.classify_license("Proprietary-Custom", policy) == "unknown"
    assert license_tool.classify_license("", policy) == "unknown"


def test_legacy_npm_licenses_field_is_supported() -> None:
    assert license_tool._legacy_npm_license({"licenses": [{"type": "MIT"}]}) == "MIT"
    assert (
        license_tool._legacy_npm_license({"licenses": [{"type": "MIT"}, {"type": "Apache-2.0"}]})
        == "MIT OR Apache-2.0"
    )
    assert license_tool._legacy_npm_license({"license": {"type": "BSD-3-Clause"}}) == "BSD-3-Clause"


def test_audit_rejects_unapproved_weak_copyleft_and_strong_copyleft_runtime() -> None:
    policy = license_tool.load_policy(ROOT)
    unapproved = license_tool.Component(
        name="some-lgpl",
        version="1.0.0",
        ecosystem="python",
        license="LGPL-3.0-only",
        inclusion="Python runtime package",
        source="https://example.org/some-lgpl",
        license_text="LGPL text",
    )
    assert any(
        "approved_weak_copyleft" in msg for msg in license_tool._audit_component(unapproved, policy)
    )

    gpl = license_tool.Component(
        name="some-gpl",
        version="1.0.0",
        ecosystem="python",
        license="GPL-3.0-only",
        inclusion="Python runtime package",
        source="https://example.org/some-gpl",
    )
    assert any("strong copyleft" in msg for msg in license_tool._audit_component(gpl, policy))

    agpl = license_tool.Component(
        name="some-agpl",
        version="1.0.0",
        ecosystem="npm",
        license="AGPL-3.0-only",
        inclusion="bundled frontend package",
        source="https://example.org/some-agpl",
    )
    assert any("network copyleft" in msg for msg in license_tool._audit_component(agpl, policy))


def test_collect_image_licenses_writes_expected_collection(tmp_path: Path) -> None:
    out = tmp_path / "image-licenses"
    written = license_tool.collect_image_licenses(ROOT, out)
    assert written >= 10
    assert (out / "LICENSE").is_file()
    assert (out / "THIRD_PARTY_NOTICES.md").is_file()
    aq = (out / "aquarium-template" / "LICENSE").read_text(encoding="utf-8")
    assert "Copyright (c) 2026 Andreas Manz [unclefish870]" in aq
    assert (out / "notices" / "python-orjson.txt").is_file()
    assert "Mozilla Public License" in (out / "notices" / "python-orjson.txt").read_text(
        encoding="utf-8"
    )
    assert (out / "notices" / "npm-echarts.txt").is_file()
    assert (out / "notices" / "npm-tabler_core.txt").is_file()
    assert (out / "notices" / "npm-fontsource-variable_geist.txt").is_file()


@pytest.mark.skipif(
    not (ROOT / "frontend" / "node_modules").is_dir(), reason="needs the dev container"
)
def test_pruning_external_access_drops_jwcrypto_and_swagger_from_notices(tmp_path: Path) -> None:
    copy = pruned(tmp_path / "no-outside", with_dependents({"external-access", "example"}))
    # Link frontend/node_modules and toolchain read-only so license collection sees package files.
    (copy / "frontend" / "node_modules").symlink_to(ROOT / "frontend" / "node_modules")
    if (ROOT / "toolchain").is_dir():
        shutil.copytree(ROOT / "toolchain" / ".base-image", copy / "toolchain" / ".base-image")

    count, notices_path, tinydb_path = license_tool.generate(copy)
    assert count > 100
    notices = notices_path.read_text(encoding="utf-8")
    tinydb = json.loads(tinydb_path.read_text(encoding="utf-8"))
    names = {entry["name"] for entry in tinydb["components"].values()}

    assert "jwcrypto" not in names
    assert "swagger-ui-dist" not in names
    assert "@scarf/scarf" not in names
    assert "| jwcrypto |" not in notices
    assert "| Aquarium template |" in notices

    assert license_tool.audit(copy) == []

    # Clean symlink before tmp_path teardown.
    (copy / "frontend" / "node_modules").unlink()
