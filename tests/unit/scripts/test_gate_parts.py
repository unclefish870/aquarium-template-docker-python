"""Unit tests for the parts of a run of scripts/gates: what counts as green before (QUA-14)."""

from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import blocks

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

GATES = blocks.ROOT / "scripts" / "gates"
SOURCE = GATES.read_text(encoding="utf-8")
_WITH_COVERAGE = ("quick", "texts", "integration", "programs", "browser", "serial")
PARTS = (
    "static",
    *_WITH_COVERAGE,
    "vitest",
    "audits",
    "history",
    "image",
    "image-run",
    "image-serve",
    "image-storage",
    "image-database",
)
# The functions of the parts, as scripts/gates defines them, with the working copy as the state.
_SECTION = SOURCE.split("# --- The parts of a run", 1)[1].split("\n", 1)[1]
_SECTION = _SECTION.split("\n# The fast gate: every hook", 1)[0]
_HEAD = "\n".join(
    [
        "set -euo pipefail",
        "PACKAGE=${PACKAGE:-standard}",
        next(line for line in SOURCE.splitlines() if line.startswith("rank() {")),
        SOURCE[SOURCE.index("worktree() {") :].split("\n}\n", 1)[0] + "\n}",
        _SECTION,
        "TREE=$(worktree)",
        "trap ended EXIT",
    ]
)
type Run = Callable[..., subprocess.CompletedProcess[str]]


