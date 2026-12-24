"""The whole mutation suite in the parts of the CI (QUA-11): each mutant once, the parts alike.

Only the template runs the whole suite, on the pull request of a release (maintaining/release.md);
the setup step removes this folder (SET-04).
"""

import fnmatch
from collections import Counter

import pytest

import python_mutation
import vue
import workflow
from blocks import ROOT

FRONTEND = ROOT / "frontend"
# What a part costs before its first mutant: the image, the tests without a mutant.
PYTHON_START, FRONTEND_START = 6, 3
PROCESSES = 4  # of a runner of GitHub
# The aim of the long run is 45 minutes, and some parts wait for a free runner first.
LIMIT = 40


def _parts(suite: str) -> list[tuple[int, int]]:
    """The parts of one suite as the workflow names them, `python-1/12` as (1, 12)."""
    names = [part.removeprefix(f"{suite}-") for part in workflow._MUTATION_SHARDS if suite in part]
    return [python_mutation.parse_shard(name) for name in names]


@pytest.mark.parametrize("suite", ["python", "frontend"])
def test_the_workflow_runs_every_part_of_a_suite_once(suite: str) -> None:
    parts = _parts(suite)
    assert parts == [(number, len(parts)) for number in range(1, len(parts) + 1)]


def test_the_python_parts_hold_every_mutant_exactly_once() -> None:
    globs = [glob for part in _parts("python") for glob in python_mutation.shard_globs(ROOT, *part)]
    for path in python_mutation.mutated_files(ROOT):
        module = path.relative_to(ROOT / "src").with_suffix("").as_posix().replace("/", ".")
        module = module.removesuffix(".__init__")  # as mutmut names them
        for mutant in ("x_function__mutmut_1", "x\u01c1Class\u01c1method__mutmut_12"):
            name = f"{module}.{mutant}"
            assert sum(fnmatch.fnmatch(name, glob) for glob in globs) == 1, name


def test_the_frontend_parts_hold_every_file_exactly_once() -> None:
    held = Counter(file for part in _parts("frontend") for file in vue.shard_files(FRONTEND, *part))
    assert set(held) == set(vue._configured_files(FRONTEND))
    assert set(held.values()) == {1}


def test_every_file_with_measured_minutes_is_there_and_mutated() -> None:
    """A file that moved would count by its size again, and its part take much longer."""
    python = {
        path.relative_to(ROOT / "src").as_posix() for path in python_mutation.mutated_files(ROOT)
    }
    assert set(python_mutation._MINUTES) <= python
    assert set(vue._MINUTES) <= set(vue._configured_files(FRONTEND))


def test_no_part_takes_longer_than_its_limit() -> None:
    minutes = {
        glob: cost
        for path in python_mutation.mutated_files(ROOT)
        for glob, cost in python_mutation._file_units(ROOT, path)
    }
    estimated = {
        f"python-{index}/{total}": PYTHON_START
        + sum(minutes[glob] for glob in python_mutation.shard_globs(ROOT, index, total)) / PROCESSES
        for index, total in _parts("python")
    } | {
        f"frontend-{index}/{total}": FRONTEND_START
        + sum(vue._minutes(FRONTEND, file) for file in vue.shard_files(FRONTEND, index, total))
        for index, total in _parts("frontend")
    }
    assert {part: round(time) for part, time in estimated.items() if time > LIMIT} == {}
