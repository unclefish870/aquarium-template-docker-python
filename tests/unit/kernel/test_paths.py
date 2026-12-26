"""The program's folders named by the config folder (DAT-18, CTR-15), without starting anything.

Many slow tests notice a mistake here too. These say it at once, which also keeps the mutation
tests short: mutmut starts with the fastest test (QUA-11).
"""

import json
import tempfile
from pathlib import Path

import pytest

from app.kernel.paths import (
    AppPaths,
    paths_variable,
    rack_cache_for,  # aquarium:part rack-cache
    run_folder_for,
)

CONFIG = Path("/srv/program/config")
DIGEST = "f90984f24ea41d92"  # the first 16 digits of the SHA-256 of CONFIG


def test_the_container_keeps_the_cache_and_the_run_folder_on_its_tmpfs() -> None:
    # aquarium:begin part rack-cache
    assert rack_cache_for(Path("/config")) == Path("/run/aquarium/cache")
    # aquarium:end part rack-cache
    assert run_folder_for(Path("/config")) == Path("/run/aquarium")


def test_elsewhere_both_are_in_the_temporary_folder_named_after_the_config_folder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", "/somewhere")
    # aquarium:begin part rack-cache
    assert rack_cache_for(CONFIG) == Path(f"/somewhere/cache-{DIGEST}")
    # aquarium:end part rack-cache
    assert run_folder_for(CONFIG) == Path(f"/somewhere/run-{DIGEST}")


def test_the_children_learn_the_four_folders_of_the_program() -> None:
    paths = AppPaths(
        program=Path("/a/program"),
        config=Path("/a/config"),
        secrets=Path("/a/secrets"),
        data=Path("/a/data"),
    )
    assert json.loads(paths_variable(paths)) == {
        "program": "/a/program",
        "config": "/a/config",
        "secrets": "/a/secrets",
        "data": "/a/data",
    }
