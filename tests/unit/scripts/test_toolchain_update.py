"""scripts/toolchain.py keeps what the project chose when it updates the toolchain (REL-03)."""

import base64
import hashlib
import io
import sys
import tomllib
from pathlib import Path
from typing import Any
from urllib.error import URLError

import pytest
from packaging.tags import Tag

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
    wheel = {
        "name": "torch-2.0.0-cp314-cp314-manylinux_2_28_x86_64.whl",
        "kind": "wheel",
        "arch": "x86_64",
        "sha256": "1" * 64,
        "from": "source",
        "source": "https://files.example/torch-2.0.0.whl",
    }
    recorded = toolchain.Recorded([wheel])
    newer = {**wheel, "name": wheel["name"].replace("2.0.0", "2.1.0"), "sha256": "2" * 64}
    assert recorded.entry(newer)["from"] == "source"
    other = {**newer, "name": "numpy-2.0.0-cp314-cp314-manylinux_2_28_x86_64.whl"}
    assert recorded.entry(other)["from"] == "release"


def test_an_unchanged_file_keeps_its_release_and_a_changed_one_has_none() -> None:
    entry = _tool("gitleaks_1.tar.gz", "gitleaks", release="toolchain-2026-01-01")
    recorded = toolchain.Recorded([entry])
    fields = {k: v for k, v in entry.items() if k not in ("from", "release")}
    assert recorded.entry(fields)["release"] == "toolchain-2026-01-01"
    assert "release" not in recorded.entry({**fields, "sha256": "f" * 64})


def test_a_pool_file_is_checked_under_the_place_it_was_recorded_from() -> None:
    urls = toolchain.pool_urls("20260101T000000Z", "pool/main/o/openssl/libssl3.deb")
    entry = {"name": "libssl3.deb", "kind": "deb", "sha256": "1" * 64, "from": "release"}
    entry["source"] = urls[1]
    recorded = toolchain.Recorded([entry])
    assert recorded.expected_at(urls, None) == "1" * 64
    with pytest.raises(SystemExit, match="changed since it was recorded"):
        recorded.expected_at(urls, "2" * 64)
    assert toolchain.Recorded([]).expected_at(urls, "3" * 64) == "3" * 64


REGISTRY = "https://registry.npmjs.org/"


def test_npm_packages_are_loaded_only_for_linux_with_glibc_and_the_chosen_architectures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64", "aarch64"))
    assert toolchain.npm_arches({}) == ["any"]
    assert toolchain.npm_arches({"os": ["darwin"]}) == []
    assert toolchain.npm_arches({"os": ["linux"], "cpu": ["x64"], "libc": ["musl"]}) == []
    assert toolchain.npm_arches({"os": ["linux"], "cpu": ["arm64"], "libc": ["glibc"]}) == [
        "aarch64"
    ]
    assert toolchain.npm_arches({"os": ["!win32"], "cpu": ["x64", "arm64"]}) == ["any"]
    assert toolchain.npm_arches({"cpu": ["!ia32"]}) == ["any"]
    assert toolchain.npm_arches({"cpu": ["!x64"]}) == ["aarch64"]
    lock = {"packages": {"": {}, "node_modules/a": _locked("a", cpu=["x64", "arm64"])}}
    assert toolchain.locked_packages(lock) == {_url("a"): ("any", "sha512-a")}
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64", "aarch64", "riscv64"))
    monkeypatch.setitem(toolchain.NPM_ARCHITECTURES, "riscv64", "riscv64")
    with pytest.raises(SystemExit, match="some architectures"):
        toolchain.locked_packages(lock)
    monkeypatch.setattr(toolchain, "ARCHITECTURES", ("x86_64",))
    assert toolchain.npm_arches({"cpu": ["arm64"]}) == []


def _url(name: str) -> str:
    return f"https://registry.npmjs.org/{name}/-/{name}-1.0.0.tgz"


