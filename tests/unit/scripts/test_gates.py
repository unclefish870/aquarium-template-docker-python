"""Unit tests for the parts of scripts/gates that decide what a run tests and records (QUA-14)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

import blocks
from core_changed import TARGETED

GATES = blocks.ROOT / "scripts" / "gates"
# Git without the user's or the system's settings, so that only what a test sets counts.
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def _function(name: str) -> str:
    """The source of the shell function `name` in scripts/gates."""
    found = re.search(rf"^{name}\(\) {{.*?^}}$", GATES.read_text(encoding="utf-8"), re.M | re.S)
    assert found, name
    return found.group(0)


def _choice() -> str:
    """What decides in scripts/gates which parts a change reaches: lists of files and functions."""
    source = GATES.read_text(encoding="utf-8")
    lists = source.split("# What a part does not read, as globs.", 1)[1]
    lists = "#" + lists.split("# The state of everything the part $1", 1)[0]
    patterns = source.split("# What a change makes due beyond the fast gates", 1)[1]
    return lists + "#" + patterns.split("# Runs the tests of the part $1", 1)[0]


_CHOICE = _choice()


def _bash(script: str, *args: str, cwd: Path, env: dict[str, str]) -> str:
    """The output of `script` in bash with the options of scripts/gates; fails on its error."""
    done = subprocess.run(  # noqa: S603 - bash with a fixed script, a list without shell
        [shutil.which("bash") or "bash", "-c", f"set -euo pipefail\n{script}", "gates", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 - git with fixed arguments
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=repo,
        env=GIT_ENV,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def test_changed_since_lists_a_moved_file_under_its_old_and_its_new_path(tmp_path: Path) -> None:
    """QUA-14: a file of Aquarium Core moved elsewhere still counts as a change of it."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "diff.renames", "true")
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "kernel.py").write_text("value = 1\n" * 20, encoding="utf-8")
    _git(tmp_path, "add", "--all")
    (tmp_path / "green").write_text(_git(tmp_path, "write-tree") + "\n", encoding="utf-8")
    _git(tmp_path, "mv", "core/kernel.py", "project.py")
    tree = _git(tmp_path, "write-tree")
    script = f'{_function("recorded_base")}\n{_function("changed_since")}\nchanged_since "$1" "$2"'

    assert _bash(script, "green", tree, cwd=tmp_path, env=GIT_ENV).split() == [
        "core/kernel.py",
        "project.py",
    ]
    assert _bash(script, "never-recorded", tree, cwd=tmp_path, env=GIT_ENV) == "*\n"
    (tmp_path / "unknown").write_text("0" * 40 + "\n", encoding="utf-8")
    assert _bash(script, "unknown", tree, cwd=tmp_path, env=GIT_ENV) == "*\n"


# changed_since answers with $CHANGED; scripts/core_changed.py reads it and ends with $STATUS.
_STUBS = """
changed_since() { printf '%s' "$CHANGED"; }
recorded_base() { echo base; }
python3() { cat >/dev/null; printf '%s' "${ALSO:-}"; return "$STATUS"; }
"""


@pytest.mark.parametrize(
    ("package", "changed", "status", "left_out"),
    [
        ("standard", "src/app/kernel/errors.py\n", 0, False),  # Aquarium Core changed
        ("standard", "src/app/modules/invoices/bill.py\n", 1, True),  # only the project changed
        ("light", "src/app/modules/invoices/bill.py\n", 1, True),
        ("standard", "", 0, True),  # nothing changed since Core's last green run
        ("standard", "src/app/kernel/errors.py\n", 2, False),  # core_changed.py failed
        ("standard", "src/app/kernel/errors.py\n", 127, False),  # no python3
        ("complete", "src/app/modules/invoices/bill.py\n", 1, True),  # a project's complete too
        ("complete", "src/app/kernel/errors.py\n", 0, False),
    ],
)
def test_core_tests_are_left_out_only_when_core_changed_answers_unchanged(
    tmp_path: Path, package: str, changed: str, status: int, left_out: bool
) -> None:
    """QUA-14: only the answer 1 leaves Aquarium Core's tests out; a failure never does."""
    script = (
        f"{_function('core_tests_needed')}\n{_STUBS}\n"
        "if core_tests_needed tree; then echo run\n"
        'else echo "left out $AQUARIUM_PROJECT_TESTS_ONLY"; fi'
    )
    env = {key: value for key, value in os.environ.items() if key != "AQUARIUM_PROJECT_TESTS_ONLY"}
    env |= {
        "PACKAGE": package,
        "CORE_GREEN": "core-green",
        "CHANGED": changed,
        "STATUS": str(status),
    }

    output = _bash(script, cwd=tmp_path, env=env).splitlines()

    assert output[-1] == ("left out 1" if left_out else "run")
    assert any("core_changed.py failed" in line for line in output) == (status not in {0, 1})


def test_the_tests_core_changed_names_run_while_core_s_others_are_left_out(tmp_path: Path) -> None:
    """QUA-14: the project's pages pass the browser checks of every page, also without Core."""
    script = (
        f"{_function('core_tests_needed')}\n{_STUBS}\n"
        "core_tests_needed tree || true\n"
        'echo "also: ${AQUARIUM_CORE_TESTS_ALSO:-none}"'
    )
    env = {key: value for key, value in os.environ.items() if not key.startswith("AQUARIUM_")}
    env |= {"PACKAGE": "standard", "CORE_GREEN": "core-green", "STATUS": "1"}
    env |= {"CHANGED": "frontend/src/invoices/InvoicesView.vue\n", "ALSO": "a.py\nb.py\n"}

    output = _bash(script, cwd=tmp_path, env=env).splitlines()

    assert output[-3:] == [
        "== ... except those the project's changes need: a.py b.py",
        "also: a.py",
        "b.py",
    ]
    changed = _bash(script, cwd=tmp_path, env=env | {"STATUS": "0"}).splitlines()
    assert changed[-1] == "also: none"
    light = _bash(script, cwd=tmp_path, env=env | {"PACKAGE": "light"}).splitlines()
    assert light[-2:] == [
        "== ... and the browser checks of the project's pages: the package light has none",
        "also: none",
    ]


