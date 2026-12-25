"""The shared fixtures and hooks for the variants' own tests (docs/development.md).

pytest hands the fixtures of a `conftest.py` to the tests below its folder only. The tests of a
variant lie with its files, so this file hands them those of tests/conftest.py. It takes that file
as pytest itself loads it, never as a second copy with lists of its own: what its hooks note, its
fixtures read. The setup step moves the chosen variant's tests into tests/ and removes this file.
"""

import importlib.util
import sys
from importlib.abc import Loader
from importlib.machinery import ModuleSpec
from pathlib import Path
from typing import cast

import pytest
from _pytest.fixtures import FixtureFunctionDefinition

_NAME = "tests.conftest"  # as pytest names it with `--import-mode=importlib`
_FILE = Path(__file__).resolve().parents[1] / "tests" / "conftest.py"

if _NAME not in sys.modules:  # a run that names only tests of a variant
    _spec = cast("ModuleSpec", importlib.util.spec_from_file_location(_NAME, _FILE))
    sys.modules[_NAME] = importlib.util.module_from_spec(_spec)
    cast("Loader", _spec.loader).exec_module(sys.modules[_NAME])
shared = sys.modules[_NAME]

globals().update(
    {name: one for name, one in vars(shared).items() if isinstance(one, FixtureFunctionDefinition)}
)


def pytest_addoption(pluginmanager: pytest.PytestPluginManager) -> None:
    """Brings the hooks and options too when no test of tests/ runs beside the variant's."""
    if not pluginmanager.is_registered(shared):
        pluginmanager.register(shared, str(_FILE))
