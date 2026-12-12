"""A backup of the external database moves between all four databases (BAK-02, BAK-09, DAT-13).

The same rows in PostgreSQL, MariaDB, MySQL and a SQLite file give the same export, and the export
of each restores into each, with every value, key and counter; what a restore does when it fails
or ends halfway is here too. It runs on a SQLite file, quickly, and on each server whose variable
is set (tests/support/external_databases.py).
"""

import json
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    Enum,
    Integer,
    MetaData,
    Table,
    Uuid,
    create_engine,
    insert,
    inspect,
    select,
)
from sqlalchemy.exc import OperationalError

from app.kernel.errors import AdapterError, RefusedError, UnsupportedVersionError
from app.platform.gateways.relational_gateway import backup as backup_module
from app.platform.gateways.relational_gateway import replacing
from app.platform.gateways.relational_gateway.backup import DATABASE, FORMAT, ExternalBackup
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from app.platform.gateways.relational_gateway.dialects import migration_lock
from app.platform.gateways.relational_gateway.migration import require_whole, upgrade_on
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
            if self.kind != "sqlite":  # there the lock is the transaction
                connection.commit()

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
            if self.kind == "postgresql":  # a row with its number given leaves its counter alone
                for table, last in (("owner", 2**53 + 1), ("sample", 14)):
                    connection.exec_driver_sql(f"SELECT setval('{table}_id_seq', {last})")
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


# Not on MySQL, where a trigger needs the rights of an administrator; it goes MariaDB's way.
TRIGGERS = {
    "sqlite": "CREATE TRIGGER log_owner AFTER INSERT ON owner BEGIN "
    "INSERT INTO label (lang, word, text) VALUES ('xx', NEW.name, 'logged'); END",
    "mariadb": "CREATE TRIGGER log_owner AFTER INSERT ON owner FOR EACH ROW "
    "INSERT INTO label (lang, word, text) VALUES ('xx', NEW.name, 'logged')",
    "postgresql": "CREATE FUNCTION log_owner() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
    "INSERT INTO label (lang, word, text) VALUES ('xx', NEW.name, 'logged'); RETURN NEW; END $$; "
    "CREATE TRIGGER log_owner AFTER INSERT ON owner FOR EACH ROW EXECUTE FUNCTION log_owner()",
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
        (DATABASE, lambda text: text.replace('"sample"', '"label"')),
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
    assert _whole(filled) == before


@pytest.mark.parametrize(
    ("old", "new", "keys"),
    [
        ('"anna"', "null", ("external_restore_failed",) * 2),  # NOT NULL
        # A foreign key to nothing: PostgreSQL finds it itself, on the others the gateway looks.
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
    assert raised.value.message_key == keys[filled.kind == "postgresql"]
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
    "postgresql": ("CREATE TABLE odd (id INTEGER PRIMARY KEY, tags text[])", "odd.tags"),
    "mariadb": ("CREATE TABLE odd (id INTEGER PRIMARY KEY, pick SET('a', 'b'))", "odd.pick"),
    "mysql": ("CREATE TABLE odd (id INTEGER PRIMARY KEY, pick SET('a', 'b'))", "odd.pick"),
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
    """SQLite and PostgreSQL hold one when it was not written through the gateway's types."""
    source = place("sqlite")
    source.migrate()
    source.fill()
    source.run("UPDATE sample SET ratio = 9e999 WHERE id = 10")
    with pytest.raises(RefusedError) as raised:
        source.backup.export(tmp_path)
    assert (raised.value.message_key, raised.value.params["table"]) == (
        "external_backup_value",
        "sample",
    )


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
