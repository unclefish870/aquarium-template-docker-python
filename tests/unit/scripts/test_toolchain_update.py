"""scripts/toolchain.py keeps what the project chose when it updates the toolchain (REL-03)."""

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from compression import zstd
from pathlib import Path

# Any (QUA-02): entries as tomllib reads them, and stand-ins.
from typing import Any
from urllib.error import URLError
from urllib.parse import urlsplit

import pytest

import toolchain

HEAD = '[toolchain]\nrepository = "owner/repo"\n\n'


def _block(**fields: Any) -> str:
    lines = [f"{k} = {v}" if isinstance(v, int) else f'{k} = "{v}"' for k, v in fields.items()]
    return "[[file]]\n" + "\n".join(lines) + "\n\n"


def _tool(name: str, tool: str, **changes: Any) -> dict[str, Any]:
    entry = {
        "name": name,
        "kind": "tool",
        "tool": tool,
        "arch": "x86_64",
        "sha256": "0" * 64,
        "size": 1,
        "source": f"https://example.org/{name}",
        "from": "release",
    }
    return entry | changes


@pytest.fixture
def targets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "targets.toml"
    monkeypatch.setattr(toolchain, "TARGETS", path)
    return path


def test_an_update_replaces_only_the_tools_it_manages(targets: Path) -> None:
    targets.write_text(
        HEAD
        + _block(**_tool("gitleaks_1.tar.gz", "gitleaks"))
        + _block(**_tool("ffmpeg", "ffmpeg")),
        encoding="utf-8",
    )
    toolchain.write_entries(
        ("tool",), [_tool("gitleaks_2.tar.gz", "gitleaks")], frozenset({"gitleaks"})
    )
    text = targets.read_text(encoding="utf-8")
    assert 'name = "ffmpeg"' in text
    assert 'name = "gitleaks_2.tar.gz"' in text
    assert "gitleaks_1" not in text
    assert text.startswith(HEAD)


def test_entries_after_the_last_one_keep_the_blank_line_between_them(targets: Path) -> None:
    ffmpeg, source = _block(**_tool("ffmpeg", "ffmpeg")), _tool("x.tar.gz", "npm", kind="source")
    targets.write_text(HEAD + ffmpeg.rstrip("\n") + "\n", encoding="utf-8")
    toolchain.write_entries(("source",), [source], frozenset({"npm"}))
    expected = HEAD + ffmpeg + _block(**source).rstrip("\n") + "\n"
    assert targets.read_text(encoding="utf-8") == expected


def test_a_section_after_the_file_entries_stops_the_update(targets: Path) -> None:
    original = HEAD + _block(**_tool("ffmpeg", "ffmpeg")) + "[extra]\nkey = 1\n"
    targets.write_text(original, encoding="utf-8")
    with pytest.raises(SystemExit, match="before the"):
        toolchain.write_entries(("tool",), [], frozenset({"gitleaks"}))
    assert targets.read_text(encoding="utf-8") == original


def test_a_file_taken_from_its_source_stays_there_in_a_new_version() -> None:
    node = _tool("node-v24.0.0-linux-x64.tar.gz", "node", **{"from": "source"})
    recorded = toolchain.Recorded([node])
    fields = {k: v for k, v in node.items() if k != "from"}
    newer = {**fields, "name": "node-v24.1.0-linux-x64.tar.gz", "sha256": "2" * 64}
    assert recorded.entry(newer)["from"] == "source"
    other = {**newer, "name": "ffmpeg-7", "tool": "ffmpeg"}
    assert recorded.entry(other)["from"] == "release"


def test_an_unchanged_file_keeps_its_release_and_a_changed_one_has_none() -> None:
    entry = _tool("gitleaks_1.tar.gz", "gitleaks", release="toolchain-2026-01-01")
    recorded = toolchain.Recorded([entry])
    fields = {k: v for k, v in entry.items() if k not in ("from", "release")}
    assert recorded.entry(fields)["release"] == "toolchain-2026-01-01"
    assert "release" not in recorded.entry({**fields, "sha256": "f" * 64})


def test_a_pool_file_is_checked_under_the_place_it_was_recorded_from() -> None:
    urls = toolchain.pool_urls("20260101T000000Z", "pool/main/o/openssl/libssl3.deb")
    entry = {"name": "libssl3.deb", "kind": "source", "sha256": "1" * 64, "from": "sources"}
    entry["source"] = urls[1]
    recorded = toolchain.Recorded([entry])
    assert recorded.expected_at(urls, None) == "1" * 64
    with pytest.raises(SystemExit, match="changed since it was recorded"):
        recorded.expected_at(urls, "2" * 64)
    assert toolchain.Recorded([]).expected_at(urls, "3" * 64) == "3" * 64


