"""The reference database: built from Django's migrations and CSV seeds, read only (DAT-09)."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from django.db.utils import OperationalError

from app.kernel.errors import ConfigError
from app.kernel.events import Event
from app.platform import reference
from app.platform.database import DatabaseError
from app.platform.reference import facts
from databases import core_database, set_up

ROOT = Path(__file__).resolve().parents[3]
SHIPPED = ROOT / "reference"


@pytest.fixture(autouse=True)
def _program_django() -> None:
    """The build runs in the program's Django here; its own one is the image build's (e2e)."""
    set_up()


def _seeds(tmp_path: Path, content: dict[str, str]) -> Path:
    seeds = tmp_path / "seed"
    seeds.mkdir()
    for name, text in content.items():
        (seeds / name).write_text(text, encoding="utf-8-sig")
    return seeds


def test_the_shipped_seeds_build_a_read_only_database(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    target = tmp_path / "reference.sqlite"
    rows = reference.build(SHIPPED / "seed", target)
    assert rows > 0
    assert Event.REFERENCE_BUILT in [record.msg for record in events.records]
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        applied = connection.execute("SELECT app, name FROM django_migrations").fetchall()
        assert ("reference", "0001_initial") in applied
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "reference.sqlite",
        "reference.sqlite.built",
    ]


@pytest.mark.texts
def test_what_the_build_keeps_beside_the_shipped_file_for_a_while_is_no_file_of_git() -> None:
    """DAT-09: the tests build it in the checkout while others list every file Git would commit.

    The file being built and what SQLite keeps beside it, as the build removes them afterward.
    """
    building = f"reference/.reference.sqlite.{'0' * 8}.tmp"
    names = [building + end for end in ("", "-journal", "-wal", "-shm")]
    ignored = subprocess.run(  # noqa: S603 - git on fixed names
        ["git", "check-ignore", "--no-index", *names],  # noqa: S607 - git from PATH
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ignored.stdout.split() == names


def test_the_program_reads_it_through_its_own_alias_and_never_writes(tmp_path: Path) -> None:
    """B3: the models of the app `reference` live in their own database, read only."""
    from app.platform.reference.models import MediaType  # noqa: PLC0415 - Django is set up

    core_database(tmp_path / "core.sqlite")  # Django with the shipped reference database
    reference.build(SHIPPED / "seed", SHIPPED / "reference.sqlite")
    assert MediaType.objects.get(extension="json").media_type == "application/json"
    with pytest.raises(OperationalError, match="readonly"):
        MediaType.objects.create(extension="xyz", media_type="x/y")
    with closing(sqlite3.connect(tmp_path / "core.sqlite")) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert "media_type" not in tables  # never in the core database


def test_the_facts_of_the_program_come_from_their_seeds(tmp_path: Path) -> None:
    """DAT-15: what the code once held as lists it reads from the reference database."""
    core_database(tmp_path / "core.sqlite")  # Django with the shipped reference database
    reference.build(SHIPPED / "seed", SHIPPED / "reference.sqlite")
    assert facts.media_type("csv") == "text/csv"
    assert facts.media_type("unknown") is None
    assert facts.schedule_forms()["@daily"] == "0 0 * * *"
    assert facts.sign_in_ways()["sftp"] == {"password", "key"}
    assert facts.color_pairs()[0] == ("color-text", "color-background", 4.5)
    # aquarium:begin block installable-app
    assert facts.app_icons()[-1] == ("maskable-512.png", "512x512", "maskable")
    assert facts.app_shortcuts()[0] == ("vue.status.title", "/app/")
    # aquarium:end block installable-app


def test_empty_fields_are_null_and_every_row_is_loaded(tmp_path: Path) -> None:
    seeds = _seeds(tmp_path, {"media_type.csv": "extension,media_type\nb,x/b\na,Ä/ä\n"})
    target = tmp_path / "r.sqlite"
    assert reference.build(seeds, target) == 2
    with closing(sqlite3.connect(target)) as connection:
        rows = connection.execute("SELECT * FROM media_type ORDER BY extension").fetchall()
    assert rows == [("a", "Ä/ä"), ("b", "x/b")]


@pytest.mark.parametrize(
    "seed",
    [
        {"unknown.csv": "code\nx\n"},
        {"media_type.csv": "extension,color\nx,red\n"},
        {"media_type.csv": "extension,media_type\nx,\n"},  # an empty field is NULL; not here
    ],
)
def test_a_seed_that_does_not_fit_leaves_the_old_database(
    tmp_path: Path, seed: dict[str, str]
) -> None:
    seeds = _seeds(tmp_path, seed)
    target = tmp_path / "r.sqlite"
    target.write_bytes(b"old")
    with pytest.raises((ConfigError, DatabaseError)):
        reference.build(seeds, target)
    assert target.read_bytes() == b"old"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["r.sqlite", "seed"]


def test_it_is_built_when_missing_or_older_than_a_source(tmp_path: Path) -> None:
    seeds = _seeds(tmp_path, {"media_type.csv": "extension,media_type\na,x/a\n"})
    target = tmp_path / "r.sqlite"
    reference.refresh(seeds, target)
    assert _codes(target) == ["a"]
    (seeds / "media_type.csv").write_text("extension,media_type\nb,x/b\n", encoding="utf-8")
    _later(seeds / "media_type.csv")
    reference.refresh(seeds, target)
    assert _codes(target) == ["b"]
    built = target.stat().st_mtime_ns
    reference.refresh(seeds, target)  # up to date: untouched
    assert target.stat().st_mtime_ns == built


@pytest.mark.texts
def test_a_process_without_the_programs_django_builds_apart_and_sets_none_up(
    tmp_path: Path,
) -> None:
    """`health`, `serve` and the deputy of a command line set up no Django of the program; one
    set up for the build alone would refuse the program's models to a later start in the same
    process (the dev container, a fresh checkout)."""
    seeds = _seeds(tmp_path, {"media_type.csv": "extension,media_type\na,x/a\n"})
    target = tmp_path / "r.sqlite"
    script = (
        "import sys\n"
        "from pathlib import Path\n"
        "from app.platform import reference\n"
        "reference.refresh(Path(sys.argv[1]), Path(sys.argv[2]), apart=True)\n"
        "conf = sys.modules.get('django.conf')\n"
        "print(bool(conf and conf.settings.configured))\n"
    )
    done = subprocess.run(  # noqa: S603 - this interpreter on a fixed script
        [sys.executable, "-c", script, str(seeds), str(target)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.strip() == "False"
    assert _codes(target) == ["a"]


@pytest.mark.texts
def test_a_build_apart_is_reported_as_the_program_s_own(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    seeds = _seeds(tmp_path, {"media_type.csv": "extension,media_type\na,x/a\nb,x/b\n"})
    target = tmp_path / "r.sqlite"
    reference.refresh(seeds, target, apart=True)
    assert _codes(target) == ["a", "b"]
    built = [record for record in events.records if record.msg == Event.REFERENCE_BUILT]
    assert [(record.file, record.rows) for record in built] == [(str(target), 2)]  # type: ignore[attr-defined]


@pytest.mark.texts
@pytest.mark.parametrize(
    "seed",
    [
        {"unknown.csv": "code\nx\n"},
        {"media_type.csv": "extension,color\nx,red\n"},
        {"media_type.csv": "extension,media_type\nx,\n"},
    ],
)
def test_a_build_apart_fails_as_the_build_in_this_process_does(
    tmp_path: Path, seed: dict[str, str]
) -> None:
    seeds = _seeds(tmp_path, seed)
    with pytest.raises((ConfigError, DatabaseError)) as here:
        reference.build(seeds, tmp_path / "here.sqlite")
    with pytest.raises((ConfigError, DatabaseError)) as apart:
        reference.refresh(seeds, tmp_path / "apart.sqlite", apart=True)
    assert type(apart.value) is type(here.value)
    assert apart.value.message_key == here.value.message_key
    expected = {name: str(value) for name, value in here.value.params.items()}
    if isinstance(here.value, DatabaseError):
        expected["file"] = str(tmp_path / "apart.sqlite")  # the file it builds
    assert apart.value.params == expected
    assert sorted(path.name for path in tmp_path.iterdir()) == ["seed"]


def test_a_database_changed_directly_is_kept_and_reported(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    seeds = _seeds(tmp_path, {"media_type.csv": "extension,media_type\na,x/a\n"})
    target = tmp_path / "r.sqlite"
    reference.refresh(seeds, target)
    with closing(sqlite3.connect(target)) as connection, connection:
        connection.execute("INSERT INTO media_type VALUES ('edited', 'x/e')")
    _later(target)
    _later(seeds / "media_type.csv", seconds=20)  # for example after git pull
    reference.refresh(seeds, target)
    assert "edited" in _codes(target)
    assert Event.REFERENCE_KEPT in [record.msg for record in events.records]
    reference.mark_built(target, seeds)  # what dump --reference does
    reference.refresh(seeds, target)
    assert "edited" in _codes(target)  # database and seeds agree
    _later(seeds / "media_type.csv", seconds=30)
    reference.refresh(seeds, target)
    assert _codes(target) == ["a"]


def _codes(target: Path) -> list[str]:
    with closing(sqlite3.connect(target)) as connection:
        query = "SELECT extension FROM media_type ORDER BY extension"
        return [row[0] for row in connection.execute(query)]


def _later(path: Path, seconds: int = 10) -> None:
    later = path.stat().st_mtime + seconds
    os.utime(path, (later, later))


def test_main_builds_below_the_program_folder(tmp_path: Path) -> None:
    program = tmp_path / "app"
    (program / "reference").mkdir(parents=True)
    seeds = _seeds(tmp_path, {"media_type.csv": "extension,media_type\na,x/a\n"})
    seeds.rename(program / "reference" / "seed")
    assert reference.main([str(program)]) == 0
    assert (program / "reference" / "reference.sqlite").exists()
    (program / "reference" / "seed" / "media_type.csv").write_text(
        "extension,x\na,b\n", encoding="utf-8"
    )
    assert reference.main([str(program)]) == 1
