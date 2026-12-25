#!/usr/bin/env python3
"""Finds the facts the code of the program may hold and compares them with their register (DAT-15).

Database first: what the program needs to know lives in its internal databases. Two things in
`src/app` can break that unseen, and this module finds both:

- a **fixed collection**: a `dict`, `list`, `tuple` or `set` with content at module level, however
  it is written (a display, a comprehension, a call such as `frozenset(...)`, a string that is
  split, or a collection that is filled after it was made),
- a **reading place**: a function that reads a file as JSON, YAML, CSV or TOML.

Every find has its entry in `config/build/facts_in_code.toml`, with its kind and its reason. The
structural test `tests/structure/test_facts_in_code.py` fails for a find without an entry and for
an entry without a find.

Not found, and left to the review (DAT-15): facts in a class, in an `Enum` or inside a function,
a collection made by a function of the program's own, and a file that one module reads and another
one takes apart.
Not looked at: `__all__`, which is Python's list of a module's names, the migrations, which are
history, and `platform/files.py`, the one place that reads the formats for all others. An empty
collection holds no fact: it needs no entry and may have one.

`scripts/facts_in_code.py pending` enters what is found in the project's own files and has no
entry yet as `pending`. It is a step of the update that brings the test to an existing project
(REL-12) and is never used for new code.
"""

from __future__ import annotations

import ast
import sys
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import prune

ROOT = Path(__file__).resolve().parents[1]
REGISTER = Path("config/build/facts_in_code.toml")
SOURCE = Path("src/app")
# The record of Aquarium Core's own exceptions. A project does not have the file (SET-04).
CORE_ADR = "docs/decisions/0004-exceptions-of-aquarium-core-to-database-first.md"
PROJECT_ADRS = "docs/adr/"
RULE = "DAT-15"
KINDS = frozenset({"logic", "exception", "user", "pending"})
RECORDED = frozenset({"exception", "user"})
COMMANDS = "src/app/catalog/commands.py"
# The files of Aquarium Core a project writes its own code into: its commands, and the tables of
# its own reference data (DAT-09).
SHARED = frozenset({COMMANDS, "src/app/platform/reference/models.py"})
READS_THE_FORMATS = "src/app/platform/files.py"

_FIELDS = frozenset({"path", "names", "kind", "reason"})
_DISPLAYS = (ast.Dict, ast.List, ast.Tuple, ast.Set)
_COMPREHENSIONS = (ast.DictComp, ast.ListComp, ast.SetComp)
_MAKERS = frozenset(
    {
        "ChainMap",
        "Counter",
        "MappingProxyType",
        "OrderedDict",
        "UserDict",
        "UserList",
        "defaultdict",
        "deque",
        "dict",
        "fromkeys",
        "frozenset",
        "list",
        "set",
        "sorted",
        "tuple",
    }
)
# Where a maker may be called on: `collections.deque`, `dict.fromkeys`; `registry.set(...)` is none.
_HOLDERS = frozenset({"builtins", "collections", "dict", "types"})
_SPLITTERS = frozenset({"split", "splitlines"})
_TRIMMERS = frozenset({"encode", "lower", "lstrip", "replace", "rstrip", "strip", "upper"})
_FILLERS = frozenset({"add", "append", "appendleft", "extend", "insert", "setdefault", "update"})
_FILES = "app.platform.files."
_YAML_LOADERS = tuple(
    f"{kind}load{many}" for kind in ("", "full_", "safe_", "unsafe_") for many in ("", "_all")
)
# What reads a file of a format, whatever it is given.
_READERS = frozenset(
    {
        *(f"{_FILES}read_{one}" for one in ("csv", "json", "toml", "yaml")),
        *(f"yaml.{one}" for one in _YAML_LOADERS),
        "csv.DictReader",
        "csv.reader",
        "json.load",
        "tomllib.load",
    }
)
# What reads a text: a find only where the same function reads the text from a file or the text
# stands in the code. What came from a request, a tool or a database is no place of the program.
_PARSERS = frozenset(
    {
        *(f"{_FILES}{one}" for one in ("decode_json", "parse_json", "parse_received_json")),
        "json.loads",
        "tomllib.loads",
    }
)
_OPENERS = frozenset({"open", "read_bytes", "read_text"})
# The working data's own way to a file (ARC-14): `area.read(...)`.
_AREAS = frozenset({"area", "areas", "_area", "_areas"})


