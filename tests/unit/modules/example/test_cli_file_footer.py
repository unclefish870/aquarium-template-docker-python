"""The footer below `dir file` (CLI-12); the file list belongs to the example module."""

from datetime import UTC, datetime
from pathlib import Path

from app.entrypoints.cli.render import FOOTERS
from app.modules.example import FileEntry, FileList
from app.platform.i18n import Translator, load_texts

ROOT = Path(__file__).resolve().parents[4]
T = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
NOW = datetime(2026, 11, 11, 12, tzinfo=UTC)


def test_the_file_footer_counts_files_with_their_size_and_names_the_folders() -> None:
    entries = (
        FileEntry(Path("/data/a.jpg"), 1_200_000_000, NOW, folder=False),
        FileEntry(Path("/data/b.jpg"), 0, NOW, folder=False),
        FileEntry(Path("/data/sub"), 0, NOW, folder=True),
    )
    footer = FOOTERS["dir_file"](FileList(Path("/data"), entries), T)
    assert footer == "2 file(s) \N{MIDDLE DOT} 1.2 GB \N{MIDDLE DOT} 1 folder(s)"
    assert FOOTERS["dir_file"](FileList(Path("/data"), ()), T) is None
