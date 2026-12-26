"""Every block in the manifest has a row in the STK-02 purpose table, and no row names a stranger.

A block without a row is a tool the plan could never learn about; `scripts/finish check` reports
the same finding in a project (FIN-04). Rows of pruned blocks stay in the skill, so the test checks
only the blocks that remain in `config/build/blocks.toml`.
"""

# reads the texts of the repository, or starts a program that may (QUA-14)
import pytest

import finish
from blocks import BLOCKS, ROOT

pytestmark = pytest.mark.texts


def test_every_block_that_is_no_reference_has_a_row_in_the_purpose_table() -> None:
    named = set(finish.purpose_blocks(ROOT))
    wanted = {
        name for name, block in BLOCKS.get("block", {}).items() if block.get("kind") != "reference"
    }
    assert wanted - named == set()


def test_every_row_names_a_block_that_exists_or_is_known_from_the_manifest_history() -> None:
    """In the unpruned template each named block is in the manifest (a typo in a row fails here)."""
    named = set(finish.purpose_blocks(ROOT))
    present = set(BLOCKS.get("block", {}))
    unpruned = {"external-access", "external-db", "two-factor", "feedback"}
    if unpruned <= present:
        assert named - present == set()
