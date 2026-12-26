#!/usr/bin/env python3
"""A throwaway probe project: Aquarium's working tree, set up as a user would set it up.

A probe shows what only a real project shows: values of the template left in tests, a part the
setup step should have removed and did not, a gate that fails only once the template is pruned.
Before a release, a probe with backup encryption and an external database runs the full gates.

    python3 scripts/maintain/probe_project.py build NAME [options]
        copies the working tree (with toolchain/ and frontend/node_modules/) to the probe's folder,
        commits it, runs `scripts/setup apply` with fixed answers, writes a banner and the docs,
        commits the setup and builds the probe's dev image
    python3 scripts/maintain/probe_project.py transfer NAME FILE ... [--write]
        prunes changed files of the template as the probe was pruned (the markers it no longer
        has), into a throwaway folder to compare, or with --write into the probe, formatted

The probe lies beside the repository, in `../aquarium-probes/NAME`, or in the folder --to names.
A folder that is already there is replaced only when it is a probe; the repository itself and the
folders above it never are. It is a throwaway: remove it with its Docker images and volumes when
it has served; a build that stops halfway names what it left.

Runs on the host, with Docker and Git; Python 3.9 or newer for `build`, for `transfer` the
Python that scripts/prune.py needs (3.13 or newer).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
# The file that marks a folder as a probe, so that a new build may replace it.
PROBE_MARK = Path(".git") / "aquarium-probe"
BANNER = r"""  _ __  _ __ ___ | |__   ___
 | '_ \| '__/ _ \| '_ \ / _ \
 | |_) | | | (_) | |_) |  __/
 | .__/|_|  \___/|_.__/ \___|
 |_|
