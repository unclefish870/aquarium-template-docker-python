"""The optional caps from the environment, such as `JOBS_MAX_PARALLEL` (CTR-16)."""

from pathlib import Path  # aquarium:part worker-limit

import pytest

from app.bootstrap import most_jobs
from app.kernel.paths import AppPaths  # aquarium:part worker-limit
from app.modules.jobs.application.slots import MAX_JOBS
from app.watching import max_workers  # aquarium:part worker-limit
from conftest import ROOT  # aquarium:part worker-limit


# aquarium:begin part worker-limit
@pytest.mark.parametrize(
    ("value", "capped"),
    [(None, None), ("", None), ("0", 2), ("1", 2), ("3", 3), ("64", 64), ("six", None)],
)
def test_the_watcher_reads_web_max_workers_as_settings_xml_defines_it(
    tmp_path: Path, value: str | None, capped: int | None
) -> None:
    """Empty or unset: no cap; below 2: 2; invalid: no cap, `serve` refused it at its start."""
    paths = AppPaths(ROOT, tmp_path, tmp_path, tmp_path)
    environ = {} if value is None else {"WEB_MAX_WORKERS": value}
    assert max_workers(paths, environ) == capped


# aquarium:end part worker-limit


@pytest.mark.parametrize(
    ("value", "most"), [("", MAX_JOBS), ("0", 1), ("1", 1), ("3", 3), ("12", 8)]
)
def test_jobs_max_parallel_caps_the_jobs_at_a_time_between_one_and_eight(
    value: str, most: int
) -> None:
    assert most_jobs(value) == most
