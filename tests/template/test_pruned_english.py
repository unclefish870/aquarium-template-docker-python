"""English-only interface after pruning the German UI language (UI-15, SET-11, QUA-13).

Builds a copy of the repository as scripts/prune leaves it with `--without-language de` (and
without `example`, as every project): `de.json` and `@zxcvbn-ts/language-de` gone, `settings.xml`
and `settings.py` English only, docs regenerated, then runs the Python unit/contract/structure
tests and the frontend typecheck, lint, Vitest and Vite build in that copy.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from blocks import ROOT, leaving, pruned, with_dependents

_SHARE = max(1, (os.cpu_count() or 4) // 4)
_WITHOUT_GIT = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


def _run(command: list[str], cwd: Path, **env: str) -> None:
    done = subprocess.run(  # noqa: S603 - the dev container's own tools, a list without shell
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env={**_WITHOUT_GIT, **env},
    )
    assert done.returncode == 0, (
        f"{' '.join(command)}:\n{done.stdout[-6000:]}\n{done.stderr[-3000:]}"
    )


@pytest.mark.heavy
@pytest.mark.deep  # the template's own matrix: only with the package complete (QUA-14)
@pytest.mark.timeout(900)
@pytest.mark.skipif(
    shutil.which("npx") is None or not (ROOT / "frontend" / "node_modules").is_dir(),
    reason="needs the dev container with Node.js and installed npm packages",
)
def test_an_english_only_program_stays_green_in_python_and_frontend(tmp_path: Path) -> None:
    gone = with_dependents({"example"})
    root = pruned(tmp_path / "copy", gone, languages={"de"})

    assert not (root / "config" / "frontend" / "i18n" / "de.json").exists()
    en = json.loads((root / "config" / "frontend" / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert "de" not in en["vue"]["account"]["languages"]
    assert "<choice>de</choice>" not in (root / "config" / "settings" / "settings.xml").read_text(
        encoding="utf-8"
    )
    assert '"de"' not in (root / "src" / "app" / "kernel" / "settings.py").read_text(
        encoding="utf-8"
    )

    frontend = root / "frontend"
    npm_gone = leaving(gone, "npm", languages={"de"})
    assert npm_gone == {"@zxcvbn-ts/language-de"}
    manifest = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
    assert "@zxcvbn-ts/language-de" not in manifest["dependencies"]
    imports = re.compile(r"""(?:from|import\(?)\s*["']([^"']+)["']""")
    for pattern in ("*.ts", "*.vue"):
        for source in (frontend / "src").rglob(pattern):
            for found in imports.findall(source.read_text(encoding="utf-8")):
                assert not found.startswith("@zxcvbn-ts/language-de"), source

    _run(["git", "init", "-q"], root)
    _run(
        [shutil.which("python") or "python", "scripts/generate_docs.py"],
        root,
        PYTHONPATH=f"{root / 'src'}:{root / 'scripts'}",
    )
    assert 'language: "en"' in (frontend / "src" / "api" / "generated.ts").read_text(
        encoding="utf-8"
    )
    (frontend / "node_modules").symlink_to(ROOT / "frontend" / "node_modules")
    npx = shutil.which("npx") or "npx"
    _run([npx, "--no-install", "vue-tsc", "--noEmit"], frontend)
    _run([npx, "--no-install", "eslint", "--max-warnings", "0", "."], frontend)
    _run([npx, "--no-install", "vitest", "run", f"--maxWorkers={_SHARE}"], frontend)
    _run([npx, "--no-install", "vite", "build"], frontend)
    (
        frontend / "node_modules"
    ).unlink()  # untracked symlink must not confuse git ls-files in pytest
    _run(
        [
            shutil.which("pytest") or "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-n",
            str(_SHARE),
            "-m",
            "not heavy and not serial",
            "tests/unit",
            "tests/contract",
            "tests/structure",
        ],
        root,
        PYTHONPATH=f"{root / 'src'}:{root / 'scripts'}:{root / 'tests'}",
    )
