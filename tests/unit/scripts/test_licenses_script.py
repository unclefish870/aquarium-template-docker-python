"""Unit tests for scripts/licenses.py (LIC-01, LIC-02, LIC-05, QUA-14)."""

from __future__ import annotations

import json
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

import licenses as license_tool
from blocks import ROOT, TEMPLATE, pruned, with_dependents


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
    assert (out / "notices" / "python-certifi.txt").is_file()
    assert "Mozilla Public License" in (out / "notices" / "python-certifi.txt").read_text(
        encoding="utf-8"
    )
    assert (out / "notices" / "npm-echarts.txt").is_file()
    assert (out / "notices" / "npm-tabler_core.txt").is_file()
    assert (out / "notices" / "npm-fontsource-variable_geist.txt").is_file()


@pytest.mark.texts
@pytest.mark.skipif(
    not (ROOT / "frontend" / "node_modules").is_dir(), reason="needs the dev container"
)
@pytest.mark.skipif(not TEMPLATE, reason="prunes blocks of the template; a project chose its own")
def test_pruning_external_access_drops_jwcrypto_and_swagger_from_notices(tmp_path: Path) -> None:
    copy = pruned(tmp_path / "no-outside", with_dependents({"external-access", "example"}))
    # Link frontend/node_modules read-only so license collection sees package files.
    (copy / "frontend" / "node_modules").symlink_to(ROOT / "frontend" / "node_modules")

    count, notices_path, reference_path = license_tool.generate(copy)
    assert count > 100
    notices = notices_path.read_text(encoding="utf-8")
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    names = {entry["name"] for entry in reference["components"].values()}

    assert "jwcrypto" not in names
    assert "swagger-ui-dist" not in names
    assert "@scarf/scarf" not in names
    assert "| jwcrypto |" not in notices
    assert "| Aquarium template |" in notices

    assert license_tool.audit(copy) == []

    # Clean symlink before tmp_path teardown.
    (copy / "frontend" / "node_modules").unlink()


_INVENTORY = """
[package."grep"]
needed_by = ["base image"]
license = "GPL-3+"
x86_64 = "3.11-4"
aarch64 = "3.11-4+b1"

[package."libc6"]
needed_by = ["base image"]
license = "LGPL-2.1+"
x86_64 = "2.41-12"
aarch64 = "2.41-12"

[package."libzstd1"]
needed_by = ["libzstd1"]
license = "PostgreSQL"
x86_64 = "17.6-1"
aarch64 = "17.6-1"
"""


def _targets(runtime: list[str], architectures: list[str]) -> dict[str, object]:
    return {
        "toolchain": {"architectures": architectures},
        "debian_packages": {"snapshot": "20261123T000000Z", "runtime": runtime},
    }


def _inventory(root: Path, text: str = _INVENTORY) -> Path:
    path = root / "config" / "build" / "debian_runtime.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return root


def test_debian_packages_come_from_the_inventory_the_same_for_every_architecture(
    tmp_path: Path,
) -> None:
    """LIC-05: both architectures' versions, never the running system's dpkg database."""
    root = _inventory(tmp_path)
    found = {
        c.name: c
        for c in license_tool.collect_debian(root, _targets(["libzstd1"], ["x86_64", "aarch64"]))
    }
    assert found["grep"].version == "3.11-4 (x86-64), 3.11-4+b1 (ARM64)"
    assert found["libc6"].version == "2.41-12"
    assert (found["grep"].kind, found["libzstd1"].kind) == ("debian_base", "debian_runtime")
    one = license_tool.collect_debian(root, _targets(["libzstd1"], ["aarch64"]))
    assert {c.name: c.version for c in one}["grep"] == "3.11-4+b1"


def test_a_debian_package_whose_root_is_pruned_leaves_the_inventory(tmp_path: Path) -> None:
    root = _inventory(tmp_path)
    names = {c.name for c in license_tool.collect_debian(root, _targets([], ["x86_64"]))}
    assert names == {"grep", "libc6"}


