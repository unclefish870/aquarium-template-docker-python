"""A program of a variant without the parts only some variants have passes its own checks (QUA-13).

The copy is the template settled on Reef as if Reef had none of the parts and blocks that
`config/build/blocks.toml` gives to some variants alone, and without `example`, as every project.
A part used in shared code without a mark leaves an import, a name or a test behind that the
copy lacks: the static checks and the copy's own tests turn red. That no line names a part any more
says `tests/template/test_variants.py`.
"""

import re
from pathlib import Path

import pytest

import prune
from blocks import (
    ROOT,
    as_a_program,
    check_statically,
    copied,
    passes_its_own_tests,
    passes_the_checks_of_its_interface,
    with_dependents,
)

pytestmark = [
    pytest.mark.heavy,
    pytest.mark.deep,  # the template's own matrix: only with the package complete (QUA-14)
    pytest.mark.timeout(900),
    pytest.mark.skipif(
        not (ROOT / "frontend" / "node_modules").is_dir(), reason="needs the dev container"
    ),
]
_SOME_VARIANTS = re.compile(r"^variants = \[.*\]$", re.MULTILINE)


def _copy(tmp_path: Path) -> Path:
    """The program without the parts and without `example`, its generated documents anew."""
    root = copied(tmp_path / "copy")
    register = root / prune.MANIFEST_PATH
    text = register.read_text(encoding="utf-8")
    register.write_text(_SOME_VARIANTS.sub('variants = ["another"]', text), encoding="utf-8")
    prune.choose_variant(root, "reef")
    own = prune.load_manifest(root)
    assert "part" not in own
    assert "external-access" not in own["block"]
    example = prune.Selection(blocks=frozenset(with_dependents({"example"}) & set(own["block"])))
    prune.prune_repository(root, example, dry_run=False, relock=False, regenerate_docs=False)
    return as_a_program(root)


def test_a_program_without_the_parts_passes_the_static_checks(tmp_path: Path) -> None:
    check_statically(_copy(tmp_path))


def test_the_interface_of_a_program_without_the_parts_stays_green(tmp_path: Path) -> None:
    passes_the_checks_of_its_interface(_copy(tmp_path))


def test_a_program_without_the_parts_passes_its_own_tests(tmp_path: Path) -> None:
    passes_its_own_tests(_copy(tmp_path), "tests/unit", "tests/contract", "tests/structure")


@pytest.mark.parametrize("half", [1, 2])
def test_a_program_without_the_parts_passes_its_integration_tests(
    tmp_path: Path, half: int
) -> None:
    """The databases, the commands and the web interface, as a program without them wires them.

    In two halves, each with a time limit of its own: together they came near it in the CI.
    """
    passes_its_own_tests(_copy(tmp_path), f"--slice={half}/2", "tests/integration")
