"""The optional caps from the environment: `WEB_WORKERS_MAX`, `JOBS_MAX_PARALLEL` (CTR-16)."""

from pathlib import Path

import pytest

from app.bootstrap import most_jobs
from app.kernel.paths import AppPaths
from app.modules.jobs.application.slots import MAX_JOBS
from app.watching import workers_max
from conftest import ROOT


@pytest.mark.parametrize(
    ("value", "capped"),
    [(None, None), ("", None), ("0", 2), ("1", 2), ("3", 3), ("64", 64), ("six", None)],
)
def test_the_watcher_reads_web_workers_max_as_settings_xml_defines_it(
    tmp_path: Path, value: str | None, capped: int | None
) -> None:
    """Empty or unset: no cap; below 2: 2; invalid: no cap, `serve` refused it at its start."""
    paths = AppPaths(ROOT, tmp_path, tmp_path, tmp_path)
    environ = {} if value is None else {"WEB_WORKERS_MAX": value}
    assert workers_max(paths, environ) == capped


@pytest.mark.parametrize(
    ("value", "most"), [("", MAX_JOBS), ("0", 1), ("1", 1), ("3", 3), ("12", 8)]
)
def test_jobs_max_parallel_caps_the_jobs_at_a_time_between_one_and_eight(
    value: str, most: int
) -> None:
    assert most_jobs(value) == most
