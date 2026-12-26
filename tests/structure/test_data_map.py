"""The data map names every place the program keeps something, and nothing contradicts it (DAT-01).

config/build/data_map.toml is read by scripts/data_map.py; here it is compared with the shipped
configuration (`data.folders`, `external_paths`), with the tables of the program's own external
database (DAT-13) and with what a backup leaves out (BAK-02), and each check is shown to find a
difference. The test that /config holds only known files reads it
too (tests/integration/test_internal_data_program.py).
"""

from dataclasses import replace

import pytest

import data_map
from app.bootstrap import (
    EXTERNAL_MODELS,  # aquarium:block external-db
    kept_out_of_backups,
)
from app.kernel.paths import AppPaths
from app.modules.backup.adapters.local_data import ALWAYS_EXCLUDED

# aquarium:begin block external-db
from app.platform.gateways.relational_gateway.migration import model_modules

# aquarium:end block external-db
from blocks import ROOT
from conftest import shipped_config

PLACES = data_map.load(ROOT)
DEFAULTS = shipped_config().defaults


def _left_out() -> set[str]:
    return set(ALWAYS_EXCLUDED) | set(DEFAULTS.backup.exclude)


def _place(  # noqa: PLR0913 - one per field of an entry
    *,
    name: str = "files/",
    kind: str = "data-folder",
    where: str = "/data",
    module: str = "kernel",
    kept: str = "k",
    backup: bool = False,
) -> data_map.Place:
    return data_map.Place(name, kind, where, module, "p", kept, backup)


def test_the_data_folders_are_those_of_the_map() -> None:
    assert data_map.folder_mismatches(PLACES, DEFAULTS.data.folders) == []


def test_a_data_folder_missing_from_the_map_is_found() -> None:
    folders = {**DEFAULTS.data.folders, "photos": "imported photos"}
    assert data_map.folder_mismatches(PLACES, folders) == [
        "photos/ is in data.folders but not in the data map"
    ]
    assert data_map.folder_mismatches((*PLACES, _place(name="scans/")), DEFAULTS.data.folders) == [
        "scans/ is in the data map but not in data.folders"
    ]


def test_every_external_path_has_its_entry() -> None:
    assert data_map.external_mismatches(PLACES, DEFAULTS.external_paths) == []


def test_an_external_path_without_its_entry_is_found() -> None:
    photos = _place(name="photos", kind="external-path", where="external_paths.photos")
    assert data_map.external_mismatches(PLACES, {"photos": object()}) == [
        "external_paths.photos has no entry in the data map"
    ]
    assert data_map.external_mismatches((*PLACES, photos), {}) == [
        "external_paths.photos is in the data map but not configured"
    ]
    assert data_map.external_mismatches((*PLACES, photos), {"photos": object()}) == []


# aquarium:begin block external-db
def test_every_table_of_the_external_database_has_its_entry() -> None:
    tables = model_modules(EXTERNAL_MODELS).tables
    assert data_map.table_mismatches(PLACES, tables) == []


# aquarium:end block external-db
def test_a_table_without_its_entry_and_an_entry_without_its_table_are_found() -> None:
    photo = _place(name="photo", kind="external-db", where="external-db", backup=True)
    assert data_map.check([photo]) == []
    assert data_map.table_mismatches([], ["photo"]) == [
        "the table photo of the external database has no entry in the data map"
    ]
    assert data_map.table_mismatches([photo], []) == [
        "photo is in the data map, but no model declares the table"
    ]
    assert data_map.table_mismatches([photo, _place()], ["photo"]) == []


def test_the_map_says_what_a_backup_leaves_out() -> None:
    kept_out = kept_out_of_backups(AppPaths.container(), DEFAULTS)
    assert data_map.backup_mismatches(PLACES, _left_out(), kept_out) == []


def test_a_wrong_backup_entry_is_found() -> None:
    kept_out = kept_out_of_backups(AppPaths.container(), DEFAULTS)
    flipped = [replace(p, backup=not p.backup) if p.name == "logs/" else p for p in PLACES]
    assert data_map.backup_mismatches(flipped, _left_out(), kept_out) == [
        "logs/: backup = true, but a backup leaves it out"
    ]
    flipped = [replace(p, backup=not p.backup) if p.name == "core.sqlite" else p for p in PLACES]
    assert data_map.backup_mismatches(flipped, _left_out(), kept_out) == [
        "core.sqlite: backup = false, but a backup holds it"
    ]
    assert data_map.backup_mismatches(PLACES, _left_out(), (*kept_out, "web/other")) == [
        "web/other is kept out of backups but has no entry"
    ]


@pytest.mark.parametrize(
    ("place", "problem"),
    [
        (_place(kind="folder"), "/data/files/: unknown kind 'folder'"),
        (_place(where="/config"), "/config/files/: its kind data-folder lies in /data"),
        (_place(kept=" "), "/data/files/ lacks kept"),
        (
            _place(backup=True),
            "/data/files/: a backup holds only /config and the program's own external database",
        ),
        (
            _place(kind="config-folder", where="/config", module="example", name="example/"),
            "/config/example/: a module keeps its files on /config only in program/example/"
            f" or as documents/example{data_map.DOCUMENTS}",
        ),
        (
            _place(
                kind="config-file",
                where="/config",
                module="example",
                name=f"documents/x{data_map.DOCUMENTS}",
            ),
            f"/config/documents/x{data_map.DOCUMENTS}: a module keeps its files on /config only in"
            f" program/example/ or as documents/example{data_map.DOCUMENTS}",
        ),
        (
            _place(kind="external-path", where="external_paths.scans", name="photos"),
            "external_paths.scans/photos: its kind external-path lies in external_paths.photos",
        ),
    ],
)
def test_the_check_finds_a_malformed_entry(place: data_map.Place, problem: str) -> None:
    assert data_map.check([place]) == [problem]


def test_a_module_folder_and_a_listed_twice_entry() -> None:
    folder = _place(
        kind="config-folder", where="/config", module="example", name="program/example/"
    )
    assert data_map.check([folder]) == []
    group = _place(
        kind="config-file",
        where="/config",
        module="example",
        name=f"documents/example{data_map.DOCUMENTS}",
    )
    assert data_map.check([group]) == []
    assert data_map.check([_place(), _place()]) == ["/data/files/ is listed twice"]


def test_a_database_brings_its_companions_and_only_config_is_known() -> None:
    known = data_map.known_files(PLACES)
    assert {"core.sqlite-wal", "program.sqlite-shm", "locks/"} <= set(known)
    assert "files/" not in known


def test_an_entry_knows_the_regions_of_the_markers_around_it() -> None:
    text = (  # `@` keeps the markers from being some of this file
        "[[place]]\n# @begin block outer\n# @begin part inner\n[[place]]\n"
        "# @end part inner\n[[place]]\n# @end block outer\n[[place]]\n"
    ).replace("@", "aquarium:")
    lines = data_map.lines_with_regions(text)
    around = [regions for line, regions in lines if line == "[[place]]"]
    assert around == [(), ("block outer", "part inner"), ("block outer",), ()]
    marker = "<!-- aquarium" + ":{} -->"
    assert data_map.line_markers(around[1]) == [marker.format(one) for one in around[1]]
    regions = {place.name: place.regions for place in PLACES}
    assert regions["external_db.revision"] == ("block external-db",)  # aquarium:block external-db
    assert regions["checksum_run"] == ("block example-db",)  # aquarium:block example-db
    assert regions["originals/"] == ()
