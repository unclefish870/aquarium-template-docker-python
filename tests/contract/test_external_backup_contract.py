"""A backup of the external database moves between every two databases (BAK-02, BAK-09, DAT-13).

The same rows give the same export in each of them, and the export of each restores into each,
with every value, key and counter; what a restore does when it fails or ends halfway is here too.
It runs on a SQLite file, quickly, and on every other database tests/support/external_databases.py
finds.
"""

import json
import logging  # aquarium:part database-servers
from collections.abc import Callable, Iterator
from contextlib import (
    ExitStack,
    contextmanager,  # aquarium:part database-servers
)
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

# aquarium:begin part database-servers
# Any (QUA-02): a driver's cursor and the values it was given.
from typing import TYPE_CHECKING, Any

# aquarium:end part database-servers
from uuid import UUID

import pytest
from pymysql.err import OperationalError as PyMySQLError  # aquarium:part database-servers
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    Enum,
    Integer,
    MetaData,
    Table,
    Uuid,
    create_engine,  # aquarium:part database-servers
    event,  # aquarium:part database-servers
    insert,
    inspect,
    select,
)
from sqlalchemy.exc import OperationalError  # aquarium:part database-servers

from app.kernel.errors import AdapterError, RefusedError, UnsupportedVersionError
from app.kernel.events import Event  # aquarium:part database-servers
from app.platform.gateways.relational_gateway import backup as backup_module
from app.platform.gateways.relational_gateway import (
    dialects,  # aquarium:part database-servers
    replacing,
)
from app.platform.gateways.relational_gateway.backup import DATABASE, FORMAT, ExternalBackup
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from app.platform.gateways.relational_gateway.dialects import migration_lock
from app.platform.gateways.relational_gateway.migration import (
    require_whole,  # aquarium:part database-servers
    upgrade_on,
)
from app.platform.gateways.relational_gateway.types import (
    BigNumber,
    Bytes,
    Exact,
    FloatNumber,
    JsonValue,
    LongText,
    ShortText,
    UtcMoment,
)
from external_databases import KINDS, empty_database

# aquarium:begin part database-servers
if TYPE_CHECKING:
    from sqlalchemy import Connection

# aquarium:end part database-servers

FIRST = '''"""A column of every type, keys on the same table and in a circle, a generated column."""

import sqlalchemy as sa
from alembic import op

from app.platform.gateways.relational_gateway import types

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "owner",
        sa.Column("id", types.BigNumber(), primary_key=True),
        sa.Column("name", types.ShortText(50), nullable=False),
        sa.Column("boss_id", types.BigNumber(), nullable=True),
        sa.Column("best_id", types.BigNumber(), nullable=True),
        sa.UniqueConstraint("name", name="uq_owner_name"),
        sa.ForeignKeyConstraint(["boss_id"], ["owner.id"], name="fk_owner_boss"),
    )
    op.create_table(
        "sample",
        sa.Column("id", types.BigNumber(), primary_key=True),
        sa.Column("owner_id", types.BigNumber(), nullable=False),
        sa.Column("long", types.LongText(), nullable=True),
        sa.Column("content", types.Bytes(), nullable=True),
        sa.Column("moment", types.UtcMoment(), nullable=True),
        sa.Column("price", types.Exact(38, 10), nullable=True),
        sa.Column("ratio", types.FloatNumber(), nullable=True),
        sa.Column("done", sa.Boolean(), nullable=True),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("mood", sa.Enum("calm", "wild", native_enum=False, length=10), nullable=True),
        sa.Column("key", sa.Uuid(), nullable=True),
        sa.Column("nested", types.JsonValue(), nullable=True),
        sa.Column("share %", sa.Integer(), nullable=True),
        sa.CheckConstraint("owner_id > 0", name="ck_sample_owner"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["owner.id"], name="fk_sample_owner", ondelete="CASCADE"
        ),
    )
    with op.batch_alter_table("owner") as batch:
        batch.create_foreign_key("fk_owner_best", "sample", ["best_id"], ["id"])
    op.create_table(
        "label",
        sa.Column("lang", types.ShortText(5), primary_key=True),
        sa.Column("word", types.ShortText(40), primary_key=True),
        sa.Column("text", types.LongText(), nullable=False),
        sa.Column("age", sa.Integer(), server_default="7", nullable=False),
        sa.Column("twice", sa.Integer(), sa.Computed("age * 2", persisted=True)),
    )
    op.execute("CREATE VIEW names AS SELECT id, name FROM owner")
    op.execute("INSERT INTO label (lang, word, text) VALUES ('en', 'seed', 'from the revision')")
'''
SECOND = '''"""An address for every owner."""

import sqlalchemy as sa
from alembic import op

from app.platform.gateways.relational_gateway import types

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.add_column("owner", sa.Column("email", types.ShortText(100), nullable=True))
    op.execute("UPDATE owner SET email = 'none'")
'''
TABLES = MetaData()
OWNER = Table(
    "owner",
    TABLES,
    Column("id", BigNumber(), primary_key=True),
    Column("name", ShortText(50)),
    Column("boss_id", BigNumber()),
    Column("best_id", BigNumber()),
)
SAMPLE = Table(
    "sample",
    TABLES,
    Column("id", BigNumber(), primary_key=True),
    Column("owner_id", BigNumber()),
    Column("long", LongText()),
    Column("content", Bytes()),
    Column("moment", UtcMoment()),
    Column("price", Exact(38, 10)),
    Column("ratio", FloatNumber()),
    Column("done", Boolean()),
    Column("day", Date()),
    Column("mood", Enum("calm", "wild", native_enum=False, length=10)),
    Column("key", Uuid()),
    Column("nested", JsonValue()),
    Column("share %", Integer(), key="share"),
)
LABEL = Table(
    "label",
    TABLES,
    Column("lang", ShortText(5), primary_key=True),
    Column("word", ShortText(40), primary_key=True),
    Column("text", LongText()),
    Column("age", Integer()),
)
# Anna's boss is ben, who comes after her; the sample each likes best refers back to its owner.
OWNERS: list[dict[str, object]] = [
    {"id": 1, "name": "anna", "boss_id": 2, "best_id": 12},
    {"id": 2, "name": "\xc4nna ", "boss_id": 2, "best_id": None},
    {"id": 2**53 + 1, "name": "", "boss_id": 1, "best_id": 10},
]
SAMPLES: list[dict[str, object]] = [
    {
        "id": 10,
        "owner_id": 1,
        "long": "line\nnext\r\ttab \\ ' \" % \N{FISH} \N{LINE SEPARATOR} end ",
        "content": bytes(range(256)),
        "moment": datetime(2026, 11, 9, 9, 11, 12, 123456, tzinfo=UTC),
        "price": Decimal("1234567890123456789012345678.0123456789"),
        "ratio": 0.1 + 0.2,
        "done": True,
        "day": date(2024, 2, 29),
        "mood": "wild",
        "key": UUID("a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11"),
        "nested": {
            "b": [1, None, 2.5, -0.0, 1e22, 2**63 - 1],
            "a": {"\xe4": "\N{LINE SEPARATOR}", "c": True},
        },
        "share": -7,
    },
    {
        "id": 11,
        "owner_id": 2,
        "long": "",
        "content": b"",
        "moment": datetime(1, 1, 1, tzinfo=UTC),
        "price": Decimal("-0.0000000001"),
        "ratio": 5e-324,
        "done": False,
        "day": date(1, 1, 1),
        "mood": "calm",
        "key": UUID(int=0),
        "nested": [],
        "share": 0,
    },
    {
        "id": 12,
        "owner_id": 1,
        "moment": datetime(9999, 12, 31, 23, 59, 59, 999999, tzinfo=UTC),
        "price": Decimal(0),
        "ratio": -1.7976931348623157e308,
        "day": date(9999, 12, 31),
        "nested": 1.0,
    },
    {"id": 13, "owner_id": 2},
]
LABELS: list[dict[str, object]] = [
    {"lang": "de", "word": "Fisch", "text": "x" * 70_000, "age": 3},
    {"lang": "en", "word": "fish", "text": "null", "age": 4},
]


