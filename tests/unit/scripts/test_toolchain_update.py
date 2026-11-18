"""scripts/toolchain.py keeps what the project chose when it updates the toolchain (REL-03)."""

import hashlib
import io
import json
import sys
import tomllib
import zipfile
from pathlib import Path
from typing import Any
from urllib.error import URLError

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
    """REL-04: the sources release covers each resolved package of every group, per architecture."""
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64",))
    groups = {"runtime": ["ca-certificates"], "git": ["git"]}
    sources = toolchain.deb_sources(_Apt(), groups)  # type: ignore[arg-type]
    assert sources == {("ca-certificates", "1"), ("openssl", "3"), ("git", "2"), ("curl", "8.0-1")}


def test_the_compiler_group_counts_on_the_runtime_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """REL-04: `native` is resolved as the fetch stage resolves it, on top of `runtime` alone."""
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64",))
    groups = {"runtime": ["ca-certificates"], "native": ["git"], "late": ["git"]}
    packages = toolchain.group_packages(_Apt(), "amd64", groups)  # type: ignore[arg-type]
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
    """A project with one own tool entry; downloads answer with CONTENT."""
    targets.write_text(HEAD + _block(**_tool("ffmpeg-7", "ffmpeg")), encoding="utf-8")
    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path / "toolchain")
    monkeypatch.setattr(toolchain, "open_url", lambda _: io.BytesIO(CONTENT))
    return ["add", "--tool", "ffmpeg", "--arch", "aarch64"]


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
        "from": "release",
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
        _add(monkeypatch, [*adding, "--kind", "model", "https://example.org/weights.bin"])
    _add(
        monkeypatch,
        [*adding, "--kind", "model", "--from", "source", "https://example.org/weights.bin"],
    )
    entry = tomllib.loads(targets.read_text(encoding="utf-8"))["file"][-1]
    assert (entry["kind"], entry["from"]) == ("model", "source")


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
        if "deb.debian.org" in url:
            return expected or "", 7
        raise failure

    monkeypatch.setattr(toolchain, "TOOLCHAIN", tmp_path)
    monkeypatch.setattr(toolchain, "store", store)
    digest, size, url = toolchain.store_pool("debs", "a.deb", "pool/a.deb", "1", "abc")
    assert (digest, size) == ("abc", 7)
    assert url == tried[-1] == "https://deb.debian.org/debian/pool/a.deb"
    assert len(tried) == 2
