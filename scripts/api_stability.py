#!/usr/bin/env python3
"""Holds the promise of the API: no breaking change inside `v1` (UI-18, block `external-access`).

    scripts/dev scripts/api_stability.py

Compares docs/openapi.json with the same file in the last release, the newest tag `vX.Y.Z`
(pre-releases do not count, REL-08) that the current commit contains, with oasdiff. A change that
oasdiff rates an error fails; one it rates a warning is shown and passes. Without a release, or
when the last release had no OpenAPI document, there is nothing to promise yet. A breaking change
waits for `/api/v2/`. Runs in the fast gate whenever the document changes.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

DOCUMENT = "docs/openapi.json"
_RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


def last_release(tags: list[str]) -> str | None:
    """The newest release among Git tags: the highest `vX.Y.Z`, pre-releases left out.

    Args:
        tags: Tag names.

    Returns:
        The tag, or `None` without a release.
    """
    releases = [
        (tuple(int(part) for part in match.groups()), tag)
        for tag in tags
        if (match := _RELEASE.fullmatch(tag))
    ]
    return max(releases)[1] if releases else None


def _git(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed arguments
        ["git", *arguments],  # noqa: S607 - git from the dev container's PATH
        capture_output=True,
        text=True,
        check=False,
    )


def released_document(tag: str) -> str | None:
    """The OpenAPI document as the release `tag` had it, or `None` when it had none."""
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
    """Compares the document with the last release."""
    tags = _git("tag", "--list", "v*", "--merged", "HEAD").stdout.split()
    tag = last_release(tags)
    if tag is None:
        print("api stability: no release yet, nothing to compare")  # noqa: T201
        return 0
    released = released_document(tag)
    if released is None:
        print(f"api stability: {tag} has no {DOCUMENT}, nothing to compare")  # noqa: T201
        return 0
    print(f"api stability: {DOCUMENT} against {tag}")  # noqa: T201
    if compare(released, Path(DOCUMENT)) != 0:
        print(  # noqa: T201
            f"api stability: a breaking change against {tag}; inside v1 the API only grows, "
            "a breaking change waits for /api/v2/ (UI-18)",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