def test_a_missing_or_stale_debian_inventory_stops_the_inventory(tmp_path: Path) -> None:
    """LIC-05: never a smaller inventory without a word."""
    with pytest.raises(license_tool.InventoryError, match=r"debian_runtime\.toml is missing"):
        license_tool.collect_debian(tmp_path, _targets(["libzstd1"], ["x86_64"]))
    root = _inventory(tmp_path)
    with pytest.raises(license_tool.InventoryError, match="lacks ca-certificates"):
        license_tool.collect_debian(root, _targets(["ca-certificates"], ["x86_64"]))
    _inventory(tmp_path, _INVENTORY.replace('aarch64 = "2.41-12"\n', ""))
    with pytest.raises(license_tool.InventoryError, match="libc6 lacks an architecture"):
        license_tool.collect_debian(root, _targets([], ["x86_64", "aarch64"]))


def test_cpython_names_the_archive_of_each_image_architecture() -> None:
    # The Python of the repository, which the inventory in bundled_runtime.toml was written for.
    targets_file = ROOT / "config/build/targets.toml"
    python = tomllib.loads(targets_file.read_text(encoding="utf-8"))["python"]
    targets = {
        "toolchain": {"architectures": ["x86_64", "aarch64"]},
        "python": {"version": python["version"], "build": python["build"]},
        "file": [
            {"kind": "python", "arch": "aarch64", "source": "https://example.org/aarch64.tar.gz"},
            {"kind": "python", "arch": "x86_64", "source": "https://example.org/x86.tar.gz"},
        ],
    }
    cpython = next(
        c for c in license_tool.collect_targets(ROOT, targets) if c.name.startswith("CPython")
    )
    assert cpython.source == (
        "https://example.org/x86.tar.gz (x86-64), https://example.org/aarch64.tar.gz (ARM64)"
    )


# aquarium:begin variant reef
def test_a_patched_extension_names_its_patch_and_an_unchanged_one_does_not() -> None:
    """STK-08, LIC-02: the notices say what Aquarium changed in a component."""
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    for version, changes in (
        ("9.9.9", "unchanged"),
        ("9.9.9+patched.1", "changed: config/build/patches/sqlite-multiwriter-9.9.9.patch"),
    ):
        targets["sqlite_multiwriter"]["version"] = version
        found = license_tool.collect_targets(ROOT, targets)
        assert [c.changes for c in found if c.name == "sqlite-multiwriter"] == [changes]


# aquarium:end variant reef


def test_a_vendor_program_of_the_image_is_in_the_inventory_with_its_license() -> None:
    """LIC-01, LIC-03, LIC-04: a program from its vendor (`add --license`) is listed once.

    Under a copyleft license it is refused without its source archive in the release: the address
    of its download is no source.
    """
    targets: dict[str, object] = {
        "toolchain": {"architectures": ["x86_64", "aarch64"]},
        "file": [
            {
                "kind": "tool",
                "tool": "gitleaks",
                "arch": "x86_64",
                "source": "https://example.org/g",
            },
            *(
                {
                    "kind": "tool",
                    "tool": "mytool",
                    "arch": arch,
                    "source": f"https://example.org/{arch}",
                    "license": "GPL-3.0-only",
                    "version": "1.2.0",
                }
                for arch in ("aarch64", "x86_64")
            ),
        ],
    }
    found = [c for c in license_tool.collect_targets(ROOT, targets) if c.kind == "vendor_program"]
    assert [(c.name, c.version, c.license) for c in found] == [("mytool", "1.2.0", "GPL-3.0-only")]
    assert "/opt/aquarium/bin/mytool" in found[0].inclusion
    assert found[0].source == (
        "https://example.org/x86_64 (x86-64), https://example.org/aarch64 (ARM64)"
    )
    policy = license_tool.load_policy(ROOT)
    for spdx in ("GPL-3.0-only", "MPL-2.0", "AGPL-3.0-only"):
        problems = license_tool._audit_component(replace(found[0], license=spdx), policy)
        assert len(problems) == 1, spdx
        assert "a copyleft program from its vendor needs its complete source" in problems[0]
    assert license_tool._audit_component(replace(found[0], license="MIT"), policy) == []
    assert license_tool._audit_component(replace(found[0], license="Apache-2.0"), policy) == []


