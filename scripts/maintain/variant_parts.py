#!/usr/bin/env python3
"""The parts each variant has for itself, and that a change to one reaches the others.

What Cove, Reef and Atoll share lies once in the repository. `variants/parts.toml` names every part
a variant has for itself, with the reason; `variants/confirmed.json` holds the checksums the parts
had when they last fitted together. As soon as two variants have a part, a change to it in one of
them is a problem until the others changed as well or the change is confirmed as that variant's
alone, with the reason. The lines of a shared file between the markers of two variants are such a
part too, under the name of the file.

    python3 scripts/maintain/variant_parts.py check
    python3 scripts/maintain/variant_parts.py confirm NAME [--why REASON]

A test of the template runs `check` in every gate, so neither a push nor a merge gets past it.
"""

import argparse
import hashlib
import json
import sys
import tomllib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import prune  # noqa: E402 - scripts/ is on the path only now

ROOT = Path(__file__).resolve().parents[2]
PARTS = Path("variants/parts.toml")
CONFIRMED = Path("variants/confirmed.json")
# What the register of a part holds besides the files of the variants.
_WORDS = frozenset({"name", "reason"})
WHY = "why"


def read_parts(root: Path) -> list[dict[str, Any]]:
    """The parts of `variants/parts.toml`."""
    parts: list[dict[str, Any]] = tomllib.loads((root / PARTS).read_text("utf-8")).get("part", [])
    return parts


def read_confirmed(root: Path) -> dict[str, dict[str, str]]:
    """By part: the checksum of each variant when they last fitted together, and the reason."""
    found: dict[str, dict[str, str]] = json.loads((root / CONFIRMED).read_text("utf-8"))
    return found


def own_files(root: Path) -> dict[str, dict[str, str]]:
    """By variant: the files that are its alone, by the path they have in a project."""
    manifest = prune.load_manifest(root)
    found: dict[str, dict[str, str]] = {name: {} for name in prune.variant_names(manifest)}
    for file in prune.repo_files(root):
        owner = prune.file_owner(manifest, file) or ""
        kind, _, variant = owner.partition(".")
        if kind == "variant" and (root / file).is_file():
            found[variant][prune.placed(file)] = file
    return found


def _checksum(contents: Iterable[bytes]) -> str:
    whole = hashlib.sha256()
    for content in contents:
        whole.update(hashlib.sha256(content).digest())
    return whole.hexdigest()


def _marked(text: str) -> dict[str, str]:
    """By variant: its marked lines in a shared text, without the lines around them."""
    found: dict[str, list[str]] = {}
    inside: list[str] = []
    for line in text.splitlines():
        tags = [
            (action, name) for action, (kind, name) in prune.markers_in(line) if kind == "variant"
        ]
        inside += [name for action, name in tags if action == "begin"]
        for name in {*inside, *(name for _, name in tags)}:
            found.setdefault(name, []).append(line.rstrip())
        inside = [name for name in inside if ("end", name) not in tags]
    return {name: "\n".join(lines) for name, lines in found.items() if name != "layout"}


def checksums(root: Path) -> dict[str, dict[str, str]]:
    """By part that two variants or more have: the checksum of each of them."""
    files = own_files(root)
    found: dict[str, dict[str, str]] = {}
    for part in read_parts(root):
        found[part["name"]] = {
            name: _checksum((root / files[name][place]).read_bytes() for place in sorted(places))
            for name in files
            if (places := [place for place in part.get(name, []) if place in files[name]])
        }
    own = {file for listed in files.values() for file in listed.values()}
    for file in prune.repo_files(root) if len(files) > 1 else []:
        if file in own or (text := prune.read_text(root / file)) is None:
            continue
        marked = _marked(text) if "aquarium:" in text else {}
        if marked:
            found[file] = {name: _checksum([lines.encode()]) for name, lines in marked.items()}
    return {name: sums for name, sums in found.items() if len(sums) > 1}


def register_problems(root: Path) -> list[str]:
    """What the register lacks: a file, a reason, or a variant's word about a part."""
    files, parts = own_files(root), read_parts(root)
    problems = []
    listed: dict[str, list[str]] = {name: [] for name in files}
    for part in parts:
        label = f"{PARTS}: {part.get('name', '?')!r}"
        if not str(part.get("reason", "")).strip():
            problems.append(f"{label} has no reason")
        problems += [f"{label} names no files of {name}" for name in files if name not in part]
        problems += [f"{label}: no variant {key}" for key in part.keys() - _WORDS - files.keys()]
        for name in files:
            listed[name] += part.get(name, [])
    for name, places in listed.items():
        problems += [
            f"{PARTS}: {place} of {name} is in no part"
            for place in sorted(files[name].keys() - set(places))
        ]
        problems += [
            f"{PARTS}: {name} has no file {place}"
            for place in sorted(set(places) - files[name].keys())
        ]
        problems += [
            f"{PARTS}: {place} of {name} is in two parts"
            for place in sorted({place for place in places if places.count(place) > 1})
        ]
    return problems


def parity_problems(root: Path) -> list[str]:
    """The parts that changed in a variant since all of them last fitted together."""
    confirmed, problems = read_confirmed(root), []
    now = checksums(root)
    for part, sums in now.items():
        before = {key: value for key, value in confirmed.get(part, {}).items() if key != WHY}
        if before == sums:
            continue
        changed = sorted(name for name in sums if before.get(name) != sums[name])
        others = sorted(sums.keys() - set(changed)) or ["none"]
        problems.append(
            f"{part}: changed in {', '.join(changed)}, unchanged in {', '.join(others)}. Bring "
            "the change to the others, or say why it is this variant's alone, then: "
            f'scripts/dev python3 scripts/maintain/variant_parts.py confirm "{part}"'
        )
    problems += [
        f"{CONFIRMED}: {part} is no part of two variants any more; confirm it to take it out"
        for part in sorted(confirmed.keys() - now.keys())
    ]
    return problems


def confirm(root: Path, part: str, why: str) -> None:
    """Records that the variants of `part` fit together as they are now.

    Raises:
        ValueError: The part is unknown, or only some of its variants changed and `why` is empty.
    """
    confirmed, sums = read_confirmed(root), checksums(root).get(part)
    if sums is None:
        if confirmed.pop(part, None) is None:
            raise ValueError(f"{part!r} is no part that two variants have")
    else:
        before = confirmed.get(part, {})
        same = sorted(name for name in sums if before.get(name) == sums[name])
        if same and not why.strip():
            raise ValueError(f"{part}: {', '.join(same)} did not change; say why with --why")
        confirmed[part] = sums | {WHY: why.strip() or "changed in every variant"}
    text = json.dumps(dict(sorted(confirmed.items())), indent=2, ensure_ascii=False) + "\n"
    (root / CONFIRMED).write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """Checks the parts or confirms one."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="name every part that no longer fits together")
    one = commands.add_parser("confirm", help="the variants of a part fit together as they are")
    one.add_argument("part")
    one.add_argument("--why", default="", help="why the other variants need no change")
    args = parser.parse_args(argv)
    if args.command == "confirm":
        try:
            confirm(root, args.part, args.why)
        except ValueError as error:
            sys.stderr.write(f"{error}\n")
            return 2
        return 0
    problems = register_problems(root) + parity_problems(root)
    sys.stderr.write("".join(f"{problem}\n" for problem in problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
