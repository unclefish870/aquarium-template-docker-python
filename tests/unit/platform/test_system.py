"""Program facts and volume probes."""

import platform
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError
from app.kernel.program import Standards
from app.platform.system import free_bytes, is_writable, read_program_info

ROOT = Path(__file__).resolve().parents[3]


def test_name_and_version_come_from_pyproject() -> None:
    info = read_program_info(ROOT / "pyproject.toml")
    assert (info.name, info.version) == ("aquarium", "1.0.0")
    assert info.python == platform.python_version()
    assert info.architecture == platform.machine()


def test_the_license_and_the_aquarium_template_come_with_the_program() -> None:
    info = read_program_info(ROOT / "pyproject.toml", ROOT / "config" / "build" / "targets.toml")
    assert info.license == "MIT"
    assert info.aquarium.version == "1.0.0"
    assert info.aquarium.repository.startswith("https://github.com/")
    assert info.aquarium.copyright.startswith("Copyright (c) ")
    assert info.version_line() == f"aquarium 1.0.0 (Aquarium 1.0.0, Python {info.python})"
    without = read_program_info(ROOT / "pyproject.toml", ROOT / "missing.toml")
    assert without.aquarium == Standards()
    assert without.version_line() == f"aquarium 1.0.0 (Python {info.python})"


def test_a_pyproject_without_version_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    with pytest.raises(ConfigError):
        read_program_info(tmp_path / "pyproject.toml")


def test_free_space_and_writability(tmp_path: Path) -> None:
    assert (free_bytes(tmp_path) or 0) > 0
    assert free_bytes(tmp_path / "missing") is None
    assert is_writable(tmp_path) is True
    assert is_writable(tmp_path / "missing") is False
    assert list(tmp_path.iterdir()) == []