@dataclass
class Place:
    """One database with the gateway's backup on it, at the revisions of one version."""

    kind: str
    database: ExternalDatabase
    another: Callable[[], ExternalDatabase]
    backup: ExternalBackup
    versions: Path

    def migrate(self) -> None:
        with self.database.connection() as connection, migration_lock(connection):
            upgrade_on(connection, "heads", self.versions)
            # aquarium:begin part database-servers
            if self.kind != "sqlite":  # there the lock is the transaction
                connection.commit()
            # aquarium:end part database-servers

    def fill(self) -> None:
        """Every row of the contract; a last sample goes again, so that its number is spent."""
        with self.database.connection() as connection:
            connection.execute(LABEL.delete())
            rows = [row | {"boss_id": None, "best_id": None} for row in OWNERS]
            connection.execute(insert(OWNER), rows)
            spent: dict[str, object] = {"id": 14, "owner_id": 1}
            for row in [*SAMPLES, spent]:
                connection.execute(insert(SAMPLE), row)
            connection.execute(SAMPLE.delete().where(SAMPLE.c.id == 14))
            for row in OWNERS:
                connection.execute(OWNER.update().where(OWNER.c.id == row["id"]), row)
            connection.execute(insert(LABEL), LABELS)
            # aquarium:begin part database-servers
            if self.kind == "postgresql":  # a row with its number given leaves its counter alone
                for table, last in (("owner", 2**53 + 1), ("sample", 14)):
                    connection.exec_driver_sql(f"SELECT setval('{table}_id_seq', {last})")
            # aquarium:end part database-servers
            connection.commit()

    def rows(self) -> dict[str, list[dict[str, object]]]:
        """Every row as the program reads it."""
        with self.database.connection() as connection:
            return {
                table.name: [
                    dict(zip(table.columns.keys(), row, strict=True))
                    for row in connection.execute(select(table).order_by(*table.primary_key))
                ]
                for table in (OWNER, SAMPLE, LABEL)
            }

    def names(self) -> set[str]:
        """Every table and view of the database."""
        with self.database.connection() as connection:
            found = inspect(connection)
            return {*found.get_table_names(), *found.get_view_names()}

    def run(self, *statements: str) -> None:
        with self.database.connection() as connection:
            for statement in statements:
                connection.exec_driver_sql(statement)
            connection.commit()

    def restore(self, folder: Path) -> None:
        """Restores an export and keeps it."""
        with self.restoring(folder):
            pass

    def restoring(self, folder: Path) -> ExitStack[bool | None]:
        stack = ExitStack()
        document = json.loads((folder / DATABASE).read_text(encoding="utf-8"))
        tables = [path.stem for path in folder.glob("*.jsonl")]
        stack.enter_context(
            self.backup.restore(folder, document["revisions"], tables, safety="safety.tar.gz")
        )
        return stack


