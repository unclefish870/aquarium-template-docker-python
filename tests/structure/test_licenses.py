"""Structural checks for the license inventory, the notices and the reference document."""

from pathlib import Path

from app.platform.system import read_components, read_notice_texts
from licenses import REFERENCE_PATH

ROOT = Path(__file__).resolve().parents[2]


def test_the_reference_document_holds_shipped_components_and_no_dev_tools() -> None:
    components = read_components(ROOT / REFERENCE_PATH)
    assert len(components) > 100
    by_key = {(item.ecosystem, item.name): item for item in components}

    assert ("aquarium", "Aquarium template") in by_key
    assert by_key[("aquarium", "Aquarium template")].license == "MIT"
    assert "Andreas Manz" in by_key[("aquarium", "Aquarium template")].notice

    for expected in (
        ("python", "django"),
        ("python", "sortedcontainers"),
        ("python", "cachetools"),
        ("python", "tinydb-smartcache"),  # aquarium:variant reef
        ("python", "adaptive-concurrency"),
        ("python", "rich"),
        ("python", "prompt-toolkit"),
        ("python", "wcwidth"),
        ("python", "markdown-it-py"),
        ("python", "mdurl"),
        ("python", "pygments"),
        ("python", "jwcrypto"),  # aquarium:block external-access
        # aquarium:begin block external-db
        ("python", "psycopg"),  # aquarium:part database-servers
        # aquarium:end block external-db
        ("npm", "vue"),
        ("npm", "echarts"),
        ("npm", "ufo"),
        ("npm", "combine-errors"),
        ("npm", "@tabler/core"),
        ("npm", "swagger-ui-dist"),  # aquarium:block external-access
        ("npm", "@scarf/scarf"),  # aquarium:block external-access
        ("tool", "sqlite-multiwriter"),  # aquarium:variant reef
        ("vendored", "htmx"),
        # compiled into the shipped binaries (config/build/bundled_runtime.toml)
        ("cargo", "pyo3"),
        ("cargo", "tokio"),
        ("native", "openssl"),
        ("native", "sqlite"),
        ("native", "libffi"),
        ("native", "libyaml"),
    ):
        assert expected in by_key, f"missing shipped component: {expected}"

    assert by_key[("native", "sqlite")].part_of == "CPython (_sqlite3)"
    # Replaced by Python's json (PYSEC-2026-4403 to 4406): neither shipped nor compiled in.
    assert all(item.name != "orjson" and "orjson" not in item.part_of for item in components)
    texts = read_notice_texts(ROOT / REFERENCE_PATH)
    assert any("Apache License" in texts[key] for key in by_key[("native", "openssl")].texts)
    # LIC-05: every crate and library compiled into a binary ships its license texts, each once.
    compiled = [item for item in components if item.ecosystem in {"cargo", "native"}]
    assert all(item.texts and set(item.texts) <= texts.keys() for item in compiled)
    assert len(set(texts.values())) == len(texts)
    assert {key for item in compiled for key in item.texts} == texts.keys()
    # Left out of the runtime image ([python] leave_out_modules): Berkeley DB and the Tk stack.
    for left_out in ("bdb", "tcl", "tk", "libX11", "libxcb", "libXau"):
        assert ("native", left_out) not in by_key, f"left-out library is listed: {left_out}"

    assert by_key[("npm", "combine-errors")].license == "MIT"
    assert "docs/reference/tabler/" in by_key[("npm", "@tabler/core")].notice

    # Development-only tools are never shipped in the runtime image or browser bundle.
    for dev_only in (
        ("python", "pytest"),
        ("python", "ruff"),
        ("python", "mypy"),
        ("python", "playwright"),
        ("npm", "vitest"),
        ("npm", "eslint"),
        ("npm", "stylelint"),
    ):
        assert dev_only not in by_key, f"dev-only tool leaked into shipped inventory: {dev_only}"


def test_third_party_notices_is_present_and_names_aquarium_template() -> None:
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "| Aquarium template |" in notices
    assert "Copyright (c) 2026 Andreas Manz [unclefish870]" in notices
    assert "docs/reference/tabler/" in notices