@dataclass(frozen=True, slots=True, order=True)
class Find:
    """A place in the code.

    Attributes:
        path: The file, from the root of the repository.
        name: The name of the collection, or the function that reads, as `Class.method()`; the
            module itself is `<module>()`.
    """

    path: str
    name: str

    def __str__(self) -> str:
        """The place as the messages name it."""
        return f"{self.path}: {self.name}"


@dataclass(frozen=True, slots=True)
class Entry:
    """An entry of the register: the finds of one file that share a kind and a reason."""

    path: str
    names: tuple[str, ...]
    kind: str
    reason: str
    adr: str | None = None

    @property
    def finds(self) -> tuple[Find, ...]:
        """The finds the entry stands for."""
        return tuple(Find(self.path, name) for name in self.names)


# ---- the finds -------------------------------------------------------------------------------


def collections_in(tree: ast.Module) -> dict[str, bool]:
    """The collections at the module level of a file, by name: whether they hold something."""
    found: dict[str, bool] = {}
    for node in _module_level(tree.body):
        for name, filled in _made(node):
            found[name] = found.get(name, False) or filled
        filled_later = _filled(node)
        if filled_later in found:
            found[filled_later] = True
    found.pop("__all__", None)
    return found


def _module_level(nodes: Iterable[ast.stmt]) -> Iterator[ast.stmt]:
    """Every statement that runs at the import, those below `if`, `for`, `try` and `with` too."""
    for node in nodes:
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for part in ("body", "orelse", "finalbody"):
            yield from _module_level(getattr(node, part, []))
        for inner in (*getattr(node, "handlers", []), *getattr(node, "cases", [])):
            yield from _module_level(inner.body)


def _made(node: ast.stmt) -> Iterator[tuple[str, bool]]:
    """The names a statement gives a collection, and whether it holds something."""
    if isinstance(node, ast.Assign):
        targets, value = node.targets, node.value
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)) and node.value is not None:
        targets, value = [node.target], node.value
    else:
        return
    pairs = [(target, value) for target in targets]
    for target, given in pairs:
        if isinstance(target, ast.Tuple) and isinstance(given, ast.Tuple):
            pairs += zip(target.elts, given.elts, strict=False)
        elif isinstance(target, ast.Name) and (filled := _holds(given)) is not None:
            yield target.id, filled


def _holds(value: ast.expr) -> bool | None:
    """Whether a collection holds something; `None` when the value is no collection."""
    if isinstance(value, _DISPLAYS):
        return bool(value.keys if isinstance(value, ast.Dict) else value.elts)
    if isinstance(value, _COMPREHENSIONS):
        return True
    if isinstance(value, ast.BinOp):
        return _either(value.left, value.right)
    if isinstance(value, ast.IfExp):
        return _either(value.body, value.orelse)
    if isinstance(value, ast.Call):
        return _called(value)
    return None


def _either(*values: ast.expr) -> bool | None:
    held = [holds for holds in map(_holds, values) if holds is not None]
    return any(held) if held else None


def _called(call: ast.Call) -> bool | None:
    """`_holds` for a call: one that makes a collection, or one that splits a text of the code."""
    if isinstance(call.func, ast.Attribute):
        name, holder = call.func.attr, call.func.value
        if name in _SPLITTERS and _is_text(holder):
            return True
        if not (isinstance(holder, ast.Name) and holder.id in _HOLDERS):
            return None
    else:
        name = getattr(call.func, "id", "")
    if name not in _MAKERS:
        return None
    # `defaultdict(list)` and `deque(maxlen=5)` are empty, `dict(jpg="image/jpeg")` is not
    given = call.args[1:] if name == "defaultdict" else call.args
    named = [one for one in call.keywords if one.arg not in {"key", "maxlen", "reverse"}]
    return bool(named) or any(_holds(one) is not False for one in given)


def _is_text(value: ast.expr) -> bool:
    """Whether a value is a text of the code, also one with methods on it, such as `.strip()`."""
    if (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Attribute)
        and value.func.attr in _TRIMMERS
    ):
        return _is_text(value.func.value)
    return isinstance(value, ast.JoinedStr) or (
        isinstance(value, ast.Constant) and isinstance(value.value, str | bytes)
    )