def _expected() -> dict[str, list[dict[str, object]]]:
    """The rows of the contract with every column; a missing value is `None`."""
    return {
        table.name: [dict.fromkeys(table.columns.keys()) | row for row in rows]
        for table, rows in ((OWNER, OWNERS), (SAMPLE, SAMPLES), (LABEL, LABELS))
    }


@pytest.fixture(scope="module")
def versions(tmp_path_factory: pytest.TempPathFactory) -> Callable[[int], Path]:
    """The revisions of a version: the first one, or both."""
    folders = []
    for count in (1, 2):
        folder = tmp_path_factory.mktemp(f"versions-{count}")
        for name, text in (("0001_first.py", FIRST), ("0002_email.py", SECOND))[:count]:
            (folder / name).write_text(text, encoding="utf-8")
        folders.append(folder)
    return lambda count: folders[count - 1]


@pytest.fixture(scope="module")
def place(
    versions: Callable[[int], Path], tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Callable[..., Place]]:
    """Makes a new, empty database of a kind; all of them are dropped at the end."""
    with ExitStack() as stack:

        def make(kind: str, count: int = 1) -> Place:
            another = stack.enter_context(empty_database(kind, tmp_path_factory.mktemp("db")))
            database = another()
            folder = versions(count)
            return Place(kind, database, another, ExternalBackup(database, folder), folder)

        yield make


@pytest.fixture(scope="module")
def exported(
    place: Callable[..., Place], tmp_path_factory: pytest.TempPathFactory
) -> Callable[[str], Path]:
    """The export of the contract's rows from a database of each kind, made once."""
    folders: dict[str, Path] = {}

    def export(kind: str) -> Path:
        if kind not in folders:
            source = place(kind)
            source.migrate()
            source.fill()
            folder = tmp_path_factory.mktemp(f"export-{kind}")
            source.backup.export(folder)
            folders[kind] = folder
        return folders[kind]

    return export


@pytest.fixture(params=KINDS)
def filled(request: pytest.FixtureRequest, place: Callable[..., Place]) -> Place:
    """A database of each kind with the contract's rows."""
    made = place(request.param)
    made.migrate()
    made.fill()
    return made


def _content(folder: Path) -> dict[str, object]:
    """What an export holds; the order of text keys is each database's own."""
    found: dict[str, object] = {
        path.name: (head, sorted(rows))
        for path in folder.glob("*.jsonl")
        for head, *rows in [path.read_text(encoding="utf-8").splitlines()]
    }
    document = json.loads((folder / DATABASE).read_text(encoding="utf-8"))
    del document["dialect"]
    return found | {DATABASE: document}


# Every direction


@pytest.mark.parametrize("kind", KINDS)
def test_the_same_rows_give_the_same_export_on_every_database(
    exported: Callable[[str], Path], kind: str
) -> None:
    content = _content(exported(kind))
    assert content == _content(exported("sqlite"))
    assert content[DATABASE] == {
        "revisions": ["0001"],
        "counters": {"owner": 2**53 + 1, "sample": 14},
    }
    labels = (exported(kind) / "label.jsonl").read_text(encoding="utf-8")
    assert "twice" not in labels  # generated: computed again
    head = (exported(kind) / "sample.jsonl").read_text(encoding="utf-8").splitlines()[0]
    assert json.loads(head) == {
        "columns": [column.name for column in SAMPLE.columns],
        "types": [
            "integer", "integer", "text", "bytes", "moment", "decimal", "float", "boolean", "date",
            "text", "uuid", "json", "integer",
        ],
    }  # fmt: skip


@pytest.mark.parametrize("target", KINDS)
@pytest.mark.parametrize("source", KINDS)
def test_a_backup_of_each_database_restores_into_each(
    exported: Callable[[str], Path], place: Callable[..., Place], source: str, target: str
) -> None:
    folder = exported(source)
    goal = place(target)
    goal.restore(folder)
    assert goal.rows() == _expected()
    assert goal.names() == {"owner", "sample", "label", "names", "alembic_version"}
    with goal.database.connection() as connection:
        statement = insert(SAMPLE).values(owner_id=1, nested=[1])
        # The removed fourteenth keeps its number.
        assert connection.execute(statement).inserted_primary_key == (15,)
        twice = connection.exec_driver_sql("SELECT twice FROM label ORDER BY age").scalars()
        assert twice.all() == [6, 8]
    with pytest.raises(AdapterError), goal.database.transaction() as session:
        session.execute(insert(SAMPLE).values(owner_id=99))  # the foreign keys hold again


# aquarium:begin part database-servers
def test_a_backup_goes_round_every_database_and_comes_back_the_same(
    exported: Callable[[str], Path], place: Callable[..., Place], tmp_path: Path
) -> None:
    folder = first = exported("postgresql")
    for kind in ("mariadb", "sqlite", "mysql", "postgresql"):
        stop = place(kind)
        stop.restore(folder)
        folder = tmp_path / kind
        folder.mkdir()
        stop.backup.export(folder)
    assert _content(folder) == _content(first)


