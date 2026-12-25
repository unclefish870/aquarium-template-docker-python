"""scripts/reference.py: the reference database written back to its seeds (DAT-09)."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

import reference as script
from app.platform import reference
from databases import set_up


@pytest.fixture(autouse=True)
def _program_django() -> None:
    """The build runs in the program's Django here; its own one is the image build's (e2e)."""
    set_up()


def _repository(tmp_path: Path) -> Path:
    folder = tmp_path / "reference"
    (folder / "seed").mkdir(parents=True)
    seed = "extension,media_type\njson,application/json\n"
    (folder / "seed" / "media_type.csv").write_text(seed, encoding="utf-8-sig")
    reference.build(folder / "seed", folder / "reference.sqlite")
    return folder


def test_dump_writes_a_change_of_the_database_back_to_its_seed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _repository(tmp_path)
    with closing(sqlite3.connect(folder / "reference.sqlite")) as connection, connection:
        connection.execute("INSERT INTO media_type VALUES ('gif', 'image/gif')")
    assert script.main(["dump"], root=tmp_path) == 0
    seed = (folder / "seed" / "media_type.csv").read_text(encoding="utf-8-sig")
    assert seed == "extension,media_type\ngif,image/gif\njson,application/json\n"
    tables = ["color_pair.csv", "media_type.csv", "schedule_form.csv", "sign_in_way.csv"]
    # aquarium:begin block installable-app
    tables += ["app_icon.csv", "app_shortcut.csv"]
    # aquarium:end block installable-app
    # aquarium:begin block example
    tables.append("approval_move.csv")
    # aquarium:end block example
    assert sorted(path.name for path in (folder / "seed").iterdir()) == sorted(tables)
    assert "reference/seed/media_type.csv: 2 rows" in capsys.readouterr().out
    reference.refresh(folder / "seed", folder / "reference.sqlite")  # agrees: kept as it is
    with closing(sqlite3.connect(folder / "reference.sqlite")) as connection:
        assert connection.execute("SELECT count(*) FROM media_type").fetchone() == (2,)


def test_dump_without_a_database_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "reference" / "seed").mkdir(parents=True)
    assert script.main(["dump"], root=tmp_path) == 1
    assert "no reference database" in capsys.readouterr().err