def test_the_template_itself_runs_core_s_tests_with_complete(tmp_path: Path) -> None:
    """QUA-14: only the template (it has tests/template/) runs them all with `complete`."""
    (tmp_path / "tests/template").mkdir(parents=True)
    script = (
        f"{_function('core_tests_needed')}\n{_STUBS}\n"
        "if core_tests_needed tree; then echo run\n"
        'else echo "left out $AQUARIUM_PROJECT_TESTS_ONLY"; fi'
    )
    env = {key: value for key, value in os.environ.items() if key != "AQUARIUM_PROJECT_TESTS_ONLY"}
    env |= {"CORE_GREEN": "core-green", "CHANGED": "src/app/modules/invoices/bill.py\n"}
    env |= {"STATUS": "1"}

    complete = _bash(script, cwd=tmp_path, env=env | {"PACKAGE": "complete"})
    standard = _bash(script, cwd=tmp_path, env=env | {"PACKAGE": "standard"})
    assert (complete.splitlines()[-1], standard.splitlines()[-1]) == ("run", "left out 1")


@pytest.mark.parametrize("changed", ["", "src/app/modules/invoices/bill.py\n"])
def test_core_tests_run_when_the_changes_since_cores_last_green_run_are_unknown(
    tmp_path: Path, changed: str
) -> None:
    """QUA-14: a list of changes that failed (a damaged Git, no memory) never leaves them out."""
    script = (
        f"{_function('core_tests_needed')}\n{_STUBS}\n"
        'changed_since() { printf "%s" "$CHANGED"; return 128; }\n'
        "if core_tests_needed tree; then echo run\n"
        'else echo "left out $AQUARIUM_PROJECT_TESTS_ONLY"; fi'
    )
    env = {key: value for key, value in os.environ.items() if key != "AQUARIUM_PROJECT_TESTS_ONLY"}
    env |= {"PACKAGE": "standard", "CORE_GREEN": "core-green", "CHANGED": changed, "STATUS": "1"}

    output = _bash(script, cwd=tmp_path, env=env).splitlines()

    assert output == [
        "== the changes since Aquarium Core's last green run are unknown: its tests run (QUA-14)",
        "run",
    ]


def test_every_path_core_changed_names_browser_tests_for_starts_them_in_check(
    tmp_path: Path,
) -> None:
    """QUA-14, UI-14: `check` starts the browser tests for each change that names them.

    Otherwise a new page in tests/support/project_pages.py alone would pass `check` unvisited.
    """
    samples = {glob: glob.replace("**", "invoices/InvoicesView.vue") for glob, _tests in TARGETED}
    script = f'{_CHOICE}\n[[ -n $(reaching browser "$1" "$WEB") ]] && echo starts || echo never'
    started = {
        glob: _bash(script, path, cwd=tmp_path, env=GIT_ENV).strip()
        for glob, path in samples.items()
    }
    assert started == dict.fromkeys(samples, "starts")


def test_the_fast_gate_runs_every_test_of_aquarium_core_whatever_the_shell_set(
    tmp_path: Path,
) -> None:
    """QUA-14: the fast gate never inherits the choice of a run that left Core's tests out."""
    script = (
        f"{_function('fast')}\n"
        "git() { :; }\ncp() { :; }\n"
        "pre-commit() {\n"
        '  echo "${AQUARIUM_PROJECT_TESTS_ONLY:-all} ${AQUARIUM_CORE_TESTS_ALSO:-}"\n'
        "}\n"
        "fast"
    )
    env = GIT_ENV | {"AQUARIUM_PROJECT_TESTS_ONLY": "1", "AQUARIUM_CORE_TESTS_ALSO": "a.py"}
    assert _bash(script, cwd=tmp_path, env=env) == "all \n"


def test_only_a_green_verify_or_full_records_the_last_green_state_of_aquarium_core() -> None:
    """QUA-14: `check` runs a selection, so only a whole run with Core's tests records it."""
    gates = GATES.read_text(encoding="utf-8")
    cases = gates.split("\ncase ${1:-} in\n", 1)[1]
    branches = dict(re.findall(r"^  ([a-z-]+)\)(.*?);;$", cases, re.M | re.S))

    assert "CORE_GREEN" not in _function("check_code")
    recorded = 'if ((CORE_RAN)); then record "$CORE_GREEN.pending" "$TREE"; fi'
    assert _function("full_last").rstrip("}\n").endswith(recorded)
    assert "commit_core_green" in _function("whole_run").rsplit("exit 3", 1)[1]
    assert [name for name, body in branches.items() if "whole_run" in body] == ["verify", "full"]
    assert "commit_core_green" not in cases
    assert [name for name, body in branches.items() if "CORE_GREEN" in body] == ["record-core"]


