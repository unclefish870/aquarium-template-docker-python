"""English-only interface after pruning the German UI language (UI-15, SET-11, QUA-13).

Each test builds a copy of the repository as scripts/prune leaves it with `--without-language de`
(and without `example`, as every project): `de.json` and `@zxcvbn-ts/language-de` gone,
`settings.xml` and `settings.py` English only, docs regenerated. One runs the frontend typecheck,
lint, Vitest and Vite build in that copy, the other the Python unit, contract and structural tests.
"""

import json
import re
import shutil
from pathlib import Path

import pytest

from blocks import (
    ROOT,
    as_a_program,
    leaving,
    passes_its_own_tests,
    passes_the_checks_of_its_interface,
    pruned,
    run_in,
    with_dependents,
)

pytestmark = [
    pytest.mark.heavy,
    pytest.mark.deep,  # the template's own matrix: only with the package complete (QUA-14)
    pytest.mark.timeout(900),
    pytest.mark.skipif(
        shutil.which("npx") is None or not (ROOT / "frontend" / "node_modules").is_dir(),
        reason="needs the dev container with Node.js and installed npm packages",
    ),
]


def _copy(tmp_path: Path) -> Path:
    """The program without German and without `example`, its generated documents anew."""
    gone = with_dependents({"example"})
    return as_a_program(pruned(tmp_path / "copy", gone, languages={"de"}))


def test_the_interface_of_an_english_only_program_stays_green(tmp_path: Path) -> None:
    root = _copy(tmp_path)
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
    npm_gone = leaving(with_dependents({"example"}), "npm", languages={"de"})
    assert npm_gone == {"@zxcvbn-ts/language-de"}
    manifest = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
    assert "@zxcvbn-ts/language-de" not in manifest["dependencies"]
    imports = re.compile(r"""(?:from|import\(?)\s*["']([^"']+)["']""")
    for pattern in ("*.ts", "*.vue"):
        for source in (frontend / "src").rglob(pattern):
            for found in imports.findall(source.read_text(encoding="utf-8")):
                assert not found.startswith("@zxcvbn-ts/language-de"), source

    assert 'language: "en"' in (frontend / "src" / "api" / "generated.ts").read_text(
        encoding="utf-8"
    )
    passes_the_checks_of_its_interface(root)
    run_in(frontend, ["npx", "--no-install", "vite", "build"])


def test_the_python_code_of_an_english_only_program_stays_green(tmp_path: Path) -> None:
    passes_its_own_tests(_copy(tmp_path), "tests/unit", "tests/contract", "tests/structure")
