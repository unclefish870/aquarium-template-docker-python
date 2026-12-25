"""The kept results (DAT-18) as the program wires them, for a test's own config volume."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from app.platform.config_files import ConfigFiles
from app.platform.document_record import Write
from app.platform.document_writer import DocumentFiles
from app.platform.results import KeptResults


def results_in(
    config: Path,
    *,
    write: Write | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> KeptResults:
    """The results below `config`, at most one megabyte, written by the process itself."""
    files, folder = ConfigFiles(config), config / "documents"
    (config / "locks").mkdir(parents=True, exist_ok=True)
    own = DocumentFiles(folder, files, config / "locks")
    return KeptResults(folder, write or own.write_one, own.discard_damaged, 1, now)
