"""The building blocks of config/build/blocks.toml for the tests (BLK-03, QUA-13).

Every file Git would commit, and a copy of the repository as scripts/prune leaves it without some
blocks: their files gone, their marked lines and regions cut out of the others.
"""

import re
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
    return tmp_path