def test_a_copyleft_npm_package_gets_its_source_archive(
    monkeypatch: pytest.MonkeyPatch, targets: Path, tmp_path: Path
) -> None:
    sources = '[npm_sources]\nlightningcss = "https://example.org/v{version}.tar.gz"\n\n'
    targets.write_text(HEAD + sources, encoding="utf-8")
    lock = {
        "packages": {
            "": {"name": "frontend"},
            "node_modules/lightningcss": {"version": "1.33.0"},
            "node_modules/vue": {"version": "3.5.44"},
        }
    }
    (tmp_path / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
    monkeypatch.setattr(toolchain, "FRONTEND", tmp_path)
    loaded: list[tuple[str, str]] = []

    def store(folder: Path, name: str, url: str, expected: str | None) -> tuple[str, int]:
        del folder, expected
        loaded.append((name, url))
        return "a" * 64, 7

    monkeypatch.setattr(toolchain, "store", store)
    entries = toolchain.npm_source_entries(toolchain.Recorded([]))
    assert loaded == [("lightningcss-1.33.0-source.tar.gz", "https://example.org/v1.33.0.tar.gz")]
    assert [e["name"] for e in entries] == ["lightningcss-1.33.0-source.tar.gz"]
    assert (entries[0]["kind"], entries[0]["tool"], entries[0]["from"]) == (
        "source",
        "npm",
        "sources",
    )


def test_the_browser_follows_the_playwright_of_the_lock_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The version comes from the locked wheel, checked against the SHA-256 of uv.lock."""
    url = "https://files.example/playwright-1.0.0-py3-none-manylinux1_x86_64.whl"
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "playwright"\nversion = "1.0.0"\n'
        f'wheels = [{{ url = "{url}", hash = "sha256:{"a" * 64}" }}]\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(toolchain, "UV_LOCK", tmp_path / "uv.lock")
    browsers = {"browsers": [{"name": "chromium-headless-shell", "browserVersion": "150.0.1"}]}
    checked: list[str | None] = []

    def store(folder: Path, name: str, address: str, expected: str | None) -> tuple[str, int]:
        assert address == url
        checked.append(expected)
        with zipfile.ZipFile(folder / name, "w") as wheel:
            wheel.writestr("playwright/driver/package/browsers.json", json.dumps(browsers))
        return expected or "", 1

    monkeypatch.setattr(toolchain, "store", store)
    assert toolchain.browser_version() == "150.0.1"
    assert checked == ["a" * 64]
    (tmp_path / "uv.lock").write_text('[[package]]\nname = "pytest"\n', encoding="utf-8")
    assert toolchain.browser_version() is None


class _Apt:
    """apt as the snapshot answers: what each installation adds, and the index records."""

    def simulate(self, arch: str, packages: list[str]) -> set[tuple[str, str]]:
        del arch
        added = {("ca-certificates", "1"), ("openssl", "3")}
        if "git" in packages:
            added |= {("git", "2"), ("libcurl", "8")}
        return added

    def records(self, arch: str, packages: list[tuple[str, str]]) -> dict[tuple[str, str], Any]:
        del arch
        source = {"libcurl": "curl (8.0-1)", "git": "git"}
        return {
            (name, version): {"Package": name, "Version": version, "Source": source.get(name, name)}
            for name, version in packages
        }


def test_the_debian_sources_are_those_of_every_package_the_groups_bring(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REL-04: the sources attachment covers each resolved package of a group and architecture."""
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64",))
    groups = {"runtime": ["ca-certificates"], "git": ["git"]}
    sources = toolchain.deb_sources(_Apt(), groups)  # type: ignore[arg-type]  # a fake of apt
    assert sources == {("ca-certificates", "1"), ("openssl", "3"), ("git", "2"), ("curl", "8.0-1")}


def test_the_compiler_group_counts_on_the_runtime_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """REL-04: `native` is resolved as the fetch stage resolves it, on top of `runtime` alone."""
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64",))
    groups = {"runtime": ["ca-certificates"], "native": ["git"], "late": ["git"]}
    packages = toolchain.group_packages(_Apt(), "amd64", groups)  # type: ignore[arg-type]  # a fake of apt
    assert packages == [
        ("runtime", "ca-certificates", "1"),
        ("runtime", "openssl", "3"),
        ("native", "git", "2"),
        ("native", "libcurl", "8"),
        ("late", "git", "2"),
        ("late", "libcurl", "8"),
    ]


def test_the_architectures_come_from_targets() -> None:
    assert toolchain.ARCHITECTURES == ("x86_64", "aarch64")


CONTENT = b"a program"
SHA = "4f2ad01a0f0e1a8cd3c0e1b0c2b5f0a1c1d3f2a6b7f0e9d8c7b6a5f4e3d2c1b0"


@pytest.fixture
def adding(monkeypatch: pytest.MonkeyPatch, targets: Path, tmp_path: Path) -> list[str]:
    """A project with one tool entry of its own; downloads answer with CONTENT."""
    targets.write_text(HEAD + _block(**_tool("ffmpeg-7", "ffmpeg")), encoding="utf-8")
    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path / "toolchain")
    monkeypatch.setattr(toolchain, "open_url", lambda _: io.BytesIO(CONTENT))
    return [
        "add",
        "--tool",
        "ffmpeg",
        "--arch",
        "aarch64",
        "--license",
        "LGPL-2.1-or-later",
        "--version",
        "7.1",
    ]


def _add(monkeypatch: pytest.MonkeyPatch, arguments: list[str]) -> None:
    monkeypatch.setattr(sys, "argv", ["toolchain.py", *arguments])
    toolchain.main()


def test_an_added_file_is_loaded_and_entered_for_its_own_tool(
    monkeypatch: pytest.MonkeyPatch, adding: list[str], targets: Path, tmp_path: Path
) -> None:
    _add(monkeypatch, [*adding, "https://example.org/dl/ffmpeg-arm64%2Bstatic"])
    entries = tomllib.loads(targets.read_text(encoding="utf-8"))["file"]
    assert [e["name"] for e in entries] == ["ffmpeg-7", "ffmpeg-arm64+static"]
    assert entries[1] == {
        "name": "ffmpeg-arm64+static",
        "kind": "tool",
        "tool": "ffmpeg",
        "arch": "aarch64",
        "sha256": hashlib.sha256(CONTENT).hexdigest(),
        "size": len(CONTENT),
        "source": "https://example.org/dl/ffmpeg-arm64%2Bstatic",
        "from": "source",
        "license": "LGPL-2.1-or-later",
        "version": "7.1",
    }
    assert (tmp_path / "toolchain/tools/ffmpeg-arm64+static").read_bytes() == CONTENT


def test_an_added_file_must_match_the_vendors_checksum(
    monkeypatch: pytest.MonkeyPatch, adding: list[str], targets: Path
) -> None:
    before = targets.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="does not match"):
        _add(monkeypatch, [*adding, "--sha256", SHA, "https://example.org/ffmpeg"])
    assert targets.read_text(encoding="utf-8") == before


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--tool", "gitleaks", "--arch", "any", "https://example.org/x"], "update manages"),
        (["--tool", "ffmpeg", "--arch", "any", "https://example.org/ffmpeg-7"], "already"),
        (["--tool", "ffmpeg", "--arch", "any", "https://example.org/"], "names no file"),
        (
            ["--tool", "ffmpeg", "--arch", "any", "https://example.org/ffmpeg-8"],
            "--license and --version",
        ),
    ],
)
@pytest.mark.usefixtures("adding")
def test_add_refuses_what_would_break_the_toolchain(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str], message: str
) -> None:
    with pytest.raises(SystemExit, match=message):
        _add(monkeypatch, ["add", *arguments])


def test_a_very_large_file_can_only_come_from_its_source(
    monkeypatch: pytest.MonkeyPatch, adding: list[str], targets: Path
) -> None:
    monkeypatch.setattr(toolchain, "VERY_LARGE", len(CONTENT))
    with pytest.raises(SystemExit, match="--from source"):
        _add(
            monkeypatch,
            [*adding, "--kind", "model", "--from", "release", "https://example.org/weights.bin"],
        )
    _add(monkeypatch, [*adding, "--kind", "model", "https://example.org/weights.bin"])
    entry = tomllib.loads(targets.read_text(encoding="utf-8"))["file"][-1]
    assert (entry["kind"], entry["from"]) == ("model", "source")


@pytest.fixture
def program(monkeypatch: pytest.MonkeyPatch, targets: Path, tmp_path: Path) -> list[str]:
    """A GPL program of the project in 7.1, the source of its 7.0 and a Debian source package."""
    targets.write_text(
        HEAD
        + _block(**_tool("ffmpeg-7", "ffmpeg", license="GPL-3.0-only", version="7.1"))
        + _block(**_tool("ffmpeg-7.0.tar.xz", "ffmpeg", kind="source", arch="any", version="7.0"))
        + _block(**_tool("git_2.dsc", "debian", kind="source", arch="any")),
        encoding="utf-8",
    )
    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path / "toolchain")
    monkeypatch.setattr(toolchain, "open_url", lambda _: io.BytesIO(CONTENT))
    return ["add", "--kind", "source", "--tool", "ffmpeg", "--arch", "any"]


