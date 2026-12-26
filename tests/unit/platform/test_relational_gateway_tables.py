"""The tables of the external database fit every database behind the gateway (DAT-13).

A program may move from one to another, also with another variant of Aquarium, and a project
usually tests on one only. So every column of a model has a type that behaves the same on all of
them (types.py of the gateway), an index and a name stay within what each of them holds, and a
revision uses nothing one of them lacks.
"""

import ast
import re
import textwrap
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeEngine

from app.bootstrap import EXTERNAL_MODELS
from app.platform.gateways.relational_gateway import types
from app.platform.gateways.relational_gateway.migration import VERSIONS, model_modules
from blocks import ROOT

ALLOWED = frozenset(
    {
        types.ShortText, types.LongText, types.Bytes, types.UtcMoment, types.Exact, types.BigNumber,
        types.FloatNumber, types.JsonValue, sa.Boolean, sa.Date, sa.Enum, sa.Uuid,
    }
)  # fmt: skip
# Not every database gives these an index and a default of their own.
UNBOUNDED = (types.LongText, types.Bytes, types.JsonValue)
MOST_INDEXED = 768  # characters of an index, all its columns together: 3072 bytes
MOST_NAME = 63  # signs of a name, the smallest limit of them all
BAD_NAME = f"a name is in small letters, at most {MOST_NAME}"
MODULES = ROOT / "src" / "app" / "modules"


def _unfit(tables: Iterable[sa.Table]) -> list[str]:
    """What the tables have that one of the databases does not."""
    return [
        complaint
        for table in tables
        for complaint in (*_unfit_columns(table), *_unfit_indexes(table))
    ]


def _unfit_columns(table: sa.Table) -> list[str]:
    found = [f"{table.name}: {BAD_NAME}"] if _bad_name(table.name) else []
    for column in table.columns:
        name, kind = f"{table.name}.{column.name}", column.type
        if type(kind) not in ALLOWED:
            found.append(f"{name}: {type(kind).__name__} is not a type of every database")
        if isinstance(kind, sa.Enum) and (kind.native_enum or not kind.length):
            found.append(f"{name}: Enum needs native_enum=False and a length")
        if isinstance(kind, UNBOUNDED) and column.server_default is not None:
            found.append(f"{name}: {type(kind).__name__} has no default in the database")
        if _bad_name(column.name):
            found.append(f"{name}: {BAD_NAME}")
    return found


def _bad_name(name: str) -> bool:
    return name != name.lower() or len(name) > MOST_NAME


def _unfit_indexes(table: sa.Table) -> list[str]:
    found = []
    for columns in _indexed(table):
        names = ", ".join(column.name for column in columns)
        if any(isinstance(column.type, UNBOUNDED) for column in columns):
            found.append(f"{table.name} ({names}): an index over content without a limit")
        if sum(getattr(column.type, "length", None) or 0 for column in columns) > MOST_INDEXED:
            found.append(f"{table.name} ({names}): an index over {MOST_INDEXED} characters")
    return found


def _indexed(table: sa.Table) -> list[list[sa.Column[object]]]:
    """The columns of each index, the ones a key or a unique constraint makes included."""
    keys = (sa.PrimaryKeyConstraint, sa.UniqueConstraint, sa.ForeignKeyConstraint)
    made = [c for c in table.constraints if isinstance(c, keys)]
    return [list(part.columns) for part in (*made, *table.indexes) if len(part.columns)]


def _unfit_revision(source: str) -> list[str]:
    """What a revision has that one of the databases does not, each with its line.

    A type that only describes the old state is no new column: `existing_type=` of a change, and
    the type of `sa.column(...)`, with which a revision reads the old values before it moves them.
    """
    tree = ast.parse(source)
    described = _describing(tree)
    found = []
    for node in ast.walk(tree):
        if id(node) in described:
            continue
        if _imports_a_dialect(node):
            found.append(f"{node.lineno}: a type of one database")  # type: ignore[attr-defined]
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        of, name = node.func.value, node.func.attr
        if isinstance(of, ast.Name) and of.id == "sa":
            kind = getattr(sa, name, None)
            if isinstance(kind, type) and issubclass(kind, TypeEngine) and kind not in ALLOWED:
                found.append(f"{node.lineno}: sa.{name} is not a type of every database")
        if name == "add_column" and any(_required_without_default(part) for part in node.args):
            found.append(f"{node.lineno}: a new column NOT NULL needs a server_default")
    return found