def _program(spdx: str, *sources: dict[str, str]) -> license_tool.Component:
    targets = {
        "file": [
            {
                "kind": "tool",
                "tool": "mytool",
                "arch": "x86_64",
                "source": "https://example.org/mytool",
                "license": spdx,
                "version": "1.2.0",
            },
            *({"kind": "source", "tool": "mytool", "arch": "any"} | s for s in sources),
        ]
    }
    return license_tool._vendor_programs(targets)[0]


SOURCE = {"name": "mytool-1.2.0.tar.gz", "version": "1.2.0", "from": "sources"}


def test_a_copyleft_vendor_program_passes_with_the_source_of_its_version_in_the_release() -> None:
    """LIC-04: the archive goes into the sources attachment and the notices name it."""
    policy = license_tool.load_policy(ROOT)
    item = _program("GPL-3.0-only", SOURCE)
    assert item.source == (
        "https://example.org/mytool; complete source: mytool-1.2.0.tar.gz in the sources "
        "attachment of the release"
    )
    assert license_tool._audit_component(item, policy) == []
    # Network copyleft is the user's decision before it is added (LIC-02, W3).
    assert license_tool._audit_component(replace(item, license="AGPL-3.0-only"), policy) == []
    old = _program("GPL-3.0-only", SOURCE | {"version": "1.1.0"})
    assert license_tool._audit_component(old, policy) == [
        "tool/mytool@1.2.0: its source mytool-1.2.0.tar.gz is for version 1.1.0; add the source "
        "of 1.2.0 (LIC-04)"
    ]
    elsewhere = _program("GPL-3.0-only", SOURCE | {"from": "release"})
    assert (
        "must go into the sources attachment" in license_tool._audit_component(elsewhere, policy)[0]
    )
    assert license_tool._audit_component(_program("MIT"), policy) == []


def test_a_weak_copyleft_vendor_program_needs_its_source_and_the_user_s_approval() -> None:
    """LIC-02: an approval holds for the license it was given for."""
    policy = license_tool.load_policy(ROOT)
    item = _program("LGPL-2.1-or-later", SOURCE)
    assert "[[approved_weak_copyleft]]" in license_tool._audit_component(item, policy)[0]
    approval = {"ecosystem": "tool", "name": "mytool", "license": "LGPL-2.1-or-later"}
    approved = replace(policy, approved_weak={**policy.approved_weak, ("tool", "mytool"): approval})
    assert license_tool._audit_component(item, approved) == []
    changed = replace(item, license="MPL-2.0")
    assert "decide again" in license_tool._audit_component(changed, approved)[0]


def test_a_source_archive_without_its_program_is_stale() -> None:
    """The Debian and npm sources belong to the toolchain; a program's goes with the program."""
    policy = license_tool.load_policy(ROOT)
    files = [
        {"name": "git_2.dsc", "kind": "source", "tool": "debian"},
        {"name": "vue-source.tar.gz", "kind": "source", "tool": "npm"},
        {"name": "mytool-1.1.0.tar.gz", "kind": "source", "tool": "mytool", "version": "1.1.0"},
        {"name": "other-1.tar.gz", "kind": "source", "tool": "other"},
        {"name": "mit-1.0.tar.gz", "kind": "source", "tool": "mit", "version": "1.0"},
        {"name": "mytool", "kind": "tool", "tool": "mytool", "license": "GPL-3.0-only"},
        {"name": "mit", "kind": "tool", "tool": "mit", "license": "MIT", "version": "2.0"},
    ]
    assert license_tool._audit_stale_sources({"file": files}, policy) == [
        "other-1.tar.gz: stale source archive in config/build/targets.toml (other is no program "
        "of the project); remove its entry",
        # G14: a program that left copyleft in its new version names no old source as its own
        "mit-1.0.tar.gz: stale source archive in config/build/targets.toml (for mit 1.0, which "
        "ships 2.0); remove its entry",
    ]