def test_a_source_archive_is_entered_for_exactly_the_version_the_program_ships(
    monkeypatch: pytest.MonkeyPatch, program: list[str], targets: Path, tmp_path: Path
) -> None:
    """LIC-04: it goes into the sources attachment; the source of 7.0 goes, Debian's stays."""
    _add(monkeypatch, [*program, "--version", "7.1", "https://example.org/ffmpeg-7.1.tar.xz"])
    entries = tomllib.loads(targets.read_text(encoding="utf-8"))["file"]
    assert [e["name"] for e in entries] == ["ffmpeg-7", "ffmpeg-7.1.tar.xz", "git_2.dsc"]
    assert entries[1] == {
        "name": "ffmpeg-7.1.tar.xz",
        "kind": "source",
        "tool": "ffmpeg",
        "arch": "any",
        "sha256": hashlib.sha256(CONTENT).hexdigest(),
        "size": len(CONTENT),
        "source": "https://example.org/ffmpeg-7.1.tar.xz",
        "from": "sources",
        "version": "7.1",
    }
    assert (tmp_path / "toolchain/sources/ffmpeg-7.1.tar.xz").read_bytes() == CONTENT


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--version", "7.0"], "exactly that version"),
        ([], "needs --version"),
        (["--version", "7.1", "--tool", "gitleaks"], "update manages"),
        (["--version", "7.1", "--tool", "debian"], "update writes the sources"),
        (["--version", "7.1", "--tool", "opus"], "no program of the project"),
        (["--version", "7.1", "--arch", "x86_64"], "--arch any"),
        (["--version", "7.1", "--from", "release"], "--arch any"),
        (["--version", "7.1", "--license", "GPL-3.0-only"], "--arch any"),
    ],
)
def test_add_refuses_a_source_archive_that_is_not_the_shipped_program_s(
    monkeypatch: pytest.MonkeyPatch, program: list[str], targets: Path, arguments: list[str],
    message: str,
) -> None:  # fmt: skip
    before = targets.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match=message):
        _add(monkeypatch, [*program, *arguments, "https://example.org/ffmpeg-7.1.tar.xz"])
    assert targets.read_text(encoding="utf-8") == before


def test_an_update_of_the_sources_keeps_the_project_s_own_source_archives(
    monkeypatch: pytest.MonkeyPatch, targets: Path
) -> None:
    """REL-04: update rewrites the Debian and npm sources and the SBOMs, never a program's."""
    targets.write_text(
        HEAD.replace("\n\n", '\n\n[debian_packages]\nsnapshot = "20261123T000000Z"\n\n')
        + _block(**_tool("ffmpeg-7.1.tar.xz", "ffmpeg", kind="source", arch="any"))
        + _block(**_tool("git_1.dsc", "debian", kind="source", arch="any"))
        + _block(**_tool("vue-1-source.tar.gz", "npm", kind="source", arch="any")),
        encoding="utf-8",
    )
    new = _tool("git_2.dsc", "debian", kind="source", arch="any")
    monkeypatch.setattr(toolchain, "source_entries", lambda *_: [new])
    monkeypatch.setattr(toolchain, "sbom_entries", list)
    monkeypatch.setattr(toolchain, "npm_source_entries", lambda _: [])
    toolchain.update_sources(toolchain.Recorded([]), None)  # type: ignore[arg-type]
    entries = tomllib.loads(targets.read_text(encoding="utf-8"))["file"]
    assert [e["name"] for e in entries] == ["ffmpeg-7.1.tar.xz", "git_2.dsc"]


def test_debian_packages_come_from_their_archive_in_the_snapshot_then_from_debian() -> None:
    path = "pool/main/g/git/git_1_amd64.deb"
    assert toolchain.pool_urls("20261021T000000Z", path) == [
        f"https://snapshot.debian.org/archive/debian/20261021T000000Z/{path}",
        f"https://deb.debian.org/debian/{path}",
    ]


def test_security_updates_come_only_from_the_security_archive() -> None:
    """pool/updates/ exists only there; the main archive answers 404 for it."""
    path = "pool/updates/main/e/expat/libexpat1_2.9.0-1~deb13u1_amd64.deb"
    assert toolchain.pool_urls("20261021T000000Z", path) == [
        f"https://snapshot.debian.org/archive/debian-security/20261021T000000Z/{path}",
        f"https://security.debian.org/debian-security/{path}",
    ]


def test_a_cached_security_update_keeps_its_place_in_the_security_archive(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = "pool/updates/main/p/pcre2/pcre2_10.46.orig.tar.gz"
    folder = tmp_path / "sources"
    folder.mkdir()
    (folder / "pcre2_10.46.orig.tar.gz").write_bytes(b"pcre2")
    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path)
    digest = toolchain.sha256(folder / "pcre2_10.46.orig.tar.gz")
    _, _, url = toolchain.store_pool("sources", "pcre2_10.46.orig.tar.gz", path, "1", digest)
    assert url == f"https://snapshot.debian.org/archive/debian-security/1/{path}"


@pytest.mark.parametrize("failure", [URLError("not here"), toolchain.MismatchError("cut short")])
def test_a_pool_file_is_taken_from_the_first_place_that_has_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: Exception
) -> None:
    tried: list[str] = []

    def store(_folder: Path, _name: str, url: str, expected: str | None) -> tuple[str, int]:
        tried.append(url)
        if urlsplit(url).hostname == "deb.debian.org":
            return expected or "", 7
        raise failure

    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path)
    monkeypatch.setattr(toolchain, "store", store)
    digest, size, url = toolchain.store_pool("debs", "a.deb", "pool/a.deb", "1", "abc")
    assert (digest, size) == ("abc", 7)
    assert url == tried[-1] == "https://deb.debian.org/debian/pool/a.deb"
    assert len(tried) == 2


# --- what is compiled into the shipped binaries (LIC-05) ------------------------------------------

GLIBC = (2, 41)
PY315 = (3, 15)


def _best(*names: str, arch: str = "x86_64", glibc: tuple[int, int] = GLIBC) -> str:
    ranked = [(rank, n) for n in names if (rank := toolchain.wheel_rank(n, arch, glibc, PY315))]
    return max(ranked)[1]


