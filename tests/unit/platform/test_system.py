"""Program facts and volume probes."""

import platform
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError
from app.kernel.program import Standards
from app.platform.system import (
    base_image,
    free_bytes,
    is_writable,
    package_version,
    read_components,
    read_notice_texts,
    read_program_info,
)

ROOT = Path(__file__).resolve().parents[3]
# The program's own name and version, and the version of Aquarium it was made from: the template
# is program and Aquarium at once, a project has its own (SET-01).
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
TARGETS = tomllib.loads((ROOT / "config" / "build" / "targets.toml").read_text(encoding="utf-8"))


def test_name_and_version_come_from_pyproject() -> None:
    info = read_program_info(ROOT / "pyproject.toml")
    assert (info.name, info.version) == (PROJECT["name"], PROJECT["version"])
    assert info.python == platform.python_version()
    assert info.architecture == platform.machine()


def test_the_license_and_the_aquarium_template_come_with_the_program() -> None:
    info = read_program_info(ROOT / "pyproject.toml", ROOT / "config" / "build" / "targets.toml")
    program = f"{PROJECT['name']} {PROJECT['version']}"
    assert info.license == PROJECT["license"]
    assert info.aquarium.version == TARGETS["standards"]["version"]
    assert info.aquarium.repository.startswith("https://github.com/")
    assert info.aquarium.copyright.startswith("Copyright (c) ")
    aquarium = f"{info.aquarium.name} {info.aquarium.version}"
    assert info.version_line() == f"{program} ({aquarium}, Python {info.python})"
    without = read_program_info(ROOT / "pyproject.toml", ROOT / "missing.toml")
    assert without.aquarium == Standards()
    assert without.version_line() == f"{program} (Python {info.python})"


def test_the_variant_of_the_family_is_named_with_the_program(tmp_path: Path) -> None:
    """REL-12: a project says which variant it is made from; the template and an old one do not."""
    targets = tmp_path / "targets.toml"
    targets.write_text('[standards]\nversion = "1.5.0"\nvariant = "reef"\n', encoding="utf-8")
    info = read_program_info(ROOT / "pyproject.toml", targets)
    assert (info.aquarium.variant, info.aquarium.name) == ("reef", "Aquarium Reef")
    assert "(Aquarium Reef 1.5.0, Python " in info.version_line()
    assert Standards("1.0.0").name == "Aquarium"


@pytest.mark.parametrize("variant", ["", 'variant = "reef"\n'])
def test_the_image_test_expects_the_name_the_program_gives(tmp_path: Path, variant: str) -> None:
    """CTR-10: tests/e2e/run builds the name in the shell; a project's has the variant in it."""
    targets = tmp_path / "config" / "build" / "targets.toml"
    targets.parent.mkdir(parents=True)
    text = f'[other]\nvariant = "x"\n[standards]\nversion = "1.5.0"\n{variant}[python]\n'
    targets.write_text(text, encoding="utf-8")
    source = (ROOT / "tests" / "e2e" / "run").read_text(encoding="utf-8")
    family = re.search(r"^family\(\) \{.*?^\}$", source, re.M | re.S)
    assert family
    done = subprocess.run(  # noqa: S603 - bash with a fixed script, a list without shell
        [shutil.which("bash") or "bash", "-c", f"{family.group(0)}\nfamily"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.strip() == read_program_info(ROOT / "pyproject.toml", targets).aquarium.name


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


def test_the_base_image_is_named_by_its_digest_for_the_architecture(tmp_path: Path) -> None:
    targets = ROOT / "config" / "build" / "targets.toml"
    for architecture in ("x86_64", "aarch64"):
        name, _, digest = base_image(targets, architecture).partition("@sha256:")
        assert (name, len(digest)) == ("debian:13-slim", 64)
    assert base_image(targets, "x86_64") != base_image(targets, "aarch64")
    assert base_image(targets, "riscv64") == ""
    assert base_image(tmp_path / "missing.toml", "x86_64") == ""
    other = tmp_path / "targets.toml"
    other.write_text('[base_image]\nname = "debian"\n', encoding="utf-8")
    assert base_image(other, "x86_64") == ""


def test_the_version_of_a_package_is_the_installed_one() -> None:
    import django  # noqa: PLC0415 - only to compare

    assert package_version("django") == django.get_version()
    assert package_version("no-such-package-of-this-program") == ""


def test_the_shared_license_texts_come_from_the_reference_data(tmp_path: Path) -> None:
    """LIC-05: each text once by its id; missing or unreadable data leaves the page usable."""
    data = tmp_path / "reference.json"
    assert read_notice_texts(data) == {}
    data.write_text(
        '{"components": {"1": {"name": "libc", "texts": ["a1"]}},'
        ' "notice_texts": {"1": {"id": "a1", "files": ["LICENSE"], "text": "MIT text"}}}',
        encoding="utf-8",
    )
    assert read_notice_texts(data) == {"a1": "MIT text"}
    assert [item.texts for item in read_components(data)] == [("a1",)]
    broken = tmp_path / "broken.json"
    broken.write_text("not json", encoding="utf-8")
    assert read_notice_texts(broken) == {}
