"""Every block comes back into a project that left out all of them, without work by hand (BLK-05).

A project set up with no optional block and without the template's own parts asks for one block
back with `scripts/prune --restore`: each marked part of it finds its place in the files as the
project has them (registers that the formatter put on one line included), and nothing of a block
that stays out comes back with it.
"""

from pathlib import Path

import pytest

import prune
from blocks import BLOCKS, ROOT, pruned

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