def test_the_wheel_is_the_one_uv_installs_in_the_image() -> None:
    """The interpreter's ABI before abi3 (the newest Python first), then the newest glibc."""
    abi3 = "cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl"
    newer = "cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_34_x86_64.whl"
    assert _best(abi3, newer) == newer
    own = "orjson-3.13.0-cp315-cp315-manylinux_2_17_x86_64.whl"
    assert _best(own, newer.replace("cryptography", "orjson")) == own
    old = "markupsafe-3.0.4-cp315-cp315-manylinux2014_x86_64.manylinux_2_17_x86_64.whl"
    new = "markupsafe-3.0.4-cp315-cp315-manylinux_2_28_x86_64.whl"
    assert _best(old, new) == new
    assert _best(old, new, glibc=(2, 27)) == old  # the base image's glibc is the limit


def test_wheels_for_another_platform_or_python_do_not_fit() -> None:
    for name in (
        "orjson-3.13.0-cp315-cp315-musllinux_1_2_x86_64.whl",
        "orjson-3.13.0-cp315-cp315-manylinux_2_17_aarch64.whl",
        "orjson-3.13.0-cp314-cp314-manylinux_2_17_x86_64.whl",
        "orjson-3.13.0-cp315-cp315t-manylinux_2_17_x86_64.whl",
        "orjson-3.13.0-cp315-cp315-manylinux_2_45_x86_64.whl",
        "orjson-3.13.0-cp315-cp315-win_amd64.whl",
    ):
        assert toolchain.wheel_rank(name, "x86_64", GLIBC, PY315) is None, name
    assert toolchain.wheel_rank("rich-15.0.0-py3-none-any.whl", "aarch64", GLIBC, PY315) == (
        (1, 0),
        (0, 0),
    )


def test_an_sbom_component_has_its_ecosystem_source_and_license() -> None:
    assert toolchain.sbom_source("pkg:cargo/libc@0.2.177", "rpds-py", "1") == (
        "cargo",
        "https://crates.io/crates/libc/0.2.177",
    )
    vcs = "pkg:cargo/pyo3-log@0.13.4?vcs_url=git%2Bhttps://github.com/gi0baro/pyo3-log.git%40398e"
    assert toolchain.sbom_source(vcs, "granian", "2.8.9") == (
        "cargo",
        "https://github.com/gi0baro/pyo3-log.git@398e",
    )
    own = "pkg:cargo/cryptography-cffi@0.50.2?download_url=file://cryptography-cffi"
    assert toolchain.sbom_source(own, "cryptography", "50.0.2") == (
        "cargo",
        "https://pypi.org/project/cryptography/50.0.2/ (source distribution)",
    )
    generic = "pkg:generic/openssl@4.0.3?download_url=https://github.com/openssl/openssl/x.tar.gz"
    assert toolchain.sbom_source(generic, "cryptography", "50.0.2") == (
        "native",
        "https://github.com/openssl/openssl/x.tar.gz",
    )
    assert toolchain.sbom_license({"licenses": [{"expression": "Apache-2.0  OR  MIT"}]}) == (
        "Apache-2.0 OR MIT"
    )
    both = {"licenses": [{"license": {"id": "MIT"}}, {"expression": "Apache-2.0 OR MIT"}]}
    assert toolchain.sbom_license(both) == "MIT AND (Apache-2.0 OR MIT)"
    assert toolchain.sbom_license({"licenses": None}) == ""


def test_build_only_components_of_an_sbom_are_not_shipped() -> None:
    document = {
        "components": [
            {"name": "cc", "scope": "excluded"},
            {"name": "libc", "scope": "required", "components": [{"name": "nested"}]},
        ]
    }
    assert [c["name"] for c in toolchain.sbom_components(document)] == ["libc", "nested"]