def _locked(name: str, **fields: Any) -> dict[str, Any]:
    return {"resolved": _url(name), "integrity": f"sha512-{name}", **fields}


def test_a_package_bundled_in_another_one_needs_no_tarball_of_its_own() -> None:
    lock = {
        "packages": {
            "node_modules/a": _locked("a"),
            "node_modules/a/node_modules/b": {"version": "1.0.0", "inBundle": True},
        }
    }
    assert toolchain.locked_packages(lock) == {_url("a"): ("any", "sha512-a")}


def test_an_npm_file_keeps_its_scope_in_the_name() -> None:
    assert (
        toolchain.npm_name(REGISTRY + "@vue/shared/-/shared-3.5.44.tgz") == "vue-shared-3.5.44.tgz"
    )
    assert toolchain.npm_name(REGISTRY + "vue/-/vue-3.5.44.tgz") == "vue-3.5.44.tgz"


def test_the_lock_file_names_each_tarball_the_build_installs_once() -> None:
    vue = {"resolved": REGISTRY + "vue/-/vue-3.5.44.tgz", "integrity": "sha512-v"}
    mac = {"resolved": REGISTRY + "fsevents/-/fsevents-2.tgz", "integrity": "sha512-f"}
    lock = {
        "packages": {
            "": {"name": "frontend"},
            "node_modules/vue": vue,
            "node_modules/other/node_modules/vue": vue,
            "node_modules/fsevents": {**mac, "os": ["darwin"]},
            "node_modules/local": {"link": True},
        }
    }
    assert toolchain.locked_packages(lock) == {vue["resolved"]: ("any", "sha512-v")}


def test_a_package_from_outside_the_registry_or_without_integrity_stops_the_update() -> None:
    elsewhere = {"resolved": "https://example.org/x-1.tgz", "integrity": "sha512-x"}
    with pytest.raises(SystemExit, match="npm registry"):
        toolchain.locked_packages({"packages": {"node_modules/x": elsewhere}})
    unchecked = {"resolved": REGISTRY + "x/-/x-1.tgz"}
    with pytest.raises(SystemExit, match="npm registry"):
        toolchain.locked_packages({"packages": {"node_modules/x": unchecked}})


def test_two_packages_with_the_same_file_name_stop_the_update() -> None:
    scoped = {"resolved": REGISTRY + "@vue/shared/-/shared-1.tgz", "integrity": "sha512-a"}
    plain = {"resolved": REGISTRY + "vue-shared/-/vue-shared-1.tgz", "integrity": "sha512-b"}
    lock = {"packages": {"node_modules/@vue/shared": scoped, "node_modules/vue-shared": plain}}
    with pytest.raises(SystemExit, match=r"vue-shared-1\.tgz"):
        toolchain.locked_packages(lock)


def test_an_npm_tarball_must_match_the_integrity_of_the_lock_file(tmp_path: Path) -> None:
    path = tmp_path / "x-1.tgz"
    path.write_bytes(b"package")
    digest = base64.b64encode(hashlib.sha512(b"package").digest()).decode()
    toolchain.check_integrity(path, f"sha512-{digest}")
    with pytest.raises(SystemExit, match="no sha512"):
        toolchain.check_integrity(path, "sha1-AAAA")
    with pytest.raises(SystemExit, match="does not match"):
        toolchain.check_integrity(path, "sha512-AAAA")
    assert not path.exists()