@pytest.mark.texts
@pytest.mark.parametrize(
    ("args", "expected_error"),
    [
        (["fast", "--part", "checks"], "--part is only valid with check, verify, full or mutation"),
        (
            ["check", "--part", "tests"],
            "part tests of check is not unit, integration, pruned, image, image-app, "
            "image-gateways, static, heavy, serial, audits, unit-K/N, int-K/N or pruned-K/N",
        ),
        (["full", "--part", "unknown"], "part unknown is not checks, tests, browser or image"),
        (["verify", "--part", "unit"], "part unit is not checks, tests, browser or image"),
        (
            ["mutation", "--part", "unknown"],
            "part unknown is not python, python-K/N, frontend or frontend-K/N",
        ),
        (["check", "--failed"], "--failed is only valid with verify or full, without --part"),
        (
            ["full", "--part", "tests", "--failed"],
            "--failed is only valid with verify or full, without --part",
        ),
        (["check", "--package", "thorough"], "package thorough is not light, standard, heavy or"),
        (["full", "--depth", "short"], "--depth became --package light|standard|heavy|complete"),
    ],
)
def test_gates_rejects_invalid_options(args: list[str], expected_error: str) -> None:
    """REL-06: `--part` is accepted only for the levels that have CI slices."""
    done = subprocess.run(  # noqa: S603 - fixed bash call to scripts/gates
        [shutil.which("bash") or "bash", str(GATES), *args],
        cwd=blocks.ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2
    assert expected_error in done.stderr


_FULL_PARTS = ("checks", "tests", "browser")


def test_full_parts_cover_every_part_of_full_and_never_record_green(tmp_path: Path) -> None:
    """REL-06, QUA-14: the parts of the CI run every part of the lanes of `full`, each once.

    None writes the green state of a level.
    """
    gates = GATES.read_text(encoding="utf-8")
    cases = gates.split("\ncase ${1:-} in\n", 1)[1]
    branches = dict(re.findall(r"^  ([a-z-]+)\)(.*?);;$", cases, re.M | re.S))
    names = ["choose_core_tests", "all_quick_tests", "parallel_groups", "browser_group"]
    names += ["fast_tests", "full_side", "full_code", "full_last", "full_part_inside"]
    stubs = "part() { echo $1; }\ngroup() { echo $1; }\ncoverage_limit() { :; }\nrecord() { :; }\n"
    stubs += "core_tests_needed() { return $WITHOUT_CORE; }\nCORE_RAN=1\nLEVEL_RANK=2\n"
    script = stubs + "\n".join(_function(name) for name in names)
    env = GIT_ENV | dict.fromkeys(("TEST_WORKERS", "HEAVY_WORKERS", "PACKAGE"), "2")
    env |= {"CORE_GREEN": "core-green", "TREE": "tree"}
    (tmp_path / "tests" / "template").mkdir(parents=True)

    def ran(call: str, without_core: str) -> list[str]:
        here = env | {"WITHOUT_CORE": without_core}
        return _bash(f"{script}\n{call}", cwd=tmp_path, env=here).split()

    for without_core in ("0", "1"):
        whole = ran("full_code; full_side; full_last", without_core)
        parts = [ran(f"full_part_inside {part}", without_core) for part in _FULL_PARTS]
        assert all(parts)
        # The tests that run alone are two halves in the CI: those of the browser and the others.
        assert "serial" in whole
        expected = sorted([*(p for p in whole if p != "serial"), "serial:tests", "serial:browser"])
        assert sorted(name for found in parts for name in found) == expected
        # With Core's tests left out, those of the fast gate run whole all the same.
        assert whole.count("quick") == (2 if without_core == "1" else 1)
    assert "record " not in branches["full-part"]
    assert "commit_core_green" not in branches["full-part"]


def test_check_parts_cover_all_of_check_and_never_record_green() -> None:
    """REL-06, QUA-14: `--part image*` runs the image gates, the others the code; none records."""
    gates = GATES.read_text(encoding="utf-8")
    cases = gates.split("\ncase ${1:-} in\n", 1)[1]
    check = dict(re.findall(r"^  ([a-z-]+)\)(.*?);;$", cases, re.M | re.S))["check"]
    image, rest = check.split(
        "if [[ $PART == image || $PART == image-app || $PART == image-gateways ]]; then", 1
    )[1].split("\n    fi\n", 1)
    assert "image_gates" in image
    assert "image_gates check app" in image
    assert "image_gates check gateways" in image
    assert "check_code" not in image
    assert image.rstrip().endswith("exit 0")
    code, whole = rest.split("if [[ -n $PART ]]; then", 1)
    assert '"$code" --package "$PACKAGE" ${PART:+--part "$PART"}' in code
    assert "code=check-code" in code
    # Beside the image run no tests that need the machine for themselves: they follow, then serve.
    lanes, ended = code.split("end_lanes", 1)
    assert "code=check-beside" in lanes
    assert "check-serial" not in lanes
    assert ended.index("gates check-serial") < ended.index("image_gates check alone")
    assert "check_code" in code + cases
    assert whole.split("\n    fi\n", 1)[0].rstrip().endswith("exit 0")
    assert 'record "$GREEN"' in whole.split("\n    fi\n", 1)[1]
    assert 'record "$GREEN"' not in image + code


def test_the_image_parts_of_check_run_every_step_of_image_gates_exactly_once(
    tmp_path: Path,
) -> None:
    """REL-06: image-app and image-gateways together run every check of image_gates once."""
    stubs = """
room() { :; }
scripts/mirror_images() { :; }
docker() {
  if [[ ${1:-} == compose ]]; then echo app-image; else return 0; fi
}
part_is_green() { return 1; }
part() { shift; "$@"; }
build_image() { :; }
begin_lane() { shift; "$@"; }
end_lanes() { :; }
ldd_gate() { echo "step: ldd $2"; }
tests/e2e/run() { echo "step: run"; }
tests/e2e/serve() { echo "step: serve"; }
tests/e2e/storage() { echo "step: storage"; }
tests/e2e/database() { echo "step: database"; }
"""
    (tmp_path / "tests" / "e2e").mkdir(parents=True)
    (tmp_path / "tests" / "e2e" / "database").touch()
    names = ("load_seconds", "image_step", "image_gates")
    functions = "\n".join(_function(name) for name in names)
    script = f'{stubs}\n{functions}\n{_CHOICE}\nIMAGE_CHANGE="*"\nimage_gates check "$1"'
    env = {**GIT_ENV, "AQUARIUM_APP_NO_BUILD": "1", "PACKAGE": "complete"}

    def steps(scope: str) -> list[str]:
        out = _bash(script, scope, cwd=tmp_path, env=env)
        return [line for line in out.splitlines() if line.startswith("step: ")]

    whole = steps("all")
    app = steps("app")
    gateways = steps("gateways")
    assert app and gateways
    assert sorted(app + gateways) == sorted(whole)
    assert set(app).isdisjoint(gateways)
    beside, alone = steps("beside"), steps("alone")
    assert sorted(beside + alone) == sorted(whole)
    assert alone == ["step: serve"]  # the load test measures the machine


def test_every_merge_part_of_the_ci_is_a_part_the_gates_take() -> None:
    """REL-06: every part of `_MERGE_PARTS` in scripts/workflow.py is accepted by scripts/gates."""
    pattern = "".join(re.findall(r"check_parts\+?='([^']+)'", GATES.read_text(encoding="utf-8")))
    assert pattern
    workflow_text = (blocks.ROOT / "scripts" / "workflow.py").read_text(encoding="utf-8")
    merge_block = workflow_text.split("_MERGE_PARTS = (", 1)[1].split(")", 1)[0]
    parts = re.findall(r'"([^"]+)"', merge_block)
    once = workflow_text.split("_MERGE_PARTS_ONCE = (", 1)[1].split(")", 1)[0]
    single = re.findall(r'"([^"]+)"', once)
    copies = [f"pruned-{index}/3" for index in (1, 2, 3)]
    assert (len(parts), single) == (10, [*copies, "audits"])
    assert [part for part in parts + single if not re.fullmatch(pattern, part)] == []


# `check` without what it runs: each part says its name.
_CHECK = "\n".join(
    [
        'part() { echo "part: $1"; }',
        "core_tests_needed() { return 0; }",
        "recorded_base() { echo ''; }",
        "tests_in() { printf 'tests/%s\\n' \"$@\"; }",
        'deep() { echo "$1"; }',
        _CHOICE,
        *(
            _function(name)
            for name in ("part_of_change", "fast_tests", "check_code", "check_serial")
        ),
        *([_function("copies_of_change")] if blocks.TEMPLATE else []),
        next(
            line for line in GATES.read_text(encoding="utf-8").splitlines() if "in_part() {" in line
        ),
        "GREEN=x HEAVY_WORKERS=8 TEST_WORKERS=16 SERIAL_LATER=0",
    ]
)


def _parts_of(changed: str, part: str = "", run: str = 'check_code "$1" HEAD') -> list[str]:
    """The parts `check` runs for these changed paths, one per line, in this repository."""
    out = _bash(f"PART={part}\n{_CHECK}\n{run}", changed, cwd=blocks.ROOT, env=GIT_ENV)
    return [line.removeprefix("part: ") for line in out.splitlines() if line.startswith("part: ")]


@pytest.mark.texts
def test_the_code_parts_of_check_run_every_step_of_it_exactly_once() -> None:
    """REL-06: unit, integration and pruned together run what `check` runs without a part."""
    whole = _parts_of("*")
    beside = _parts_of("*", run='SERIAL_LATER=1; check_code "$1" HEAD')
    later = _parts_of("*", run='check_serial "$1"')
    assert len(later) == 1 and later[0].startswith("serial:")
    assert beside + later == whole
    parts = {part: _parts_of("*", part) for part in ("unit", "integration", "pruned")}
    assert bool(parts["pruned"]) is blocks.TEMPLATE
    assert sorted(step for found in parts.values() for step in found) == sorted(whole)
    assert {"static", "quick", "texts"} <= set(parts["unit"])


_FAST = ["static", "quick", "texts"]
_SERVE = "serial:tests/integration/test_web_workers.py"


@pytest.mark.texts
@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        # Texts and the tools of the repository: what the fast gates hold, nothing more.
        ("docs/faq.md", []),
        ("README.md", []),
        (".agents/skills/aquarium-ui/SKILL.md", []),
        (".github/workflows/ci.yml", []),
        ("scripts/workflow.py", []),
        ("tests/unit/kernel/test_paths.py", []),
        # The program: its tests; what else depends on where the file lies.
        ("src/app/modules/system/domain/status.py", ["integration", "programs"]),
        ("src/app/entrypoints/web/api.py", ["integration", "programs", "browser", "serial"]),
        ("src/app/platform/locks.py", ["integration", "programs", "serial"]),
        ("variants/reef/src/app/platform/writer.py", ["integration", "programs", "serial"]),
        ("src/app/kernel/paths.py", ["integration", "programs", "browser", "serial"]),
        ("config/backend/app_config.yaml", ["integration", "programs"]),
        ("docs/openapi.json", ["integration", "programs"]),
        # The interface.
        ("frontend/src/app/router.ts", ["vitest", "browser", "serial"]),
        # A test alone: itself.
        ("tests/integration/test_api_program.py", ["integration:"]),
        ("tests/integration/test_crashes_program.py", ["integration:", "serial:"]),
        ("tests/browser/test_journeys.py", ["browser:"]),
        # What the interface's own tests read of the program.
        (
            "src/app/entrypoints/web/templates/pages/base.html",
            ["integration", "programs", "vitest", "browser", "serial"],
        ),
        # In doubt all.
        ("tests/conftest.py", ["integration", "programs", "browser", "serial"]),
        ("a_new_kind.file", ["integration", "programs", "vitest", "browser", "serial"]),
    ],
)
def test_a_change_runs_the_parts_it_can_reach(changed: str, expected: list[str]) -> None:
    """QUA-14: for each kind of file the parts of `check` beyond the fast gates; a new kind all."""
    found = [part for part in _parts_of(changed) if not part.startswith("pruned")]
    assert found[:3] == _FAST
    names = [part.partition(":")[0] for part in found[3:]]
    assert names == [part.partition(":")[0] for part in expected]
    for part, wanted in zip(found[3:], expected, strict=True):
        if wanted.endswith(":"):  # only this test, not the part
            assert changed in part


