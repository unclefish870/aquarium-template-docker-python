"""The values of .env: the Compose files, .env.example and config/build/environment.toml agree,
and none of them holds a secret but the database password (SEC-05).

The checks are functions that return the problems they find, so that the counterproofs below
show each of them failing on a broken input.
"""

import ipaddress
import re
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path

# Any (QUA-02): TOML as tomllib reads it.
from typing import Any
from zoneinfo import ZoneInfo

import pytest

import prune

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
# The one secret .env may hold (SEC-05): the password of the program's own external database, when
# the user chose the variable. Listed as a password without a default; Compose requires it
# (`${DB_PASSWORD:?...}`), so a missing one stops the start instead of an empty one.
SECRET_VARIABLES = frozenset({"DB_PASSWORD"})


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


# aquarium:begin block external-db
# aquarium:begin part database-servers
DIALECTS = ("postgresql+psycopg", "mariadb+pymysql", "mysql+pymysql", "sqlite")
# aquarium:end part database-servers
# aquarium:end block external-db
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
    "database": lambda value: re.fullmatch(r"[\w-]+|/[\w ./-]+", value, re.ASCII) is not None,
    # aquarium:begin block external-db
    "dialect": lambda value: value in DIALECTS,  # aquarium:part database-servers
    # aquarium:end block external-db
    "usual_port": lambda value: value.isdigit() and int(value) <= 65535,
    "password": lambda value: "\n" not in value,
    "cap": lambda value: re.fullmatch(r"[0-9]{0,4}", value) is not None,
}


def value_problems(name: str, value: str, listing: dict[str, dict[str, Any]]) -> list[str]:
    """What is wrong with one value of .env or .env.example."""
    if FORBIDDEN.search(name) and name not in SECRET_VARIABLES:
        return [f"{name}: a secret belongs into a Docker secret, not into .env (SEC-05)"]
    if name not in listing:
        return [f"{name}: not in config/build/environment.toml"]
    if name in SECRET_VARIABLES:  # a real password: it may look random
        return [] if listing[name]["type"] == "password" else [f"{name}: needs the type password"]
    if listing[name]["type"] == "password":
        return [f"{name}: only {', '.join(sorted(SECRET_VARIABLES))} is a password in .env"]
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
            found += _reference_problems(file, name, rest, listing)
    return found, used


def _reference_problems(
    file: str, name: str, rest: str, listing: dict[str, dict[str, Any]]
) -> list[str]:
    """One `${NAME...}`: a default as listed, or required for the database password."""
    if name in SECRET_VARIABLES:
        return [] if rest.startswith(":?") else [f"{file}: ${{{name}{rest}}} needs :? (required)"]
    default = listing.get(name, {}).get("default")
    if default is None:
        return [f"{file}: ${{{name}}} is not listed with a default"]
    if rest != f":-{default}":
        return [f"{file}: ${{{name}{rest}}} needs the default :-{default}"]
    return []


def problems(
    compose: dict[str, str], listing: dict[str, dict[str, Any]], example: str
) -> list[str]:
    """Where the Compose files, the listing and .env.example disagree."""
    found, used = _compose_problems(compose, listing)
    lines = env_lines(example)
    for name, entry in listing.items():
        own = "default" in entry
        value = entry["default"] if own else entry["example"]
        if name in SECRET_VARIABLES and (own or value):
            found.append(f"{name}: a password comes without a default and with an empty example")
        if own and name not in used:
            found.append(f"{name}: listed, but no Compose file uses it")
        if (
            not own
            and name not in SECRET_VARIABLES
            and (not name.startswith("COMPOSE_") or name in used)
        ):
            found.append(f"{name}: only Compose's own variables come without a default")
        if lines.get(name) != (value, not own):
            found.append(f".env.example: needs {'' if own else '# '}{name}={value}")
        if value or FORBIDDEN.search(name):
            found += value_problems(name, value, listing)
    found += [f".env.example: {name} is not listed" for name in lines.keys() - listing.keys()]
    return found


def _as_it_counts(path: Path) -> str:
    """The file without the lines another variant has in the place of others."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    return "".join(line for line in lines if prune.instead_of(line) is None)


def test_compose_env_example_and_the_listing_agree() -> None:
    compose = {path.name: _as_it_counts(path) for path in COMPOSE}
    example = _as_it_counts(ROOT / ".env.example")
    assert problems(compose, LISTING, example) == []


@pytest.mark.texts
def test_a_local_env_is_ignored_and_follows_the_same_rules() -> None:
    """A user's .env is never committed (git check-ignore, like .secrets/) and holds no secret."""
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", ".env"],  # noqa: S607 - git from PATH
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


PASSWORD = {"DB_PASSWORD": {"type": "password", "example": ""}}
# A value as a password generator makes it, which the check refuses everywhere else.
LOOKS_RANDOM = "Zx8kQ2mN7pL4vR9tW3yB6cF1"


def test_the_database_password_may_come_from_env_when_compose_requires_it() -> None:
    """SEC-05: the way the agent switches a database to, when the user chose it."""
    compose = {
        "compose.yaml": GOOD_COMPOSE["compose.yaml"]
        + "  DB_PASSWORD: ${DB_PASSWORD:?set DB_PASSWORD in .env}\n"
        + "  POSTGRES_PASSWORD: ${DB_PASSWORD:?set DB_PASSWORD in .env}\n"
    }
    example = GOOD_EXAMPLE + "# DB_PASSWORD=\n"
    assert problems(compose, {**GOOD_LISTING, **PASSWORD}, example) == []
    assert problems(GOOD_COMPOSE, {**GOOD_LISTING, **PASSWORD}, example) == []  # template: file
    assert value_problems("DB_PASSWORD", LOOKS_RANDOM, PASSWORD) == []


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
        (
            {"compose.yaml": GOOD_COMPOSE["compose.yaml"] + "  P: ${DB_PASSWORD:-x}\n"},
            {**GOOD_LISTING, **PASSWORD},
            GOOD_EXAMPLE + "# DB_PASSWORD=\n",
            "needs :?",
        ),
        (
            GOOD_COMPOSE,
            {**GOOD_LISTING, "DB_PASSWORD": {"type": "password", "default": ""}},
            GOOD_EXAMPLE + "DB_PASSWORD=\n",
            "without a default",
        ),
        (
            GOOD_COMPOSE,
            {**GOOD_LISTING, "DB_PASSWORD": {"type": "name", "example": ""}},
            GOOD_EXAMPLE + "# DB_PASSWORD=\n",
            "needs the type password",
        ),
        (
            GOOD_COMPOSE,
            {**GOOD_LISTING, "API_PASSWORD": {"type": "password", "example": ""}},
            GOOD_EXAMPLE + "# API_PASSWORD=\n",
            "Docker secret",
        ),
        (
            GOOD_COMPOSE,
            {**GOOD_LISTING, "MODE": {"type": "password", "default": "x"}},
            GOOD_EXAMPLE + "MODE=x\n",
            "only DB_PASSWORD is a password",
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
        ("DB_PASSWORD_FILE=/x", "Docker secret"),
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
