#!/usr/bin/env python3
"""Writes the offline reference of Tabler: docs/reference/tabler/, for reading without network.

The pages of scripts/maintain/tabler_reference.toml come as Markdown from Tabler's documentation
(Tabler's own Markdown version of each page, examples as finished HTML), as built from exactly the
commit of the tag of the version in frontend/package.json: Vercel builds the documentation of every
commit (the deployment "tabler-docs" of that commit). Without one, the script takes
docs.tabler.io, which follows Tabler's branch `dev`, and stops when one of the pages changed there
since the tag, compared page by page, so that the reference fits the version. Every page gets a
head with its source, version and license and the note on how it reads on Aquarium's stack. A
structural test checks the version against frontend/package.json.

Run it after every update of @tabler/core; a new page goes into the list with its note (STK-06).
The new reference is written beside the old one and replaces it only when every page is there.

    python3 scripts/maintain/tabler_reference.py   on the host: needs network and `gh` signed in

Python 3.11 or newer, the standard library only.
"""

from __future__ import annotations

import json
import shutil
import string
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).resolve().with_name("tabler_reference.toml")
TARGET = Path("docs/reference/tabler")
REPO = "tabler/tabler"
DOCS = "https://docs.tabler.io"
LIVE_BRANCH = "dev"


def pages(source: Path = SOURCE) -> dict[str, str]:
    """Every page with its note, the shared notes filled in."""
    listed = tomllib.loads(source.read_text(encoding="utf-8"))
    notes = {name: text for name, text in listed["notes"].items() if name != "readme"}
    return {page: note.format(**notes) for page, note in listed["pages"].items()}


def gh(path: str) -> Any:
    """An answer of GitHub's API, through `gh`; a message without `gh`, its sign-in or network."""
    try:
        done = subprocess.run(  # noqa: S603 - gh with fixed arguments
            ["gh", "api", path],  # noqa: S607 - gh from PATH
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        raise SystemExit(
            "gh is missing: install the GitHub CLI and sign in (gh auth login)"
        ) from None
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"gh api {path}: {error.stderr.strip() or error}") from None
    return json.loads(done.stdout)


def fetch(url: str) -> str:
    """A page; docs.tabler.io refuses Python's own user agent."""
    request = urllib.request.Request(url, headers={"User-Agent": "aquarium/1"})  # noqa: S310 - https
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 - fixed https addresses
        return str(answer.read().decode("utf-8"))


def docs_build(commit: str) -> str | None:
    """The address of the successful documentation build of exactly this commit, else None."""
    for deployment in gh(f"repos/{REPO}/deployments?sha={commit}"):
        if "tabler-docs" not in deployment["environment"]:
            continue
        for status in gh(f"repos/{REPO}/deployments/{deployment['id']}/statuses"):
            if status["state"] == "success" and status.get("environment_url"):
                return str(status["environment_url"]).rstrip("/")
    return None


def blob(page: str, ref: str) -> str:
    """The Git blob of a page's source at a ref."""
    return str(gh(f"repos/{REPO}/contents/docs/content/{page}.mdx?ref={ref}")["sha"])


def _front_matter(text: str) -> tuple[str | None, str]:
    """The title from a page's front matter, and the page without it."""
    end = text.find("\n---\n", 4) if text.startswith("---\n") else -1
    if end == -1:
        return None, text
    titles = [line for line in text[4:end].splitlines() if line.startswith("title:")]
    title = titles[0].split(":", 1)[1].strip().strip("\"'") if titles else None
    return title, text[end + 5 :]


def strip_mdx(text: str) -> str:
    """The page without front matter and MDX statements (export, import) outside code blocks."""
    title, text = _front_matter(text)
    lines, fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence and line.startswith(("export const ", "import ")):
            continue
        lines.append(line)
    body = "\n".join(lines).strip() + "\n"
    if title and not body.startswith("# "):
        body = f"# {title}\n\n" + body
    return body


def page_text(body: str, note: str, tag: str, commit: str, source: str) -> str:
    """A page of the reference: its head, the note for Aquarium, Tabler's text unchanged."""
    return (
        f"<!-- Tabler documentation, {tag} (commit {commit[:12]}), {source} as built from that "
        "commit. MIT license, see LICENSE in this folder. Copied unchanged; replaced as a whole "
        "with the next version. -->\n\n"
        f"> **In Aquarium:** {note}\n\n" + body
    )


def readme(version: str, tag: str, commit: str, rows: list[str], source: Path = SOURCE) -> str:
    """The reference's README: version, source, license, how to read it, and its pages."""
    text = tomllib.loads(source.read_text(encoding="utf-8"))["notes"]["readme"]
    filled = string.Template(text).substitute(
        version=version, tag=tag, commit=commit, docs=DOCS, pages="\n".join(rows)
    )
    return str(filled)


def main() -> int:
    """Fetch the pages of the version in the lock and write the reference anew."""
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    version = package["dependencies"]["@tabler/core"]
    tag = f"@tabler/core@{version}"
    commit = str(gh(f"repos/{REPO}/commits/{tag}")["sha"])
    listed = pages()
    base = docs_build(commit)
    if base is None:
        stale = sorted(page for page in listed if blob(page, tag) != blob(page, LIVE_BRANCH))
        if stale:
            changed = ", ".join(stale)
            sys.stderr.write(
                f"no build of the documentation of {tag}; on {LIVE_BRANCH}: {changed}\n"
            )
            return 1
        base = DOCS
    sys.stdout.write(f"source: {base} (commit {commit[:12]})\n")
    target = ROOT / TARGET
    target.parent.mkdir(parents=True, exist_ok=True)
    # Written beside the reference and put in its place only when every page is there.
    new = Path(tempfile.mkdtemp(prefix=f".{target.name}-", dir=target.parent))
    try:
        rows = _write_pages(new, base, tag, commit, listed)
        (new / "README.md").write_text(readme(version, tag, commit, rows), encoding="utf-8")
    except BaseException as error:
        shutil.rmtree(new, ignore_errors=True)
        if isinstance(error, OSError):  # the network and HTTP errors too
            raise SystemExit(f"the reference is unchanged, a page failed: {error}") from None
        raise
    if target.exists():
        shutil.rmtree(target)
    new.rename(target)
    sys.stdout.write(f"{len(listed)} pages of version {version} in {TARGET}\n")
    return 0


def _write_pages(
    target: Path, base: str, tag: str, commit: str, listed: dict[str, str]
) -> list[str]:
    """Fetches the license and the pages into `target`; returns the rows of the README."""
    target.chmod(0o755)
    (target / "LICENSE").write_text(
        fetch(f"https://raw.githubusercontent.com/{REPO}/{commit}/LICENSE"), encoding="utf-8"
    )
    rows = []
    for page, note in listed.items():
        name = page.removeprefix("ui/")
        body = strip_mdx(fetch(f"{base}/{page}.md"))
        title = body.splitlines()[0].removeprefix("# ").strip()
        path = target / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page_text(body, note, tag, commit, f"{DOCS}/{page}.md"), encoding="utf-8")
        rows.append(f"| [{title}]({name}.md) | {note} |")
        sys.stdout.write(f"  {name}.md\n")
    return rows


if __name__ == "__main__":
    sys.exit(main())