def _filled(node: ast.stmt) -> str:
    """The collection a statement at module level puts something into, or an empty string."""
    target: ast.expr | None = None
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Subscript):
        target = node.targets[0].value
    elif (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and node.value.func.attr in _FILLERS
    ):
        target = node.value.func.value
    return target.id if isinstance(target, ast.Name) else ""


def readers_in(tree: ast.Module) -> set[str]:
    """The functions of a file that read a file as JSON, YAML, CSV or TOML.

    Also one that takes apart what another function of the same file reads, and one that takes
    apart a text of the code.
    """
    names, texts = _imported(tree), _texts(tree)
    calls: dict[str, set[str]] = {}
    called: dict[str, set[str]] = {}
    for owner, call in _calls(tree, ()):
        dotted = _dotted(call.func, names)
        holder, _, short = dotted.rpartition(".")
        found = calls.setdefault(owner, set())
        if dotted in _READERS:
            found.add("reads")
        elif dotted in _PARSERS:
            given = [*call.args, *(one.value for one in call.keywords)]
            in_code = any(
                _is_text(one) or (isinstance(one, ast.Name) and one.id in texts) for one in given
            )
            found.add("reads" if in_code else "parses")
        elif short in _OPENERS or (short == "read" and holder.rpartition(".")[2] in _AREAS):
            found.add("opens")
        elif holder in {"", "self", "cls"}:
            called.setdefault(owner, set()).add(short)
    opening = {owner[:-2].rpartition(".")[2] for owner, found in calls.items() if "opens" in found}
    return {
        owner
        for owner, found in calls.items()
        if "reads" in found
        or ("parses" in found and ("opens" in found or called.get(owner, set()) & opening))
    }


def _texts(tree: ast.Module) -> set[str]:
    """The names a file gives a text at module level."""
    return {
        target.id
        for node in _module_level(tree.body)
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value and _is_text(node.value)
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name)
    }


def _imported(tree: ast.Module) -> dict[str, str]:
    """What each imported name of a file stands for."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names |= {one.asname or one.name: f"{node.module}.{one.name}" for one in node.names}
        elif isinstance(node, ast.Import):
            names |= {one.asname: one.name for one in node.names if one.asname}
    return names


def _dotted(func: ast.expr, names: dict[str, str]) -> str:
    """The full name of a called function; `?` stands for what is no name."""
    if isinstance(func, ast.Name):
        return names.get(func.id, func.id)
    if isinstance(func, ast.Attribute):
        return f"{_dotted(func.value, names)}.{func.attr}"
    return "?"


def _calls(node: ast.AST, inside: tuple[str, ...]) -> Iterator[tuple[str, ast.Call]]:
    """Every call with the function it stands in; a function within one counts to the outer one."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.Call):
            yield f"{'.'.join(inside) or '<module>'}()", child
        within = inside
        in_function = bool(inside) and not isinstance(node, (ast.Module, ast.ClassDef))
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not (
            in_function
        ):
            within = (*inside, child.name)
        yield from _calls(child, within)


def find(root: Path) -> dict[Find, bool]:
    """Every find below `src/app`, and whether it needs an entry: an empty collection needs none."""
    found: dict[Find, bool] = {}
    folders = [folder / SOURCE.relative_to("src") for folder in prune.source_folders(root)]
    for file in sorted(path for folder in folders for path in folder.rglob("*.py")):
        path = file.relative_to(root).as_posix()
        if "migrations" in file.parts or path == READS_THE_FORMATS:
            continue
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=path)
        found |= {Find(path, name): filled for name, filled in collections_in(tree).items()}
        found |= {Find(path, name): True for name in readers_in(tree)}
    return found


# ---- the register ----------------------------------------------------------------------------


def load(root: Path) -> tuple[Entry, ...]:
    """Reads the register of a repository.

    Raises:
        ValueError: An entry does not have the fields it needs; the message names it.
    """
    given = tomllib.loads((root / REGISTER).read_text(encoding="utf-8")).get("fact", [])
    entries = []
    for number, one in enumerate(given, 1):
        names = one.get("names")
        texts = [value for key, value in one.items() if key != "names"]
        if (
            set(one) - {"adr"} != _FIELDS
            or not isinstance(names, list)
            or not names
            or not all(isinstance(text, str) for text in (*texts, *names))
        ):
            message = (
                f"entry {number}: needs path, names, kind and reason, and adr where it has one"
            )
            raise ValueError(message)
        entries.append(Entry(**one | {"names": tuple(names)}))
    return tuple(entries)


