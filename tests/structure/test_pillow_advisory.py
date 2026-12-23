"""No code uses Pillow's ImageMath, so CVE-2026-137940 cannot reach it (SEC-13).

The proof of the exception in config/build/audit_exceptions.toml: only a division with
`PIL.ImageMath` can crash on a crafted image, and Pillow itself loads that module nowhere else.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
FOLDERS = ("src", "scripts", "tests", "playground")
MODULES = {"ImageMath", "_imagingmath"}


def _uses(source: str) -> bool:
    """Whether the code names the module: an import, an attribute, a name or a text."""
    for node in ast.walk(ast.parse(source)):
        named: list[str] = []
        if isinstance(node, ast.ImportFrom):
            named = [node.module or "", *(alias.name for alias in node.names)]
        elif isinstance(node, ast.Import):
            named = [alias.name for alias in node.names]
        elif isinstance(node, ast.Attribute):
            named = [node.attr]
        elif isinstance(node, ast.Name):
            named = [node.id]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            named = [node.value]
        if any(MODULES & set(name.split(".")) for name in named):
            return True
    return False


def test_every_way_to_reach_the_module_is_found() -> None:
    """So the test below proves something."""
    assert _uses("from PIL import Image, ImageMath")
    assert _uses("from PIL.ImageMath import lambda_eval")
    assert _uses("import PIL.ImageMath as renamed")
    assert _uses("import PIL\nPIL.ImageMath.lambda_eval(print)")
    assert _uses('import importlib\nimportlib.import_module("PIL.ImageMath")')
    assert not _uses("from PIL import Image, ImageChops")


def test_no_code_uses_the_module_of_the_advisory() -> None:
    files = [path for folder in FOLDERS for path in sorted((ROOT / folder).rglob("*.py"))]
    assert len(files) > 1
    using = [
        path.relative_to(ROOT).as_posix()
        for path in files
        if path != Path(__file__).resolve() and _uses(path.read_text(encoding="utf-8"))
    ]
    assert using == [], "CVE-2026-137940: keep to Image and ImageChops, or end the exception"
