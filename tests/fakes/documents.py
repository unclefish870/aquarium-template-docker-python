"""A writer process for the TinyDB tests (DAT-07): a process imports it by module name."""

from pathlib import Path

from app.platform.documents import opened


def add(path: str, folder: str, count: int) -> None:
    """Inserts `count` documents, one use of the file each."""
    for number in range(count):
        with opened(Path(path), Path(folder)) as database:
            database.insert({"n": number})
