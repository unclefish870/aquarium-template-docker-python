"""Settings that apply at once in every process: read again only when the file changed (ARC-01)."""

from collections.abc import Mapping
from pathlib import Path

from app.kernel.settings import Settings
from app.platform.config import load_app_config, resolve, valid_user_values
from app.platform.live_settings import LiveSettings
from app.platform.user_settings import UserSettingsFile

ROOT = Path(__file__).resolve().parents[3]
CONFIG = load_app_config(ROOT / "config" / "backend" / "app_config.yaml")


def _live(
    tmp_path: Path, arguments: Mapping[str, str]
) -> tuple[LiveSettings, UserSettingsFile, list[int]]:
    file = UserSettingsFile(
        tmp_path / "user_settings.xml", ROOT / "config" / "settings" / "user_settings.default.xml"
    )
    reads: list[int] = []

    def effective(stored: Mapping[str, str]) -> Settings:
        reads.append(1)
        return resolve(
            CONFIG, user=valid_user_values(CONFIG, stored), environ={}, arguments=arguments
        ).settings

    return LiveSettings(file, effective, effective(file.read())), file, reads


def test_a_change_in_another_process_applies_at_the_next_look(tmp_path: Path) -> None:
    live, file, reads = _live(tmp_path, {})
    assert live.current().ui.language == "en"
    assert live.current().ui.language == "en"
    assert len(reads) == 1  # unchanged: nothing read again
    file.update(lambda values: {**values, "ui.language": "de"})  # as `set` in another worker
    assert live.current().ui.language == "de"
    assert live.current().ui.language == "de"
    assert len(reads) == 2


def test_the_command_line_still_comes_before_the_file(tmp_path: Path) -> None:
    live, file, _ = _live(tmp_path, {"ui.language": "en"})  # --lang en
    file.update(lambda values: {**values, "ui.language": "de"})
    assert live.current().ui.language == "en"


def test_a_missing_file_keeps_the_last_settings(tmp_path: Path) -> None:
    live, file, _ = _live(tmp_path, {})
    file.update(lambda values: {**values, "ui.language": "de"})
    assert live.current().ui.language == "de"
    file.path.unlink()
    assert live.current().ui.language == "de"
