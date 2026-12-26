"""Reads the data map, config/build/data_map.toml: every place the program keeps something (DAT-01).

generate_docs.py writes its tables into docs/data.md; the tests read the files /config may hold
from it and compare it with data.folders, external_paths, the tables of the program's own external
database and what a backup leaves out (DAT-17).
"""

import re
import tomllib
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

PATH = Path("config/build/data_map.toml")
KINDS = frozenset(
    {"database", "config-file", "config-folder", "data-folder", "external-path", "external-db"}
)
KERNEL = "kernel"
# SQLite's own files beside a database, and the log of the database engine (DAT-11).
COMPANIONS = (
    "-wal",
    "-shm",
    "-mw",  # aquarium:variant reef
)
# The segments of the engine's log, after the database's name.
_SEGMENT = re.compile(r"-mw\.\d+")  # aquarium:variant reef
# The ending of a group of documents.
DOCUMENTS = ".tinydb"  # aquarium:variant reef
# Where each kind lies.
_WHERE = {
    "database": "/config",
    "config-file": "/config",
    "config-folder": "/config",
    "data-folder": "/data",
    "external-db": "external-db",
}
_TEXTS = ("purpose", "kept", "module")
_FIELDS = ("name", "kind", "where", "module", "purpose", "kept", "backup")
_REGION = re.compile(r"aquarium:(begin|end) ((?:block|part|variant) [\w-]+)")


@dataclass(frozen=True, slots=True)
class Place:
    """One entry of the data map.

    Attributes:
        name: The file or folder in its place; a folder ends with a slash. For the kind
            `external-db` the name of a table.
        kind: What it is (`KINDS`).
        where: `/config`, `/data`, `external_paths.<key>` or `external-db`.
        module: `kernel` or the owning module.
        purpose: What it holds.
        kept: How long, or what bounds it (DAT-17).
        backup: Whether a backup holds it, with the default settings.
        regions: The regions of blocks.toml around the entry.
    """

    name: str
    kind: str
    where: str
    module: str
    purpose: str
    kept: str
    backup: bool
    # The regions of blocks.toml around the entry, as their markers name them: `block external-db`.
    regions: tuple[str, ...] = ()

    @property
    def folder(self) -> bool:
        """Whether the place is a folder, holding anything below it."""
        return self.name.endswith("/")

    @property
    def top(self) -> str:
        """Its first path part, as /config lists it."""
        return self.name.split("/", 1)[0]


def load(root: Path) -> tuple[Place, ...]:
    """Reads and checks the data map of a repository.

    Raises:
        ValueError: An entry is malformed; the message names it.
    """
    text = (root / PATH).read_text(encoding="utf-8")
    entries = tomllib.loads(text).get("place", [])
    problems = [
        f"entry {number}: needs exactly the fields {', '.join(_FIELDS)}"
        for number, entry in enumerate(entries, 1)
        if set(entry) != set(_FIELDS) or not isinstance(entry.get("backup"), bool)
    ]
    if problems:
        raise ValueError("; ".join(problems))
    places = tuple(
        Place(**entry, regions=around)
        for entry, around in zip(entries, _regions(text), strict=True)
    )
    problems = check(places)
    if problems:
        raise ValueError("; ".join(problems))
    return places


def check(places: Iterable[Place]) -> list[str]:
    """What is wrong with the entries, each named; empty when the map is sound."""
    problems, seen = [], set()
    for place in places:
        if (place.where, place.name) in seen:
            problems.append(f"{place.where}/{place.name} is listed twice")
        seen.add((place.where, place.name))
        problems.extend(_problems(place))
    return problems


def _problems(place: Place) -> list[str]:
    """What is wrong with one entry."""
    label = f"{place.where}/{place.name}"
    if place.kind not in KINDS:
        return [f"{label}: unknown kind {place.kind!r}"]
    expected = _WHERE.get(place.kind, f"external_paths.{place.name}")
    found = (
        [] if place.where == expected else [f"{label}: its kind {place.kind} lies in {expected}"]
    )
    # kept: nothing grows without bound (DAT-17)
    found += [f"{label} lacks {name}" for name in _TEXTS if not getattr(place, name).strip()]
    folder = f"program/{place.module}/"
    own = place.kind == "config-folder" and place.name.startswith(folder)
    documents = place.kind == "config-file" and place.name == f"documents/{place.module}{DOCUMENTS}"
    if place.where == "/config" and place.module != KERNEL and not (own or documents):
        found.append(
            f"{label}: a module keeps its files on /config only in {folder}"
            f" or as documents/{place.module}{DOCUMENTS}"
        )
    if place.where != "/config" and place.backup and place.kind != "external-db":
        found.append(
            f"{label}: a backup holds only /config and the program's own external database"
        )
    return found