def test_a_copyleft_npm_package_gets_its_source_archive_beside_the_debian_sources(
    monkeypatch: pytest.MonkeyPatch, targets: Path
) -> None:
    debian = _tool("acl_2.3.2.dsc", "debian", kind="source", arch="any", **{"from": "sources"})
    sources = '[npm_sources]\nlightningcss = "https://example.org/v{version}.tar.gz"\n\n'
    targets.write_text(HEAD + sources + _block(**debian), encoding="utf-8")
    loaded: list[tuple[str, str]] = []

    def store(folder: Path, name: str, url: str, expected: str | None) -> tuple[str, int]:
        del folder, expected
        loaded.append((name, url))
        return "a" * 64, 7

    monkeypatch.setattr(toolchain, "store", store)
    lock = {
        "packages": {
            "": {"name": "frontend"},
            "node_modules/lightningcss": {"version": "1.33.0"},
            "node_modules/vue": {"version": "3.5.44"},
        }
    }
    toolchain.update_npm_sources(toolchain.Recorded([]), lock)
    assert loaded == [("lightningcss-1.33.0-source.tar.gz", "https://example.org/v1.33.0.tar.gz")]
    entries = {e["name"]: e for e in tomllib.loads(targets.read_text(encoding="utf-8"))["file"]}
    assert set(entries) == {"acl_2.3.2.dsc", "lightningcss-1.33.0-source.tar.gz"}
    archive = entries["lightningcss-1.33.0-source.tar.gz"]
    assert (archive["kind"], archive["tool"], archive["from"]) == ("source", "npm", "sources")


def test_an_npm_package_taken_from_its_source_stays_there_in_a_new_version() -> None:
    old = {
        "name": "vue-3.5.44.tgz",
        "kind": "npm",
        "arch": "any",
        "sha256": "1" * 64,
        "from": "source",
        "source": REGISTRY + "vue/-/vue-3.5.44.tgz",
    }
    recorded = toolchain.Recorded([old])
    newer = {**old, "name": "vue-3.5.45.tgz", "source": REGISTRY + "vue/-/vue-3.5.45.tgz"}
    assert recorded.entry(newer)["from"] == "source"


def _wheel(filename: str) -> dict[str, Any]:
    return {"packagetype": "bdist_wheel", "filename": filename}


def test_the_wheel_is_chosen_as_pip_would_for_the_base_image() -> None:
    priority = toolchain.tag_priority("3.14.8", "x86_64", "2.43")
    files = [
        _wheel("pkg-1.0-cp314-cp314-manylinux_2_28_x86_64.whl"),
        _wheel("pkg-1.0-cp314-cp314-manylinux_2_34_x86_64.whl"),
        _wheel("pkg-1.0-cp314-cp314-musllinux_1_2_x86_64.whl"),
        _wheel("pkg-1.0-py3-none-any.whl"),
    ]
    best = toolchain.best_wheel(files, priority)
    assert best is not None
    assert best["filename"] == "pkg-1.0-cp314-cp314-manylinux_2_34_x86_64.whl"
    assert Tag("cp314", "cp314", "manylinux_2_45_x86_64") not in priority
    assert (
        toolchain.best_wheel([_wheel("pkg-1.0-cp314-cp314-manylinux_2_45_x86_64.whl")], priority)
        is None
    )


def test_new_hashes_keep_names_order_and_comments(tmp_path: Path) -> None:
    path = tmp_path / "requirements.txt"
    path.write_text(
        "# comment\nb==1.0 \\\n    --hash=sha256:old\na==2.0 \\\n    --hash=sha256:old\n",
        encoding="utf-8",
    )
    text = toolchain.with_hashes(path, {"a": ["x", "y"], "b": ["z"]})
    assert text == (
        "# comment\nb==1.0 \\\n    --hash=sha256:z\n"
        "a==2.0 \\\n    --hash=sha256:x \\\n    --hash=sha256:y\n"
    )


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


def test_a_failed_npm_update_puts_the_old_lock_file_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    lock = tmp_path / "package-lock.json"
    lock.write_text("old", encoding="utf-8")
    monkeypatch.setattr(toolchain, "FRONTEND", tmp_path)

    def failing(_recorded: object) -> object:
        lock.write_text("new", encoding="utf-8")
        sys.exit("toolchain: a tarball failed")

    monkeypatch.setattr(toolchain, "_npm_entries", failing)
    with pytest.raises(SystemExit):
        toolchain.update_npm(toolchain.Recorded([]))
    assert lock.read_text(encoding="utf-8") == "old"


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
