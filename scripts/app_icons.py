#!/usr/bin/env python3
"""Draws the PNG icons of the installable app from config/frontend/icon.svg (UI-05).

    scripts/dev python scripts/app_icons.py

Block installable-app. The manifest names icons of 192 and 512 pixels and a maskable one, Apple's
home screen takes one of 180 (src/app/entrypoints/web/public_files.py). The dev container's
Chromium draws them, the same browser the interface tests use; run it again after every change of
icon.svg and commit the PNGs.
"""

import base64
import sys
from pathlib import Path

from playwright.sync_api import FloatRect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "config" / "frontend" / "icon.svg"
TARGET = ROOT / "config" / "frontend" / "app-icons"
SIZES = {
    "icon-192.png": 192,
    "icon-512.png": 512,
    "maskable-512.png": 512,
    "apple-touch-icon.png": 180,
}


def page(svg: bytes, size: int) -> str:
    """The icon alone, `size` pixels square, without margins."""
    data = base64.b64encode(svg).decode("ascii")
    return (
        '<!doctype html><html><body style="margin:0">'
        f'<img src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" alt="">'
        "</body></html>"
    )


def main() -> int:
    """Draws every icon of SIZES into config/frontend/app-icons/."""
    svg = SOURCE.read_bytes()
    TARGET.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for name, size in SIZES.items():
                tab = browser.new_page(viewport={"width": size, "height": size})
                tab.set_content(page(svg, size))
                tab.wait_for_load_state("load")
                square = FloatRect(x=0, y=0, width=size, height=size)
                tab.screenshot(path=TARGET / name, clip=square)
                tab.close()
                sys.stdout.write(f"app_icons: {name} ({size} px)\n")
        finally:
            browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
