"""Structural checks for shipped license inventory, THIRD_PARTY_NOTICES.md and reference.tinydb."""

from pathlib import Path

from app.platform.system import read_components

ROOT = Path(__file__).resolve().parents[2]


def test_reference_tinydb_holds_shipped_components_and_no_dev_tools() -> None:
    components = read_components(ROOT / "reference" / "seed" / "reference.tinydb")
    assert len(components) > 100
    by_key = {(item.ecosystem, item.name): item for item in components}

    assert ("aquarium", "Aquarium template") in by_key
    assert by_key[("aquarium", "Aquarium template")].license == "MIT"
    assert "Andreas Manz" in by_key[("aquarium", "Aquarium template")].notice

    for expected in (
        ("python", "django"),
        ("python", "orjson"),
        ("python", "sortedcontainers"),
        ("python", "cachetools"),
        ("python", "tinydb-smartcache"),
        ("python", "adaptive-concurrency"),
        ("python", "rich"),
        ("python", "prompt-toolkit"),
        ("python", "wcwidth"),
        ("python", "markdown-it-py"),
        ("python", "mdurl"),
        ("python", "pygments"),
        ("python", "jwcrypto"),  # aquarium:block external-access
        ("python", "psycopg"),  # aquarium:block external-db
        ("npm", "vue"),
        ("npm", "echarts"),
        ("npm", "ufo"),
        ("npm", "combine-errors"),
        ("npm", "@tabler/core"),
        ("npm", "swagger-ui-dist"),  # aquarium:block external-access
        ("npm", "@scarf/scarf"),  # aquarium:block external-access
        ("tool", "sqlite-multiwriter"),
        ("vendored", "htmx"),
    ):
        assert expected in by_key, f"missing shipped component: {expected}"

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