@pytest.mark.parametrize(
    ("cpus", "memory", "tests", "heavy"),
    [
        (1, 2, "1", "1"),
        (2, 8, "2", "1"),
        (4, 8, "4", "2"),  # the smallest computer the gates are made for
        (4, 16, "4", "2"),
        (12, 16, "10", "5"),
        (16, 32, "16", "8"),
        (16, 8, "5", "2"),  # many threads, little memory
        (64, 256, "64", "8"),
    ],
)
def test_the_tests_use_the_threads_the_memory_has_room_for(
    tmp_path: Path, cpus: int, memory: int, tests: str, heavy: str
) -> None:
    """QUA-09: one test per thread with 1.5 GB each, half as many with a browser, 3 GB each."""
    script = f"{_function('test_workers')}\n{_function('heavy_workers')}\n"
    script += 'echo "$(test_workers "$1" "$2") $(heavy_workers "$1" "$2")"'
    ran = _bash(script, str(cpus), str(memory), cwd=tmp_path, env=GIT_ENV)
    assert ran.split() == [tests, heavy]


@pytest.mark.parametrize("cpus", [1, 2, 4, 8, 12, 16, 64])
def test_a_copy_gets_the_threads_of_its_heavy_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cpus: int
) -> None:
    """QUA-14: the copies that run at a time leave no thread idle, on a small runner either."""
    script = f"{_function('heavy_workers')}\nheavy_workers {cpus} 1000"
    at_a_time = int(_bash(script, cwd=tmp_path, env=GIT_ENV))
    monkeypatch.setattr("os.cpu_count", lambda: cpus)
    assert blocks.share() * at_a_time >= cpus


