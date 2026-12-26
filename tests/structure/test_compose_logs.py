"""Every container that runs for long limits the log file Docker keeps of it (CTR-10, CTR-12).

Docker writes what a container sends to stdout and stderr into a file that grows as long as the
container runs; a program that runs for months fills the disk with it. Each service of the Compose
files a target runs, the program's, the database's and every companion's (and the template of the
companions), keeps at most a few files of a set size. The dev container runs only for a command and
needs no limit.
"""

import sys
from pathlib import Path

# Any (QUA-02): YAML as PyYAML reads it.
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / ".agents/skills/aquarium-main/assets/templates/compose.companion.yaml"


def _targets() -> list[Path]:
    """The Compose files a target runs: each compose*.yaml but the dev one's, those of the
    deployment targets in `deploy/<target>/` (CTR-12), and the template."""
    files = [p for p in ROOT.glob("compose*.yaml") if p.name != "compose.dev.yaml"]
    targets = ROOT.glob("deploy/*/compose*.yaml")
    return sorted([*files, *targets, TEMPLATE])


def _problems(compose: dict[str, Any]) -> list[str]:
    """The services whose log file Docker keeps without a limit."""
    problems = []
    for name, service in (compose.get("services") or {}).items():
        if "image" not in service and "build" not in service:
            continue  # only joins a network or waits for another, as `app` in the companion files
        logging = service.get("logging") or {}
        options = logging.get("options") or {}
        if logging.get("driver") != "json-file" or not options.get("max-size"):
            problems.append(f"{name}: the log file has no size limit")
        elif not str(options.get("max-file", "")).isdigit() or int(options["max-file"]) < 1:
            problems.append(f"{name}: the number of log files has no limit")
    return problems


@pytest.mark.texts
@pytest.mark.parametrize("path", _targets(), ids=lambda p: str(p.relative_to(ROOT)))
def test_every_long_running_container_limits_its_log(path: Path) -> None:
    compose = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert not _problems(compose), path.name


def test_the_rule_finds_a_log_without_a_limit() -> None:
    limited = {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}
    services = {
        "app": {"image": "a", "logging": limited},
        "joins": {"networks": ["x"]},
        "none": {"image": "b"},
        "local": {"image": "c", "logging": {"driver": "local"}},
        "files": {"build": ".", "logging": {"driver": "json-file", "options": {"max-size": "1m"}}},
        "zero": {"image": "d", "logging": limited | {"options": {"max-size": "1m", "max-file": 0}}},
    }
    assert _problems({"services": services}) == [
        "none: the log file has no size limit",
        "local: the log file has no size limit",
        "files: the number of log files has no limit",
        "zero: the number of log files has no limit",
    ]


def test_the_files_of_the_deployment_targets_are_checked_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CTR-12: a target's file in `deploy/<target>/` runs the program as long as `compose.yaml`."""
    (tmp_path / "deploy" / "nas").mkdir(parents=True)
    for path in ("compose.yaml", "compose.dev.yaml", "deploy/nas/compose.yaml", "deploy/nas/x.xml"):
        (tmp_path / path).touch()
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    assert [p.relative_to(tmp_path) for p in _targets() if p != TEMPLATE] == [
        Path("compose.yaml"),
        Path("deploy/nas/compose.yaml"),
    ]