def _environment(**more: str) -> dict[str, str]:
    kept = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "AQUARIUM_"))}
    return kept | {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **more}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A repository with one file of each kind the parts tell apart."""
    for name in (
        "src/app/x.py",
        "docs/faq.md",
        "tests/integration/test_x.py",
        "tests/unit/test_x.py",
        "tests/e2e/run",
        "tests/e2e/storage",
        "uv.lock",
    ):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("one\n", encoding="utf-8")
    subprocess.run(  # noqa: S603 - git with fixed arguments
        ["git", "init", "-q", str(tmp_path)],  # noqa: S607 - git from PATH
        check=True,
        env=_environment(),
    )
    return tmp_path


@pytest.fixture
def run(project: Path) -> Run:
    """Runs a script with the functions of the parts in the repository."""

    def runs(script: str, **more: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 - bash with a fixed script, a list without shell
            [shutil.which("bash") or "bash", "-c", f"{_HEAD}\n{script}"],
            cwd=project,
            env=_environment(LEVEL="2", **more),
            capture_output=True,
            text=True,
            check=False,
        )

    return runs


def _ran(done: subprocess.CompletedProcess[str]) -> bool:
    assert done.returncode == 0, done.stderr
    return "it ran" in done.stdout


def _part(name: str) -> str:
    """A part that keeps an empty coverage, as `tests_with_coverage` does without a test."""
    keeps = f'mkdir -p "$PARTS"; : >"$(part_coverage {name} "$PART_KEY")"'
    return f"work() {{ echo it ran; {keeps}; }}\npart {name} work"


def test_a_green_part_runs_again_only_after_a_change_it_can_depend_on(
    project: Path, run: Run
) -> None:
    """QUA-14: a file the part leaves out changes nothing, any other one runs it again."""
    assert _ran(run(_part("integration")))
    assert not _ran(run(_part("integration")))
    (project / "docs/faq.md").write_text("two\n", encoding="utf-8")
    (project / "tests/unit/test_x.py").write_text("two\n", encoding="utf-8")
    assert not _ran(run(_part("integration")))
    for changed in ("src/app/x.py", "tests/integration/test_x.py", "uv.lock", "a_new_kind.file"):
        (project / changed).write_text("two\n", encoding="utf-8")
        assert _ran(run(_part("integration"))), changed
        assert not _ran(run(_part("integration")))
    (project / "src/app/x.py").unlink()
    assert _ran(run(_part("integration")))


def test_going_back_to_a_state_that_was_green_runs_nothing_again(project: Path, run: Run) -> None:
    source = project / "src/app/x.py"
    assert _ran(run(_part("vitest")))
    source.write_text("two\n", encoding="utf-8")
    assert _ran(run(_part("vitest")))
    source.write_text("one\n", encoding="utf-8")
    assert not _ran(run(_part("vitest")))


def test_a_change_of_one_test_of_the_image_runs_only_that_one_again(
    project: Path, run: Run
) -> None:
    """QUA-14: the tests of the image are parts of their own."""
    names = ("image", "image-run", "image-storage")
    script = "\n".join(_part(name).replace("it ran", f"ran:{name}") for name in names)
    assert run(script).stdout.count("ran:") == 3
    (project / "tests/e2e/run").write_text("two\n", encoding="utf-8")
    again = run(script).stdout
    assert re.findall(r"ran:(\S+)", again) == ["image-run"]


@pytest.mark.parametrize(
    ("first", "second", "runs"),
    [
        ({"PACKAGE": "standard"}, {"PACKAGE": "heavy"}, True),
        ({"PACKAGE": "heavy"}, {"PACKAGE": "standard"}, False),
        ({"RANK": "1"}, {"RANK": "2"}, True),  # `check` has no coverage and fewer examples
        ({"RANK": "2"}, {"RANK": "1"}, False),
        ({"ONLY": "1"}, {"ONLY": ""}, True),  # Aquarium Core's tests were left out
        ({"ONLY": ""}, {"ONLY": "1"}, False),
        ({"ONLY": "1", "ALSO": "a.py"}, {"ONLY": "1", "ALSO": "b.py"}, True),
        ({"NAME": "serial:a.py"}, {"NAME": "serial"}, True),  # one file, then all
        ({"NAME": "serial", "RANK": "1"}, {"NAME": "serial:a.py", "RANK": "1"}, False),
        ({"NAME": "serial"}, {"NAME": "serial:a.py"}, True),  # the coverage of a.py alone
        ({"NAME": "serial:a.py"}, {"NAME": "serial:b.py"}, True),
    ],
)
def test_a_part_that_tested_less_does_not_stand_for_one_that_tests_more(
    run: Run, first: dict[str, str], second: dict[str, str], *, runs: bool
) -> None:
    """QUA-14: level, package, the tests left out and the selection all count."""

    def once(given: dict[str, str]) -> bool:
        script = (
            "LEVEL_RANK=${RANK:-2}\n"
            "if [[ -n ${ONLY:-} ]]; then export AQUARIUM_PROJECT_TESTS_ONLY=1; fi\n"
            "if [[ -n ${ALSO:-} ]]; then export AQUARIUM_CORE_TESTS_ALSO=$ALSO; fi\n"
            f"{_part(given.get('NAME', 'serial'))}"
        )
        return _ran(run(script, **{k: v for k, v in given.items() if k != "NAME"}))

    assert once(first)
    assert once(second) is runs


def test_a_red_part_ends_the_run_and_only_it_and_what_follows_run_again(run: Run) -> None:
    """QUA-14: the run names the red part and the command that goes on; green parts stand."""
    script = (
        'begin_times "scripts/gates full"\n'
        "one() { echo one ran; }\ntwo() { echo two ran; [[ $RED == 0 ]]; echo after; }\n"
        "three() { echo three ran; }\npart vitest one\npart static two\npart history three"
    )
    red = run(script, RED="1")
    assert red.returncode != 0
    assert "after" not in red.stdout  # the first failing command ends the part
    assert "three ran" not in red.stdout
    assert "== red: static. After the fix run scripts/gates full again" in red.stdout
    assert re.search(r"^ +\d+ s  green +vitest$", red.stdout, re.M)
    assert re.search(r"^ +\d+ s  red +static$", red.stdout, re.M)
    green = run(script, RED="0")
    assert green.returncode == 0, green.stderr
    assert "one ran" not in green.stdout
    assert "two ran" in green.stdout and "three ran" in green.stdout
    assert re.search(r"^ +0 s  before +vitest$", green.stdout, re.M)


def test_a_part_whose_files_changed_while_it_ran_is_not_recorded(project: Path, run: Run) -> None:
    done = run("work() { echo two >src/app/x.py; }\npart vitest work")
    assert "files changed while the gates ran" in done.stdout
    assert _ran(run(_part("vitest")))
    assert (project / "src/app/x.py").read_text(encoding="utf-8") == "two\n"


def test_an_audit_of_outside_sources_is_green_for_a_day(project: Path, run: Run) -> None:
    """SEC-13: new advisories appear without a change here."""
    assert _ran(run(_part("audits")))
    assert not _ran(run(_part("audits")))
    record = project / ".git/aquarium/parts/audits"
    *rest, when = record.read_text(encoding="utf-8").split()
    assert abs(int(when) - time.time()) < 60
    record.write_text(" ".join([*rest, str(int(when) - 86_401)]) + "\n", encoding="utf-8")
    assert _ran(run(_part("audits")))


def test_a_part_whose_coverage_is_gone_runs_again(project: Path, run: Run) -> None:
    """QUA-10: the limit adds up the coverage of all parts."""
    assert _ran(run(_part("quick")))
    for kept in (project / ".git/aquarium/parts").glob("coverage-quick-*"):
        kept.unlink()
    assert _ran(run(_part("quick")))


def test_the_limit_adds_up_only_the_coverage_of_these_files(run: Run) -> None:
    """QUA-10: the coverage a part left on another state gives nothing."""
    limit = SOURCE[SOURCE.index("coverage_limit() {") :].split("\n}\n", 1)[0] + "\n}"
    script = "\n".join(
        [
            limit,
            'coverage() { echo "$@"; }',
            "coverage_limits() { return 0; }",
            "CORE=x",
            'mkdir -p "$PARTS"',
            "for name in quick browser; do",
            'echo x >"$(part_coverage $name "$(part_key $name)")"; done',
            # The quick tests read it, the browser tests do not.
            "echo x >tests/integration/test_x.py",
            "TREE=$(worktree)",
            "coverage_limit 1 quick browser",
        ]
    )
    done = run(script)
    assert done.returncode == 0, done.stderr
    combined = next(line for line in done.stdout.splitlines() if line.startswith("combine"))
    assert "coverage-browser-" in combined
    assert "coverage-quick-" not in combined


def test_the_lanes_show_their_output_and_a_red_one_makes_the_run_red(run: Run) -> None:
    """QUA-14: every lane runs to its end; one that is red is not lost."""
    script = (
        'begin_times "scripts/gates full"\nbad() { echo bad ran; false; }\n'
        "good() { sleep 0.3; echo good ran; }\n"
        "begin_lane a part vitest bad\nbegin_lane b part history good\n"
        "if end_lanes; then echo all green; else echo one red; exit 1; fi"
    )
    done = run(script)
    assert done.returncode == 1
    assert (
        done.stdout.index("bad ran") < done.stdout.index("good ran") < done.stdout.index("one red")
    )
    assert "== red: vitest." in done.stdout


def test_a_run_that_is_stopped_stops_its_lanes(project: Path) -> None:
    """QUA-14: nothing goes on in the background after Ctrl+C or the end of the agent's command."""
    script = "begin_lane a sleep 60\nbegin_lane b sleep 61\necho started\nend_lanes"
    process = subprocess.Popen(  # noqa: S603 - bash with a fixed script, a list without shell
        [shutil.which("bash") or "bash", "-c", f"{_HEAD}\n{script}"],
        cwd=project,
        env=_environment(),
        stdout=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    with process.stdout:
        assert process.stdout.readline() == "started\n"
        begin = time.monotonic()
        process.terminate()
        assert process.wait(timeout=20) == 130
    assert time.monotonic() - begin < 20


def _lists(function: str, part: str) -> list[str]:
    done = subprocess.run(  # noqa: S603 - bash with a fixed script, a list without shell
        [shutil.which("bash") or "bash", "-c", f"{_HEAD}\n{function} {part}"],
        cwd=blocks.ROOT,
        env=_environment(),
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.split()


def test_every_part_is_known_and_leaves_out_only_files_there_are() -> None:
    """QUA-14: a list that no longer fits the files would quietly say less than it means."""
    called = set(
        re.findall(r"^\s*(?:LEVEL_RANK=1 )?(?:part|group|part_of_change) ([a-z-]+)", SOURCE, re.M)
    )
    steps = {step for line in re.findall(r"steps='([^']+)'", SOURCE) for step in line.split()}
    # `pruned` reads everything the template has; a project has no such part.
    assert (called | steps) - {"pruned"} == set(PARTS)
    names = blocks.files()
    missing = set()
    for part in PARTS:
        for glob in {*_lists("leaves_out", part), *_lists("keeps", part)}:
            pattern = re.compile(re.escape(glob).replace(r"\*", ".*"))
            if not any(pattern.fullmatch(name) for name in names):
                missing.add(glob)
    # What only the template has, or a project takes out with a block.
    may_miss = {"maintaining/*", "chat/*", "scripts/maintain/*", "tests/template/*"}
    may_miss |= {".agents/*", ".claude/*", ".cursor/*", ".gemini/*", ".github/*"}
    may_miss |= {".github/instructions/*"}  # the hints for one of the AI tools
    may_miss |= {"tests/e2e/database"}
    assert missing <= may_miss
    if blocks.TEMPLATE:
        assert missing == set()


def _tables_of_the_parts(document: str) -> list[list[str]]:
    """The first column of every table of the document that has a row for the part `static`."""
    tables = re.findall(r"(?:^\|.*\n)+", document + "\n", re.M)
    rows = [re.findall(r"^\| `([a-z-]+)` \|(?=.*\S.*\|.*\S.*\|)", table, re.M) for table in tables]
    return [names for names in rows if "static" in names]


def test_the_document_says_of_every_part_when_it_runs() -> None:
    """QUA-14: a part without a row in docs/development.md would be a test without a place."""
    document = (blocks.ROOT / "docs" / "development.md").read_text(encoding="utf-8")
    parts = [part for part in PARTS if part != "image-database" or _has_databases()]
    tables = _tables_of_the_parts(document)
    assert tables  # one, or one for each language of the documents
    for names in tables:
        assert sorted(names) == sorted([*parts, *(["pruned"] if blocks.TEMPLATE else [])])


def _has_databases() -> bool:
    return (blocks.ROOT / "tests" / "e2e" / "database").is_file()


def test_a_part_without_a_place_in_the_table_is_found() -> None:
    """QUA-14: neither a part nobody names nor a row that says nothing counts."""
    table = "| Part | Holds | When |\n| --- | --- | --- |\n| `static` | the hooks | always |\n"
    assert _tables_of_the_parts(f"text\n\n{table}| `quick` | |\n\n| `fast` | a | b |\n") == [
        ["static"]
    ]
    assert _tables_of_the_parts("| `quick` | the tests | always |\n") == []


def _watched(*tests: Path, leaves_out: str, keeps: str = "") -> subprocess.CompletedProcess[str]:
    """Runs test files as a part of the gates that leaves out some files."""
    return subprocess.run(  # noqa: S603 - fixed pytest call on the given test files
        [
            *(sys.executable, "-m", "pytest", "-q", "-p", "conftest", "-p", "no:cacheprovider"),
            *("-c", str(blocks.ROOT / "pyproject.toml"), "--rootdir", str(blocks.ROOT)),
            *map(str, tests),
        ],
        cwd=blocks.ROOT,
        env=_environment(AQUARIUM_PART_LEAVES_OUT=leaves_out, AQUARIUM_PART_KEEPS=keeps),
        capture_output=True,
        text=True,
        check=False,
    )


def test_a_test_that_reads_a_file_its_part_leaves_out_fails(tmp_path: Path) -> None:
    """QUA-14: tests/conftest.py watches the reads, so the lists of scripts/gates stay true."""
    test = tmp_path / "test_reads.py"
    test.write_text(
        "from pathlib import Path\n\nimport pytest\n\n"
        f"ROOT = Path({str(blocks.ROOT)!r})\n\n\n"
        "@pytest.fixture(scope='module')\ndef shared():\n"
        "    return (ROOT / 'docs' / 'cli.md').read_text()\n\n\n"
        "def test_docs():\n    (ROOT / 'src' / '..' / 'docs' / 'faq.md').read_text()\n\n\n"
        "def test_shared(shared):\n    pass\n\n\n"
        "def test_elsewhere(tmp_path, monkeypatch):\n    monkeypatch.chdir(tmp_path)\n"
        "    Path('docs').mkdir()\n    Path('docs/faq.md').write_text('')\n\n\n"
        "def test_kept():\n    (ROOT / 'docs' / 'installation.md').read_text()\n\n\n"
        "def test_other():\n    (ROOT / 'pyproject.toml').read_text()\n",
        encoding="utf-8",
    )
    imports = tmp_path / "test_imports.py"
    imports.write_text(
        f"from pathlib import Path\n\nPath({str(blocks.ROOT / 'docs' / 'data.md')!r}).read_text()\n"
        "\n\ndef test_import():\n    pass\n",
        encoding="utf-8",
    )
    done = _watched(test, imports, leaves_out="docs/* *.md", keeps="docs/installation.md")
    for name in ("faq", "cli", "data"):
        said = f"docs/{name}.md, which its part of scripts/gates leaves out"
        assert said in done.stdout, done.stdout
    assert "6 passed" in done.stdout and "3 errors" in done.stdout, done.stdout


def test_what_a_script_imports_counts_only_for_the_tests_that_import_it(tmp_path: Path) -> None:
    """QUA-14: `scripts/gates full` collects every test for `serial`, also those of the scripts."""
    script = tmp_path / "test_script.py"
    script.write_text("import finish\n\n\ndef test_script():\n    assert finish\n", "utf-8")
    other = tmp_path / "test_other.py"
    other.write_text("def test_other():\n    pass\n", encoding="utf-8")
    done = _watched(script, other, leaves_out="scripts/*")
    assert "scripts/setup.py" in done.stdout, done.stdout  # what scripts/finish.py imports
    assert re.search(r"\b2 passed\b.*\b1 error\b", done.stdout), done.stdout


def test_vitest_and_the_audits_leave_out_nothing_they_name() -> None:
    """QUA-14: nothing watches what they read, so their sources say it."""
    vitest = [*(blocks.ROOT / "frontend").glob("*.ts")]
    for folder in ("build", "src", "tests"):
        for kind in ("*.ts", "*.js", "*.vue"):
            vitest += (blocks.ROOT / "frontend" / folder).rglob(kind)
    exceptions = [
        blocks.ROOT / name
        for name in (
            *("config/build/audit_exceptions.toml", "scripts/python_audit.py", "scripts/vue.py"),
        )
    ]
    for part, sources in (("vitest", vitest), ("audits", exceptions)):
        named = {
            name
            for source in sources
            for name in re.findall(
                r"[\"'](?:\.\./)*([\w.-]+/[\w./-]+)[\"']", source.read_text("utf-8")
            )
            if (blocks.ROOT / name).is_file()
        }
        assert named, part
        left_out = {
            name
            for name in named
            if any(fnmatch.fnmatchcase(name, one) for one in _lists("leaves_out", part))
        }
        kept = _lists("keeps", part)
        assert [
            name for name in left_out if not any(fnmatch.fnmatchcase(name, one) for one in kept)
        ] == [], part
