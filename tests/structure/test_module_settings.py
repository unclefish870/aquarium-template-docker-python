"""Settings per module (FMT-07): each module brings its own section, and the kernel stays as it is.

A module with settings defines a frozen dataclass in `application/settings.py` and bootstrap.py
registers it in `MODULE_SETTINGS` under the module's name; its keys are `<module>.<name>` and stand
in the group of that name in settings.xml. Each check is shown to find its case.
"""

import dataclasses
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from app.bootstrap import MODULE_SETTINGS
from blocks import ROOT
from conftest import shipped_definition

MODULES = ROOT / "src" / "app" / "modules"
SETTINGS_FILE = Path("application") / "settings.py"


def _registration_problems(folders: Iterable[str], registered: Mapping[str, type]) -> list[str]:
    """What breaks the registration: a module's settings file without its entry, an entry whose
    dataclass lies elsewhere, or a dataclass that is not frozen.

    Args:
        folders: The modules that have `application/settings.py`.
        registered: `MODULE_SETTINGS`.
    """
    found = [f"{name} has settings but no entry" for name in folders if name not in registered]
    for name, kind in registered.items():
        if kind.__module__ != f"app.modules.{name}.application.settings":
            found.append(f"{name}: {kind.__name__} is not in app/modules/{name}/{SETTINGS_FILE}")
        params = getattr(kind, "__dataclass_params__", None)
        if not dataclasses.is_dataclass(kind) or params is None or not params.frozen:
            found.append(f"{name}: {kind.__name__} is no frozen dataclass")
    return found


def _group_problems(keys: Mapping[str, str], registered: Iterable[str]) -> list[str]:
    """Keys of a module outside its group, and keys of another section in a module's group.

    Args:
        keys: The group of every key in settings.xml.
        registered: The modules with settings.
    """
    modules = set(registered)
    found = []
    for key, group in keys.items():
        section = key.split(".", 1)[0]
        if (section in modules or group in modules) and section != group:
            found.append(f"{key} stands in the group {group}")
    return found


@dataclass(frozen=True, slots=True)
class PhotoSettings:
    """A module's settings as the checks expect them, but defined here, not in its module."""

    size: int


def _with_settings_file() -> list[str]:
    return sorted(path.name for path in MODULES.iterdir() if (path / SETTINGS_FILE).is_file())


def test_every_module_registers_its_frozen_settings_dataclass() -> None:
    assert _registration_problems(_with_settings_file(), MODULE_SETTINGS) == []


def test_the_registration_check_finds_each_case() -> None:
    @dataclass
    class Loose:
        value: int

    assert _registration_problems(["photos"], {}) == ["photos has settings but no entry"]
    assert _registration_problems([], {"photos": PhotoSettings}) == [
        f"photos: PhotoSettings is not in app/modules/photos/{SETTINGS_FILE}"
    ]
    misplaced, loose = _registration_problems([], {"photos": Loose})
    assert misplaced.startswith("photos: Loose is not in")
    assert loose == "photos: Loose is no frozen dataclass"
    PhotoSettings.__module__ = "app.modules.photos.application.settings"  # as in its module
    try:
        assert _registration_problems(["photos"], {"photos": PhotoSettings}) == []
    finally:
        PhotoSettings.__module__ = __name__


def test_a_modules_keys_stand_in_its_own_group() -> None:
    keys = {key: setting.group for key, setting in shipped_definition().settings.items()}
    assert _group_problems(keys, MODULE_SETTINGS) == []


def test_the_group_check_finds_a_key_in_the_wrong_group() -> None:
    keys = {"photos.size": "ui", "ui.extra": "photos", "ui.theme": "ui", "photos.kind": "photos"}
    assert _group_problems(keys, ["photos"]) == [
        "photos.size stands in the group ui",
        "ui.extra stands in the group photos",
    ]