# aquarium:end part database-servers
@pytest.mark.parametrize("target", KINDS)
def test_a_row_with_the_number_0_keeps_it(
    place: Callable[..., Place], target: str, tmp_path: Path
) -> None:
    """Some databases would give such a row the next number, and no row may refer to it."""
    source = place("sqlite")
    source.migrate()
    with source.database.transaction() as session:
        session.execute(insert(OWNER).values(id=0, name="nobody"))
        session.execute(insert(OWNER).values(id=1, name="anna", boss_id=0))
    source.backup.export(tmp_path)
    goal = place(target)
    goal.restore(tmp_path)
    assert [(row["id"], row["boss_id"]) for row in goal.rows()["owner"]] == [(0, None), (1, 0)]


# The restore of one database


def test_a_restore_replaces_everything_in_the_database(
    filled: Place, exported: Callable[[str], Path]
) -> None:
    filled.run(
        "DELETE FROM label",
        "UPDATE owner SET name = 'changed' WHERE id = 1",
        "CREATE TABLE stray (id INTEGER PRIMARY KEY)",
        "CREATE VIEW strays AS SELECT id FROM stray",
    )
    assert filled.backup.size() > 0
    filled.restore(exported(filled.kind))
    assert filled.rows() == _expected()
    assert filled.names() == {"owner", "sample", "label", "names", "alembic_version"}


def test_an_older_backup_is_loaded_at_its_revisions_and_migrated(
    filled: Place, exported: Callable[[str], Path], versions: Callable[[int], Path]
) -> None:
    newer = Place(
        filled.kind,
        filled.database,
        filled.another,
        ExternalBackup(filled.database, versions(2)),
        versions(2),
    )
    newer.migrate()
    newer.restore(exported(filled.kind))
    with newer.database.connection() as connection:
        found = connection.exec_driver_sql("SELECT email FROM owner").scalars().all()
        recorded = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
        assert (found, recorded.all()) == (["none"] * 3, ["0002"])


def _whole(place: Place) -> tuple[object, ...]:
    """The database with its constraints, to compare before and after."""
    with place.database.connection() as connection:
        found = inspect(connection)
        keys = {
            name: (
                sorted(str(key) for key in found.get_foreign_keys(name)),
                sorted(str(check) for check in found.get_check_constraints(name)),
                sorted(str(index) for index in found.get_indexes(name)),
            )
            for name in sorted(found.get_table_names())
        }
        counters = replacing.server_of(connection).counters(connection)
    return place.rows(), keys, counters, place.names()


TRIGGERS = {
    "sqlite": "CREATE TRIGGER log_owner AFTER INSERT ON owner BEGIN "
    "INSERT INTO label (lang, word, text) VALUES ('xx', NEW.name, 'logged'); END",
    # aquarium:begin part database-servers
    # Not on MySQL, where a trigger needs an administrator's rights; it goes MariaDB's way.
    "mariadb": "CREATE TRIGGER log_owner AFTER INSERT ON owner FOR EACH ROW "
    "INSERT INTO label (lang, word, text) VALUES ('xx', NEW.name, 'logged')",
    "postgresql": "CREATE FUNCTION log_owner() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
    "INSERT INTO label (lang, word, text) VALUES ('xx', NEW.name, 'logged'); RETURN NEW; END $$; "
    "CREATE TRIGGER log_owner AFTER INSERT ON owner FOR EACH ROW EXECUTE FUNCTION log_owner()",
    # aquarium:end part database-servers
}


def test_a_failure_in_the_block_takes_all_of_it_back(
    filled: Place, exported: Callable[[str], Path]
) -> None:
    """The switch of /config fails: the database stays as it was, its keys and views too."""
    filled.run("DELETE FROM label WHERE lang = 'en'", "UPDATE owner SET name = 'x' WHERE id = 1")
    before = _whole(filled)
    stack = filled.restoring(exported("sqlite"))
    with pytest.raises(RuntimeError), stack:
        raise RuntimeError
    assert _whole(filled) == before
    filled.restore(exported("sqlite"))  # and it can be restored afterward
    assert filled.rows() == _expected()


@pytest.mark.parametrize(
    ("file", "change"),
    [
        ("sample.jsonl", lambda text: text.replace('"moment"', '"moment; DROP TABLE owner"', 1)),
        ("sample.jsonl", lambda text: text.replace('"share %"', '"long"', 1)),
        ("owner.jsonl", lambda text: text[:5]),
        ("owner.jsonl", lambda text: text.replace('"anna"', "7", 1)),
        ("owner.jsonl", lambda text: text.replace('"anna",', "", 1)),
        ("owner.jsonl", lambda text: text + "{}\n"),
        ("sample.jsonl", lambda text: text.replace("2026-11-09T", "2026-11-99T", 1)),
        (DATABASE, lambda text: text.replace('"sample": 14', '"sample": "14"')),
        (DATABASE, lambda text: text.replace('"sample": 14', f'"sample": {2**100}')),
        (DATABASE, lambda text: text.replace('"sample"', '"label"')),
        ("owner.jsonl", lambda text: text.replace("[1,", f"[{2**100},", 1)),
    ],
)
def test_an_export_that_does_not_fit_its_revisions_changes_nothing(
    filled: Place,
    exported: Callable[[str], Path],
    tmp_path: Path,
    file: str,
    change: Callable[[str], str],
) -> None:
    """Only names and kinds the database gave go into a statement, also from a forged backup."""
    before = _whole(filled)
    for path in exported("sqlite").iterdir():
        text = path.read_text(encoding="utf-8")
        changed = change(text) if path.name == file else text
        assert path.name != file or changed != text
        (tmp_path / path.name).write_text(changed, encoding="utf-8")
    with pytest.raises(RefusedError) as raised:
        filled.restore(tmp_path)
    assert raised.value.message_key == "external_backup_mismatch"
    assert "line " not in str(raised.value.params["detail"]) or raised.value.__cause__ is None
    assert _whole(filled) == before