def problems(root: Path, found: dict[Find, bool], entries: Iterable[Entry]) -> list[str]:
    """What is wrong between the code and the register, each named; empty when both agree.

    Args:
        root: The repository, for its decision records and the owners of its files.
        found: The finds and whether they need an entry (`find`).
        entries: The register (`load`).
    """
    manifest = prune.load_manifest(root)
    wrong, listed = [], set[Find]()
    for entry in entries:
        for one in entry.finds:
            if one in listed:
                wrong.append(f"{one} is listed twice")
            if one not in found:
                wrong.append(f"{one} has an entry, but the code no longer has it: remove the entry")
            listed.add(one)
        core = prune.is_core_owned(manifest, entry.path) and entry.path not in SHARED
        wrong += [
            f"{entry.path}: {', '.join(entry.names)}: {one}"
            for one in _wrong(root, entry, core=core)
        ]
    wrong += [
        f"{one} holds facts or reads them from a file, and has no entry: move them into the"
        f" database, or enter it in {REGISTER} with why it is logic ({RULE})"
        for one, needed in sorted(found.items())
        if needed and one not in listed
    ]
    return wrong


def _wrong(root: Path, entry: Entry, *, core: bool) -> Iterator[str]:
    """What is wrong with one entry by itself."""
    if entry.kind not in KINDS:
        yield f"unknown kind {entry.kind!r}"
    if not entry.reason.strip():
        yield "needs a reason"
    if core and entry.kind in {"user", "pending"}:
        yield f"a file of Aquarium Core is never {entry.kind!r}"
    if entry.kind not in RECORDED:
        if entry.adr is not None:
            yield f"only the kinds {' and '.join(sorted(RECORDED))} have an adr"
        return
    if entry.adr is None:
        yield f"the kind {entry.kind!r} needs its adr"
    elif entry.adr == CORE_ADR:
        yield from _wrong_in_core(root, entry, core=core)
    elif not entry.adr.startswith(PROJECT_ADRS) or not (root / entry.adr).is_file():
        yield f"its adr {entry.adr} is no file below {PROJECT_ADRS}"
    elif RULE not in (root / entry.adr).read_text(encoding="utf-8"):
        yield f"its adr {entry.adr} does not name {RULE}"


def _wrong_in_core(root: Path, entry: Entry, *, core: bool) -> Iterator[str]:
    """What is wrong with an entry that names the record of Aquarium Core's exceptions."""
    record = root / CORE_ADR
    if not core and entry.path != COMMANDS:
        yield "the exceptions of Aquarium Core are no pattern: it needs an adr of its own"
    elif record.is_file() and entry.path not in record.read_text(encoding="utf-8"):
        yield f"{CORE_ADR} does not name the file"


# ---- the step of an existing project ---------------------------------------------------------


def as_pending(root: Path) -> str:
    """The entries `pending` for what the project's own files hold without an entry, as TOML."""
    reason = "found by the update that brought the test; still to be moved"
    manifest = prune.load_manifest(root)
    listed = {one for entry in load(root) for one in entry.finds}
    names: dict[str, list[str]] = {}
    for one, needed in sorted(find(root).items()):
        own = one.path in SHARED or not prune.is_core_owned(manifest, one.path)
        if needed and own and one not in listed:
            names.setdefault(one.path, []).append(one.name)
    return "".join(
        f'\n[[fact]]\npath = "{path}"\nnames = [{", ".join(f'"{name}"' for name in found)}]\n'
        f'kind = "pending"\nreason = "{reason}"\n'
        for path, found in names.items()
    )


def main(arguments: list[str]) -> int:
    """`check` prints what is wrong and exits 1 then; `pending` enters what is found."""
    if arguments == ["pending"]:
        added = as_pending(ROOT)
        with (ROOT / REGISTER).open("a", encoding="utf-8") as register:
            register.write(added)
        sys.stdout.write(f"{added.count('[[fact]]')} entries added to {REGISTER}\n")
        return 0
    if arguments != ["check"]:
        sys.stderr.write("usage: facts_in_code.py check | pending\n")
        return 2
    wrong = problems(ROOT, find(ROOT), load(ROOT))
    sys.stdout.writelines(f"{one}\n" for one in wrong)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
