"""A frontend without one of its building blocks still checks, lints, tests and builds (QUA-13).

The structural test prunes the Python side; this one the frontend of every block that has a part
of it: the copy as scripts/prune leaves it, the block's npm packages and keys gone from
package.json and no import of them left, then vue-tsc, ESLint, Vitest and the build, which then
holds nothing of the block. The installed packages are the repository's: a leftover import would
still resolve there, which is why the imports are searched first.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from blocks import BLOCKS, ROOT, leaving, pruned, with_dependents

FRONTEND_BLOCKS = sorted(
    name
    for name, block in BLOCKS["block"].items()
    if block.get("npm") or any(glob.startswith("frontend/") for glob in block.get("files", []))
)
SOURCES = ("*.ts", "*.vue")
# The cores of one copy's Vitest: four copies run at a time (`heavy`, scripts/gates), and Vitest
# alone takes every core, which put four times as many tests on the machine as it has cores, each
# near its time limit.
_SHARE = max(1, (os.cpu_count() or 4) // 4)
# These runs ask whether the interface works without the block, not how fast: a page that takes one
# second alone took more than Vitest's five with the other copies and parts beside it.
_TIME_LIMIT_MS = 30_000

pytestmark = [
    pytest.mark.skipif(
        shutil.which("npx") is None or not (ROOT / "frontend" / "node_modules").is_dir(),
        reason="needs Node.js and the installed npm packages of the dev container",
    ),
    pytest.mark.heavy,  # builds a copy of the interface in its own folder, on every core
    pytest.mark.deep,  # the template's own matrix: only with the package complete (QUA-14)
]


def _npx(frontend: Path, *command: str) -> None:
    done = subprocess.run(  # noqa: S603 - the dev container's npx, a list without shell
        [shutil.which("npx") or "npx", "--no-install", *command],
        cwd=frontend,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, f"{' '.join(command)}:\n{done.stdout}\n{done.stderr}"


@pytest.mark.parametrize("block", FRONTEND_BLOCKS)
def test_a_frontend_without_the_block_builds(tmp_path: Path, block: str) -> None:
    gone = with_dependents({block})
    root = pruned(tmp_path, gone)
    frontend = root / "frontend"
    packages = leaving(gone, "npm")
    manifest = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
    assert not {*manifest["dependencies"], *manifest["devDependencies"]} & packages
    imports = re.compile(r"""(?:from|import\(?)\s*["']([^"']+)["']""")
    for pattern in SOURCES:
        for source in frontend.rglob(pattern):
            for found in imports.findall(source.read_text(encoding="utf-8")):
                name = found if found.startswith("@") else found.split("/")[0]
                scoped = "/".join(found.split("/")[:2]) if found.startswith("@") else name
                assert scoped not in packages, f"{source.relative_to(root)} imports {found}"
    (frontend / "node_modules").symlink_to(ROOT / "frontend" / "node_modules")
    _npx(frontend, "vue-tsc", "--noEmit")
    _npx(frontend, "eslint", "--max-warnings", "0", ".")
    _npx(frontend, "vitest", "run", f"--maxWorkers={_SHARE}", f"--testTimeout={_TIME_LIMIT_MS}")
    _npx(frontend, "vite", "build")
    built = root / "src" / "app" / "entrypoints" / "web" / "static" / "build" / "vue"
    page = (built / "index.html").read_text(encoding="utf-8")
    if "installable-app" in gone:
        assert not (built / "sw.js").exists()
        assert "manifest" not in page
    if "external-access" in gone:
        assert not list(built.glob("swagger-*"))
        scripts = "".join(path.read_text(encoding="utf-8") for path in built.glob("*.js"))
        assert "/admin/api" not in scripts
        assert "/account/accesses" not in scripts
