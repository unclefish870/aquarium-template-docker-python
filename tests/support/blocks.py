"""The building blocks of config/build/blocks.toml for the tests (BLK-03, QUA-13).

Delegates pruning logic to scripts/prune.py so tests and scripts/prune stay identical (PRI-13).
"""

import os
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


def sources(below: str = "", pattern: str = "*.py") -> list[Path]:
    """Every file of the program below `src/app/<below>` that matches `pattern`, sorted.

    In the template the files of its variants too, which lie below `variants/<name>/src/app/`
    (docs/development.md); in a project all lie in `src/`.
    """
    roots = [ROOT / "src" / "app", *sorted(ROOT.glob("variants/*/src/app"))]
    return sorted(path for root in roots for path in (root / below).rglob(pattern))


def in_app(path: Path) -> str:
    """The place of a file of the program within the package `app`, wherever it lies."""
    parts = path.relative_to(ROOT).parts
    return "/".join(parts[parts.index("app") + 1 :])


def placed(name: str) -> str:
    """The path of `name` as it is in a project: a variant's own file at its place."""
    return prune.placed(name)


def text(name: str) -> str | None:
    """The content of a text file, `None` for binary files."""
    return prune.read_text(ROOT / name)


def without_blocks(content: str, blocks: set[str]) -> str:
    """The text as scripts/prune leaves it: the blocks' marked lines and regions removed."""
    parts = prune.parts_of(BLOCKS, blocks)
    return prune.without_markers(
        content, {("block", name) for name in blocks} | {("part", name) for name in parts}
    )


def with_dependents(pruned_blocks: set[str]) -> set[str]:
    """The blocks that go with these: every block that requires one of them (BLK-03)."""
    return prune.with_dependents(BLOCKS, pruned_blocks)


def goes_with(kind: str, name: str) -> set[tuple[str, str]]:
    """The blocks and parts that go when the block or part `name` does, itself included."""
    if kind == "part":
        return {
            ("part", name),
            *(("block", one) for one in BLOCKS["part"][name].get("requires", [])),
        }
    blocks = with_dependents({name})
    return {("block", one) for one in blocks} | {
        ("part", p) for p in prune.parts_of(BLOCKS, blocks)
    }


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
    """A copy of the repository as scripts/prune leaves it without the chosen parts.

    In the template it becomes the first variant before, as the setup step settles it.
    """
    copied(tmp_path)
    prune.choose_variant(tmp_path, prune.project_variant(tmp_path))
    selection = prune.Selection(
        blocks=frozenset(blocks),
        languages=frozenset(languages),
        pointers=frozenset(pointers),
        template_only=template_only,
    )
    prune.prune_repository(tmp_path, selection, dry_run=False, relock=False, regenerate_docs=False)
    return tmp_path


def copied(tmp_path: Path) -> Path:
    """A copy of the repository's files as they are."""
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
    return tmp_path


# The fast gate's static checks of Python (QUA-03, QUA-14): a copy without some blocks passes them
# too, or a project that left a block out finds its first gate red.
STATIC_CHECKS = (
    ("ruff", "check", "--no-fix", "--force-exclude", "."),
    ("mypy",),
    ("lint-imports", "--no-cache"),
    ("deptry", "src", "scripts"),
    ("vulture",),
)


def check_statically(root: Path) -> None:
    """Runs the fast gate's static checks of Python in a pruned copy; each must pass there."""
    # The dev container's paths point at the template's sources; the copy checks its own.
    env = {**os.environ, "PYTHONPATH": f"{root / 'src'}", "MYPYPATH": f"{root / 'src'}"}
    for command in STATIC_CHECKS:
        program = shutil.which(command[0]) or command[0]
        done = subprocess.run(  # noqa: S603 - the dev container's own programs, a list without shell
            [program, *command[1:]], cwd=root, capture_output=True, text=True, check=False, env=env
        )
        assert done.returncode == 0, (
            f"{' '.join(command)} in the copy:\n{done.stdout[-6000:]}\n{done.stderr[-3000:]}"
        )


def share() -> int:
    """How many workers the tests of one copy get, pytest and Vitest alike.

    One heavy test runs per two threads (`heavy_workers`, scripts/gates), so two are always its
    own: with one, a runner of four threads left half of them idle, and the integration tests of
    a copy ran into their time limit.
    """
    return max(2, (os.cpu_count() or 4) // 4)


# A commit's hooks get `GIT_INDEX_FILE` of the template; the copy keeps its own index.
_WITHOUT_GIT = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


def run_in(root: Path, command: list[str], **env: str) -> str:
    """Runs a program of the dev container in a copy, which must succeed; returns its output."""
    program = shutil.which(command[0]) or command[0]
    done = subprocess.run(  # noqa: S603 - the dev container's own programs, a list without shell
        [program, *command[1:]],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env={**_WITHOUT_GIT, **env},
    )
    assert done.returncode == 0, (
        f"{' '.join(command)}:\n{done.stdout[-6000:]}\n{done.stderr[-3000:]}"
    )
    return done.stdout


def as_a_program(root: Path) -> Path:
    """Makes the copy at `root` a repository with its generated documents written anew."""
    # what the copy does not build: the interface, which the template's own build stands for
    built = root / "src/app/entrypoints/web/static/build/vue"
    built.mkdir(parents=True, exist_ok=True)
    run_in(root, ["git", "init", "-q"])
    path = f"{root / 'src'}:{root / 'scripts'}"
    run_in(root, ["python", "scripts/generate_docs.py"], PYTHONPATH=path)
    return root


def passes_the_checks_of_its_interface(root: Path) -> None:
    """Runs the type check, the linter and the unit tests of the interface in the copy at `root`."""
    frontend = root / "frontend"
    (frontend / "node_modules").symlink_to(ROOT / "frontend" / "node_modules")
    npx = ["npx", "--no-install"]
    run_in(frontend, [*npx, "vue-tsc", "--noEmit"])
    run_in(frontend, [*npx, "eslint", "--max-warnings", "0", "."])
    run_in(frontend, [*npx, "vitest", "run", f"--maxWorkers={share()}"])


def passes_its_own_tests(root: Path, *tests: str, **env: str) -> None:
    """Runs tests of the copy at `root`, those that need no program or machine of their own."""
    command = ["pytest", "-q", "-p", "no:cacheprovider", "-n", str(share())]
    # The dev container's path points at the template's sources; the copy tests its own.
    env = {**env, "PYTHONPATH": f"{root / 'src'}"}
    run_in(root, [*command, "-m", "not heavy and not serial", *tests], **env)
