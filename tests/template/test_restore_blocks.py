"""Every block comes back into a project that left out all of them, without work by hand (BLK-05).

A project set up with no optional block and without the template's own parts asks for one block
back with `scripts/prune --restore`: each marked part of it finds its place in the files as the
project has them (registers that the formatter put on one line included), and nothing of a block
that stays out comes back with it.
"""

import shutil
from pathlib import Path

import pytest

import prune
from blocks import BLOCKS, ROOT, pruned

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

OPTIONAL = sorted(BLOCKS["block"])


@pytest.fixture(scope="module")
def without_every_block(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return pruned(tmp_path_factory.mktemp("bare"), set(OPTIONAL), template_only=True)


@pytest.mark.parametrize("block", OPTIONAL)
def test_a_block_comes_back_without_work_by_hand(without_every_block: Path, block: str) -> None:
    restored = prune.restore_repository(
        without_every_block,
        prune.Selection(blocks=frozenset({block})),
        source=ROOT,
        dry_run=True,
        relock=False,
        regenerate_docs=False,
    )
    assert restored.manual_hunks == []


@pytest.mark.parametrize("block", OPTIONAL)
def test_a_block_comes_back_without_a_line_of_what_stays_out(
    without_every_block: Path, block: str, tmp_path: Path
) -> None:
    """Whole files and marked parts alike: no marker of a block the project still leaves out."""
    project = tmp_path / "project"
    shutil.copytree(without_every_block, project, symlinks=True)
    restored = prune.restore_repository(
        project,
        prune.Selection(blocks=frozenset({block})),
        source=ROOT,
        relock=False,
        regenerate_docs=False,
    )
    there = set(prune.load_manifest(project)["block"])
    assert block in there
    strange = {
        f"{name}: {marked}"
        for name in {*restored.restored_files, *restored.updated_files}
        if name != "config/build/blocks.toml" and (project / name).is_file()
        for line in (prune.read_text(project / name) or "").splitlines()
        for _, (kind, marked) in prune.markers_in(line)
        if kind == "block" and marked in OPTIONAL and marked not in there
    }
    assert strange == set()
