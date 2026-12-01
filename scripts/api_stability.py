#!/usr/bin/env python3
"""Holds the promise of the API: no breaking change inside `v1` (UI-18, block `external-access`).

    scripts/dev scripts/api_stability.py

Compares docs/openapi.json with the same file in the last stable version, the newest tag `vX.Y.Z`
from `v1.0.0` on that the current commit contains (pre-releases and 0.x do not count: 0.x promises
nothing yet, REL-08), with oasdiff. A change that oasdiff rates an error fails; one it rates a
warning is shown and passes. Without a stable version, or when it had no OpenAPI document, there is
nothing to promise yet. A breaking change waits for `/api/v2/`. Runs in the fast gate whenever the
document changes.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

DOCUMENT = "docs/openapi.json"
_VERSION = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


def last_stable(tags: list[str]) -> str | None:
    """The newest stable version among Git tags: the highest `vX.Y.Z` from `v1.0.0` on.

    Pre-releases and 0.x versions are left out: the promise of the API starts with 1.0.0 (REL-08).

    Args:
        tags: Tag names.

    Returns:
        The tag, or `None` without a stable version.
    """
    versions = [
        (numbers, tag)
        for tag in tags
        if (match := _VERSION.fullmatch(tag))
        and (numbers := tuple(int(part) for part in match.groups()))[0] >= 1
    ]
    return max(versions)[1] if versions else None


def _git(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed arguments
        ["git", *arguments],  # noqa: S607 - git from the dev container's PATH
        capture_output=True,
        text=True,
        check=False,
    )


def released_document(tag: str) -> str | None:
    """The OpenAPI document as the version `tag` had it, or `None` when it had none."""
    shown = _git("show", f"{tag}:{DOCUMENT}")
    return shown.stdout if shown.returncode == 0 else None


def compare(released: str, current: Path) -> int:
    """Runs oasdiff on the released and the current document.

    Args:
        released: The released document's text.
        current: The current document.

    Returns:
        oasdiff's exit code: 0 without a breaking change, 1 with one.
    """
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder) / "released.json"
        base.write_text(released, encoding="utf-8")
        command = ["breaking", str(base), str(current), "--fail-on", "ERR", "--color", "never"]
        done = subprocess.run(  # noqa: S603 - fixed arguments
            ["oasdiff", *command],  # noqa: S607 - oasdiff from the dev container's PATH
            check=False,
        )
    return done.returncode


def main() -> int:
    """Compares the document with the last stable version."""
    tags = _git("tag", "--list", "v*", "--merged", "HEAD").stdout.split()
    tag = last_stable(tags)
    if tag is None:
        print("api stability: no version from 1.0.0 on yet, nothing to compare")  # noqa: T201 - the script's report
        return 0
    released = released_document(tag)
    if released is None:
        print(f"api stability: {tag} has no {DOCUMENT}, nothing to compare")  # noqa: T201 - the script's report
        return 0
    print(f"api stability: {DOCUMENT} against {tag}")  # noqa: T201 - the script's report
    if compare(released, Path(DOCUMENT)) != 0:
        print(  # noqa: T201 - the script's report
            f"api stability: a breaking change against {tag}; inside v1 the API only grows, "
            "a breaking change waits for /api/v2/ (UI-18)",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
