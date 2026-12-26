"""The code holds no facts beyond those its register names, each with its reason (DAT-15).

scripts/facts_in_code.py finds the fixed collections at module level in `src/app` and the functions
that read a file as JSON, YAML, CSV or TOML; config/build/facts_in_code.toml says of each why it is
there. Here both are compared, and each check is shown to find what it is for.
"""

import ast
import shutil
from pathlib import Path

import pytest

import facts_in_code
from blocks import ROOT
from facts_in_code import CORE_ADR, REGISTER, Entry, Find

MODULE = "src/app/modules/invoices/domain/rates.py"
ADR = "docs/adr/0007-rates-in-code.md"
RATES = Find(MODULE, "RATES")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A small project with a module of its own that keeps a list of facts in its code."""
    for name, text in {
        "config/build/blocks.toml": '[core]\nfiles = ["src/app/platform/**"]\n'
        '[project]\nfiles = ["src/app/modules/invoices/**"]\n',
        str(REGISTER): "# the register\n",
        MODULE: 'RATES = {"DE": 19, "AT": 20}\n',
        "src/app/platform/sizes.py": '_UNITS = ("B", "KB")\n',
        ADR: "# ADR 0007: The rates in the code\n\nRelated: DAT-15\n",
        "docs/adr/0008-other.md": "# ADR 0008: Another decision\n",
    }.items():
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return tmp_path


def _problems(root: Path, *entries: Entry) -> list[str]:
    units = Entry("src/app/platform/sizes.py", ("_UNITS",), "logic", "the code divides by them")
    return facts_in_code.problems(root, facts_in_code.find(root), (units, *entries))


def _entry(kind: str, adr: str | None = None, *, path: str = MODULE, name: str = "RATES") -> Entry:
    return Entry(path, (name,), kind, "why it is there", adr)


@pytest.mark.texts
def test_every_fact_in_the_code_has_its_entry_and_every_entry_its_fact() -> None:
    """DAT-15: a new list of facts goes into the database, or its entry says why it is logic."""
    found = facts_in_code.find(ROOT)
    assert facts_in_code.problems(ROOT, found, facts_in_code.load(ROOT)) == []


def test_a_new_list_of_facts_is_found(project: Path) -> None:
    """DAT-15: without an entry the check fails, with one it passes."""
    (problem,) = _problems(project)
    assert problem.startswith(f"{RATES} holds facts")
    assert _problems(project, _entry("logic")) == []


def test_an_entry_without_a_find_is_red(project: Path) -> None:
    """DAT-15: what the code no longer has leaves the register."""
    (problem,) = _problems(project, _entry("logic"), _entry("logic", name="GONE"))
    assert "GONE has an entry, but the code no longer has it" in problem


def test_an_entry_listed_twice_is_red(project: Path) -> None:
    """DAT-15: a find has one kind and one reason."""
    assert _problems(project, _entry("logic"), _entry("pending")) == [f"{RATES} is listed twice"]


@pytest.mark.parametrize("kind", ["exception", "user"])
@pytest.mark.parametrize(
    ("adr", "problem"),
    [
        (None, "needs its adr"),
        ("docs/adr/0009-missing.md", "is no file below docs/adr/"),
        ("docs/README.md", "is no file below docs/adr/"),
        ("docs/adr/0008-other.md", "does not name DAT-15"),
        (CORE_ADR, "are no pattern"),
    ],
)
def test_both_ways_need_a_decision_record_of_their_own(
    project: Path, kind: str, adr: str | None, problem: str
) -> None:
    """DAT-15: an exception and the user's instruction stand in an ADR that names the rule."""
    (found,) = _problems(project, _entry(kind, adr))
    assert problem in found
    assert _problems(project, _entry(kind, ADR)) == []


@pytest.mark.parametrize(
    ("entry", "problem"),
    [
        (_entry("allowed"), "unknown kind 'allowed'"),
        (Entry(MODULE, ("RATES",), "logic", " "), "needs a reason"),
        (_entry("logic", ADR), "only the kinds exception and user have an adr"),
    ],
)
def test_a_wrong_entry_is_named(project: Path, entry: Entry, problem: str) -> None:
    """DAT-15: every entry has a known kind and its reason."""
    (found,) = _problems(project, entry)
    assert problem in found


