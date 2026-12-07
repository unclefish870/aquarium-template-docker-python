"""The building blocks of config/build/blocks.toml for the tests (BLK-03, QUA-13).

Delegates pruning logic to scripts/prune.py so tests and scripts/prune stay identical (PRI-13).
"""

import shutil
import subprocess
from pathlib import Path

import prune

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = prune.load_manifest(ROOT)
MARKER = prune.MARKER
# Whether this is the template itself: the setup step removes tests/template/ (SET-04).
TEMPLATE = (ROOT / "tests" / "template").is_dir()


def owners() -> dict[str, list[str]]:
    """The file globs per owner from config/build/blocks.toml."""
    return prune.manifest_owners(BLOCKS)


def owner(name: str) -> str | None:
    """The owner of `name` in config/build/blocks.toml, or `None` for an unlisted path."""
    return prune.file_owner(BLOCKS, name)


def core_owned(name: str) -> bool:
    """Whether `name` belongs to Aquarium Core: core, a building block or a UI language."""
    return prune.is_core_owned(BLOCKS, name)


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
        if name and (ROOT / name).is_file() and not name.startswith("playground/")
    )


def text(name: str) -> str | None:
    """The content of a text file, `None` for binary files."""
    return prune.read_text(ROOT / name)


def without_blocks(content: str, blocks: set[str]) -> str:
    """The text as scripts/prune leaves it: the blocks' marked lines and regions removed."""
    return prune.without_markers(content, {("block", name) for name in blocks})


def with_dependents(pruned_blocks: set[str]) -> set[str]:
    """The blocks that go with these: every block that requires one of them (BLK-03)."""
    return prune.with_dependents(BLOCKS, pruned_blocks)


def leaving(
    blocks: set[str],
    key: str,
    *,
    languages: set[str] = frozenset(),  # type: ignore[assignment]
    pointers: set[str] = frozenset(),  # type: ignore[assignment]
    template_only: bool = False,
) -> set[str]:
    """The packages or tools of `key` (`requirements`, `npm`, `toolchain`) that leave."""
    selection = prune.Selection(
        blocks=frozenset(blocks),
        languages=frozenset(languages),
        pointers=frozenset(pointers),
        template_only=template_only,
    )
    return prune.leaving(BLOCKS, selection, key)


def pruned(
    tmp_path: Path,
    blocks: set[str],
    *,
    languages: set[str] = frozenset(),  # type: ignore[assignment]
    pointers: set[str] = frozenset(),  # type: ignore[assignment]
    template_only: bool = False,
) -> Path:
    """A copy of the repository as scripts/prune leaves it without the chosen parts."""
    for name in files():
        source = ROOT / name
        target = tmp_path / name
        try:
            data = source.read_bytes()
        except FileNotFoundError:  # a test in parallel removed its file meanwhile
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        shutil.copymode(source, target)  # scripts stay executable
    selection = prune.Selection(
        blocks=frozenset(blocks),
        languages=frozenset(languages),
        pointers=frozenset(pointers),
        template_only=template_only,
    )
    prune.prune_repository(tmp_path, selection, dry_run=False, relock=False, regenerate_docs=False)
    return tmp_path