def _project(tmp_path: Path, gates_toml: str, *, setup: bool) -> Path:
    """A Git repository with a copy of scripts/gates and its gates.toml, with or without setup."""
    (tmp_path / "scripts").mkdir()
    shutil.copy2(GATES, tmp_path / "scripts" / "gates")
    (tmp_path / "config" / "build").mkdir(parents=True)
    (tmp_path / "config" / "build" / "gates.toml").write_text(gates_toml, encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "--all")
    message = "chore(setup): set up demo from Aquarium v1.0.0" if setup else "Initial commit"
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", message)
    return tmp_path


def _gates(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in GIT_ENV.items() if not key.startswith("GIT_INDEX")}
    return subprocess.run(  # noqa: S603 - bash with the copied scripts/gates
        [shutil.which("bash") or "bash", str(project / "scripts" / "gates"), *args],
        cwd=project,
        env=env | {"AQUARIUM_DEV_CONTAINER": "1"},
        capture_output=True,
        text=True,
        check=False,
    )


def test_changed_since_starts_at_the_setup_commit_without_a_record(tmp_path: Path) -> None:
    """QUA-11, QUA-14: what the setup step pruned is no change of the project."""
    project = _project(tmp_path, 'package = "heavy"\n', setup=True)
    (project / "bill.py").write_text("value = 1\n", encoding="utf-8")
    _git(project, "add", "--all")
    tree = _git(project, "write-tree")
    names = ("setup_tree", "recorded_base", "changed_since")
    functions = "\n".join(_function(name) for name in names)
    script = f'{functions}\nchanged_since "$1" "$2" "${{3:-}}"'

    assert _bash(script, "never-recorded", tree, "setup", cwd=project, env=GIT_ENV) == "bill.py\n"
    assert _bash(script, "never-recorded", tree, cwd=project, env=GIT_ENV) == "*\n"


@pytest.mark.parametrize("gates_toml", ['package = "Heavy"\n', 'package = "short"\n'])
def test_gates_refuses_a_package_it_does_not_know(tmp_path: Path, gates_toml: str) -> None:
    """QUA-14: only the four packages; a typo never runs with a guess."""
    done = _gates(_project(tmp_path, gates_toml, setup=True), "fast")

    assert done.returncode == 2
    assert "is not light, standard, heavy or complete" in done.stderr


@pytest.mark.parametrize(
    "gates_toml",
    ['depth = "thorough"\n', 'mutation = "off"\n', 'package = "light"\ncoverage = "on"\n'],
)
def test_gates_asks_for_the_package_that_replaced_depth_coverage_and_mutation(
    tmp_path: Path, gates_toml: str
) -> None:
    """QUA-14: a project of an older version gets no guess for its user's three answers."""
    project = _project(tmp_path, gates_toml, setup=True)
    done = _gates(project, "mutation")

    assert done.returncode == 2
    assert "became one, the test package; ask the user which one" in done.stderr
    assert _gates(project, "mutation", "--package", "light").returncode == 2


def test_a_package_option_without_a_value_never_falls_back_to_standard(tmp_path: Path) -> None:
    """QUA-14: `--package` at the end of the line is a mistake, not a choice."""
    done = _gates(_project(tmp_path, 'package = "complete"\n', setup=True), "verify", "--package")

    assert done.returncode == 2
    assert "--package needs a value" in done.stderr


# What the packages add, by the helpers of scripts/gates that say it (QUA-14).
_ADDS = """
echo "$(profile) $(deep x) $(coverage_limits && echo limits || echo shown)" \
  "$(mutates && echo mutates || echo not) $(load_seconds check) $(load_seconds verify)" \
  "$(load_seconds full)"
"""


@pytest.mark.parametrize(
    ("package", "expected"),
    [
        ("light", "fast (x) and not deep shown not 0 0 0"),
        ("standard", "fast (x) and not deep limits not 0 10 10"),
        ("heavy", "standard (x) and not deep limits mutates 0 30 30"),
        ("complete", "full x limits mutates 0 30 30"),
    ],
)
def test_every_package_adds_what_the_settings_say(
    tmp_path: Path, package: str, expected: str
) -> None:
    """QUA-10, QUA-11, QUA-12, QUA-14: each package holds what the one before it holds."""
    text = GATES.read_text(encoding="utf-8")
    lines = [
        found.group(0)
        for name in ("profile", "deep", "coverage_limits", "mutates")
        if (found := re.search(rf"^{name}\(\) {{ .* }}$", text, re.M))
    ]
    assert len(lines) == 4
    script = "\n".join([*lines, _function("load_seconds"), _ADDS])
    env = GIT_ENV | {"PACKAGE": package}
    assert _bash(script, cwd=tmp_path, env=env) == f"{expected}\n"
    (tmp_path / "tests/template").mkdir(parents=True)  # the template tests a merge under load
    assert _bash(script, cwd=tmp_path, env=env).split()[-3] == expected.rsplit(maxsplit=1)[-1]


