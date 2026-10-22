"""scripts/toolchain.py keeps what the project chose when it updates the toolchain (REL-03)."""

import hashlib
import io
import sys
import tomllib
from pathlib import Path
from typing import Any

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