@pytest.mark.parametrize(
    ("old", "new", "keys"),
    [
        ('"anna"', "null", ("external_restore_failed",) * 2),  # NOT NULL
        # A foreign key to nothing: where the database does not find it itself, the gateway looks.
        ('[11,2,"",', '[11,77,"",', ("external_backup_mismatch", "external_restore_failed")),
    ],
)
def test_rows_the_constraints_refuse_change_nothing(  # noqa: PLR0913, PLR0917 - three values of a case
    filled: Place,
    exported: Callable[[str], Path],
    tmp_path: Path,
    old: str,
    new: str,
    keys: tuple[str, str],
) -> None:
    before = _whole(filled)
    for path in exported("sqlite").iterdir():
        text = path.read_text(encoding="utf-8")
        (tmp_path / path.name).write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(AdapterError) as raised:
        filled.restore(tmp_path)
    # aquarium:begin part database-servers
    assert raised.value.message_key == keys[filled.kind == "postgresql"]
    # aquarium:end part database-servers
    # aquarium:without database-servers assert raised.value.message_key == keys[0]
    assert "anna" not in repr(raised.value.params)  # LOG-11: only the kind, never the value
    assert _whole(filled) == before


@pytest.mark.parametrize("kind", TRIGGERS)
def test_triggers_do_not_act_on_the_rows_of_a_backup(
    place: Callable[..., Place], kind: str, tmp_path: Path
) -> None:
    """The rows they once wrote are in the backup; a trigger would write them a second time."""
    statement = TRIGGERS[kind]
    filled = place(kind)
    filled.migrate()
    filled.fill()
    folder = tmp_path / "versions"
    folder.mkdir()
    revision = FIRST + f"    op.execute({statement!r})\n"
    (folder / "0001_first.py").write_text(revision, encoding="utf-8")
    filled.run(statement)
    (tmp_path / "export").mkdir()
    filled.backup.export(tmp_path / "export")
    filled.backup = ExternalBackup(filled.database, folder)
    filled.restore(tmp_path / "export")
    assert filled.rows() == _expected()
    with filled.database.connection() as connection:
        connection.execute(insert(OWNER), {"name": "cara"})
        logged = connection.exec_driver_sql("SELECT word FROM label WHERE lang = 'xx'")
        assert logged.scalars().all() == ["cara"]  # afterward it acts again