@pytest.mark.texts
def test_a_changed_helper_reaches_every_part_whose_tests_take_it() -> None:
    """QUA-14: also a part whose lists do not name the helper, and there only the tests that do."""
    parts = _parts_of("tests/support/https_proxy.py")
    assert parts[:3] == _FAST
    found = dict(part.split(":", 1) for part in parts[3:] if not part.startswith("pruned"))
    # each names the helper's users alone, never the folder; a project may lack a block with one
    users = {
        "browser": "tests/browser/test_below_a_path.py",
        "serial": "tests/browser/test_installable_app.py",
    }
    assert {part for part, name in users.items() if (blocks.ROOT / name).exists()} <= set(found)
    assert not blocks.TEMPLATE or {"browser", "serial"} <= set(found)
    for part, tests in found.items():
        for name in tests.split():
            assert name.endswith(".py"), part
            assert "https_proxy" in (blocks.ROOT / name).read_text(encoding="utf-8")


_STEPS = ("image", "image-run", "image-serve", "image-storage", "image-database")


def _reaches(step: str, *changed: str) -> bool:
    """Whether a change of these files makes the part of the image gates due."""
    script = f'{_CHOICE}\nif reaches_image "$1" "$2"; then echo due; fi'
    out = _bash(script, step, "\n".join(changed), cwd=blocks.ROOT, env=GIT_ENV)
    return out.strip() == "due"


@pytest.mark.texts
def test_every_file_a_test_of_the_image_uses_makes_it_due() -> None:
    """QUA-14: what tests/e2e/<name> names in its code, the tests of Python it runs among them."""
    missing: list[str] = []
    for step in _STEPS[1:]:
        script = blocks.ROOT / "tests" / "e2e" / step.removeprefix("image-")
        if not script.is_file():  # a program without that block
            continue
        code = re.sub(r"(?m)^\s*#.*$", "", script.read_text(encoding="utf-8"))
        named = set(
            re.findall(r"\b(?:tests|scripts|config|src)/[\w./-]+\w|compose[\w.]*yaml", code)
        )
        used = {name for name in named if (blocks.ROOT / name).is_file()}
        used -= {"config/backend/app_config.yaml"}  # the program's own, in the image
        assert used, step
        missing += [f"{step}: {name}" for name in sorted(used) if not _reaches(step, name)]
    assert missing == []


@pytest.mark.texts
def test_every_file_the_image_is_built_with_makes_it_due() -> None:
    """QUA-14: what the Dockerfile takes besides the program itself, whose build others test."""
    dockerfile = (blocks.ROOT / "Dockerfile").read_text(encoding="utf-8")
    sources = set(re.findall(r"type=bind,source=([^,\s]+)", dockerfile))
    for line in re.findall(r"^COPY (?!--from)(.+)$", dockerfile, re.M):
        sources |= set(line.split()[:-1])
    program = (
        *("src/app/", "frontend/", "config/backend/", "config/frontend/", "config/settings/"),
        *("reference/", "variants/", "LICENSE", "THIRD_PARTY_NOTICES.md"),
    )
    inputs = {name for name in sources if not name.startswith(program)}
    inputs |= {name for name in sources if name.startswith("frontend/") and name != "frontend/"}
    assert {"uv.lock", "scripts/vue.py", "frontend/.npmrc"} <= inputs
    files = {name if (blocks.ROOT / name).is_file() else f"{name}/a.patch" for name in inputs}
    assert [name for name in sorted(files) if not _reaches("image", name)] == []


@pytest.mark.parametrize(
    ("level", "changed", "due"),
    [
        ("full", "docs/faq.md", True),
        ("verify", "docs/faq.md", False),
        ("verify", "config/build/blocks.toml", False),  # no input of the image
        ("verify", "a_new_kind.file", True),  # in doubt all
        ("verify", "config/build/targets.toml", True),
        ("verify", "config/build/patches/tool-1.0.patch", True),
        ("verify", "uv.lock", True),
        ("verify", "src/app/entrypoints/web/serve.py", True),
        ("verify", "src/app/entrypoints/web/middleware.py", True),
        ("verify", "src/app/entrypoints/cli/render.py", True),
        ("verify", "src/app/modules/system/domain/status.py", False),
        ("verify", "*", True),  # no green verify or full recorded
    ],
)
def test_verify_runs_the_image_gates_only_for_a_change_that_reaches_the_image(
    tmp_path: Path, level: str, changed: str, due: bool
) -> None:
    """QUA-14: `full` always runs them; `verify` compares with the last green verify or full."""
    stub = f"changed_since() {{ [[ $1 == verify-green ]] && echo '{changed}'; }}"
    stub += "\ntested_with_less() { false; }"
    functions = f"{_CHOICE}\n{_function('image_due')}\n{stub}"
    script = f"{functions}\nif image_due {level} tree; then echo due; fi"
    env = GIT_ENV | {"VERIFY_GREEN": "verify-green"}
    assert _bash(script, cwd=tmp_path, env=env).endswith("due\n") is due