@pytest.mark.parametrize("kind", ["user", "pending"])
def test_aquarium_core_has_neither_instructions_nor_open_finds(project: Path, kind: str) -> None:
    """DAT-15: whatever the user says, Aquarium Core and its blocks keep their data in databases."""
    core = _entry(kind, ADR if kind == "user" else None, path="src/app/platform/sizes.py")
    core = Entry(core.path, ("_UNITS",), core.kind, core.reason, core.adr)
    problems = facts_in_code.problems(project, {core.finds[0]: True}, [core])
    assert problems == [f"{core.path}: _UNITS: a file of Aquarium Core is never {kind!r}"]


def test_an_exception_of_aquarium_core_is_named_in_its_record(project: Path) -> None:
    """DAT-15: ADR 0004 names the file; a project does not have the record (SET-04)."""
    core = Entry("src/app/platform/sizes.py", ("_UNITS",), "exception", "why", CORE_ADR)
    found = {core.finds[0]: True}
    assert facts_in_code.problems(project, found, [core]) == []
    record = project / CORE_ADR
    record.parent.mkdir(parents=True)
    record.write_text("| Another | `src/app/platform/volumes.py` |", encoding="utf-8")
    assert "does not name the file" in facts_in_code.problems(project, found, [core])[0]
    record.write_text("| Sizes | `src/app/platform/sizes.py` |", encoding="utf-8")
    assert facts_in_code.problems(project, found, [core]) == []


def test_an_update_enters_what_the_project_already_has_as_pending(project: Path) -> None:
    """DAT-15, REL-12: the project's own finds stay green after the step, a new one is red."""
    added = facts_in_code.as_pending(project)
    assert MODULE in added
    assert "sizes.py" not in added  # a find in Aquarium Core is no work of the project
    with (project / REGISTER).open("a", encoding="utf-8") as register:
        register.write(added)
    entries = facts_in_code.load(project)
    assert [(one.finds, one.kind) for one in entries] == [((RATES,), "pending")]
    assert _problems(project, *entries) == []
    assert facts_in_code.as_pending(project) == ""
    with (project / MODULE).open("a", encoding="utf-8") as module:
        module.write('CITIES = ["Berlin"]\n')
    (problem,) = _problems(project, *entries)
    assert problem.startswith(f"{MODULE}: CITIES holds facts")