def _describing(tree: ast.AST) -> set[int]:
    """The nodes that describe the old state of a column: `existing_type=` and `sa.column` types."""
    described: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        parts = [k.value for k in node.keywords if k.arg == "existing_type"]
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "column"
            and isinstance(func.value, ast.Name)
            and func.value.id == "sa"
        ):
            parts += node.args[1:]
        for part in parts:
            described.update(id(inner) for inner in ast.walk(part))
    return described


def _imports_a_dialect(node: ast.AST) -> bool:
    names = []
    if isinstance(node, ast.ImportFrom) and node.module:
        names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
    if isinstance(node, ast.Import):
        names = [alias.name for alias in node.names]
    return any(name.startswith("sqlalchemy.dialects") for name in names)


def _required_without_default(column: ast.expr) -> bool:
    """A `Column(..., nullable=False)` without a default: one database refuses it in a
    table with rows, another fills in an empty value of its own."""
    if not isinstance(column, ast.Call):
        return False
    given = {keyword.arg: keyword.value for keyword in column.keywords}
    required = given.get("nullable")
    return (
        isinstance(required, ast.Constant)
        and required.value is False
        and "server_default" not in given
    )


def test_the_models_fit_every_database() -> None:
    assert _unfit(model_modules(EXTERNAL_MODELS).tables.values()) == []


def test_the_revisions_fit_every_database() -> None:
    found = {
        path.name: _unfit_revision(path.read_text(encoding="utf-8"))
        for path in sorted(VERSIONS.glob("*.py"))
    }
    assert {name: lines for name, lines in found.items() if lines} == {}


def test_no_adapter_uses_a_type_of_one_database() -> None:
    adapters = sorted(MODULES.glob("*/adapters/sql_*.py"))
    assert [str(path.relative_to(ROOT)) for path in adapters if _names_a_dialect(path)] == []


def _names_a_dialect(path: Path) -> bool:
    return any(map(_imports_a_dialect, ast.walk(ast.parse(path.read_text(encoding="utf-8")))))


@pytest.mark.parametrize(
    ("make", "complaint"),
    [
        (lambda: sa.Column("a", sa.String(20)), "x.a: String is not a type of every database"),
        (lambda: sa.Column("a", sa.Integer()), "x.a: Integer is not a type of every database"),
        (lambda: sa.Column("a", sa.DateTime()), "x.a: DateTime is not a type of every database"),
        (lambda: sa.Column("a", sa.Numeric(10, 2)), "x.a: Numeric is not a type of every database"),
        (
            lambda: sa.Column("a", sa.Enum("b", name="k")),
            "x.a: Enum needs native_enum=False and a length",
        ),
        (
            lambda: sa.Column("a", types.LongText(), server_default="b"),
            "x.a: LongText has no default in the database",
        ),
        (lambda: sa.Column("A", types.BigNumber()), "x.A: a name is in small letters, at most 63"),
        (
            lambda: sa.Column("a", types.LongText(), unique=True),
            "x (a): an index over content without a limit",
        ),
        (
            lambda: sa.Column("a", types.ShortText(769), index=True),
            "x (a): an index over 768 characters",
        ),
    ],
)
def test_the_check_finds_each_unfit_column(
    make: Callable[[], sa.Column[object]], complaint: str
) -> None:
    # Made per run: a column belongs to one table, and mutmut runs the tests twice in one process.
    assert _unfit([sa.Table("x", sa.MetaData(), make())]) == [complaint]


def test_a_type_that_describes_the_old_state_is_no_new_column() -> None:
    """DAT-13: a revision reads an old column with its type and names it as the existing one."""
    source = (
        "old = sa.table('x', sa.column('a', sa.Numeric()))\n"
        "batch.alter_column('a', type_=types.Exact(18, 2), existing_type=sa.Numeric())\n"
        "batch.alter_column('a', type_=sa.Numeric(), existing_type=sa.Text())\n"
        "op.add_column('x', sa.Column('b', sa.Numeric(), nullable=True))\n"
    )
    assert sorted(_unfit_revision(source)) == [
        "3: sa.Numeric is not a type of every database",
        "4: sa.Numeric is not a type of every database",
    ]


@pytest.mark.texts
def test_the_example_revisions_of_the_skill_fit_every_database() -> None:
    """The skill's example of moving an old column is a revision the check lets through."""
    guide = ROOT / ".agents" / "skills" / "aquarium-data" / "references" / "guide-outside.md"
    blocks = re.findall(r"```python\n(.*?)```", guide.read_text(encoding="utf-8"), re.S)
    revisions = [textwrap.dedent(block) for block in blocks if "def upgrade()" in block]
    assert revisions
    assert {block[:40]: _unfit_revision(block) for block in revisions} == {
        block[:40]: [] for block in revisions
    }