def is_known(name: str, known: Iterable[str]) -> bool:
    """Whether /config may hold a file.

    By its name, below a known folder, or as a segment of the database engine's log next to a
    known database.
    """
    known = tuple(known)
    if name in known or any(name.startswith(folder) for folder in known if folder.endswith("/")):
        return True
    segment = False
    # aquarium:begin variant reef
    base, _, number = name.rpartition("-mw.")
    segment = f"{base}-mw" in known and _SEGMENT.fullmatch(f"-mw.{number}") is not None
    # aquarium:end variant reef
    return segment


def known_files(places: Iterable[Place]) -> tuple[str, ...]:
    """What /config may hold: files by name, folders with a trailing slash."""
    found = []
    for place in places:
        if place.where != "/config":
            continue
        found.append(place.name)
        if place.kind == "database":
            found.extend(place.name + suffix for suffix in COMPANIONS)
    return tuple(found)


def backup_mismatches(
    places: Iterable[Place], excluded: Iterable[str], kept_out: Iterable[str]
) -> list[str]:
    """Entries of /config whose `backup` disagrees with what a backup leaves out.

    Args:
        places: The data map.
        excluded: The top-level names a backup leaves out (BAK-02).
        kept_out: The files below /config a backup leaves out and a restore keeps.
    """
    excluded, kept_out = set(excluded), set(kept_out)
    config = [place for place in places if place.where == "/config"]
    problems = [
        f"{place.name}: backup = {str(place.backup).lower()}, but a backup "
        + ("leaves it out" if place.backup else "holds it")
        for place in config
        if place.backup == (place.top in excluded or place.name in kept_out)
    ]
    names = {place.name for place in config}
    problems.extend(f"{name} is kept out of backups but has no entry" for name in kept_out - names)
    return problems


def folder_mismatches(places: Iterable[Place], folders: Iterable[str]) -> list[str]:
    """Differences between the data folders of the map and `data.folders` (with the fixed ones)."""
    mapped = {place.name for place in places if place.kind == "data-folder"}
    configured = {f"{name}/" for name in folders} | {
        "backups/",
        ".work/",
    }  # fixed, never in data.folders
    return [
        f"{name} is in data.folders but not in the data map" for name in configured - mapped
    ] + [f"{name} is in the data map but not in data.folders" for name in mapped - configured]


def external_mismatches(places: Iterable[Place], external: Mapping[str, object]) -> list[str]:
    """Keys of `external_paths` without their entry, and entries without their key."""
    mapped = {place.name for place in places if place.kind == "external-path"}
    return [
        f"external_paths.{key} has no entry in the data map" for key in external.keys() - mapped
    ] + [
        f"external_paths.{key} is in the data map but not configured"
        for key in mapped - external.keys()
    ]


def table_mismatches(places: Iterable[Place], tables: Iterable[str]) -> list[str]:
    """Tables of the program's own external database without their entry, and entries without one.

    Args:
        places: The data map.
        tables: The names of the tables the modules' models declare (DAT-13).
    """
    mapped = {place.name for place in places if place.kind == "external-db"}
    declared = set(tables)
    return sorted(
        f"the table {name} of the external database has no entry in the data map"
        for name in declared - mapped
    ) + sorted(
        f"{name} is in the data map, but no model declares the table" for name in mapped - declared
    )


def table(places: Iterable[Place], *, backup: bool) -> str:
    """A table of docs/data.md, a row inside a region of blocks.toml with its marker.

    Args:
        places: The entries of the table.
        backup: With the column whether a backup holds the entry (/config); otherwise with the
            column where it lies.
    """
    lines = (
        ["| Entry | Content | Kept | Backup |", "| --- | --- | --- | --- |"]
        if backup
        else ["| Entry | Where | Content | Kept |", "| --- | --- | --- | --- |"]
    )
    for place in places:
        cells = [f"`{place.name}`", place.purpose, place.kept]
        if backup:
            cells.append("yes" if place.backup else "no")
        else:
            cells.insert(1, f"`{place.where}`")
        lines.append(" ".join(["| " + " | ".join(cells) + " |", *line_markers(place.regions)]))
    return "\n".join(lines) + "\n"


def lines_with_regions(text: str) -> Iterator[tuple[str, tuple[str, ...]]]:
    """Every line but the markers, with the regions of blocks.toml around it, the outer one first.

    A region is named as its markers name it: `block external-db`, `part worker-limit`.
    """
    around: list[str] = []
    for line in text.splitlines():
        marker = _REGION.search(line)
        if marker is None:
            yield line, tuple(around)
        elif marker[1] == "begin":
            around.append(marker[2])
        else:
            around.remove(marker[2])


def line_markers(regions: Iterable[str]) -> list[str]:
    """The markers for one line of Markdown that belongs to these regions."""
    return [f"<!-- aquarium:{region} -->" for region in regions]


def _regions(text: str) -> list[tuple[str, ...]]:
    """The regions around every `[[place]]`, in order."""
    return [around for line, around in lines_with_regions(text) if line.strip() == "[[place]]"]
