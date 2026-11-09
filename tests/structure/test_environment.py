"""The values of .env: the Compose files, .env.example and config/build/environment.toml agree,
and none of them holds a secret (SEC-05).

The checks are functions that return the problems they find, so that the counterproofs below
show each of them failing on a broken input.
"""

import ipaddress
import re
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[2]
LISTING: dict[str, dict[str, Any]] = tomllib.loads(
    (ROOT / "config" / "build" / "environment.toml").read_text(encoding="utf-8")
)["variable"]
# The program's Compose files; compose.dev.yaml takes its values from scripts/dev, not from .env.
COMPOSE = sorted(path for path in ROOT.glob("compose*.yaml") if path.name != "compose.dev.yaml")

REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)([^}]*)\}")
LINE = re.compile(r"(#\s*)?([A-Z][A-Z0-9_]*)=(.*)")
FORBIDDEN = re.compile(r"PASS|SECRET|TOKEN|KEY|CREDENTIAL|PRIVATE")
RANDOM = re.compile(r"[A-Za-z0-9+=_-]{24,}")
NAME = re.compile(r"[A-Za-z0-9_-]+")
LOWER = re.compile(r"[a-z0-9][a-z0-9_-]*")


def _volume(value: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*|(/|\./|\.\./|~/)\S*", value) is not None


def _timezone(value: str) -> bool:
    try:
        ZoneInfo(value)
    except ValueError, KeyError:
        return False
    return True


def _address(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


TYPES: dict[str, Callable[[str], bool]] = {
    "timezone": _timezone,
    "address": _address,
    "port": lambda value: value.isdigit() and 1 <= int(value) <= 65535,
    "volume": _volume,
    "project": lambda value: LOWER.fullmatch(value) is not None,
    "files": lambda value: all(
        re.fullmatch(r"compose[\w.-]*\.yaml", part) for part in value.split(":")
    ),
    "profiles": lambda value: all(LOWER.fullmatch(part) for part in value.split(",")),
    "host": lambda value: re.fullmatch(r"[A-Za-z0-9.-]*", value) is not None,
    "name": lambda value: NAME.fullmatch(value) is not None,
}


def value_problems(name: str, value: str, listing: dict[str, dict[str, Any]]) -> list[str]:
    """What is wrong with one value of .env or .env.example."""
    if FORBIDDEN.search(name):
        return [f"{name}: a secret belongs into a Docker secret, not into .env (SEC-05)"]
    if name not in listing:
        return [f"{name}: not in config/build/environment.toml"]
    problems = []
    if not TYPES[listing[name]["type"]](value):
        problems.append(f"{name}={value}: not a valid {listing[name]['type']}")
    if RANDOM.fullmatch(value) and re.search(r"\d", value) and re.search(r"[A-Za-z]", value):
        problems.append(f"{name}: a long random value looks like a secret (SEC-05)")
    return problems


def env_lines(text: str) -> dict[str, tuple[str, bool]]:
    """Every variable of an .env text: its value and whether it is commented out."""
    found: dict[str, tuple[str, bool]] = {}
    for line in text.splitlines():
        match = LINE.fullmatch(line.strip())
        if match is not None:
            found[match.group(2)] = (match.group(3), match.group(1) is not None)
        elif line.strip() and not line.startswith("#"):
            found[line] = ("", False)  # neither a comment nor NAME=value: value_problems names it
    return found


def _compose_problems(
    compose: dict[str, str], listing: dict[str, dict[str, Any]]
) -> tuple[list[str], set[str]]:
    """Every `${NAME:-default}` of the Compose files against the listing, and the names used."""
    found: list[str] = []
    used: set[str] = set()
    for file, text in compose.items():
        if "env_file" in text:
            found.append(f"{file}: env_file would hand .env to the container")
        for name, rest in REFERENCE.findall(text):
            used.add(name)
            default = listing.get(name, {}).get("default")
            if default is None:
                found.append(f"{file}: ${{{name}}} is not listed with a default")
            elif rest != f":-{default}":
                found.append(f"{file}: ${{{name}{rest}}} needs the default :-{default}")
    return found, used


def problems(
    compose: dict[str, str], listing: dict[str, dict[str, Any]], example: str
) -> list[str]:
    """Where the Compose files, the listing and .env.example disagree."""
    found, used = _compose_problems(compose, listing)
    lines = env_lines(example)
    for name, entry in listing.items():
        own = "default" in entry
        value = entry["default"] if own else entry["example"]
        if own and name not in used:
            found.append(f"{name}: listed, but no Compose file uses it")
        if not own and (not name.startswith("COMPOSE_") or name in used):
            found.append(f"{name}: only Compose's own variables come without a default")
        if lines.get(name) != (value, not own):
            found.append(f".env.example: needs {'' if own else '# '}{name}={value}")
        if value or FORBIDDEN.search(name):
            found += value_problems(name, value, listing)
    found += [f".env.example: {name} is not listed" for name in lines.keys() - listing.keys()]
    return found


def test_compose_env_example_and_the_listing_agree() -> None:
    compose = {path.name: path.read_text(encoding="utf-8") for path in COMPOSE}
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert problems(compose, LISTING, example) == []


def test_a_local_env_is_ignored_and_follows_the_same_rules() -> None:
    """A user's .env is never committed (git check-ignore, like .secrets/) and holds no secret."""
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", ".env"],  # noqa: S607
        cwd=ROOT,
        check=False,
    )
    assert ignored.returncode == 0, ".env is not ignored by Git"
    local = ROOT / ".env"
    if local.is_file():
        found = [
            problem
            for name, (value, commented) in env_lines(local.read_text(encoding="utf-8")).items()
            if not commented
            for problem in value_problems(name, value, LISTING)
        ]
        assert found == []


GOOD_LISTING = {
    "TZ": {"type": "timezone", "default": "Etc/UTC"},
    "COMPOSE_PROFILES": {"type": "profiles", "example": "extra"},
}
GOOD_COMPOSE = {"compose.yaml": "environment:\n  TZ: ${TZ:-Etc/UTC}\n"}
GOOD_EXAMPLE = "# comment\nTZ=Etc/UTC\n# COMPOSE_PROFILES=extra\n"


def test_the_counterproof_starts_from_a_valid_case() -> None:
    assert problems(GOOD_COMPOSE, GOOD_LISTING, GOOD_EXAMPLE) == []


@pytest.mark.parametrize(
    ("compose", "listing", "example", "expected"),
    [
        ({"compose.yaml": "x: ${TZ}\n"}, GOOD_LISTING, GOOD_EXAMPLE, "needs the default"),
        ({"compose.yaml": "x: ${TZ:-UTC}\n"}, GOOD_LISTING, GOOD_EXAMPLE, "needs the default"),
        (
            {"compose.yaml": "x: ${OTHER:-1}\n"},
            GOOD_LISTING,
            GOOD_EXAMPLE,
            "not listed with a default",
        ),
        ({"compose.yaml": "env_file: .env\n"}, GOOD_LISTING, GOOD_EXAMPLE, "env_file"),
        ({"compose.yaml": ""}, GOOD_LISTING, GOOD_EXAMPLE, "no Compose file uses it"),
        (
            GOOD_COMPOSE,
            GOOD_LISTING,
            "TZ=Europe/Berlin\n# COMPOSE_PROFILES=extra\n",
            "needs TZ=Etc/UTC",
        ),
        (GOOD_COMPOSE, GOOD_LISTING, GOOD_EXAMPLE + "MORE=1\n", "MORE is not listed"),
        (GOOD_COMPOSE, GOOD_LISTING, "TZ=Etc/UTC\n", "needs # COMPOSE_PROFILES"),
        (
            {"compose.yaml": GOOD_COMPOSE["compose.yaml"] + "  K: ${API_TOKEN:-}\n"},
            {**GOOD_LISTING, "API_TOKEN": {"type": "name", "default": ""}},
            GOOD_EXAMPLE + "API_TOKEN=\n",
            "Docker secret",
        ),
        (
            {"compose.yaml": "TZ: ${TZ:-Mars/Base}\n"},
            {"TZ": {"type": "timezone", "default": "Mars/Base"}},
            "TZ=Mars/Base\n",
            "not a valid timezone",
        ),
        (
            GOOD_COMPOSE,
            {**GOOD_LISTING, "OWN": {"type": "name", "example": "x"}},
            GOOD_EXAMPLE + "# OWN=x\n",
            "only Compose's own",
        ),
    ],
)
def test_each_check_finds_its_problem(
    compose: dict[str, str], listing: dict[str, dict[str, Any]], example: str, expected: str
) -> None:
    assert any(expected in problem for problem in problems(compose, listing, example))


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("ADMIN_PASSWORD=x", "Docker secret"),
        ("HOST_PORT=99999", "not a valid port"),
        ("HOST_BIND=localhost", "not a valid address"),
        ("DATA_PATH=Zx8kQ2mN7pL4vR9tW3yB6cF1", "long random value"),
        ("UNKNOWN=1", "not in config/build/environment.toml"),
        ("just text", "not in config/build/environment.toml"),
    ],
)
def test_a_local_env_with_a_problem_is_refused(line: str, expected: str) -> None:
    found = [
        problem
        for name, (value, _) in env_lines(line).items()
        for problem in value_problems(name, value, LISTING)
    ]
    assert any(expected in problem for problem in found)