def test_every_architecture_of_a_vendor_program_ships_one_version_and_license() -> None:
    """LIC-01, LIC-04: the inventory names one; another on an architecture is a problem."""
    entry = {"kind": "tool", "tool": "mytool", "license": "GPL-3.0-only", "version": "2.0.0"}
    same = [entry | {"arch": "x86_64"}, entry | {"arch": "aarch64"}]
    assert license_tool._audit_vendor_entries({"file": same}) == []
    older = [entry | {"arch": "x86_64"}, entry | {"arch": "aarch64", "version": "1.0.0"}]
    assert license_tool._audit_vendor_entries({"file": older}) == [
        "tool/mytool: its architectures ship the versions 1.0.0, 2.0.0 in "
        "config/build/targets.toml; give every architecture the same version (LIC-01, LIC-04)"
    ]
    other = [entry | {"arch": "x86_64", "license": "MIT"}, entry | {"arch": "aarch64"}]
    assert (
        "the licenses GPL-3.0-only, MIT" in license_tool._audit_vendor_entries({"file": other})[0]
    )


def test_a_decision_holds_for_the_python_name_in_any_spelling_and_for_each_version(
    tmp_path: Path,
) -> None:
    """PRI-08: `my_pkg` is `my-pkg` in uv.lock (PEP 503); two versions of one npm package each
    need their own decision, and both may stand."""
    config = tmp_path / "config" / "build" / "licenses.toml"
    config.parent.mkdir(parents=True)
    decided = (
        '[[user_decision]]\necosystem = "python"\nname = "My_Pkg"\nversion = "1.0.0"\n'
        'license = "GPL-3.0-only"\nduty = "x"\ndecided = "2026-12-11"\n'
    )
    config.write_text(
        (ROOT / "config" / "build" / "licenses.toml").read_text(encoding="utf-8") + decided,
        encoding="utf-8",
    )
    policy = license_tool.load_policy(tmp_path)
    assert ("python", "my-pkg", "1.0.0") in policy.decisions

    def lib(version: str) -> license_tool.Component:
        return replace(_program("GPL-3.0-only"), ecosystem="npm", name="lib", version=version)

    def decision(version: str) -> dict[str, str]:
        return {"version": version, "license": "GPL-3.0-only", "decided": "2026-12-11"}

    both = replace(
        policy,
        decisions={
            ("npm", "lib", "1.0.0"): decision("1.0.0"),
            ("npm", "lib", "2.0.0"): decision("2.0.0"),
        },
    )
    items = [lib("1.0.0"), lib("2.0.0")]
    found = [p for item in items for p in license_tool._audit_component(item, policy)]
    assert found
    problems, warnings = license_tool._decided(items, both)
    assert (problems, len(warnings)) == ([], len(found))


def test_what_the_user_decided_to_keep_is_a_warning_that_blocks_nothing() -> None:
    """PRI-08: the agent advises against it; the user decides, for this version and license."""
    policy = license_tool.load_policy(ROOT)
    item = _program("GPL-3.0-only")
    decision = {
        "ecosystem": "tool",
        "name": "mytool",
        "version": "1.2.0",
        "license": "GPL-3.0-only",
        "duty": "its source is not in the release",
        "decided": "2026-12-10",
    }
    decided = replace(policy, decisions={("tool", "mytool", "1.2.0"): decision})
    problems, warnings = license_tool._decided([item], decided)
    assert problems == []
    assert len(warnings) == 1
    assert warnings[0].startswith("tool/mytool@1.2.0 (GPL-3.0-only): a copyleft program")
    assert warnings[0].endswith(
        "kept by the user's decision of 2026-12-10: its source is not in the release (PRI-08)"
    )
    newer = replace(item, version="1.3.0")
    problems, warnings = license_tool._decided([newer], decided)
    assert (len(problems), warnings) == (2, [])
    assert "is for 1.2.0 (GPL-3.0-only), now 1.3.0 (GPL-3.0-only); decide again" in problems[1]
    problems, warnings = license_tool._decided([_program("MIT")], decided)
    assert warnings == []
    assert problems == [
        "tool/mytool: stale [[user_decision]] entry in config/build/licenses.toml (the component "
        "is not included or meets its license); remove it"
    ]
    assert license_tool._decided([item], policy)[0] == license_tool._audit_component(item, policy)