@pytest.mark.parametrize(
    "text",
    [
        'path = "a.py"\nnames = ["A"]\nkind = "logic"',
        'path = "a.py"\nnames = []\nkind = "logic"\nreason = "r"',
        'path = "a.py"\nnames = "A"\nkind = "logic"\nreason = "r"',
        'path = "a.py"\nnames = ["A"]\nkind = "logic"\nreason = "r"\nnote = "n"',
    ],
)
def test_an_entry_needs_its_fields(project: Path, text: str) -> None:
    """DAT-15: a malformed entry is refused with its number."""
    (project / REGISTER).write_text(f"[[fact]]\n{text}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="entry 1: needs path, names, kind and reason"):
        facts_in_code.load(project)


@pytest.mark.parametrize(
    "code",
    [
        'X = {"jpg": "image/jpeg"}',
        'X: Final[tuple[str, ...]] = ("a", "b")',
        'X = [one for one in "ab"]',
        'X = frozenset({"a"})',
        'X = MappingProxyType({"a": 1})',
        "X = types.MappingProxyType(dict(a=1))",
        'X = tuple(sorted(("b", "a")))',
        'X = "de at ch".split()',
        'X = """de\nat""".splitlines()',
        'X = """\nde\nat\n""".strip().splitlines()',
        'X = dict.fromkeys(("a", "b"), 0)',
        'X = collections.ChainMap({"a": 1})',
        'X = ("a",) + OTHER',
        'X = ("a",) if DEV else ()',
        'X, Y = ("a",), 1',
        'X = ()\nX += ("a",)',
        'X = {}\nX["jpg"] = "image/jpeg"',
        'X = []\nX.append("a")',
        'if DEV:\n    X = ["a"]',
        'try:\n    X = ["a"]\nexcept OSError:\n    pass',
    ],
)
def test_a_fixed_collection_is_found_however_it_is_written(code: str) -> None:
    """DAT-15: another way to write a list of facts does not hide it."""
    assert facts_in_code.collections_in(ast.parse(code)).get("X") is True


@pytest.mark.parametrize(
    "code",
    ["X = {}", "X = []", "X = ()", "X = set()", "X = defaultdict(list)", "X = deque(maxlen=5)"],
)
def test_an_empty_collection_needs_no_entry(code: str) -> None:
    """DAT-15: what is empty in the code holds no fact; an entry of it is no mistake either."""
    assert facts_in_code.collections_in(ast.parse(code)) == {"X": False}


@pytest.mark.parametrize(
    "code",
    [
        'X = "a"',
        "X = compile()",
        'X = registry.set("a")',
        "X = OTHER.split()",
        '__all__ = ["A"]',
        'def f():\n    x = ["a"]',
        'class A:\n    x = ["a"]',
    ],
)
def test_what_is_no_collection_of_the_module_is_not_found(code: str) -> None:
    """DAT-15: the names a module exports, and what the review looks for, are no finds."""
    assert facts_in_code.collections_in(ast.parse(code)) == {}


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("from app.platform.files import read_json\ndef f(p):\n    return read_json(p)", "f()"),
        ("import yaml\nclass A:\n    def f(self, p):\n        return yaml.safe_load(p)", "A.f()"),
        ("from csv import DictReader as rows\ndef f(p):\n    return list(rows(p))", "f()"),
        (
            "from app.platform.files import parse_json\n"
            "def f(p):\n    def g():\n        return p.read_text()\n    return parse_json(g())",
            "f()",
        ),
        (
            "import json\ndef f(p):\n    with open(p) as x:\n        return json.loads(x.read())",
            "f()",
        ),
        ("import json\nX = json.loads('[1]')", "<module>()"),
        ("import json\nRAW = '[1]'\ndef f():\n    return json.loads(s=RAW)", "f()"),
        ("import yaml\ndef f(p):\n    return yaml.full_load(p)", "f()"),
        (
            "import json\ndef _raw(p):\n    return p.read_text()\n"
            "def f(p):\n    return json.loads(_raw(p))",
            "f()",
        ),
        (
            "from app.platform.files import parse_json\nclass A:\n    def f(self):\n"
            "        with self._area.read('x.json') as x:\n            return parse_json(x.read())",
            "A.f()",
        ),
    ],
)
def test_a_function_that_reads_a_file_of_facts_is_found(code: str, name: str) -> None:
    """DAT-15: a JSON, YAML, CSV or TOML file a module reads itself is no way around the rule."""
    assert facts_in_code.readers_in(ast.parse(code)) == {name}


@pytest.mark.parametrize(
    "code",
    [
        "from app.platform.files import parse_json\ndef f(row):\n    return parse_json(row.value)",
        "def f(p):\n    return p.read_text()",
    ],
)
def test_what_the_program_was_given_is_no_reading_place(code: str) -> None:
    """DAT-15: a value of the database or of a request, or a plain text, is no file of facts."""
    assert facts_in_code.readers_in(ast.parse(code)) == set()


def test_the_command_checks_and_enters(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """DAT-15: what an agent calls in the step of an update."""
    monkeypatch.setattr(facts_in_code, "ROOT", project)
    shutil.rmtree(project / "src/app/platform")
    assert facts_in_code.main(["check"]) == 1
    assert facts_in_code.main(["pending"]) == 0
    assert facts_in_code.main(["check"]) == 0
    assert facts_in_code.main([]) == 2
    assert "1 entries added" in capsys.readouterr().out
