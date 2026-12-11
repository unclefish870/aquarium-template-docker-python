"""Human output of `dir file` and `type file` (example module)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entrypoints.cli import render_project as render
from app.modules.example import FileEntry, FileList
from app.platform.i18n import Translator, load_texts

ROOT = Path(__file__).resolve().parents[4]
T = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")


MOMENT = datetime(2026, 10, 22, 9, 30, tzinfo=UTC)


def test_files_are_listed_with_time_size_and_name() -> None:
    files = FileList(
        Path("/data"),
        (
            FileEntry(Path("/data/a.txt"), 999, MOMENT, folder=False),
            FileEntry(Path("/data/photos"), 0, MOMENT, folder=True),
        ),
    )
    assert render.render_file_list(files, T) == [
        "2026-10-22 09:30       999 B  a.txt",
        "2026-10-22 09:30         0 B  photos/",
    ]
    assert render.render_file_list(FileList(Path("/data"), ()), T) == ["The folder /data is empty."]


def test_one_file_shows_every_field() -> None:
    entry = FileEntry(Path("/data/a.txt"), 1_234_567, MOMENT, folder=False)
    assert render.render_file(entry, T) == [
        "Path: /data/a.txt",
        "Kind: file",
        "Size: 1.2 MB",
        "Changed: 2026-10-22 09:30",
    ]


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (0, "0 B"),
        (999, "999 B"),
        (1000, "1.0 KB"),
        (1_500_000, "1.5 MB"),
        (10**9, "1.0 GB"),
        (10**12, "1.0 TB"),
        (10**16, "10000.0 TB"),
    ],
)
def test_sizes_use_decimal_units(size: int, text: str) -> None:
    entry = FileEntry(Path("/data/a"), size, MOMENT, folder=False)
    assert render.render_file(entry, T)[2] == f"Size: {text}"
