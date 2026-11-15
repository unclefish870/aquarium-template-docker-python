"""The building blocks of config/build/blocks.toml for the tests (BLK-03, QUA-13).

Every file Git would commit, and a copy of the repository as scripts/prune leaves it without some
blocks: their files gone, their marked lines and regions cut out of the others.
"""

import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
BLOCKS = tomllib.loads((ROOT / "config" / "build" / "blocks.toml").read_text(encoding="utf-8"))
MARKER = re.compile(r"aquarium:(begin|end) block ([\w-]+)|aquarium:block ([\w-]+)")


def files() -> list[str]:
    """Every file Git would commit, uncommitted ones included."""
    listing = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    names = listing.stdout.decode().split("\0")
    return sorted(
        name
        for name in names
        if name and (ROOT / name).exists() and not name.startswith("playground/")
    )


def text(name: str) -> str | None:
    """The content of a text file, `None` for binary files."""
    try:
        return (ROOT / name).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def without_blocks(content: str, blocks: set[str]) -> str:
    """The text as scripts/prune leaves it: the blocks' marked lines and regions removed."""
    kept, inside = [], None
    for line in content.splitlines(keepends=True):
        found = {kind or "line": region or single for kind, region, single in MARKER.findall(line)}
        if inside is None and found.get("begin") in blocks:
            inside = found["begin"]
        elif inside is not None:
            if found.get("end") == inside:
                inside = None
        elif found.get("line") not in blocks or "line" not in found:
            kept.append(line)
    return "".join(kept)


def with_dependents(pruned: set[str]) -> set[str]:
    """The blocks that go with these: every block that requires one of them (BLK-03)."""
    pruned = set(pruned)
    while True:
        more = {
            name
            for name, block in BLOCKS["block"].items()
            if name not in pruned
            and any(
                all(alternative.strip() in pruned for alternative in requirement.split("|"))
                for requirement in block.get("requires", [])
            )
        }
        if not more:
            return pruned
        pruned |= more


def pruned(tmp_path: Path, blocks: set[str]) -> Path:
    """A copy of the repository without the blocks' files and marked lines."""
    globs = [glob for name in blocks for glob in BLOCKS["block"][name].get("files", [])]
    for name in files():
        if any(PurePosixPath(name).full_match(glob) for glob in globs):
            continue
        target = tmp_path / name
        try:
            content = text(name)
            data = (ROOT / name).read_bytes() if content is None else None
        except FileNotFoundError:  # a test in parallel removed its file meanwhile
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if data is not None:
            target.write_bytes(data)
        else:
            target.write_text(without_blocks(content or "", blocks), encoding="utf-8")
        shutil.copymode(ROOT / name, target)  # scripts stay executable
    manifest = tmp_path / "config" / "build" / "blocks.toml"
    manifest.write_text(without_sections(manifest.read_text(encoding="utf-8"), blocks), "utf-8")
    _remove_packages(tmp_path, blocks)
    return tmp_path


def leaving(blocks: set[str], key: str) -> set[str]:
    """The packages of `key` (`requirements`, `npm`) that go with these blocks: no other owner keeps
    them (BLK-03)."""
    keys = ("requirements", "requirements_dev") if key == "requirements" else (key,)
    owners = [BLOCKS["core"], *(b for name, b in BLOCKS["block"].items() if name not in blocks)]
    kept = {package for owner in owners for k in keys for package in owner.get(k, [])}
    return {p for name in blocks for k in keys for p in BLOCKS["block"][name].get(k, [])} - kept


def _remove_packages(root: Path, blocks: set[str]) -> None:
    """The blocks' packages out of pyproject.toml and package.json, and their keys of
    package.json, as scripts/prune takes them out; the lock files stay (it locks anew)."""
    python = leaving(blocks, "requirements")
    project = root / "pyproject.toml"
    pin = re.compile(r'\s*"([\w.-]+)==[^"]*",?\s*')
    project.write_text(
        "".join(
            line
            for line in project.read_text(encoding="utf-8").splitlines(keepends=True)
            if not ((found := pin.fullmatch(line)) and found[1].lower() in python)
        ),
        "utf-8",
    )
    path = root / "frontend" / "package.json"
    if not path.exists():
        return
    npm = leaving(blocks, "npm")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for group in ("dependencies", "devDependencies"):
        manifest[group] = {k: v for k, v in manifest[group].items() if k not in npm}
    for name in blocks:
        for key in BLOCKS["block"][name].get("package_keys", []):
            del manifest[key]  # a key the block names but package.json lacks is an error
    path.write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")


def without_sections(manifest: str, blocks: set[str]) -> str:
    """blocks.toml without the blocks' own sections, as scripts/prune leaves it."""
    kept, inside = [], False
    for line in manifest.splitlines(keepends=True):
        if line.startswith("["):
            inside = line.strip() in {f"[block.{name}]" for name in blocks}
        if not inside:
            kept.append(line)
    return "".join(kept)