><(((o> built with Aquarium
"""
# The lines of `scripts/setup apply` worth showing: what it removed, created and kept of the core.
_SETUP_LINE = re.compile(r"^setup|removed|created|Core")


def _environment(**env: str) -> dict[str, str]:
    """The environment without the variables that tie Git to a repository (GIT_DIR, GIT_INDEX_FILE).

    A hook or another Git command that started this tool would else point the probe's Git at the
    repository it came from (maintaining/pitfalls.md, Git in tests).
    """
    listed = subprocess.run(
        ["git", "rev-parse", "--local-env-vars"],  # noqa: S607 - git from PATH
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        capture_output=True,
        text=True,
        check=False,
    )
    tied = set(listed.stdout.split())
    return {**{key: value for key, value in os.environ.items() if key not in tied}, **env}


def _run(command: list[str], cwd: Path, **env: str) -> str:
    done = subprocess.run(  # noqa: S603 - git, docker and the probe's scripts with fixed arguments
        command,
        cwd=cwd,
        env=_environment(**env),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise SystemExit(f"{' '.join(command)}:\n{done.stdout[-3000:]}{done.stderr[-3000:]}")
    return done.stdout


def copy_tree(source: Path, probe: Path) -> int:
    """The files Git sees (tracked or not ignored), with the toolchain and the npm packages."""
    listed = _run(["git", "ls-files", "-co", "--exclude-standard", "-z"], source)
    names = [name for name in listed.split("\0") if name and (source / name).exists()]
    for name in names:
        (probe / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, probe / name, follow_symlinks=False)
    for folder in ("toolchain", "frontend/node_modules"):
        if (source / folder).is_dir():
            shutil.copytree(source / folder, probe / folder, symlinks=True, dirs_exist_ok=True)
    return len(names)


def setup_answers(name: str, owner: str, options: argparse.Namespace) -> list[str]:
    """The fixed answers of the setup step, as a user who wants everything would give them."""
    return [
        *("--name", name, "--description", "Throwaway probe of Aquarium's setup and gates."),
        *("--owner", owner, "--license", "MIT", "--scope", "full", "--start-kind", "new"),
        *("--working-language", "en", "--repository", f"https://github.com/{owner}/{name}"),
        *("--architecture", "both", "--ai-tools", "claude", "--two-factor", "no"),
        *("--doc-languages", options.doc_languages, "--ui-languages", options.ui_languages),
        *("--backup-encryption", "yes" if options.encryption else "no"),
        *("--external-access", options.external_access),
        *("--external-db", "yes" if options.external_db else "no"),
        *("--backup-working-data", "no", "--working-data", "files under /data"),
        *("--ci", "yes", "--publish", "yes", "--package", options.package),
    ]


def _dev_image(probe: Path) -> str:
    """The name of the probe's dev image, which follows the name of its folder."""
    config = ["docker", "compose", "-f", "compose.dev.yaml", "config", "--images", "dev"]
    return _run(config, probe).strip()


def _lend_dev_image(probe: Path) -> None:
    """The setup runs before the probe has an image of its own: the template's stands in.

    It also takes the place of the one an earlier probe left, which lacks what that one removed.
    """
    _run(["docker", "tag", _dev_image(ROOT), _dev_image(probe)], ROOT)


def replaceable(probe: Path, root: Path = ROOT) -> str:
    """Why `probe` may not be built into; "" when it may: new, empty, or an earlier probe."""
    if probe == root or probe in root.parents or root in probe.parents:
        return f"{probe} is the repository, a folder above it or one inside it"
    if probe.exists() and not probe.is_dir():
        return f"{probe} is a file, not a folder: name a folder with --to"
    if probe.exists() and any(probe.iterdir()) and not (probe / PROBE_MARK).is_file():
        return f"{probe} is there and is no probe: remove it or name another folder with --to"
    return ""


def build(name: str, probe: Path, options: argparse.Namespace) -> None:
    """Copy, commit, set up, write the banner and the docs, commit, build the probe's dev image."""
    refused = replaceable(probe)
    if refused:
        raise SystemExit(refused)
    shutil.rmtree(probe, ignore_errors=True)
    probe.mkdir(parents=True)
    try:
        _build(name, probe, options)
    except BaseException:
        sys.stderr.write(
            f"the probe stopped halfway; remove what it left: rm -rf {probe} and, if it is "
            f"there, its dev image (docker image ls '*{probe.name}*')\n"
        )
        raise


def _build(name: str, probe: Path, options: argparse.Namespace) -> None:
    git = ["git", "-c", f"user.name={options.owner}"]
    git += ["-c", f"user.email={options.owner}@users.noreply.github.com"]
    _say(f"{copy_tree(ROOT, probe)} files copied to {probe}")
    _run(["git", "init", "-q", "-b", "main"], probe)
    (probe / PROBE_MARK).write_text(f"a probe of Aquarium: {name}\n", encoding="utf-8")
    _run(["git", "add", "-A"], probe)
    _run([*git, "commit", "-q", "-m", "Initial commit"], probe)
    _lend_dev_image(probe)
    setup = _run(
        ["scripts/setup", "apply", *setup_answers(name, options.owner, options)],
        probe,
        AQUARIUM_DEV_NO_BUILD="1",
    )
    _say("\n".join(line for line in setup.splitlines() if _SETUP_LINE.search(line)))
    (probe / "src/app/banner.txt").write_text(BANNER, encoding="utf-8")
    docs = _run(
        ["scripts/dev", "python3", "scripts/generate_docs.py"], probe, AQUARIUM_DEV_NO_BUILD="1"
    )
    _say(docs.strip().splitlines()[-1] if docs.strip() else "docs generated")
    _run(["git", "add", "-A"], probe)
    message = ["-m", f"chore(setup): set up {name} from Aquarium", "-m", "Refs: M1-S1"]
    _run([*git, "commit", "-q", "--no-verify", *message], probe)
    _run(["scripts/dev", "true"], probe)
    _say(f"probe {name} is ready in {probe}")


def _prune() -> ModuleType:
    """scripts/prune.py, which only `transfer` needs, with its Python."""
    if str(ROOT / "scripts") not in sys.path:
        sys.path[:0] = [str(ROOT / "scripts")]
    import prune  # noqa: PLC0415 - the Python of scripts/prune.py only for this command

    return prune


def markers(root: Path) -> set[tuple[str, str]]:
    """Every marker in the files Git sees as scripts/prune.py reads them, the template's too."""
    prune = _prune()
    listed = _run(["git", "ls-files", "-co", "--exclude-standard", "-z"], root)
    found: set[tuple[str, str]] = set()
    for name in filter(None, listed.split("\0")):
        try:
            text = (root / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        for line in text.splitlines():
            found |= {tag for _action, tag in prune.markers_in(line)}
    return found


def transfer(probe: Path, files: list[str], *, write: bool) -> None:
    """Prune changed files of the template the way the probe was pruned."""
    prune = _prune()
    variant = prune.project_variant(probe)
    own = {("variant", variant), *(("part", name) for name in prune.load_manifest(probe)["part"])}
    removed = markers(ROOT) - markers(probe) - own - {prune.LAYOUT_MARKER}
    _say(f"removed in the probe: {', '.join(f'{kind} {name}' for kind, name in sorted(removed))}")
    settings = prune.template_settings(prune.load_manifest(ROOT))
    target = probe if write else Path(tempfile.mkdtemp(prefix="probe-pruned-"))
    for name in files:
        pruned = prune.without_markers((ROOT / name).read_text(encoding="utf-8"), removed)
        if prune.TEMPLATE_MARKER in removed and name in settings:
            pruned = prune.without_settings(pruned, settings[name])
        place = target / prune.placed(name)
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(prune.placed_text(pruned, variant), encoding="utf-8")
    if write:
        tidy = "import sys; sys.path.insert(0, 'scripts'); import prune; from pathlib import Path; "
        tidy += "prune.tidy(Path('.'), sys.argv[1:])"
        _run(["scripts/dev", "python3", "-c", tidy, *map(prune.placed, files)], probe)
        _say(f"{len(files)} files pruned into {probe} and formatted")
    else:
        _say(f"{len(files)} files pruned into {target}, to compare")


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")


def main(argv: list[str] | None = None) -> int:
    """Build a probe or transfer files into it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    where = argparse.ArgumentParser(add_help=False)
    where.add_argument(
        "--to", type=Path, help="the probe's folder; ../aquarium-probes/NAME by default"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    made = commands.add_parser("build", parents=[where], help="build a probe from the working tree")
    made.add_argument("name")
    made.add_argument(
        "--owner", default="probe", help="the owner in the license and the Git identity"
    )
    made.add_argument("--external-access", choices=("yes", "no"), default="yes")
    made.add_argument(
        "--package",
        choices=("light", "standard", "heavy", "complete"),
        default="standard",
        help="the probe's test package (QUA-14)",
    )
    made.add_argument("--encryption", action="store_true", help="encrypt the backups")
    made.add_argument("--external-db", action="store_true", help="keep the external database")
    made.add_argument("--doc-languages", default="en")
    made.add_argument("--ui-languages", default="en")
    moved = commands.add_parser(
        "transfer", parents=[where], help="prune changed files of the template into a probe"
    )
    moved.add_argument("name")
    moved.add_argument("files", nargs="+")
    moved.add_argument("--write", action="store_true", help="write into the probe and format")
    args = parser.parse_args(argv)
    probe = (args.to or ROOT.parent / "aquarium-probes" / args.name).resolve()
    if args.command == "build":
        build(args.name, probe, args)
    else:
        transfer(probe, args.files, write=args.write)
    return 0


if __name__ == "__main__":
    sys.exit(main())