def test_the_export_reads_every_table_at_the_same_moment(
    filled: Place, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row and the one it refers to, written between two tables, are both left out."""
    real = ExternalBackup._export_table
    other = filled.another()

    def meanwhile(self: ExternalBackup, connection: object, name: str, path: Path) -> None:
        real(self, connection, name, path)  # type: ignore[arg-type]  # what it was given
        if name == "label":  # before owner and sample
            with other.transaction() as session:
                session.execute(insert(OWNER).values(id=77, name="dora"))
                session.execute(insert(SAMPLE).values(id=77, owner_id=77, long="late"))

    monkeypatch.setattr(ExternalBackup, "_export_table", meanwhile)
    filled.backup.export(tmp_path)
    assert "dora" not in (tmp_path / "owner.jsonl").read_text(encoding="utf-8")
    assert "late" not in (tmp_path / "sample.jsonl").read_text(encoding="utf-8")


def test_rows_go_in_batches(
    filled: Place, exported: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[int] = []
    real = backup_module._insert

    def counted(connection: object, server: object, table: object, batch: list[object]) -> None:
        sent.append(len(batch))
        real(connection, server, table, batch)  # type: ignore[arg-type]  # what it was given

    monkeypatch.setattr(backup_module, "_insert", counted)
    monkeypatch.setattr(backup_module, "BATCH_ROWS", 2)
    filled.restore(exported("sqlite"))
    assert sent == [2, 2, 1, 2, 2]  # label, owner, sample
    assert filled.rows() == _expected()


# What no other database holds


ONLY_HERE = {
    "sqlite": ("CREATE TABLE odd (id INTEGER PRIMARY KEY, clock TIME)", "odd.clock"),
    # aquarium:begin part database-servers
    "postgresql": ("CREATE TABLE odd (id INTEGER PRIMARY KEY, tags text[])", "odd.tags"),
    "mariadb": ("CREATE TABLE odd (id INTEGER PRIMARY KEY, pick SET('a', 'b'))", "odd.pick"),
    "mysql": ("CREATE TABLE odd (id INTEGER PRIMARY KEY, pick SET('a', 'b'))", "odd.pick"),
    # aquarium:end part database-servers
}


def test_a_column_only_one_database_has_is_refused_by_its_name(
    filled: Place, tmp_path: Path
) -> None:
    statement, column = ONLY_HERE[filled.kind]
    filled.run(statement)
    with pytest.raises(RefusedError) as raised:
        filled.backup.export(tmp_path)
    assert raised.value.message_key == "external_backup_type"
    assert raised.value.params["column"] == column


def test_an_infinite_number_is_refused_and_not_left_out(
    place: Callable[..., Place], tmp_path: Path
) -> None:
    """SQLite holds one when it was not written through the gateway's types."""
    source = place("sqlite")
    source.migrate()
    source.fill()
    source.run("UPDATE sample SET ratio = 9e999 WHERE id = 10")
    with pytest.raises(RefusedError) as raised:
        source.backup.export(tmp_path)
    found = raised.value
    assert (found.message_key, found.params["table"], found.params["column"]) == (
        "external_backup_value",
        "sample",
        "ratio",
    )


# aquarium:begin part database-servers
LEGACY = '''"""Money of an older version: NUMERIC without precision, as each database makes it."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.add_column("sample", sa.Column("legacy", sa.Numeric(), nullable=True))
'''
# More digits than the old column holds on MariaDB and MySQL, where `NUMERIC` without a precision
# is `DECIMAL(10, 0)`, and more than a float keeps.
MANY = "123456789012345678901234567890.123456789012345678901234567890"
MANY_IN_10 = (
    "UPDATE sample SET legacy = 123456789012345678901234567890.123456789012345678901234567890"
    " WHERE id = 10"
)


@pytest.fixture(scope="module")
def legacy(
    place: Callable[..., Place], tmp_path_factory: pytest.TempPathFactory
) -> Callable[[str], Place]:
    """Makes a database of a kind with the contract's rows and the old column `sample.legacy`."""
    folder = tmp_path_factory.mktemp("versions-legacy")
    for name, text in (("0001_first.py", FIRST), ("0002_legacy.py", LEGACY)):
        (folder / name).write_text(text, encoding="utf-8")

    def make(kind: str) -> Place:
        made = place(kind)
        old = Place(
            kind, made.database, made.another, ExternalBackup(made.database, folder), folder
        )
        old.migrate()
        old.fill()
        return old

    return make


def _legacy_values(place: Place) -> list[object]:
    with place.database.connection() as connection:
        found = connection.exec_driver_sql("SELECT legacy FROM sample ORDER BY id")
        return list(found.scalars())


def test_an_old_numeric_without_precision_goes_digit_by_digit(
    legacy: Callable[[str], Place], tmp_path: Path
) -> None:
    """The backup before the migration that gives the column one of the gateway's types passes."""
    source = legacy("postgresql")
    source.run(
        MANY_IN_10,
        "UPDATE sample SET legacy = 0.01 WHERE id = 11",
    )
    source.backup.export(tmp_path)
    # Lines end with "\n" alone: a text may hold other breaks, which JSON keeps as they are.
    lines = (tmp_path / "sample.jsonl").read_text(encoding="utf-8").split("\n")
    head = json.loads(lines[0])
    assert head["types"][head["columns"].index("legacy")] == "decimal"
    assert f'"{MANY}"' in lines[1]
    target = legacy("postgresql")
    target.restore(tmp_path)
    assert _legacy_values(target) == [Decimal(MANY), Decimal("0.01"), None, None]


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE sample SET legacy = 'NaN' WHERE id = 11",
        "UPDATE sample SET legacy = 'Infinity' WHERE id = 11",
    ],
)
def test_a_value_no_other_database_holds_is_refused_with_its_column(
    legacy: Callable[[str], Place], tmp_path: Path, statement: str
) -> None:
    source = legacy("postgresql")
    source.run(statement)
    with pytest.raises(RefusedError) as raised:
        source.backup.export(tmp_path)
    found = raised.value
    assert (found.message_key, found.params["table"], found.params["column"]) == (
        "external_backup_value",
        "sample",
        "legacy",
    )


@pytest.mark.parametrize(
    ("kind", "key"),
    [
        ("sqlite", "external_backup_type"),
        ("mariadb", "external_db_value"),
        ("mysql", "external_db_value"),
    ],
)
def test_an_old_numeric_goes_nowhere_it_would_lose_a_digit(
    legacy: Callable[[str], Place], tmp_path: Path, kind: str, key: str
) -> None:
    """Into another database only after its column has one of the gateway's types: never rounded."""
    source = legacy("postgresql")
    source.run(MANY_IN_10)
    source.backup.export(tmp_path)
    target = legacy(kind)
    before = target.rows()
    with pytest.raises(RefusedError) as raised:
        target.restore(tmp_path)
    assert raised.value.message_key == key
    assert target.rows() == before


# aquarium:end part database-servers
def test_another_form_or_a_newer_revision_is_refused_before_connecting(
    place: Callable[..., Place],
) -> None:
    backup = place("sqlite").backup
    backup.check(("0001",), FORMAT)
    for revisions, form, key in (
        (("0001",), 0, "external_backup_format"),
        (("0001",), FORMAT + 1, "external_backup_format"),
        (("0001", "0099"), FORMAT, "database_too_new"),
    ):
        with pytest.raises(UnsupportedVersionError) as raised:
            backup.check(revisions, form)
        assert raised.value.message_key == key


