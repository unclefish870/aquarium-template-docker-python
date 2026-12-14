"""The host scripts run in the bash of every supported host, macOS's 3.2 included (CTR-01).

Every Bash script of the repository runs on the host: the scripts in scripts/, the Git hooks and
the end-to-end tests in tests/e2e/. macOS ships bash 3.2 and the BSD tools, so they use nothing
newer than bash 3.2 and no option only GNU's tools know. bash 3.2 also ends a script under
`set -u` when it expands an empty array: an array that may be empty is expanded as
`${name[@]+"${name[@]}"}`.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("scripts", "scripts/hooks", "tests/e2e")
# Builtins, options and syntax newer than bash 3.2.
BASH4 = re.compile(
    r"\bmapfile\b|\breadarray\b|\bcoproc\b|\b(?:declare|local|typeset) -[a-zA-Z]*[AnlUug]"
    r"|\$\{[a-zA-Z_]\w*(?:\[[^]]*\])?(?:,|\^)|;;&|;&|\|&|&>>|\[-1\]|\[\[ -v |\bwait -n\b"
    r"|\{[a-zA-Z_]+\}[<>]"
    r"|shopt -s (?:globstar|lastpipe|autocd|direxpand|checkjobs)|printf '%\("
)
# Options only GNU's tools know, on a line that does not run in a container.
GNU = re.compile(
    r"\bsed -[a-zA-Z]*[ir]\b|\breadlink -f\b|\brealpath\b|\bdate -d\b|\bdate --|\bstat -c\b"
    r"|\bgrep -[a-zA-Z]*P\b|-printf\b|\bbase64 -w\b|\bxargs --|\bxargs\b(?: -\S+)* -[a-zA-Z0-9]*r\b"
    r"|\bopenssl\b.*-addext\b"
)
IN_CONTAINER = re.compile(r"docker (?:exec|run)|\bsh -c\b|\bin_container\b|scripts/dev\b")
# An array that may be empty: made empty, or read from a line that may hold nothing.
MAY_BE_EMPTY = re.compile(r"\b([a-zA-Z_]\w*)=\(\)|\bread -[a-zA-Z]*a[a-zA-Z]* ([a-zA-Z_]\w*)")


def _scripts() -> list[Path]:
    found = []
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).iterdir()):
            if path.is_file() and path.read_bytes().startswith(b"#!/usr/bin/env bash"):
                found.append(path)
    return found


def _problems(text: str) -> list[str]:
    """What breaks under bash 3.2 or the BSD tools, by line."""
    problems = []
    lines = text.splitlines()
    contained = False  # the command, continued from the line before, runs in a container
    for number, line in enumerate(lines, 1):
        code = line.split(" # ", 1)[0] if not line.lstrip().startswith("#") else ""
        contained = contained or bool(IN_CONTAINER.search(code))
        if BASH4.search(code):
            problems.append(f"{number}: newer than bash 3.2: {line.strip()}")
        if GNU.search(code) and not contained:
            problems.append(f"{number}: only GNU's tools know it: {line.strip()}")
        contained = contained and code.rstrip().endswith("\\")
    names = {m.group(1) or m.group(2) for m in MAY_BE_EMPTY.finditer(text)}
    for name in sorted(names):
        bare = re.compile(rf'(?<!\[@\]\+)"\$\{{{name}\[[@*]\]\}}"')
        for number, line in enumerate(lines, 1):
            if bare.search(line):
                problems.append(f"{number}: ${{{name}[@]}} may be empty: {line.strip()}")
    return problems


def test_every_bash_script_is_found() -> None:
    names = {str(p.relative_to(ROOT)) for p in _scripts()}
    assert {"scripts/dev", "scripts/gates", "scripts/doctor", "scripts/hooks/pre-commit"} <= names
    assert {"tests/e2e/run", "tests/e2e/serve"} <= names


@pytest.mark.parametrize("path", _scripts(), ids=lambda p: str(p.relative_to(ROOT)))
def test_a_host_script_runs_in_bash_3_2_with_the_bsd_tools(path: Path) -> None:
    assert _problems(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("line", "finds"),
    [
        ("mapfile -t ids < <(list)", "newer than bash 3.2"),
        ('echo "${name,,}"', "newer than bash 3.2"),
        ("declare -A seen", "newer than bash 3.2"),
        ("[[ -v FOO ]] && echo set", "newer than bash 3.2"),
        ("exec {fd}>file", "newer than bash 3.2"),
        ('echo "${list[-1]}"', "newer than bash 3.2"),
        ("sed -i 's/a/b/' file", "only GNU"),
        ('index=$(realpath "$file")', "only GNU"),
        ("date -d yesterday", "only GNU"),
        ("grep -oP 'x' file", "only GNU"),
        ("list | xargs -r docker rm", "only GNU"),
        ("done | xargs -0 -r -n 20 gh release upload", "only GNU"),
        ('openssl req -x509 -addext "subjectAltName=DNS:a"', "only GNU"),
        ('files=()\nrun "${files[@]}"', "may be empty"),
        ('read -ra parts <<<"$1"\nfor p in "${parts[@]}"; do :; done', "may be empty"),
    ],
)
def test_each_rule_finds_what_breaks_it(line: str, finds: str) -> None:
    problems = _problems(line)
    assert problems
    assert finds in problems[0]


@pytest.mark.parametrize(
    "line",
    [
        'files=()\nrun ${files[@]+"${files[@]}"}',
        'compose=(docker compose)\n"${compose[@]}" up',
        "docker exec app sed -i 's/a/b/' file",
        "read -r line",
        "# mapfile in a comment",
        'echo "${size:+ $size GiB,} more"',
        "docker run --rm image sh -c \\\n  'stat -c %u /data'",
        "docker run --rm --entrypoint openssl image req -x509 \\\n  -addext subjectAltName=DNS:a",
        "find . -print0 | xargs -0 -n 20 rm",
    ],
)
def test_what_bash_3_2_and_the_bsd_tools_run_passes(line: str) -> None:
    assert _problems(line) == []


# A folder of the host that a script makes for a run and mounts into a container: under SELinux the
# container may use it only with the label for containers, which `:z` gives it (CTR-01).
MADE = re.compile(r"\b([a-zA-Z_]\w*)=\$\(mktemp -d\)")
MOUNT = re.compile(r'-v "\$(?:\{)?([a-zA-Z_]\w*)(?:\})?[^":]*:[^":]*(?::([^"]*))?"')


def _unlabeled(text: str) -> list[str]:
    """The mounts of folders the script made, by line, that lack `:z`."""
    made = set(MADE.findall(text))
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for name, options in MOUNT.findall(line):
            if name in made and "z" not in (options or "").split(","):
                found.append(f"{number}: {line.strip()}")
    return found


@pytest.mark.parametrize("path", _scripts(), ids=lambda p: str(p.relative_to(ROOT)))
def test_a_folder_a_script_made_is_mounted_with_the_label_for_containers(path: Path) -> None:
    assert _unlabeled(path.read_text(encoding="utf-8")) == []


def test_a_mount_of_a_made_folder_without_the_label_is_found() -> None:
    text = 'work=$(mktemp -d)\ndocker run -v "$work/a:/a:ro" -v "$work:/w:z" -v "$PWD:/app" image'
    assert _unlabeled(text) == [f"2: {text.splitlines()[1]}"]
    assert _unlabeled('work=$(mktemp -d)\ndocker run -v "$work/a:/a:ro,z" image') == []