@pytest.fixture
def declarations(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "licenses.toml"
    path.write_text(
        '[[native_wheel]]\nname = "cffi"\nversion = "2.1.1"\nevidence = "checked"\n\n'
        '[[native_wheel.bundle]]\nname = "libffi"\nversion = "3.4.6"\nlicense = "MIT"\n'
        'source = "https://example.org/libffi"\ntext_url = "https://example.org/LICENSE"\n'
        'text_sha256 = "00"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(toolchain, "LICENSE_POLICY", path)
    return path


@pytest.mark.usefixtures("declarations")
def test_a_compiled_wheel_needs_an_sbom_or_its_entry_for_exactly_its_version() -> None:
    """LIC-05: what a wheel compiles in is never guessed."""
    entry = toolchain.checked_declaration("cffi", "2.1.1", "cffi.whl", has_sbom=False)
    assert entry is not None and entry["bundle"][0]["name"] == "libffi"
    assert toolchain.checked_declaration("orjson", "3.13.0", "orjson.whl", has_sbom=True) is None
    with pytest.raises(SystemExit, match="has a compiled part but no SBOM"):
        toolchain.checked_declaration("brotli", "1.2.1", "brotli.whl", has_sbom=False)
    with pytest.raises(SystemExit, match=r"is for 2\.1\.1 and uv\.lock has 2\.2\.0"):
        toolchain.checked_declaration("cffi", "2.2.0", "cffi.whl", has_sbom=False)


def test_an_sbom_component_without_a_license_must_be_a_declared_bundle() -> None:
    document = {
        "components": [
            {"name": "openssl", "version": "4.0.3", "purl": "pkg:generic/openssl@4.0.3"},
            {
                "name": "libc",
                "version": "0.2.177",
                "purl": "pkg:cargo/libc@0.2.177",
                "licenses": [{"expression": "MIT OR Apache-2.0"}],
            },
        ]
    }
    bundles = {("openssl", "4.0.3"): {"name": "openssl"}}
    entries = toolchain.wheel_sbom_entries("cryptography", "50.0.2", [document], bundles)
    assert [e["name"] for e in entries] == ["libc"]
    with pytest.raises(SystemExit, match=r"names openssl 4\.0\.3 without a license"):
        toolchain.wheel_sbom_entries("cryptography", "50.0.2", [document], {})


def test_a_declared_license_text_must_keep_its_checksum(monkeypatch: pytest.MonkeyPatch) -> None:
    text = b"Permission is hereby granted\n"
    monkeypatch.setattr(toolchain, "open_url", lambda _url: io.BytesIO(text))
    bundle = {
        "text_url": "https://example.org/LICENSE",
        "text_sha256": hashlib.sha256(text).hexdigest(),
    }
    texts: dict[str, str] = {}
    assert toolchain.declared_text(bundle, texts) == "Permission is hereby granted"
    with pytest.raises(SystemExit, match="changed; check it again"):
        toolchain.declared_text({**bundle, "text_sha256": "0" * 64}, {})


def test_equal_components_of_several_wheels_become_one() -> None:
    found: toolchain.Found = {}
    crate = {"name": "libc", "version": "0.2.177", "ecosystem": "cargo", "license": "MIT"}
    toolchain.add_component(crate, "orjson", "x86_64", found)
    toolchain.add_component(crate, "granian", "aarch64", found)
    entry = found[("cargo", "libc", "0.2.177")]
    assert (entry["part_of"], entry["architectures"]) == (
        {"orjson", "granian"},
        {"x86_64", "aarch64"},
    )
    with pytest.raises(SystemExit, match="two different licenses"):
        toolchain.add_component({**crate, "license": "GPL-3.0-only"}, "rpds-py", "x86_64", found)


def _download(version: str, licenses: list[str], license_file: str, **more: Any) -> dict[str, Any]:
    url = f"https://example.org/{license_file}.tar.gz"
    return {
        "version": version,
        "licenses": licenses,
        "license_file": license_file,
        "url": url,
        **more,
    }


_DOWNLOADS: dict[str, dict[str, Any]] = {
    "openssl-3.5": _download("3.5.9", ["Apache-2.0"], "LICENSE.openssl-3.txt"),
    "sqlite": _download("3540100", [], "LICENSE.sqlite.txt", license_public_domain=True),
    "bdb": _download("6.0.19", ["Sleepycat"], "LICENSE.bdb.txt"),
    "tk-windows-bin-904": _download("9.0.4", ["TCL"], "LICENSE.tcl.txt"),
    "cpython-3.15": _download("3.15.2", ["Python-2.0"], "LICENSE.cpython.txt"),
}


def _python_json() -> dict[str, Any]:
    def extension(*paths: str) -> list[dict[str, Any]]:
        return [{"license_paths": [f"licenses/{p}" for p in paths]}]

    return {
        "licenses": ["Python-2.0", "CNRI-Python"],
        "license_path": "licenses/LICENSE.cpython.txt",
        "build_info": {
            "extensions": {
                "_ssl": extension("LICENSE.openssl-3.txt"),
                "_hashlib": extension("LICENSE.openssl-3.txt"),
                "_sqlite3": extension("LICENSE.sqlite.txt"),
                "_dbm": extension("LICENSE.bdb.txt"),
                "_json": [{}],
            }
        },
    }


@pytest.fixture
def python_build(monkeypatch: pytest.MonkeyPatch, targets: Path) -> Path:
    texts = {
        f"licenses/LICENSE.{n}.txt": f"{n} text" for n in ("openssl-3", "sqlite", "bdb", "cpython")
    }
    by_file: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for key, download in _DOWNLOADS.items():
        if not ("windows" in key or key.startswith("cpython-")):
            by_file.setdefault(download["license_file"], []).append((key, download))
    monkeypatch.setattr(toolchain, "downloads_by_license", lambda _build: by_file)
    monkeypatch.setattr(
        toolchain, "python_archive", lambda arch, _python: (f"full-{arch}", _python_json(), texts)
    )
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64", "aarch64"))
    targets.write_text(
        '[python]\nversion = "3.15.2"\nbuild = "20261123"\nleave_out_modules = ["_dbm"]\n',
        encoding="utf-8",
    )
    return targets


@pytest.mark.usefixtures("python_build")
def test_the_libraries_in_cpython_come_from_its_full_archive() -> None:
    """LIC-05: license and text per library; a module left out of the image brings none."""
    found: toolchain.Found = {}
    registry = toolchain.Texts()
    table = toolchain.python_components(found, registry)
    assert table["cpython"] == ("Python-2.0 AND CNRI-Python", "cpython text")
    assert (table["x86_64"], table["version"]) == ("full-x86_64", "3.15.2+20261123")
    openssl = found[("native", "openssl", "3.5.9")]
    assert (openssl["modules"], openssl["license"]) == ({"_ssl", "_hashlib"}, "Apache-2.0")
    assert openssl["architectures"] == {"x86_64", "aarch64"}
    (key,) = openssl["texts"]
    assert registry.by_id[key] == {"text": "openssl-3 text", "files": {"LICENSE.openssl-3.txt"}}
    assert found[("native", "sqlite", "3540100")]["license"] == "LicenseRef-public-domain"
    assert ("native", "bdb", "6.0.19") not in found


def test_a_module_left_out_that_python_lacks_stops_the_update(python_build: Path) -> None:
    python_build.write_text(
        '[python]\nversion = "3.15.2"\nbuild = "20261123"\nleave_out_modules = ["_gdbm"]\n',
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="leaves out _gdbm, which full-x86_64 lacks"):
        toolchain.python_components({}, toolchain.Texts())


def test_the_full_archive_is_read_as_a_stream_and_checked_whole() -> None:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name, data in (
            ("python/PYTHON.json", b'{"version": "8"}'),
            ("python/licenses/LICENSE.zlib.txt", b"zlib text\n"),
            ("python/install/lib/libpython3.15.so", b"\0" * 4096),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    packed = zstd.compress(raw.getvalue())
    stream = toolchain.Hashing(io.BytesIO(packed + b"tail"))
    with zstd.ZstdFile(stream) as unpacked, tarfile.open(fileobj=unpacked, mode="r|") as tar:
        found, texts = toolchain.archive_members(tar)
    assert found == {"version": "8"}
    assert texts == {"licenses/LICENSE.zlib.txt": "zlib text"}
    assert stream.drain() == hashlib.sha256(packed + b"tail").hexdigest()


@pytest.mark.parametrize(
    "text",
    ["plain\ntext", "with ''' inside", "ends with a quote '", "form\x0cfeed", "tab\tand ü"],
)
def test_license_texts_keep_every_character_in_the_inventory(text: str) -> None:
    assert tomllib.loads(f"text = {toolchain.toml_text(text)}")["text"] == text


def test_the_glibc_of_the_wheels_is_the_base_image_s_own(
    monkeypatch: pytest.MonkeyPatch, targets: Path, tmp_path: Path
) -> None:
    (tmp_path / "status-amd64").write_text(
        "Package: base-files\nVersion: 13.8\n\nPackage: libc6\nVersion: 2.41-12\n", encoding="utf-8"
    )
    monkeypatch.setattr(toolchain, "BASE_STATUS", tmp_path)
    targets.write_text('[base_image]\nglibc = "2.41"\n', encoding="utf-8")
    assert toolchain.glibc_of("amd64") == (2, 41)
    targets.write_text('[base_image]\nglibc = "2.36"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match=r"glibc is 2\.36, the base image has 2\.41-12"):
        toolchain.glibc_of("amd64")


# --- the license texts of the Rust crates (LIC-05) ------------------------------------------------


def test_equal_license_texts_are_kept_once_by_their_checksum() -> None:
    registry = toolchain.Texts()
    first = registry.of({"LICENSE-MIT": "MIT text\r\n", "LICENSE-APACHE": "Apache text"})
    second = registry.of({"licenses/LICENSE.txt": "  MIT text\n"})
    mit = hashlib.sha256(b"MIT text").hexdigest()[: toolchain.TEXT_ID]
    assert list(second) == [mit] and first[mit] == "LICENSE-MIT"
    assert registry.by_id[mit] == {"text": "MIT text", "files": {"LICENSE-MIT", "LICENSE.txt"}}
    assert len(registry.by_id) == 2


def _tar(files: dict[str, bytes]) -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return raw.getvalue()


def test_the_license_files_of_a_folder_are_its_own_and_never_source_code() -> None:
    files = {
        "c-1/LICENSE-MIT": b"MIT",
        "c-1/COPYING": b"Unlicense",
        "c-1/NOTICE.md": b"Notice",
        "c-1/LICENSES/Apache-2.0.txt": b"Apache",
        "c-1/license.rs": b"fn main() {}",
        "c-1/src/LICENSE": b"of a test",
        "c-1/AUTHORS": b"Permission is hereby granted",
        "other/LICENSE": b"another crate",
    }
    assert sorted(toolchain.license_texts_in(files, "c-1")) == [
        "COPYING",
        "LICENSE-MIT",
        "LICENSES/Apache-2.0.txt",
        "NOTICE.md",
    ]
    authors = {"c-1/AUTHORS": b"MIT License: Permission is hereby granted", "c-1/README": b"x"}
    assert toolchain.license_texts_in(authors, "c-1/") == {
        "AUTHORS": "MIT License: Permission is hereby granted"
    }
    assert toolchain.license_texts_in({"c-1/AUTHORS": b"Jane Doe <jane@example.org>"}, "c-1") == {}
    assert toolchain.read_tar(_tar(files), lambda name: name.endswith("COPYING")) == {
        "c-1/COPYING": b"Unlicense"
    }


def test_the_index_path_of_a_crate_follows_crates_io() -> None:
    assert [toolchain.index_path(n) for n in ("a", "cc", "log", "Serde")] == [
        "1/a",
        "2/cc",
        "3/l/log",
        "se/rd/serde",
    ]


def _crate_server(monkeypatch: pytest.MonkeyPatch, answers: dict[str, bytes]) -> list[str]:
    asked: list[str] = []

    def answer(url: str) -> io.BytesIO:
        asked.append(url)
        return io.BytesIO(answers[url])

    monkeypatch.setattr(toolchain, "open_url", answer)
    return asked


def test_a_crate_comes_from_crates_io_checked_against_its_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LIC-05: the archive must be the one the index names, by its SHA-256."""
    crate = _tar({"log-0.4.0/LICENSE-MIT": b"MIT", "log-0.4.0/src/lib.rs": b""})
    index = json.dumps({"vers": "0.4.0", "cksum": hashlib.sha256(crate).hexdigest()}) + "\n"
    _crate_server(
        monkeypatch,
        {
            "https://index.crates.io/3/l/log": index.encode(),
            "https://static.crates.io/crates/log/log-0.4.0.crate": crate,
        },
    )
    checksums = toolchain.crate_checksums("log")
    assert toolchain.published_crate_texts("log", "0.4.0", checksums) == {"LICENSE-MIT": "MIT"}
    with pytest.raises(SystemExit, match=r"does not match the checksum of the crates\.io index"):
        toolchain.published_crate_texts("log", "0.4.0", {"0.4.0": "0" * 64})
    with pytest.raises(SystemExit, match=r"the index of crates\.io has no log 0\.5\.0"):
        toolchain.published_crate_texts("log", "0.5.0", checksums)


def test_a_crate_without_license_files_takes_those_of_its_repository_at_its_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commit = "a" * 40
    crate = _tar(
        {
            "rt-1.0.0/Cargo.toml": b'[package]\nname = "rt"\nrepository = "https://github.com/o/w"\n',
            "rt-1.0.0/.cargo_vcs_info.json": json.dumps(
                {"git": {"sha1": commit}, "path_in_vcs": "crates/rt"}
            ).encode(),
        }
    )
    repository = _tar(
        {
            f"w-{commit}/LICENSE-MIT": b"MIT of the repository",
            f"w-{commit}/crates/rt/Cargo.toml": b'[package]\nname = "rt"\n',
            f"w-{commit}/crates/rt/src/lib.rs": b"",
        }
    )
    asked = _crate_server(
        monkeypatch,
        {
            "https://static.crates.io/crates/rt/rt-1.0.0.crate": crate,
            f"https://codeload.github.com/o/w/tar.gz/{commit}": repository,
        },
    )
    checksums = {"1.0.0": hashlib.sha256(crate).hexdigest()}
    assert toolchain.published_crate_texts("rt", "1.0.0", checksums) == {
        "LICENSE-MIT": "MIT of the repository"
    }
    assert asked[-1].endswith(commit)


def test_a_git_crate_is_read_at_its_commit_in_the_folder_that_names_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commit = "b" * 40
    repository = _tar(
        {
            f"l-{commit}/Cargo.toml": b"[workspace]\n",
            f"l-{commit}/LICENSE": b"of the workspace",
            f"l-{commit}/log/Cargo.toml": b'[package]\nname = "pyo3-log"\n',
            f"l-{commit}/log/LICENSE-APACHE": b"Apache of the crate",
            f"l-{commit}/broken/Cargo.toml": b"[package\n",
        }
    )
    _crate_server(monkeypatch, {f"https://codeload.github.com/g/l/tar.gz/{commit}": repository})
    url = "https://github.com/g/l.git"
    assert toolchain.repository_texts(url, commit, "pyo3-log", None) == {
        "LICENSE-APACHE": "Apache of the crate"
    }
    with pytest.raises(SystemExit, match="has no single crate other"):
        toolchain.repository_texts(url, commit, "other", None)
    with pytest.raises(SystemExit, match="names no full commit"):
        toolchain.repository_texts(url, "b" * 12, "pyo3-log", None)
    with pytest.raises(SystemExit, match="only GitHub repositories"):
        toolchain.repository_texts("https://gitlab.com/g/l", commit, "pyo3-log", None)


def test_every_crate_gets_the_texts_of_where_it_comes_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LIC-05: crates.io, a Git commit or the wheel's own source distribution; never nothing."""
    monkeypatch.setattr(toolchain, "crate_checksums", lambda _name: {"0.2.1": "sum"})
    monkeypatch.setattr(
        toolchain, "published_crate_texts", lambda name, *_: {"LICENSE": f"{name} text"}
    )
    monkeypatch.setattr(
        toolchain, "repository_texts", lambda _url, commit, *_: {"LICENSE": f"at {commit}"}
    )

    def crate(name: str, source: str) -> dict[str, Any]:
        return {"name": name, "version": "0.2.1", "source": source, "part_of": {"cryptography"}}

    found: toolchain.Found = {
        ("cargo", "libc", "0.2.1"): crate("libc", "https://crates.io/crates/libc/0.2.1"),
        ("cargo", "own", "0.2.1"): crate(
            "own", "https://pypi.org/project/cryptography/50.0.2/ (source distribution)"
        ),
        ("cargo", "log", "0.2.1"): crate("log", "https://github.com/g/l.git@" + "c" * 40),
        ("native", "openssl", "4"): {"name": "openssl", "texts": {"x": "LICENSE"}},
    }
    wheels = {"cryptography": {"licenses": {"licenses/LICENSE.BSD": "BSD text"}}}
    registry = toolchain.Texts()
    toolchain.crate_texts(found, wheels, registry)
    texts = {
        key[1]: registry.by_id[next(iter(entry["texts"]))]["text"]
        for key, entry in found.items()
        if key[0] == "cargo"
    }
    assert texts == {"libc": "libc text", "own": "BSD text", "log": "at " + "c" * 40}
    assert found[("native", "openssl", "4")]["texts"] == {"x": "LICENSE"}  # not a crate
    found[("cargo", "odd", "1")] = crate("odd", "https://example.org/odd.tar.gz")
    with pytest.raises(SystemExit, match="no way to read the license texts of odd"):
        toolchain.crate_texts(found, wheels, registry)


def test_the_inventory_keeps_each_text_once_and_every_component_needs_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64",))
    registry = toolchain.Texts()
    mit = registry.of({"LICENSE-MIT": "MIT text"})
    found: toolchain.Found = {
        key: {
            "name": key[1],
            "version": "1",
            "ecosystem": "cargo",
            "license": "MIT",
            "source": f"https://crates.io/crates/{key[1]}/1",
            "part_of": {"orjson"},
            "architectures": {"x86_64"},
            "texts": dict(mit),
        }
        for key in (("cargo", "a", "1"), ("cargo", "b", "1"))
    }
    python = {"version": "3.15.2+1", "cpython": ("PSF-2.0", "PSF text"), "x86_64": "full.tar.zst"}
    wheels = {"orjson": {"version": "3", "sboms": [], "x86_64": "orjson.whl"}}
    text = "\n".join(toolchain.inventory_lines(python, wheels, found, registry))
    inventory = tomllib.loads(text)
    (key,) = mit
    assert [c["texts"] for c in inventory["component"]] == [[key], [key]]
    assert inventory["text"] == {key: {"files": ["LICENSE-MIT"], "text": "MIT text"}}
    found[("cargo", "a", "1")]["texts"] = {}
    with pytest.raises(SystemExit, match="a 1 ships no license text"):
        toolchain.inventory_lines(python, wheels, found, registry)


def test_a_wheel_brings_its_own_license_files(tmp_path: Path) -> None:
    wheel = tmp_path / "own" / "own-1-cp315-cp315-linux_x86_64.whl"
    wheel.parent.mkdir()
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("own/_rust.abi3.so", b"\0")
        archive.writestr("own-1.dist-info/licenses/LICENSE.BSD", "BSD text")
        archive.writestr("own-1.dist-info/licenses/vendor/LICENSE", "vendored text")
        archive.writestr("own-1.dist-info/METADATA", "Name: own")
    package = {"source": {"path": "own/own-1.tar.gz"}}
    entry = {"filename": wheel.name, "hash": f"sha256:{toolchain.sha256(wheel)}"}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(toolchain, "ROOT", tmp_path)
        compiled, sboms, documents, licenses = toolchain.read_wheel(package, entry)
    assert (compiled, sboms, documents) == (True, [], [])
    assert licenses == {
        "licenses/LICENSE.BSD": "BSD text",
        "licenses/vendor/LICENSE": "vendored text",
    }


def _bundled(tmp_path: Path, targets: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """Seven files in toolchain/: four the build takes, two sources and an SBOM."""
    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path / "toolchain")
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64", "aarch64"))
    files = {
        ("browser-x86.zip", "browser", "x86_64", "release"): b"x86 browser",
        ("browser-arm64.zip", "browser", "aarch64", "release"): b"arm64 browser",
        ("model.bin", "model", "any", "release"): b"model",
        ("tool.tar.gz", "tool", "x86_64", "source"): b"from its vendor",
        ("git_2.dsc", "source", "any", "sources"): b"source package",
        ("ffmpeg-7.1.tar.xz", "source", "any", "sources"): b"a program's source",
        ("sbom-x86.json", "sbom", "x86_64", "sources"): b'{"spdx": 1}' * 100,
    }
    blocks = ""
    for (name, kind, arch, origin), content in files.items():
        file = tmp_path / "toolchain" / toolchain.FOLDERS[kind] / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
        blocks += _block(
            name=name, kind=kind, arch=arch, sha256=hashlib.sha256(content).hexdigest(),
            size=len(content), source=f"https://example.org/{name}", **{"from": origin},
        )  # fmt: skip
    targets.write_text(HEAD + blocks, encoding="utf-8")
    return {name: content for (name, *_rest), content in files.items()}


def test_a_release_bundles_every_file_by_architecture_unchanged(
    monkeypatch: pytest.MonkeyPatch, targets: Path, tmp_path: Path
) -> None:
    """REL-01, REL-04: an archive per architecture, the sources, the SBOMs, the list and sums."""
    contents = _bundled(tmp_path, targets, monkeypatch)
    out = tmp_path / "release"
    written = toolchain.bundle("aquarium", "1.0.0", out)
    assert [path.name for path in written] == [
        "aquarium-v1.0.0-toolchain-x86-64.tar",
        "aquarium-v1.0.0-toolchain-arm64.tar",
        "aquarium-v1.0.0-sources.tar",
        "aquarium-v1.0.0-sbom.tar.zst",
        "aquarium-v1.0.0-toolchain.json",
        "SHA256SUMS",
    ]

    def members(name: str) -> dict[str, bytes]:
        with tarfile.open(out / name) as archive:
            found = {m.name: archive.extractfile(m) for m in archive.getmembers()}
            return {name: file.read() for name, file in found.items() if file is not None}

    assert members("aquarium-v1.0.0-toolchain-x86-64.tar") == {
        "browsers/browser-x86.zip": contents["browser-x86.zip"],
        "models/model.bin": contents["model.bin"],
    }
    assert set(members("aquarium-v1.0.0-toolchain-arm64.tar")) == {
        "browsers/browser-arm64.zip",
        "models/model.bin",
    }
    assert members("aquarium-v1.0.0-sources.tar") == {
        "sources/ffmpeg-7.1.tar.xz": contents["ffmpeg-7.1.tar.xz"],
        "sources/git_2.dsc": contents["git_2.dsc"],
    }
    assert members("aquarium-v1.0.0-sbom.tar.zst") == {
        "sources/sbom-x86.json": contents["sbom-x86.json"]
    }
    listing = json.loads((out / "aquarium-v1.0.0-toolchain.json").read_text(encoding="utf-8"))
    assert {row["file"]: row["archives"] for row in listing} == {
        "browser-x86.zip": ["aquarium-v1.0.0-toolchain-x86-64.tar"],
        "browser-arm64.zip": ["aquarium-v1.0.0-toolchain-arm64.tar"],
        # A file of every architecture lies in both archives.
        "model.bin": [
            "aquarium-v1.0.0-toolchain-x86-64.tar",
            "aquarium-v1.0.0-toolchain-arm64.tar",
        ],
        "git_2.dsc": ["aquarium-v1.0.0-sources.tar"],
        "ffmpeg-7.1.tar.xz": ["aquarium-v1.0.0-sources.tar"],
        "sbom-x86.json": ["aquarium-v1.0.0-sbom.tar.zst"],
    }
    assert "tool.tar.gz" not in {row["file"] for row in listing}  # from its source, not attached
    sums = dict(line.split("  ")[::-1] for line in (out / "SHA256SUMS").read_text().splitlines())
    assert all(sums[p.name] == hashlib.sha256(p.read_bytes()).hexdigest() for p in written[:-1])
    first = (out / "aquarium-v1.0.0-toolchain-x86-64.tar").read_bytes()
    toolchain.bundle("aquarium", "1.0.0", out)
    assert (out / "aquarium-v1.0.0-toolchain-x86-64.tar").read_bytes() == first


def test_a_release_is_not_bundled_from_a_damaged_or_missing_file(
    monkeypatch: pytest.MonkeyPatch, targets: Path, tmp_path: Path
) -> None:
    _bundled(tmp_path, targets, monkeypatch)
    (tmp_path / "toolchain/models/model.bin").write_bytes(b"changed")
    (tmp_path / "toolchain/sources/git_2.dsc").unlink()
    with pytest.raises(SystemExit, match=r"git_2\.dsc, model\.bin"):
        toolchain.bundle("aquarium", "1.0.0", tmp_path / "release")


# scripts/update_toolchain, the shell part: fetch from a mirror of the releases (TOOLCHAIN_MIRROR).


def test_fetch_loads_every_file_it_can_and_counts_the_ones_it_cannot(tmp_path: Path) -> None:
    """REL-01: a failed load does not end the run; it is named, counted and leaves no part."""
    project = tmp_path / "project"
    (project / "scripts").mkdir(parents=True)
    shutil.copy(toolchain.ROOT / "scripts" / "update_toolchain", project / "scripts")
    (project / "scripts" / "mirror_images").write_text(
        '#!/bin/sh\necho "mirror_images $*" >&2\n', encoding="utf-8"
    )
    (project / "scripts" / "mirror_images").chmod(0o755)
    # curl, as far as fetch uses it: -o <file> and a file:// address of the mirror. Like curl, it
    # leaves the part it wrote when the load fails (22: the server answered with an error).
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "curl").write_text(
        "#!/bin/sh\nout=''; url=''\nwhile [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;;\n"
        '-*) shift ;; *) url=$1; shift ;; esac; done\nprintf part >"$out"\n'
        '[ -f "${url#file://}" ] || exit 22\ncp "${url#file://}" "$out"\n',
        encoding="utf-8",
    )
    (tools / "curl").chmod(0o755)
    mirror = tmp_path / "mirror" / "owner" / "repo" / "releases" / "download" / "toolchain-1"
    mirror.mkdir(parents=True)
    blocks = ""
    for name, content in (("missing.zip", b"never uploaded"), ("there.zip", b"in the release")):
        if name == "there.zip":
            (mirror / name).write_bytes(content)
        blocks += _block(
            name=name, kind="browser", arch="any", sha256=hashlib.sha256(content).hexdigest(),
            size=len(content), source=f"https://example.org/{name}", release="toolchain-1",
            **{"from": "release"},
        )  # fmt: skip
    (project / "config" / "build").mkdir(parents=True)
    (project / "config" / "build" / "targets.toml").write_text(HEAD + blocks, encoding="utf-8")

    done = subprocess.run(  # noqa: S603 - the copied script, a list without shell
        [shutil.which("bash") or "bash", "scripts/update_toolchain", "fetch", "--arch", "x86_64"],
        cwd=project,
        env={"PATH": f"{tools}:/usr/bin:/bin", "TOOLCHAIN_MIRROR": (tmp_path / "mirror").as_uri()},
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 1
    assert "missing.zip failed to load" in done.stderr
    assert "1 loaded, 0 already there, 1 failed" in done.stderr
    assert "mirror_images" not in done.stderr  # only after every file loaded
    browsers = project / "toolchain" / "browsers"
    assert sorted(path.name for path in browsers.iterdir()) == ["there.zip"]


def test_a_recorded_sbom_stays_without_a_release_and_without_its_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The name holds the base image's digest: syft runs again only for a new digest (REL-04)."""
    digests = {"x86_64": "sha256:" + "a" * 64, "aarch64": "sha256:" + "b" * 64}
    names = {arch: f"debian-13-slim-{d[7:19]}-{arch}.spdx.json" for arch, d in digests.items()}
    path = tmp_path / "targets.toml"
    path.write_text(
        '[base_image]\nname = "debian"\nrelease = "13-slim"\nindex_digest = "sha256:'
        + "c" * 64
        + '"\n[base_image.digest]\n'
        + "".join(f'{arch} = "{d}"\n' for arch, d in digests.items())
        + "\n"
        + "".join(
            _block(name=name, kind="sbom", tool="syft", arch=arch, sha256="d" * 64, size=1)
            for arch, name in names.items()
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(toolchain, "TARGETS", path)
    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path / "toolchain")
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ["x86_64", "aarch64"])

    def no_syft(*_: object, **__: object) -> None:
        raise AssertionError("syft must not run for a recorded SBOM")

    monkeypatch.setattr(subprocess, "run", no_syft)
    assert [e["name"] for e in toolchain.sbom_entries()] == list(names.values())


def test_add_refuses_a_source_while_the_architectures_ship_different_versions(
    monkeypatch: pytest.MonkeyPatch, targets: Path, tmp_path: Path
) -> None:
    """LIC-04: one source for one version; it would leave one architecture without its source."""
    targets.write_text(
        HEAD
        + _block(**_tool("ffmpeg-x", "ffmpeg", license="GPL-3.0-only", version="7.1"))
        + _block(
            **_tool("ffmpeg-a", "ffmpeg", license="GPL-3.0-only", version="7.0", arch="aarch64")
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path / "toolchain")
    monkeypatch.setattr(toolchain, "open_url", lambda _: io.BytesIO(CONTENT))
    before = targets.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match=r"ships the versions 7\.0, 7\.1"):
        _add(
            monkeypatch,
            ["add", "--kind", "source", "--tool", "ffmpeg", "--arch", "any", "--version", "7.1",
             "https://example.org/ffmpeg-7.1.tar.xz"],
        )  # fmt: skip
    assert targets.read_text(encoding="utf-8") == before
