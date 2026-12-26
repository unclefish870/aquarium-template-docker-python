"""Companion services beside the program (UI-20, CTR-02): hardened, pinned and without a way out.

A companion service is a container of another vendor that the program calls through its API, a
connection of `outgoing`. The template of its Compose file lies in the skill `aquarium-main`; a
project copies it to `compose.<service>.yaml`. Each such file, and the template itself, follows the
same rules: the service runs in a profile of its own, read-only and without privileges, publishes no
port, sits only in networks without a way out, has a health check the program waits for without
needing it, and its image is pinned by digest and named again in config/build/targets.toml.
"""

import copy
import re
import tomllib
from pathlib import Path

# Any (QUA-02): YAML as PyYAML reads it.
from typing import Any

# reads the texts of the repository, or starts a program that may (QUA-14)
import pytest
import yaml

pytestmark = pytest.mark.texts

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / ".agents/skills/aquarium-main/assets/templates/compose.companion.yaml"
# The Compose files that are no companion's: the program's own, the dev container's, the database's.
NOT_COMPANIONS = frozenset(
    {
        "compose.yaml",
        "compose.dev.yaml",
        # aquarium:begin block external-db
        "compose.database.yaml",  # aquarium:part database-servers
        # aquarium:end block external-db
    }
)
PINNED = re.compile(r"^(?P<image>[^@\s:]+):(?P<version>[^@\s]+)@(?P<digest>sha256:[0-9a-f]{64})$")
PLACEHOLDER = "sha256:" + "0" * 64


def _load(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded


def _companion_files() -> list[Path]:
    return sorted(p for p in ROOT.glob("compose.*.yaml") if p.name not in NOT_COMPANIONS)


def _problems(compose: dict[str, Any], *, template: bool) -> list[str]:
    """What a Compose file of companion services breaks; empty when it keeps every rule."""
    services: dict[str, Any] = compose.get("services") or {}
    networks: dict[str, Any] = compose.get("networks") or {}
    companions = {name: service for name, service in services.items() if name != "app"}
    if not companions:
        return ["no companion service"]
    waits = (services.get("app") or {}).get("depends_on") or {}
    problems = []
    for name, service in companions.items():
        problems += _image_problems(name, service, template=template)
        problems += _hardening_problems(name, service)
        joined = service.get("networks") or []
        if not joined or any(not (networks.get(n) or {}).get("internal") for n in joined):
            problems.append(f"{name}: in a network with a way out")
        wait = waits.get(name) or {}
        if wait.get("condition") != "service_healthy" or wait.get("required") is not False:
            problems.append(
                f"{name}: the program does not wait for it healthy, or needs it to start"
            )
    return problems


def _image_problems(name: str, service: dict[str, Any], *, template: bool) -> list[str]:
    pinned = PINNED.match(str(service.get("image", "")))
    if pinned is None:
        return [f"{name}: the image is not pinned by version and digest"]
    if pinned["digest"] == PLACEHOLDER and not template:
        return [f"{name}: the digest is still a placeholder"]
    return []


def _hardening_problems(name: str, service: dict[str, Any]) -> list[str]:
    rules = {
        "no profile of its own": bool(service.get("profiles")),
        "not read_only": service.get("read_only") is True,
        "cap_drop is not [ALL]": service.get("cap_drop") == ["ALL"],
        "capabilities, devices or the host's process or IPC namespace added back": not any(
            service.get(key) for key in ("cap_add", "devices", "pid", "ipc")
        ),
        "no-new-privileges is missing": "no-new-privileges:true"
        in (service.get("security_opt") or []),
        "privileged, a published port or a network mode of its own": not (
            service.get("privileged") or service.get("ports") or service.get("network_mode")
        ),
        "no health check": bool(service.get("healthcheck")),
    }
    return [f"{name}: {broken}" for broken, kept in rules.items() if not kept]


def test_the_template_of_a_companion_service_keeps_every_rule() -> None:
    assert _problems(_load(TEMPLATE), template=False) == []  # pinned for real, tried as it is


def test_each_rule_finds_what_breaks_it() -> None:
    """The rules are no empty words: each finds a file that breaks it."""
    sound = _load(TEMPLATE)
    breaks: list[tuple[str, Any]] = [
        ("image", "gotenberg/gotenberg:8"),
        ("profiles", []),
        ("read_only", False),
        ("cap_drop", ["NET_RAW"]),
        ("security_opt", []),
        ("ports", ["3000:3000"]),
        ("healthcheck", None),
        ("networks", ["default"]),
        ("cap_add", ["SYS_ADMIN"]),
        ("devices", ["/dev/fuse"]),
        ("pid", "host"),
        ("ipc", "host"),
    ]
    for key, value in breaks:
        broken = copy.deepcopy(sound)
        broken["services"]["gotenberg"][key] = value
        assert _problems(broken, template=True), key
    needed = copy.deepcopy(sound)
    needed["services"]["app"]["depends_on"]["gotenberg"]["required"] = True
    assert _problems(needed, template=True)
    placeholder = copy.deepcopy(sound)
    placeholder["services"]["gotenberg"]["image"] = f"gotenberg/gotenberg:8@{PLACEHOLDER}"
    assert _problems(placeholder, template=True) == []
    assert _problems(placeholder, template=False) == [
        "gotenberg: the digest is still a placeholder"
    ]


def test_the_companion_services_of_the_project_keep_every_rule() -> None:
    for path in _companion_files():
        assert _problems(_load(path), template=False) == [], path.name


def test_the_images_of_the_companion_services_are_the_pinned_ones() -> None:
    """CTR-02, PRI-13: each image is named again in targets.toml, for the package round."""
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    pinned = {
        f"{entry['image']}:{entry['version']}@{entry['index_digest']}"
        for entry in targets.values()
        if isinstance(entry, dict) and {"image", "version", "index_digest"} <= entry.keys()
    }
    for path in _companion_files():
        for name, service in (_load(path).get("services") or {}).items():
            if name != "app":
                assert service["image"] in pinned, f"{path.name}: {name} is not in targets.toml"