def test_the_audit_names_the_warnings_and_stays_green_without_problems(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(license_tool, "audit_report", lambda *_, **__: ([], ["kept"]))
    assert license_tool.main(["audit"]) == 0
    out = capsys.readouterr()
    assert "licenses: warning: kept" in out.err
    assert "audit green" in out.out


def test_the_audit_ends_with_a_message_when_a_source_is_missing(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(*_: object) -> list[license_tool.Component]:
        raise license_tool.InventoryError("config/build/debian_runtime.toml is missing")

    monkeypatch.setattr(license_tool, "collect_debian", missing)
    # Only this source is missing: a pruned copy's npm packages are not the test's concern.
    monkeypatch.setattr(license_tool, "collect_npm", lambda *_, **__: [])
    assert license_tool.main(["audit"]) == 1
    assert "debian_runtime.toml is missing" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("dep5", "spdx"),
    [
        ("GPL-2+ AND GPL-2+ and curl AND Expat", "curl AND GPL-2.0-or-later AND MIT"),
        ("GPL-3+ with Bison exception", "GPL-3.0-or-later"),
        ("LGPL-2.1+-with-link-exception", "LGPL-2.1-or-later"),
        (
            "REGCOMP, and GPL-1+ or Artistic",
            "Artistic-1.0-Perl AND GPL-1.0-or-later AND LicenseRef-REGCOMP",
        ),
        ("GFDL-NIV-1.3", "GFDL-1.3-no-invariants-only"),
        ("BSD-3-clause AND public-domain", "BSD-3-Clause AND LicenseRef-public-domain"),
        ("GPL", "GPL-1.0-or-later"),
        ("", ""),
    ],
)
def test_debian_copyright_licenses_become_spdx_expressions(dep5: str, spdx: str) -> None:
    """LIC-05: every license a copyright file names, as SPDX (LicenseRef-… where SPDX has none)."""
    assert license_tool.debian_spdx(dep5) == spdx


def test_an_approval_holds_only_for_the_license_it_was_given_for() -> None:
    """LIC-02: a package that changes its license needs a new decision."""
    policy = license_tool.load_policy(ROOT)
    changed = license_tool.Component(
        name="certifi",
        version="1.0.0",
        ecosystem="python",
        license="LGPL-2.1-only",
        inclusion="Python runtime package",
        source="https://github.com/certifi/python-certifi",
        license_text="text",
    )
    assert any("decide again" in msg for msg in license_tool._audit_component(changed, policy))


_BUNDLED = """
[python]
version = "3.15.2+20261123"
license = "Python-2.0 AND CNRI-Python"
text = "PSF LICENSE AGREEMENT"

[wheel."granian"]
version = "{granian}"
x86_64 = "granian-x86_64.whl"
aarch64 = "granian-aarch64.whl"
sboms = ["granian.cyclonedx.json"]

[wheel."left-behind"]
version = "1.0.0"
x86_64 = "left_behind-x86_64.whl"
sboms = []

[[component]]
name = "xxhash-rust"
version = "0.8.19"
ecosystem = "cargo"
license = "BSL-1.0"
source = "https://crates.io/crates/xxhash-rust/0.8.19"
part_of = ["granian"]
architectures = ["aarch64", "x86_64"]
texts = ["b51"]

[[component]]
name = "core_detect"
version = "1.0.0"
ecosystem = "cargo"
license = "MIT OR Apache-2.0"
source = "https://crates.io/crates/core_detect/1.0.0"
part_of = ["granian"]
architectures = ["x86_64"]
texts = ["a2", "m17"]

[[component]]
name = "openssl"
version = "3.5.9"
ecosystem = "native"
license = "Apache-2.0"
source = "https://github.com/openssl/openssl/releases/download/openssl-3.5.9/openssl-3.5.9.tar.gz"
part_of = ["python"]
modules = ["_hashlib", "_ssl"]
architectures = ["aarch64", "x86_64"]
texts = ["a2"]

[[component]]
name = "only-in-a-pruned-wheel"
version = "1.0"
ecosystem = "cargo"
license = "MIT"
source = "https://crates.io/crates/only-in-a-pruned-wheel/1.0"
part_of = ["left-behind"]
architectures = ["x86_64"]
texts = ["m17"]

[text."a2"]
files = ["LICENSE-APACHE", "LICENSE.txt"]
text = "Apache License"

[text."b51"]
files = ["LICENSE"]
text = "Boost Software License"

[text."m17"]
files = ["LICENSE-MIT"]
text = "Permission is hereby granted"
"""


def _bundled(root: Path, **changes: str) -> tuple[Path, dict[str, object]]:
    """A project root with the real pyproject.toml and uv.lock and a small bundled inventory."""
    root.mkdir(parents=True, exist_ok=True)
    for name in ("pyproject.toml", "uv.lock"):
        (root / name).write_bytes((ROOT / name).read_bytes())
    _, _, versions = license_tool._reach_python(ROOT)
    path = root / "config" / "build" / "bundled_runtime.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_BUNDLED.format(granian=changes.get("granian", versions["granian"])), "utf-8")
    targets = {
        "toolchain": {"architectures": ["x86_64", "aarch64"]},
        "python": {"version": changes.get("python", "3.15.2"), "build": "20261123"},
    }
    return root, targets


def test_compiled_in_components_come_from_the_bundled_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LIC-05: the Rust crates of the wheels and the libraries in CPython, per architecture."""
    monkeypatch.setattr(license_tool, "_compiled", lambda name: name == "granian")
    root, targets = _bundled(tmp_path)
    found = {c.name: c for c in license_tool.collect_bundled(root, targets)}
    assert set(found) == {"xxhash-rust", "core_detect", "openssl"}  # a pruned wheel's crate leaves
    assert (found["xxhash-rust"].kind, found["xxhash-rust"].part_of) == ("rust_crate", "granian")
    assert found["xxhash-rust"].inclusion == "Rust crate compiled into granian"
    assert found["core_detect"].inclusion == "Rust crate compiled into granian, x86-64 only"
    assert found["openssl"].part_of == "CPython (_hashlib, _ssl)"
    assert found["openssl"].inclusion == "library compiled into CPython (_hashlib, _ssl)"
    assert (found["openssl"].kind, found["openssl"].notice) == ("native_library", "")
    assert [t.text for t in found["openssl"].texts] == ["Apache License"]
    assert [(t.id, t.files) for t in found["core_detect"].texts] == [
        ("a2", ("LICENSE-APACHE", "LICENSE.txt")),
        ("m17", ("LICENSE-MIT",)),
    ]


def test_equal_license_texts_stand_once_with_every_component_that_ships_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LIC-05: the notices, the page "About" and the image's collection keep each text once."""
    monkeypatch.setattr(license_tool, "_compiled", lambda name: name == "granian")
    root, targets = _bundled(tmp_path)
    components = license_tool.collect_bundled(root, targets)
    notices = license_tool.render_notices(components)
    assert notices.count("Apache License") == 1
    assert "### Text a2 (LICENSE-APACHE, LICENSE.txt)" in notices
    assert "Shipped by: core_detect 1.0.0, openssl 3.5.9" in notices
    reference = json.loads(license_tool.render_reference(components))
    assert [t["id"] for t in reference["notice_texts"].values()] == ["a2", "b51", "m17"]
    by_name = {c["name"]: c for c in reference["components"].values()}
    assert by_name["core_detect"]["texts"] == ["a2", "m17"]
    assert reference["components"]["1"]["notice"] == ""
    (root / "reference" / "seed").mkdir(parents=True)
    (root / license_tool.REFERENCE_PATH).write_text(
        license_tool.render_reference(components), encoding="utf-8"
    )
    out = tmp_path / "image-licenses"
    assert license_tool.collect_image_licenses(root, out) == 3
    shared = sorted(path.name for path in (out / "notices" / "texts").iterdir())
    assert shared == ["a2.txt", "b51.txt", "m17.txt"]
    crate = (out / "notices" / "cargo-core_detect-1.0.0.txt").read_text(encoding="utf-8")
    assert "texts/a2.txt\ntexts/m17.txt" in crate
    assert (out / "notices" / "texts" / "a2.txt").read_text(encoding="utf-8") == (
        "Shipped as: LICENSE-APACHE, LICENSE.txt\n\nApache License\n"
    )


def test_a_license_text_the_inventory_does_not_hold_stops_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(license_tool, "_compiled", lambda name: name == "granian")
    root, targets = _bundled(tmp_path)
    path = root / "config" / "build" / "bundled_runtime.toml"
    path.write_text(path.read_text(encoding="utf-8").replace('[text."b51"]', '[text."b52"]'))
    with pytest.raises(
        license_tool.InventoryError, match=r"xxhash-rust 0\.8\.19 names the license"
    ):
        license_tool.collect_bundled(root, targets)


def test_cpython_takes_its_license_and_text_from_the_bundled_inventory(tmp_path: Path) -> None:
    root, targets = _bundled(tmp_path)
    cpython = next(
        c for c in license_tool.collect_targets(root, targets) if c.name.startswith("CPython")
    )
    assert (cpython.license, cpython.notice) == (
        "Python-2.0 AND CNRI-Python",
        "PSF LICENSE AGREEMENT",
    )


def test_a_missing_or_stale_bundled_inventory_stops_the_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LIC-05: a new wheel version, a new compiled package or a new Python is never left out."""
    monkeypatch.setattr(license_tool, "_compiled", lambda name: name == "granian")
    with pytest.raises(license_tool.InventoryError, match=r"bundled_runtime\.toml is missing"):
        license_tool.read_bundled(tmp_path, {"python": {"version": "3.15.2", "build": "1"}})
    root, targets = _bundled(tmp_path / "old-python", python="3.15.3")
    with pytest.raises(license_tool.InventoryError, match=r"is for Python 3\.15\.2\+20261123"):
        license_tool.collect_bundled(root, targets)
    root, targets = _bundled(tmp_path / "old-wheel", granian="0.0.1")
    with pytest.raises(license_tool.InventoryError, match=r"out of date for granian 0\.0\.1"):
        license_tool.collect_bundled(root, targets)
    monkeypatch.setattr(license_tool, "_compiled", lambda name: name in {"granian", "brotli"})
    root, targets = _bundled(tmp_path / "new-wheel")
    with pytest.raises(license_tool.InventoryError, match=r"brotli \(not in it, but compiled\)"):
        license_tool.collect_bundled(root, targets)


def test_a_native_wheel_entry_holds_only_for_a_shipped_wheel_and_its_version() -> None:
    """LIC-05: a new version must be checked again, an entry without its wheel goes."""
    policy = license_tool.load_policy(ROOT)
    runtime, _, versions = license_tool._reach_python(ROOT)
    assert license_tool._audit_native_wheels(policy, runtime, versions) == []
    old = {**versions, "cffi": "0.0.1"}
    problems = license_tool._audit_native_wheels(policy, runtime - {"brotli"}, old)
    assert len(problems) == 2
    assert "python/brotli: stale [[native_wheel]]" in problems[0]
    assert "python/cffi: [[native_wheel]] in config/build/licenses.toml is for 2.1.1" in problems[1]


def test_the_collection_keeps_two_versions_of_one_library_apart(tmp_path: Path) -> None:
    out = tmp_path / "image-licenses"
    license_tool.collect_image_licenses(ROOT, out)
    texts = sorted(path.name for path in (out / "notices").glob("native-openssl-*.txt"))
    assert len(texts) == 2
    first = (out / "notices" / texts[0]).read_text(encoding="utf-8")
    shared = first.rsplit("LICENSE TEXTS (in texts/):\n", 1)[1].split()
    assert shared == (out / "notices" / texts[1]).read_text(encoding="utf-8").split()[-1:]
    assert "Apache License" in (out / "notices" / shared[0]).read_text(encoding="utf-8")