def test_the_check_adds_up_the_columns_of_an_index() -> None:
    class Model(DeclarativeBase):
        pass

    half = types.ShortText(400)
    table = sa.Table(
        "x",
        Model.metadata,
        sa.Column("a", half),
        sa.Column("b", half),
        sa.UniqueConstraint("a", "b"),
    )
    assert _unfit([table]) == ["x (a, b): an index over 768 characters"]


def test_the_check_finds_each_unfit_line_of_a_revision() -> None:
    source = (
        "import sqlalchemy as sa\n"
        "from sqlalchemy.dialects import sqlite\n"
        "op.add_column('x', sa.Column('a', sa.Uuid(), nullable=False))\n"
        "op.add_column('x', sa.Column('a', sa.Boolean(), server_default='0', nullable=False))\n"
        "op.add_column('x', sa.Column('a', sa.Text(), nullable=True))\n"
        "op.add_column('x', sa.Column('a', sa.Integer(), nullable=True))\n"
    )
    assert sorted(_unfit_revision(source)) == [
        "2: a type of one database",
        "3: a new column NOT NULL needs a server_default",
        "5: sa.Text is not a type of every database",
        "6: sa.Integer is not a type of every database",
    ]


def _links(source: str) -> tuple[object, object]:
    """The `revision` and `down_revision` a revision assigns."""
    found: dict[str, object] = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id in {"revision", "down_revision"}:
                found[target.id] = ast.literal_eval(node.value)
    return found.get("revision"), found.get("down_revision")


def _chain_problems(revisions: Mapping[str, tuple[object, object]]) -> list[str]:
    """What breaks the one chain of revisions, by file name (DAT-13).

    Two branches that each made a revision get the same next number: after the merge two files
    carry it, and a database that ran the one would count as having run the other. A merge
    revision, whose `down_revision` names both, joins two chains into one again.
    """
    problems = []
    owners: dict[object, list[str]] = {}
    for name, (revision, _down) in revisions.items():
        owners.setdefault(revision, []).append(name)
        if name.partition("_")[0] != revision:
            problems.append(f"{name}: its name does not start with its revision {revision!r}")
    problems += [
        f"revision {revision!r} in more than one file: {', '.join(names)}"
        for revision, names in owners.items()
        if len(names) > 1
    ]
    below: set[object] = set()
    for name, (_revision, down) in revisions.items():
        parents = down if isinstance(down, tuple) else (down,)
        below.update(parents)
        problems += [
            f"{name}: its down_revision {parent!r} is no revision"
            for parent in parents
            if parent is not None and parent not in owners
        ]
    heads = sorted(str(revision) for revision in owners if revision not in below)
    if len(heads) > 1:
        problems.append(f"more than one head: {', '.join(heads)}; a merge revision joins them")
    return problems


def test_the_revisions_are_one_chain_with_a_number_each() -> None:
    revisions = {
        path.name: _links(path.read_text(encoding="utf-8"))
        for path in sorted(VERSIONS.glob("[0-9]*.py"))
    }
    assert _chain_problems(revisions) == []


def test_the_check_finds_twice_the_same_number_a_lost_parent_and_two_heads() -> None:
    assert _links('revision = "0002"\ndown_revision = ("0001", "0003")\nx = 1\n') == (
        "0002",
        ("0001", "0003"),
    )
    merged = {
        "0001_a.py": ("0001", None),
        "0002_b.py": ("0002", "0001"),
        "0003_c.py": ("0003", "0001"),
        "0004_join.py": ("0004", ("0002", "0003")),
    }
    assert _chain_problems(merged) == []
    assert _chain_problems({}) == []
    parallel = {
        "0001_a.py": ("0001", None),
        "0002_left.py": ("0002", "0001"),
        "0002_right.py": ("0002", "0001"),
        "0003_x.py": ("0004", "0009"),
    }
    assert _chain_problems(parallel) == [
        "0003_x.py: its name does not start with its revision '0004'",
        "revision '0002' in more than one file: 0002_left.py, 0002_right.py",
        "0003_x.py: its down_revision '0009' is no revision",
        "more than one head: 0002, 0004; a merge revision joins them",
    ]