@pytest.mark.parametrize(("level", "image"), [("verify", False), ("full", True)])
def test_a_green_verify_or_full_records_its_state_for_the_next_run(
    tmp_path: Path, level: str, image: bool
) -> None:
    """QUA-14: both record the state for `check` and `verify`; `full` always tests the image."""
    script = (
        "inside() { false; }\nimage_gates() { echo image; }\ncommit_core_green() { echo core; }\n"
        'record() { echo "record $1 $2"; }\ntouches() { false; }\nchanged_since() { :; }\n'
        "tested_with_less() { false; }\nside_by_side() { false; }\n"
        "mkdir scripts\nprintf '#!/bin/sh\necho \"dev $*\"\n' >scripts/dev\nchmod +x scripts/dev\n"
        f"{_function('image_due')}\n{_function('whole_run')}\nwhole_run {level} tree"
    )
    env = GIT_ENV | {"FAILED": "0", "PART": "", "PACKAGE": "standard", "IMAGE": ""}
    env |= {"GREEN": "green", "VERIFY_GREEN": "verify-green", "FULL_GREEN": "full-green"}
    lines = _bash(script, cwd=tmp_path, env=env).splitlines()
    lanes = [line for line in lines if line.startswith("dev ")]
    assert lanes == [
        f"dev scripts/gates full-{lane} --package standard tree"
        for lane in ("code", "side", "last")
    ]
    assert ("image" in lines) is image
    assert lines[lines.index("record green tree") :] == [
        "record green tree",
        "record verify-green tree",
        "record green.package standard",
        "record verify-green.package standard",
        *(["record full-green tree"] if level == "full" else []),
        "core",
    ]


def test_a_verify_with_nothing_changed_ends_at_once(tmp_path: Path) -> None:
    """QUA-14: the state of the last green verify or full is not tested again; full always runs."""
    project = _project(tmp_path, 'package = "standard"\n', setup=True)
    (project / ".git" / "aquarium").mkdir()
    tree = _git(project, "rev-parse", "HEAD^{tree}")
    (project / ".git" / "aquarium" / "verify-green").write_text(f"{tree}\n", encoding="utf-8")

    done = _gates(project, "verify")

    assert (done.returncode, done.stdout) == (
        0,
        "Nothing changed since the last green verify or full.\n",
    )


@pytest.mark.parametrize(
    ("recorded", "wanted", "less"),
    [
        ("light", "light", False),
        ("light", "standard", True),
        ("standard", "heavy", True),
        ("heavy", "complete", True),
        ("complete", "light", False),
        (None, "standard", False),  # the CI records only the tree; its settings say standard
        (None, "heavy", True),
    ],
)
def test_a_state_tested_with_less_is_tested_again(
    tmp_path: Path, recorded: str | None, wanted: str, *, less: bool
) -> None:
    """QUA-14: `verify --package heavy` after a green `verify --package light` is no empty run."""
    project = _project(tmp_path, 'package = "standard"\n', setup=True)
    green = tmp_path / "green"
    green.write_text(_git(project, "rev-parse", "HEAD^{tree}") + "\n", encoding="utf-8")
    if recorded:
        (tmp_path / "green.package").write_text(f"{recorded}\n", encoding="utf-8")
    rank = re.search(r"^rank\(\) \{ .* \}$", GATES.read_text(encoding="utf-8"), re.M)
    assert rank
    script = (
        f"{rank.group(0)}\n{_function('recorded_base')}\n{_function('tested_with_less')}\n"
        f"if tested_with_less '{green}'; then echo less; else echo enough; fi"
    )
    done = _bash(script, cwd=project, env=GIT_ENV | {"PACKAGE": wanted})

    assert done == ("less\n" if less else "enough\n")


def test_full_says_first_that_it_takes_long() -> None:
    """QUA-14: before it does anything; not for a slice or for what failed."""
    cases = GATES.read_text(encoding="utf-8").split("\ncase ${1:-} in\n", 1)[1]
    full = cases.split("\n  full)\n", 1)[1].split(";;", 1)[0]
    assert full.lstrip().startswith('if [[ -z $PART ]] && ((!FAILED)); then\n      echo "== full')
    assert "up to 15 minutes" in full.split("tree=", 1)[0]
    assert "scripts/gates verify" in full.split("tree=", 1)[0]


@pytest.mark.parametrize("package", ["light", "standard"])
def test_a_package_without_mutation_testing_mutates_nothing(tmp_path: Path, package: str) -> None:
    """QUA-11: `light` and `standard` end the run at once, green."""
    done = _gates(_project(tmp_path, f'package = "{package}"\n', setup=True), "mutation")

    assert done.returncode == 0, done.stderr
    assert f"The test package {package} has no mutation testing" in done.stdout


def test_a_project_never_mutates_everything(tmp_path: Path) -> None:
    """QUA-11: `--all` is the template's own run; a project has no tests/template/."""
    done = _gates(_project(tmp_path, 'package = "heavy"\n', setup=True), "mutation", "--all")

    assert done.returncode == 2
    assert "only the template itself" in done.stderr


def test_a_project_without_an_earlier_state_records_it_and_mutates_nothing(tmp_path: Path) -> None:
    """QUA-11: no green run, no setup commit: not the whole code; the next run compares with now."""
    project = _project(tmp_path, 'package = "heavy"\n', setup=False)

    done = _gates(project, "mutation")

    assert done.returncode == 0, done.stderr
    assert "no earlier state to compare with" in done.stdout
    recorded = (
        (project / ".git" / "aquarium" / "mutation-green").read_text(encoding="utf-8").strip()
    )
    assert recorded == _git(project, "rev-parse", "HEAD^{tree}")


def test_full_failed_runs_only_the_tests_that_failed_in_the_groups_of_full(tmp_path: Path) -> None:
    """QUA-14: after a red `full` and its fix, only what failed runs again, each in its group."""
    script = (
        'profile() { echo standard; }\ndeep() { echo "$1"; }\nHEAVY_WORKERS=2\n'
        'TEST_WORKERS=4\nselected_tests() { shift; echo "pytest ${*:2}"; }\n'
        f"{_function('failed_tests')}\nfailed_tests"
    )
    assert _bash(script, cwd=tmp_path, env=GIT_ENV) == "== no test failed on its last run\n"
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").touch()
    cache = tmp_path / ".pytest_cache" / "v" / "cache"
    cache.mkdir(parents=True)
    failed = {
        "tests/test_a.py::test_x[1]": True,
        "tests/test_a.py::test_y": True,
        "tests/gone.py::test_z": True,  # its file is gone: pytest would refuse the whole run
    }
    (cache / "lastfailed").write_text(json.dumps(failed), encoding="utf-8")
    lines = _bash(script, cwd=tmp_path, env=GIT_ENV).splitlines()
    ids = "tests/test_a.py::test_x[1] tests/test_a.py::test_y"
    assert lines == [
        "== the 2 tests that failed on their last run: in parallel",
        f"pytest -n 4 -m not serial and not heavy {ids}",
        "== ... those with their own serve and browser or a build of the interface, 2 at a time",
        f"pytest -n 2 -m heavy and not serial {ids}",
        "== ... those that need the machine or a shared file for themselves, one at a time",
        f"pytest -m serial {ids}",
    ]