# aquarium:begin part database-servers
# MariaDB and MySQL: no transaction holds a change of a table


@pytest.fixture(params=["mariadb", "mysql"])
def halting(request: pytest.FixtureRequest, place: Callable[..., Place]) -> Place:
    """A filled database of a kind that commits every change of a table at once."""
    made = place(request.param)
    made.migrate()
    made.fill()
    return made


def test_a_restore_that_ends_halfway_is_marked_until_a_backup_is_restored(
    halting: Place, exported: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """As when the server goes away in between: nothing can put the old tables back."""

    def gone(*_arguments: object) -> None:
        raise OperationalError("RENAME TABLE", {}, Exception("gone"))

    with monkeypatch.context() as patched:
        patched.setattr(replacing, "_put_back", gone)
        stack = halting.restoring(exported("sqlite"))
        with pytest.raises(RefusedError) as raised, stack:
            raise RuntimeError
    assert raised.value.message_key == "external_db_interrupted"
    assert raised.value.params["backup"] == "safety.tar.gz"
    assert halting.backup.interrupted()
    for refused in (halting.backup.size, lambda: _require_whole(halting)):
        with pytest.raises(RefusedError) as again:
            refused()
        assert again.value.params["backup"] == "safety.tar.gz"
    # A restore that fails now leaves the mark of the first one.
    with pytest.raises(RuntimeError), halting.restoring(exported("mysql")):
        raise RuntimeError
    assert halting.backup.interrupted()
    halting.restore(exported("mariadb"))
    assert not halting.backup.interrupted()
    assert halting.rows() == _expected()
    assert halting.names() == {"owner", "sample", "label", "names", "alembic_version"}


def _require_whole(place: Place) -> None:
    with place.database.connection() as connection:
        require_whole(connection, place.database.shown)


def test_a_row_larger_than_the_server_takes_is_named_and_changes_nothing(
    halting: Place, exported: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server ends the connection for it, as if it could not be reached."""
    before = _whole(halting)
    monkeypatch.setattr(replacing._MysqlFamily, "most_sent", lambda *_arguments: 1 << 16)
    with pytest.raises(RefusedError) as raised:
        halting.restore(exported("sqlite"))
    assert (raised.value.message_key, raised.value.params["table"]) == (
        "external_restore_row",
        "label",
    )
    assert _whole(halting) == before


def test_a_lost_connection_puts_the_old_state_back_over_a_new_one(
    halting: Place, exported: Callable[[str], Path]
) -> None:
    before = _whole(halting)
    url = halting.database.engine().url
    with pytest.raises(AdapterError), halting.restoring(exported("sqlite")):
        other = create_engine(url)
        with other.connect() as connection:
            for number in connection.exec_driver_sql(
                "SELECT id FROM information_schema.processlist WHERE db = database() "
                "AND id <> connection_id()"
            ).scalars():
                connection.exec_driver_sql(f"KILL {number}")
        other.dispose()
        raise AdapterError("external_restore_failed")
    assert _whole(halting) == before


@contextmanager
def _answer_lost(place: Place, start: str, *, done: bool = True) -> Iterator[None]:
    """The first statement with this start gets no answer: the connection ends there.

    Args:
        place: The database.
        start: How the statement begins.
        done: The server carried it out before.
    """
    engine = place.database.engine()
    waiting = [start]

    def execute(cursor: Any, statement: str, parameters: Any, _context: object) -> bool:
        if not waiting or not statement.startswith(waiting[0]):
            return False
        waiting.clear()
        if done:
            send = cursor.executemany if isinstance(parameters, list) else cursor.execute
            send(statement, parameters or None)
        cursor.connection._force_close()
        raise PyMySQLError(2013, "Lost connection to MySQL server during query")

    for name in ("do_execute", "do_executemany"):
        event.listen(engine, name, execute)
    try:
        yield
    finally:
        for name in ("do_execute", "do_executemany"):
            event.remove(engine, name, execute)
    assert not waiting  # the statement came


@pytest.mark.parametrize("done", [True, False])
@pytest.mark.parametrize(
    "start",
    [
        "CREATE TABLE IF NOT EXISTS aquarium_restore",
        "INSERT INTO aquarium_restore",
        "DROP VIEW",
        "ALTER TABLE `sample` DROP CONSTRAINT",
        "RENAME TABLE `",
        "CREATE VIEW",
        "INSERT INTO owner",
    ],
)
def test_an_answer_lost_before_the_new_state_is_complete_puts_the_old_one_back(
    halting: Place, exported: Callable[[str], Path], start: str, *, done: bool
) -> None:
    """Whether the server carried the statement out or not: nobody can tell from the error."""
    before = _whole(halting)
    with pytest.raises(AdapterError) as raised, _answer_lost(halting, start, done=done):
        halting.restore(exported("sqlite"))
    assert raised.value.message_key == "external_db_unavailable"
    assert _whole(halting) == before
    assert halting.backup.interrupted() is None


@pytest.mark.parametrize("done", [True, False])
def test_the_old_state_comes_back_also_when_an_answer_is_lost_on_the_way(
    halting: Place, exported: Callable[[str], Path], *, done: bool
) -> None:
    for start in ("DROP TABLE", "RENAME TABLE `aq", "ALTER TABLE `owner` ADD", "CREATE VIEW"):
        before = _whole(halting)
        stack = halting.restoring(exported("sqlite"))
        with pytest.raises(RuntimeError), _answer_lost(halting, start, done=done), stack:
            raise RuntimeError
        assert _whole(halting) == before, start
        assert halting.backup.interrupted() is None


@pytest.mark.parametrize("kind", ["mariadb", "mysql"])
def test_tables_without_keys_come_back_after_a_lost_answer(
    place: Callable[..., Place], exported: Callable[[str], Path], kind: str
) -> None:
    """Nothing but the names tells then that the tables stand aside."""
    plain = place(kind)
    plain.run("CREATE TABLE fish (id INTEGER PRIMARY KEY)", "INSERT INTO fish VALUES (7)")
    with pytest.raises(AdapterError), _answer_lost(plain, "RENAME TABLE"):
        plain.restore(exported("sqlite"))
    assert plain.names() == {"fish"}
    with plain.database.connection() as connection:
        assert connection.exec_driver_sql("SELECT id FROM fish").scalar() == 7


@pytest.mark.parametrize("done", [True, False])
def test_an_answer_lost_at_the_last_step_keeps_one_state_whole(
    halting: Place, exported: Callable[[str], Path], *, done: bool
) -> None:
    """Without the marker the new state counts, with it the old one; never neither."""
    halting.run("UPDATE owner SET name = 'x' WHERE id = 1")
    before = _whole(halting)
    with _answer_lost(halting, "DROP TABLE IF EXISTS `aquarium_restore`", done=done):
        if done:
            halting.restore(exported("sqlite"))
        else:
            with pytest.raises(AdapterError) as raised:
                halting.restore(exported("sqlite"))
            assert raised.value.message_key == "external_db_unavailable"
    assert halting.backup.interrupted() is None
    if done:
        assert halting.rows() == _expected()
        assert halting.names() == {"owner", "sample", "label", "names", "alembic_version"}
    else:
        assert _whole(halting) == before


def test_old_tables_that_could_not_go_are_told_and_removed_by_the_next_restore(
    halting: Place,
    exported: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def refused(*_arguments: object) -> None:
        raise OperationalError("DROP TABLE", {}, Exception("refused"))

    with monkeypatch.context() as patched, caplog.at_level(logging.WARNING):
        patched.setattr(replacing, "_forget", refused)
        halting.restore(exported("sqlite"))  # the new state is complete: no error
    assert [record.msg for record in caplog.records] == [Event.EXTERNAL_DB_OLD_TABLES]
    assert halting.rows() == _expected()
    assert halting.backup.interrupted() is None
    assert "aquarium_old_0" in halting.names()
    halting.restore(exported("sqlite"))
    assert halting.names() == {"owner", "sample", "label", "names", "alembic_version"}


def test_a_view_that_cannot_go_leaves_every_one_as_it_was(
    halting: Place, exported: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    halting.run("CREATE VIEW views_first AS SELECT id FROM names")
    before = _whole(halting)
    real = replacing._run
    dropped: list[str] = []

    def run(connection: Connection, statement: str) -> None:
        if statement.startswith("DROP VIEW") and len(dropped) < 2:
            dropped.append(statement)
            if len(dropped) == 2:
                raise OperationalError(statement, {}, Exception("refused"))
        real(connection, statement)

    monkeypatch.setattr(replacing, "_run", run)
    with pytest.raises(AdapterError):
        halting.restore(exported("sqlite"))
    assert len(dropped) == 2
    assert _whole(halting) == before


def test_an_empty_marker_stops_nothing(halting: Place, exported: Callable[[str], Path]) -> None:
    """The process ended between making it and writing the name: nothing was touched yet."""
    halting.run("CREATE TABLE aquarium_restore (backup VARCHAR(255) NOT NULL)")
    assert halting.backup.interrupted() is None
    _require_whole(halting)
    with pytest.raises(RuntimeError), halting.restoring(exported("sqlite")):
        raise RuntimeError
    assert halting.rows() == _expected()
    halting.restore(exported("sqlite"))
    assert halting.names() == {"owner", "sample", "label", "names", "alembic_version"}


def test_the_lock_is_held_again_while_the_old_state_comes_back(
    halting: Place, exported: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process that migrates meanwhile would change tables that go away."""
    held: list[tuple[bool, int]] = []
    real = replacing._run

    def run(connection: Connection, statement: str) -> None:
        if statement.startswith("RENAME TABLE `aquarium_old_0`") or " TO `owner`" in statement:
            name = dialects._lock_name(connection)
            mine = connection.exec_driver_sql(
                "SELECT IS_USED_LOCK(%s) = connection_id(), @@SESSION.foreign_key_checks", (name,)
            ).one()
            held.append((bool(mine[0]), int(mine[1])))
        real(connection, statement)

    monkeypatch.setattr(replacing, "_run", run)
    with pytest.raises(AdapterError), _answer_lost(halting, "INSERT INTO owner"):
        halting.restore(exported("sqlite"))
    assert held == [(True, 0)]  # ... and no key is checked while tables change their names


# aquarium:end part database-servers