@pytest.mark.texts
def test_a_second_heavy_run_on_the_machine_waits_for_the_first(tmp_path: Path) -> None:
    """QUA-14: every level but `fast` takes one lock of the machine, shared by every project.

    Agents working side by side so never load the machine with several test runs at once (AUT-12).
    """
    if shutil.which("flock") is None:
        pytest.skip("needs flock")
    lock = tmp_path / f"aquarium-gates-heavy-{os.getuid()}.lock"
    script = f"{_function('one_heavy_run')}\none_heavy_run\necho running"
    env = GIT_ENV | {"TMPDIR": str(tmp_path)}
    assert _bash(script, cwd=tmp_path, env=env) == "running\n"
    holder = subprocess.Popen(  # noqa: S603 - flock holds the lock file the gates use
        ["flock", str(lock), "sleep", "1"],  # noqa: S607 - flock from PATH
    )
    try:
        time.sleep(0.2)
        output = _bash(script, cwd=tmp_path, env=env)
    finally:
        holder.wait()
    assert output.splitlines() == [
        "== another check, verify, full or mutation run is going on on this machine:"
        " waiting until it has ended (QUA-14)",
        "running",
    ]
    gates = GATES.read_text(encoding="utf-8")
    cases = gates.split("\ncase ${1:-} in\n", 1)[1]
    branches = dict(re.findall(r"^  ([a-z-]+)\)(.*?);;$", cases, re.M | re.S))
    assert [name for name, body in branches.items() if "one_heavy_run" in body] == [
        "check",
        "verify",
        "full",
        "mutation",
    ]
    # A `check` with nothing to test ends at once, without waiting for the lock.
    assert branches["check"].index("Nothing changed") < branches["check"].index("one_heavy_run")


def test_only_a_whole_green_run_records_the_green_state() -> None:
    """QUA-14: `--failed` runs only what failed; Vitest, audits, image gates may not run."""
    whole = _function("whole_run")
    partial, rest = whole.split("if ((FAILED)); then", 1)[1].split("\n  if inside; then\n", 1)
    assert "record " not in partial
    assert partial.count("exit 0") == 2  # what failed, and a slice
    assert 'record "$GREEN"' in rest


@pytest.mark.parametrize(
    ("ci", "status", "expected"),
    [
        ("", 0, "doctor --space\ndoctor --space\nbuilding\n"),
        ("", 1, "doctor --space\n"),
        ("true", 1, "building\n"),
    ],
)
def test_a_heavy_run_checks_the_room_once_and_stops_without_it(
    tmp_path: Path, ci: str, status: int, expected: str
) -> None:
    """QUA-14: a full disk stops WSL or the Docker VM mid-run, so the room is checked first."""
    (tmp_path / "scripts").mkdir()
    doctor = tmp_path / "scripts" / "doctor"
    doctor.write_text(f'#!/bin/sh\necho "doctor $*"\nexit {status}\n', encoding="utf-8")
    doctor.chmod(0o755)
    script = f"{_function('room')}\nROOM_CHECKED=0\nroom\nROOM_CHECKED=0\nroom\nroom\necho building"
    done = subprocess.run(  # noqa: S603 - bash with a fixed script, a list without shell
        [shutil.which("bash") or "bash", "-c", f"set -euo pipefail\n{script}"],
        cwd=tmp_path,
        env=GIT_ENV | {"CI": ci},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.stdout == expected
    assert (done.returncode == 0) is (status == 0 or bool(ci))
    text = GATES.read_text(encoding="utf-8")
    assert _function("build_image").splitlines()[1] == "  room"
    for level in ("verify", "full"):
        branch = text.split(f"\n  {level})\n", 1)[1].split(";;", 1)[0]
        assert "one_heavy_run && room" in branch
    assert "one_heavy_run\n      room\n" in text.split("\n  mutation)\n", 1)[1]


def test_every_mutation_shard_of_the_ci_is_a_part_the_gates_take() -> None:
    """REL-06: a shard with two digits, such as python-10/12, is no part the gates refuse."""
    pattern = re.search(
        r"\[\[ \$PART =~ \^\((python\|python-[^)]*)\)\$ \]\]", GATES.read_text(encoding="utf-8")
    )
    assert pattern is not None
    workflow = blocks.ROOT / "scripts" / "workflow.py"
    shards = re.findall(r'"((?:python|frontend)-\d+/\d+)"', workflow.read_text(encoding="utf-8"))
    assert shards
    assert [shard for shard in shards if not re.fullmatch(f"(?:{pattern[1]})", shard)] == []


def _collected(*args: str) -> list[str]:
    done = subprocess.run(  # noqa: S603 - fixed pytest call on one test file
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args],
        cwd=blocks.ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return [line for line in done.stdout.splitlines() if "::" in line]


@pytest.mark.texts
def test_the_slices_of_the_short_check_hold_every_test_once() -> None:
    """REL-06: the parts unit-K/N of the CI together run every test, none twice."""
    target = "tests/unit/scripts/test_gates.py"
    whole = _collected(target)
    slices = [_collected(target, "--slice", f"{index}/3") for index in (1, 2, 3)]
    assert all(slices)
    assert sorted(name for part in slices for name in part) == sorted(whole)
