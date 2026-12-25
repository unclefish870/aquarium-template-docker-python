#!/usr/bin/env python3
"""Writes the pictures of the README the same way every time.

    python3 scripts/maintain/readme_pictures.py banner      the tank as a banner
    python3 scripts/maintain/readme_pictures.py tank        the tank as a diagram of Aquarium's parts
    python3 scripts/maintain/readme_pictures.py terminal    the Aquarium CLI in a terminal, from real output
    python3 scripts/maintain/readme_pictures.py interface   the pages of the web app with sample data (4 minutes)
    python3 scripts/maintain/readme_pictures.py all         these four, one after the other
    python3 scripts/maintain/readme_pictures.py social --to DIR     the preview of the repository page
    python3 scripts/maintain/readme_pictures.py drafts --to DIR     every page whole, to choose the parts
    python3 scripts/maintain/readme_pictures.py workbench --to DIR  the workbench of the development build

The pictures go to `.github/readme/`; `--to` writes them to another folder, which `social`,
`drafts` and `workbench` need: they are not shipped. Look at every picture before it is committed.

Playwright renders them in the dev image (`scripts/dev` builds it), with the Geist fonts of
`frontend/node_modules`, without network, at twice the resolution and on a transparent ground.
Colors and fonts are the defaults of `config/frontend/ui.json`; the fish and the wave are the paths
of `config/frontend/icon.svg`.

`terminal` runs the CLI in the program image (`docker compose build` or the gates build it) in a
throwaway container with throwaway volumes, and shows its output as the program colors it at a
terminal; date and time in it are those of the run.

`interface` fills an empty installation through the program's commands (users, made-up files,
backups, checksum jobs, schedules), spreads the jobs over the last day, writes made-up measurements
for the charts (also for every minute `serve` measures while the pictures are taken, through a
top-up in the container), starts `serve` in the program image (2 GiB, 4 cores, no network to the
outside) and takes the pictures with Playwright: always the look as shipped, motion off, time
zone Europe/Berlin. Three large jobs run while the pictures are taken.

`workbench` needs the development build (`scripts/dev scripts/vue.py build`, also made by the
browser tests): `serve` runs for it in the dev image from the sources, mounted read-only.

Runs on the host, with Docker; Python 3.9 or newer, the standard library only.
"""

from __future__ import annotations

import argparse
import functools
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import astuple, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FONTS = "frontend/node_modules/@fontsource-variable"
PICTURES = ".github/readme"


@dataclass(frozen=True)
class Images:
    """The names of the dev image and the program image, as Compose names them."""

    dev: str
    app: str


@functools.cache
def images() -> Images:
    """The images of this repository, by their services in the Compose files."""

    def image(service: str, compose: str) -> str:
        done = subprocess.run(  # noqa: S603 - docker with fixed arguments
            ["docker", "compose", "-f", compose, "config", "--images", service],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    return Images(dev=image("dev", "compose.dev.yaml"), app=image("app", "compose.yaml"))


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")


BLUE = "#0067c8"
FISH = (
    '<g transform="translate(4 -26)">'
    '<path fill="{fill}" d="M160 256c38-58 102-82 166-60 26 9 48 27 66 60-18 33-40 51-66 60-64 22-128-2-166-60z"/>'
    '<path fill="{fill}" d="M168 256l-58-52v104z"/>'
    '<circle cx="334" cy="242" r="13" fill="{eye}"/>'
    "</g>"
)
WAVE = (
    '<path fill="none" stroke="#ffffff" stroke-width="14" stroke-linecap="round" '
    'd="M150 370c27-18 53-18 80 0s53 18 80 0 53-18 80 0" transform="translate(4 -26)"/>'
)
SURFACE = (
    "M0 46 C 80 28, 160 28, 240 46 S 400 64, 480 46 S 640 28, 720 46 S 880 64, 960 46 "
    "S 1120 28, 1200 46 S 1300 60, 1360 46"
)

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'Geist Variable'; font-weight: 100 900;
  src: url('file:///fonts/geist/files/geist-latin-wght-normal.woff2') format('woff2'); }}
@font-face {{ font-family: 'Geist Mono Variable'; font-weight: 100 900;
  src: url('file:///fonts/geist-mono/files/geist-mono-latin-wght-normal.woff2') format('woff2'); }}
html, body {{ margin: 0; background: transparent; }}
body {{ font-family: 'Geist Variable', system-ui, sans-serif; }}
svg {{ display: block; }}
svg text {{ font-family: 'Geist Variable', system-ui, sans-serif; }}
.mono, svg .mono {{ font-family: 'Geist Mono Variable', ui-monospace, monospace; }}
{css}
</style></head><body>{body}</body></html>"""

SHOOT = """
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(device_scale_factor=2, viewport={{"width": {width}, "height": 900}})
    page = context.new_page()
    page.goto("file:///work/page.html")
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(300)
    page.locator("#art").screenshot(path="/work/out.png", omit_background=True)
    browser.close()
"""


def render(body: str, target: Path, *, width: int = 1280, css: str = "") -> None:
    """Renders the element `#art` of the page in the dev image to a PNG on a transparent ground."""
    fonts = ROOT / FONTS
    if not (fonts / "geist/files/geist-latin-wght-normal.woff2").is_file():
        sys.exit(f"the fonts are missing: {fonts} (run `scripts/dev scripts/vue.py build` once)")
    with tempfile.TemporaryDirectory(prefix="readme-pictures-") as folder:
        work = Path(folder)
        (work / "page.html").write_text(PAGE.format(css=css, body=body), encoding="utf-8")
        (work / "shoot.py").write_text(SHOOT.format(width=width), encoding="utf-8")
        subprocess.run(  # noqa: S603 - docker with fixed arguments
            [  # noqa: S607 - docker from PATH
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--user",
                f"{os.getuid()}:{os.getgid()}",
                "-e",
                "HOME=/tmp",
                "-v",
                f"{work}:/work",
                "-v",
                f"{fonts}:/fonts:ro",
                images().dev,
                "python3",
                "/work/shoot.py",
            ],
            check=True,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work / "out.png", target)
    _say(f"written: {target}")


# --- The banner ---------------------------------------------------------------------------------


def _small_fish(x: float, y: float, size: float, opacity: float, flip: bool = False) -> str:
    scale = size / 512
    turn = (
        f"translate({x + size} {y}) scale({-scale} {scale})"
        if flip
        else f"translate({x} {y}) scale({scale})"
    )
    return (
        f'<g transform="{turn}" opacity="{opacity}">'
        + FISH.format(fill="#ffffff", eye="#0a5fb4")
        + "</g>"
    )


def _bubble(x: float, y: float, radius: float, opacity: float) -> str:
    return f'<circle cx="{x}" cy="{y}" r="{radius}" fill="none" stroke="#ffffff" stroke-width="2.5" opacity="{opacity}"/>'


def _plant(x: float, height: float, lean: float, opacity: float) -> str:
    top = 360 - height
    return (
        f'<path d="M{x} 360 C {x - lean} {360 - height * 0.35}, {x + lean} {360 - height * 0.7}, '
        f'{x + lean * 0.3} {top}" fill="none" stroke="#ffffff" stroke-width="9" stroke-linecap="round" '
        f'opacity="{opacity}"/>'
    )


def banner_svg() -> str:
    """The tank: water, surface, plants, small fish, bubbles, the mark, the name, the motto, the signature."""
    plants = _plant(962, 110, 24, 0.14) + _plant(1000, 176, -30, 0.2) + _plant(1040, 128, 26, 0.16)
    plants += _plant(1076, 84, -18, 0.12)
    fish = _small_fish(1000, 86, 124, 0.3) + _small_fish(1120, 168, 88, 0.2, flip=True)
    fish += _small_fish(1168, 78, 58, 0.16)
    bubbles = _bubble(914, 262, 9, 0.5) + _bubble(930, 226, 6, 0.45) + _bubble(908, 198, 4, 0.4)
    bubbles += _bubble(226, 150, 6, 0.55) + _bubble(240, 124, 4, 0.5) + _bubble(232, 102, 2.8, 0.45)
    mark = FISH.format(fill="#ffffff", eye=BLUE) + WAVE
    return f"""<svg id="art" xmlns="http://www.w3.org/2000/svg" width="1280" height="360" viewBox="0 0 1280 360">
  <defs>
    <linearGradient id="water" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#1a86e8"/><stop offset="0.45" stop-color="{BLUE}"/>
      <stop offset="1" stop-color="#004a94"/>
    </linearGradient>
    <clipPath id="glass"><rect x="0" y="0" width="1280" height="360" rx="28"/></clipPath>
  </defs>
  <g clip-path="url(#glass)">
    <rect width="1280" height="360" fill="url(#water)"/>
    <path d="{SURFACE} L 1360 0 L 0 0 Z" fill="#ffffff" opacity="0.14"/>
    <path d="{SURFACE}" fill="none" stroke="#ffffff" stroke-width="3" opacity="0.55"/>
    {plants}{fish}{bubbles}
    <rect x="0" y="338" width="1280" height="22" fill="#00356b" opacity="0.35"/>
  </g>
  <rect x="1.5" y="1.5" width="1277" height="357" rx="27" fill="none" stroke="#ffffff" stroke-opacity="0.35"
        stroke-width="3"/>
  <g transform="translate(40 74) scale(0.42)">{mark}</g>
  <text x="262" y="196" font-size="112" font-weight="700" letter-spacing="-3" fill="#ffffff">Aquarium</text>
  <text x="268" y="252" font-size="31" font-weight="400" fill="#ffffff" opacity="0.92">We build the tank. You bring the fish.</text>
  <text x="1236" y="316" text-anchor="end" class="mono" font-size="20" font-weight="500" fill="#ffffff"
        opacity="0.62">&gt;&lt;(((o&gt;</text>
</svg>"""


def banner(target: Path) -> None:
    """The banner at the top of the README."""
    render(banner_svg(), target / "aquarium-banner.png")


def social_svg() -> str:
    """The preview of the repository page (1280 by 640): the tank without a frame, with what Aquarium is."""
    plants = _plant(1010, 150, 26, 0.14) + _plant(1052, 230, -34, 0.2) + _plant(1096, 170, 28, 0.16)
    fish = _small_fish(960, 150, 150, 0.3) + _small_fish(1100, 270, 100, 0.2, flip=True)
    fish += _small_fish(1010, 400, 70, 0.18)
    bubbles = _bubble(900, 430, 10, 0.5) + _bubble(918, 388, 7, 0.45) + _bubble(894, 352, 5, 0.4)
    mark = FISH.format(fill="#ffffff", eye=BLUE) + WAVE
    return f"""<svg id="art" xmlns="http://www.w3.org/2000/svg" width="1280" height="640" viewBox="0 0 1280 640">
  <defs>
    <linearGradient id="sea" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#1a86e8"/><stop offset="0.45" stop-color="{BLUE}"/>
      <stop offset="1" stop-color="#004a94"/>
    </linearGradient>
  </defs>
  <rect width="1280" height="640" fill="url(#sea)"/>
  <path d="{SURFACE} L 1360 0 L 0 0 Z" fill="#ffffff" opacity="0.14" transform="translate(0 30)"/>
  <path d="{SURFACE}" fill="none" stroke="#ffffff" stroke-width="3" opacity="0.55" transform="translate(0 30)"/>
  <g transform="translate(0 280)">{plants}</g>{fish}{bubbles}
  <rect x="0" y="610" width="1280" height="30" fill="#00356b" opacity="0.35"/>
  <g transform="translate(60 150) scale(0.42)">{mark}</g>
  <text x="282" y="272" font-size="118" font-weight="700" letter-spacing="-3" fill="#ffffff">Aquarium</text>
  <text x="96" y="372" font-size="38" font-weight="600" fill="#ffffff">We build the tank. You bring the fish.</text>
  <text x="96" y="436" font-size="27" fill="#ffffff" opacity="0.92">A GitHub template for self-hosted Python apps</text>
  <text x="96" y="474" font-size="27" fill="#ffffff" opacity="0.92">that run around the clock in one Docker container.</text>
  <text x="1200" y="574" text-anchor="end" class="mono" font-size="24" font-weight="500" fill="#ffffff"
        opacity="0.62">&gt;&lt;(((o&gt;</text>
</svg>"""


def social(target: Path) -> None:
    """Uploaded in the settings of the repository, never shipped: written to a folder outside it."""
    render(social_svg(), target / "social-preview.png")


# --- The tank as a diagram ----------------------------------------------------------------------

# The labels: side, height, title, two lines, the end of the line.
TANK_LABELS = (
    ("left", 104, "Aquarium Halo", "the light: caches that are", "never the only copy", (452, 135)),
    (
        "left",
        236,
        "serve and the Watcher",
        "the pump: starts every process",
        "and restarts one that stops",
        (338, 292),
    ),
    (
        "left",
        372,
        "Nothing grows unchecked",
        "the filter: every internal store",
        "has a bound and a cleanup",
        (398, 448),
    ),
    (
        "left",
        504,
        "The Glass Wall",
        "internal data stays inside,",
        "external data stays outside",
        (382, 492),
    ),
    (
        "right",
        104,
        "The Steward",
        "the hatch: takes every request,",
        "each change happens exactly once",
        (848, 160),
    ),
    (
        "right",
        236,
        "The Regulator",
        "the thermostat: fits workers, jobs",
        "and caches to the machine",
        (882, 262),
    ),
    (
        "right",
        372,
        "Your program",
        "the fish, the plants, the look:",
        "all of that is yours",
        (806, 444),
    ),
    (
        "right",
        504,
        "Aquarium Gateways",
        "the pipes: external data passes",
        "only through them",
        (942, 482),
    ),
)


@dataclass(frozen=True)
class Palette:
    """The colors of the diagram: titles, text, lines, the glass, the parts, the ground, its edge."""

    title: str
    text: str
    line: str
    glass: str
    part: str
    ground: str
    edge: str


def tank_svg(colors: Palette) -> str:
    """The tank with its parts, each labeled with the part of Aquarium it stands for.

    On a ground of its own, like the terminal: GitHub does not switch `<picture>` to its color
    scheme everywhere (a page such as `AQUARIUM_CORE.md` keeps the light picture in the dark), and a
    picture with its own ground looks the same on a light and a dark page.
    """
    title, text, line, glass, part, ground, edge = astuple(colors)
    labels = []
    for side, y, name, first, second, (to_x, to_y) in TANK_LABELS:
        x, anchor, from_x = (300, "end", 312) if side == "left" else (980, "start", 968)
        labels.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="21" font-weight="700" fill="{title}">{name}</text>'
            f'<text x="{x}" y="{y + 25}" text-anchor="{anchor}" font-size="17" fill="{text}">{first}</text>'
            f'<text x="{x}" y="{y + 47}" text-anchor="{anchor}" font-size="17" fill="{text}">{second}</text>'
            f'<path d="M{from_x} {y + 8} L {to_x} {to_y}" stroke="{line}" stroke-width="1.5" fill="none"/>'
            f'<circle cx="{to_x}" cy="{to_y}" r="4" fill="{line}"/>'
        )
    plants = (
        '<g fill="none" stroke="#ffffff" stroke-width="8" stroke-linecap="round" opacity="0.22">'
        '<path d="M500 478 C 484 440, 520 410, 506 372"/><path d="M528 478 C 548 446, 512 428, 534 398"/>'
        '<path d="M700 478 C 684 446, 720 424, 704 392"/></g>'
    )
    fish = (
        _small_fish(520, 232, 170, 1.0)
        + _small_fish(690, 228, 84, 0.75, flip=True)
        + _small_fish(742, 404, 74, 0.9)
    )
    bubbles = (
        _bubble(412, 352, 6, 0.8)
        + _bubble(420, 322, 4.5, 0.7)
        + _bubble(410, 296, 3.5, 0.6)
        + _bubble(418, 272, 2.5, 0.5)
    )
    sponge = "".join(
        f'<path d="M402 {y} H 436" stroke="{BLUE}" stroke-width="2" opacity="0.5"/>'
        for y in range(432, 472, 9)
    )
    return f"""<svg id="art" xmlns="http://www.w3.org/2000/svg" width="1360" height="540" viewBox="-40 48 1360 540">
  <defs>
    <linearGradient id="deep" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#1a86e8"/><stop offset="0.5" stop-color="{BLUE}"/>
      <stop offset="1" stop-color="#004a94"/>
    </linearGradient>
    <clipPath id="inside"><rect x="380" y="170" width="520" height="330" rx="14"/></clipPath>
  </defs>
  <rect x="-39.5" y="48.5" width="1359" height="539" rx="14" fill="{ground}" stroke="{edge}"/>
  <rect x="452" y="126" width="330" height="16" rx="8" fill="#f59f00"/>
  <path d="M812 150 H 852 L 842 172 H 822 Z" fill="{part}"/>
  <path d="M832 122 V 144 M 824 137 L 832 146 L 840 137" stroke="{part}" stroke-width="3" fill="none"
        stroke-linecap="round" stroke-linejoin="round"/>
  <g clip-path="url(#inside)">
    <rect x="380" y="170" width="520" height="330" fill="url(#deep)"/>
    <path d="M380 204 C 420 192, 460 192, 500 204 S 580 216, 620 204 S 700 192, 740 204 S 820 216, 860 204 S 900 196, 920 204
             L 920 170 L 380 170 Z" fill="#ffffff" opacity="0.16"/>
    {plants}{fish}{bubbles}
    <rect x="396" y="422" width="46" height="56" rx="5" fill="#ffffff" opacity="0.82"/>{sponge}
    <rect x="868" y="244" width="10" height="148" rx="5" fill="#ffffff" opacity="0.9"/>
    <rect x="868" y="356" width="10" height="36" rx="5" fill="#ec7b7b"/>
    <rect x="380" y="478" width="520" height="22" fill="#00356b" opacity="0.4"/>
  </g>
  <rect x="380" y="170" width="520" height="330" rx="14" fill="none" stroke="{glass}" stroke-width="5"/>
  <rect x="338" y="250" width="42" height="86" rx="7" fill="{part}"/>
  <path d="M359 336 V 366 H 398" stroke="{part}" stroke-width="7" fill="none" stroke-linecap="round"/>
  <circle cx="873" cy="230" r="10" fill="{part}"/>
  <path d="M900 458 H 936 M 900 482 H 936" stroke="{part}" stroke-width="8" stroke-linecap="round"/>
  <circle cx="942" cy="458" r="7" fill="{part}"/><circle cx="942" cy="482" r="7" fill="{part}"/>
  {"".join(labels)}
</svg>"""


def tank(target: Path) -> None:
    """One diagram for both color schemes: the colors of the dark one on the ground of the terminal."""
    art = tank_svg(
        Palette(
            title="#f0f0f0",
            text="#b8b8b8",
            line="#8a8a8a",
            glass="#8cc0f2",
            part="#9ca3af",
            ground="#171717",
            edge="#404040",
        )
    )
    render(art, target / "aquarium-tank.png", width=1360)


# --- The terminal -------------------------------------------------------------------------------

# What the picture shows: the commands as they are typed; each runs the part after "aquarium".
SESSION = (
    "docker compose exec app aquarium --version",
    "docker compose exec app aquarium backup",
    "docker compose exec app aquarium dir job",
    "docker compose exec app aquarium dir schedule",
    "docker compose exec app aquarium dri job",
)
# The colors of the terminal: the dark ground and the state colors of the dark scheme of ui.json.
ANSI_COLORS = {
    31: "#ec7b7b",
    32: "#2fb344",
    33: "#f59f00",
    34: "#49a0e8",
    36: "#17a2b8",
    90: "#a3a3a3",
}
TERMINAL_CSS = """
#art { width: 920px; background: #171717; border: 1px solid #404040; border-radius: 10px; overflow: hidden; }
.bar { height: 40px; background: #202020; display: flex; align-items: stretch; justify-content: space-between;
       position: relative; box-shadow: inset 0 -1px 0 #333333; }
.tabs { display: flex; align-items: flex-end; padding-left: 8px; gap: 4px; }
.tab { height: 32px; min-width: 196px; padding: 0 10px 0 12px; background: #171717;
       border: 1px solid #333333; border-bottom: none; border-radius: 8px 8px 0 0;
       display: flex; align-items: center; gap: 8px; position: relative; z-index: 1; }
.tab-icon { width: 15px; height: 15px; flex: none; display: block; }
.tab-title { flex: 1; color: #e5e5e5; font-size: 12.5px; font-weight: 500; letter-spacing: 0.01em; }
.tab-close { width: 10px; height: 10px; color: #8c8c8c; flex: none; display: block; }
.tab-actions { height: 32px; display: flex; align-items: center; padding: 0 4px; gap: 2px; }
.tab-btn { width: 28px; height: 24px; display: flex; align-items: center; justify-content: center;
           color: #a3a3a3; border-radius: 4px; }
.tab-sep { width: 1px; height: 14px; background: #383838; margin: 0 2px; }
.controls { display: flex; align-items: stretch; }
.ctrl { width: 46px; height: 40px; display: flex; align-items: center; justify-content: center; color: #d4d4d4; }
.ctrl svg { width: 10px; height: 10px; display: block; }
pre { margin: 0; padding: 18px 22px 22px; color: #e5e5e5; font-size: 14.5px; line-height: 1.5;
      font-family: 'Geist Mono Variable', ui-monospace, monospace; white-space: pre; }
.prompt { color: #a3a3a3; }
.typed { color: #ffffff; font-weight: 600; }
.dim { opacity: 0.62; }
.bold { font-weight: 700; }
"""
# The codes of the Select Graphic Rendition the CLI writes: reset, bold, dim, and a color as 38;2;r;g;b.
RESET, BOLD, DIM, FOREGROUND, TRUE_COLOR = 0, 1, 2, 38, 2
_CSI = re.compile(r"\x1b\[([0-9;]*)([A-Za-z])")


def _run_cli(volumes: tuple[str, str], arguments: list[str], *, terminal: bool) -> str:
    """Runs a command of the CLI in the program image, as `compose.yaml` starts the container."""
    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:size=128m",  # noqa: S108 - a tmpfs in the container
        "--tmpfs",
        "/run/aquarium:size=256m,mode=1777",
        "--shm-size",
        "1g",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "-v",
        f"{volumes[0]}:/config",
        "-v",
        f"{volumes[1]}:/data",
    ]
    if terminal:
        command += [
            "-t",
            "-e",
            "TERM=xterm-256color",
            "-e",
            "COLORTERM=truecolor",
            "-e",
            "COLUMNS=100",
        ]
    done = subprocess.run([*command, images().app, *arguments], capture_output=True, check=False)  # noqa: S603 - docker with fixed arguments
    return (done.stdout + done.stderr).decode("utf-8", "replace").replace("\r\n", "\n")


def ansi_to_html(text: str) -> str:
    """The colors and marks of a terminal's output as HTML; everything else goes."""
    out: list[str] = []
    open_spans = 0
    position = 0
    for match in _CSI.finditer(text):
        out.append(html.escape(text[position : match.start()]))
        position = match.end()
        if match.group(2) != "m":
            continue
        codes = [int(code) for code in match.group(1).split(";") if code] or [0]
        styles: list[str] = []
        classes: list[str] = []
        index = 0
        while index < len(codes):
            code = codes[index]
            if code == RESET:
                out.append("</span>" * open_spans)
                open_spans = 0
            elif code == BOLD:
                classes.append("bold")
            elif code == DIM:
                classes.append("dim")
            elif code == FOREGROUND and codes[index + 1 : index + 2] == [TRUE_COLOR]:
                red, green, blue = codes[index + 2 : index + 5]
                styles.append(f"color: rgb({red}, {green}, {blue})")
                index += 4
            elif code in ANSI_COLORS:
                styles.append(f"color: {ANSI_COLORS[code]}")
            index += 1
        if styles or classes:
            attributes = (f' class="{" ".join(classes)}"' if classes else "") + (
                f' style="{"; ".join(styles)}"' if styles else ""
            )
            out.append(f"<span{attributes}>")
            open_spans += 1
    out.append(html.escape(text[position:]))
    out.append("</span>" * open_spans)
    return "".join(out)


def terminal(target: Path) -> None:
    """The CLI at a terminal: the banner, a backup, the jobs, the schedules, a typing error."""
    suffix = f"readme-pictures-{os.getpid()}"
    volumes = (f"{suffix}-config", f"{suffix}-data")
    try:
        for volume in volumes:
            subprocess.run(["docker", "volume", "create", volume], check=True, capture_output=True)  # noqa: S603, S607 - docker with fixed arguments
        _run_cli(volumes, ["status"], terminal=False)  # creates the databases
        parts: list[str] = []
        for line in SESSION:
            arguments = line.split(" aquarium ", 1)[1].split()
            output = _run_cli(volumes, arguments, terminal=True).rstrip("\n")
            parts.append(
                f'<span class="prompt">$</span> <span class="typed">{html.escape(line)}</span>\n'
                f"{ansi_to_html(output)}\n"
            )
    finally:
        subprocess.run(["docker", "volume", "rm", *volumes], check=False, capture_output=True)  # noqa: S603, S607 - docker with fixed arguments
    # The frame of the Windows 11 terminal: a dark tab on the left, minimize, maximize and close on the right.
    win_bar = (
        '<div class="bar">'
        '<div class="tabs">'
        '<div class="tab">'
        '<svg class="tab-icon" viewBox="0 0 16 16" fill="none">'
        '<rect x="1" y="2" width="14" height="12" rx="2" fill="#2b2b2b" stroke="#525252" stroke-width="1"/>'
        '<path d="M4.2 6.2L6.8 8.2L4.2 10.2" stroke="#6aa9e3" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>'
        '<line x1="8.2" y1="10.2" x2="11.6" y2="10.2" stroke="#e5e5e5" stroke-width="1.3" stroke-linecap="round"/>'
        "</svg>"
        '<span class="tab-title">aquarium</span>'
        '<svg class="tab-close" viewBox="0 0 10 10" fill="none">'
        '<path d="M2 2L8 8M8 2L2 8" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/>'
        "</svg>"
        "</div>"
        '<div class="tab-actions">'
        '<span class="tab-btn"><svg width="10" height="10" viewBox="0 0 10 10" fill="none">'
        '<path d="M5 1.5V8.5M1.5 5H8.5" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/>'
        "</svg></span>"
        '<span class="tab-sep"></span>'
        '<span class="tab-btn"><svg width="10" height="10" viewBox="0 0 10 10" fill="none">'
        '<path d="M2.5 3.8L5 6.3L7.5 3.8" stroke="currentColor" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg></span>"
        "</div>"
        "</div>"
        '<div class="controls">'
        '<span class="ctrl"><svg viewBox="0 0 10 10" fill="none">'
        '<line x1="0" y1="5" x2="10" y2="5" stroke="currentColor" stroke-width="1"/>'
        "</svg></span>"
        '<span class="ctrl"><svg viewBox="0 0 10 10" fill="none">'
        '<rect x="0.6" y="0.6" width="8.8" height="8.8" rx="1.2" stroke="currentColor" stroke-width="1"/>'
        "</svg></span>"
        '<span class="ctrl"><svg viewBox="0 0 10 10" fill="none">'
        '<path d="M1 1L9 9M9 1L1 9" stroke="currentColor" stroke-width="1.1"/>'
        "</svg></span>"
        "</div>"
        "</div>"
    )
    body = f'<div id="art">{win_bar}<pre>{chr(10).join(parts).rstrip()}</pre></div>'
    render(body, target / "aquarium-cli.png", width=1000, css=TERMINAL_CSS)


# --- The interface ------------------------------------------------------------------------------

PASSWORD = "a readme picture phrase"  # noqa: S105 - of a throwaway installation
# The folders of made-up working files: name, number of files.
FOLDERS = (
    ("invoices", 180),
    ("letters", 60),
    ("receipts", 240),
    ("archive-2024", 16000),
    ("archive-2025", 16000),
    ("archive-2026", 16000),
)
# The large folders: their jobs still run while the pictures are taken.
RUNNING = ("/data/files/archive-2024", "/data/files/archive-2025", "/data/files/archive-2026")
# The commands that fill the program, in this order; most of them become a job.
FILL = (
    ("backup",),
    ("run", "checksum", "/data/files/letters", "--yes"),
    ("run", "checksum", "/data/files/invoices", "--yes"),
    ("backup",),
    ("export", "job"),
    ("run", "checksum", "/data/files/receipts", "--yes"),
    ("backup",),
    ("run", "checksum", "/data/files/invoices", "--yes"),
    ("export", "audit"),
    ("backup",),
    ("unhold", "schedule", "backup"),
    (
        "new",
        "schedule",
        "invoices",
        "30 2 * * *",
        "--command",
        "run checksum /data/files/invoices",
        "--yes",
    ),
    (
        "new",
        "schedule",
        "receipts",
        "every 6h",
        "--command",
        "run checksum /data/files/receipts",
        "--yes",
    ),
)

FILES = """
import pathlib, random
random.seed(7)
for folder, count in @@FOLDERS@@:
    target = pathlib.Path("/data/files") / folder
    target.mkdir(parents=True, exist_ok=True)
    for n in range(count):
        name = f"2026-{1 + n % 11:02d}-{1 + n % 27:02d}_{folder[:-1]}_{1000 + n}.pdf"
        (target / name).write_bytes(random.randbytes(600 if count > 1000 else 20000 + n * 37))
"""

# The made-up measurement of a minute, the same for the seed and the top-up: a curve over the day in the pictures'
# local time (one hour ahead of UTC), a fixed noise per minute, running jobs raise requests and memory.
MINUTE = """
import math, random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from app.platform.database import Database

MEMORY = 2 * 1024**3
stamp = lambda moment: moment.strftime("%Y-%m-%d %H:%M:%S")
core = Database(Path("/config/core.sqlite"), Path("/config/locks"))


def minute_values(at, running):
    noise = random.Random(int(at.replace(tzinfo=UTC).timestamp()))
    hour = (at.hour + at.minute / 60 + 1) % 24
    day = max(0.0, math.sin((hour - 6.5) / 16 * math.pi)) if 6.5 <= hour <= 22.5 else 0.0
    requests = int(day * 70 + noise.random() * (8 + day * 30)) + running * 6
    used = int(MEMORY * (0.27 + 0.11 * day + 0.07 * running + noise.random() * 0.015))
    return used, round(noise.random() * 0.4, 2), requests
"""

# Spreads the jobs over the last day and writes a made-up measurement for every minute, through the program's
# database class (multiwriter), while no other process runs. The last line tells the top-up the first minute after
# the seeded ones and their total of requests.
SEED = (
    MINUTE  # noqa: S608 - code that runs in the container, no input
    + """
import json
now = datetime.now(UTC).replace(tzinfo=None, second=0, microsecond=0)
with core.connect() as connection:
    jobs = list(connection.execute("SELECT id, started, ended FROM job ORDER BY id"))
ago = [23.2, 21.5, 19.4, 19.1, 16.3, 13.9, 13.6, 13.2, 10.4, 7.8, 5.6, 5.3, 2.4]
windows = []
moved = []
for (job, started, ended), hours in zip(jobs, ago[-len(jobs):]):
    seconds = max(40.0, (datetime.fromisoformat(ended) - datetime.fromisoformat(started)).total_seconds() * 90)
    end = now - timedelta(hours=hours)
    start = end - timedelta(seconds=seconds)
    windows.append((start, end))
    moved.append((stamp(start - timedelta(seconds=2)), stamp(start), stamp(end), stamp(end), seconds, job))
rows = []
total = 0
for minute in range(24 * 60, 0, -1):
    at = now - timedelta(minutes=minute)
    running = sum(1 for start, end in windows if start <= at <= end + timedelta(minutes=1))
    used, pressure, requests = minute_values(at, running)
    total += requests
    rows.append((stamp(at), used, MEMORY, pressure, 0, running, 0, total, requests))
for attempt in core.transactions(measured=False):
    with attempt as connection:
        connection.executemany(
            "UPDATE job SET created = ?, started = ?, ended = ?, updated = ?, run_seconds = ? WHERE id = ?", moved
        )
        connection.executemany("INSERT OR REPLACE INTO activity VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
print(len(moved), "jobs moved,", len(rows), "minutes written")
print(json.dumps({"after": stamp(now), "total": total}))
"""
)

# Runs beside `serve` in the container until it is removed: every minute the sampler writes after the seeded ones
# (`Activity.save()`, the real values of a fresh installation) gets the memory and requests of the curve at once, or
# the chart would drop at its right edge. Running and waiting jobs stay real but do not raise the curve: the three
# large jobs that run while the pictures are taken would give the last minute 21% more memory, a spike at the right
# edge, depending on whether a minute ends before the picture.
TOPUP = (
    MINUTE  # noqa: S608 - code that runs in the container, no input
    + """
import time
after, total = @@AFTER@@, @@TOTAL@@
while True:
    with core.connect() as connection:
        found = list(connection.execute(
            "SELECT at, memory_used, memory_limit, memory_pressure, requests FROM activity"
            " WHERE at >= ? ORDER BY at", (after,)))
    changes = []
    counted = total
    for at, used, limit, pressure, requests in found:
        want_used, want_pressure, want_requests = minute_values(datetime.fromisoformat(at), 0)
        counted += want_requests
        if (used, limit, pressure, requests) != (want_used, MEMORY, want_pressure, want_requests):
            changes.append((want_used, MEMORY, want_pressure, want_requests, counted, at))
    if changes:
        for attempt in core.transactions(measured=False):
            with attempt as connection:
                connection.executemany(
                    "UPDATE activity SET memory_used = ?, memory_limit = ?, memory_pressure = ?, requests = ?,"
                    " requests_total = ? WHERE at = ?", changes)
    time.sleep(0.5)
"""
)

SCREENS = """
import json
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8080"
SHOTS = json.loads(@@SHOTS@@)


def tile_as_chart(context):
    # The tile "Memory" would show the container's real memory, which with the three large jobs lies far above the
    # right end of the made-up curve: it gets the last minute of the chart. The regulator says `steady`: the three
    # large jobs take almost three of the four cores, and when the web part wants another worker while the page
    # loads, it would say `cpu_full`, depending on the moment.
    def handle(route):
        response = route.fetch()
        report = response.json()
        samples = context.request.get(BASE + "/api/v1/activity").json()["samples"]
        if report.get("server") and samples:
            last = samples[-1]
            for name in ("memory_used", "memory_limit", "memory_pressure"):
                report["server"][name] = last[name]
        if report.get("server") and report["server"].get("regulator"):
            report["server"]["regulator"] = "steady"
        route.fulfill(response=response, json=report)
    return handle


def signed_in(browser, scheme, viewport, scale, mobile=False):
    context = browser.new_context(
        base_url=BASE, color_scheme=scheme, viewport=viewport, device_scale_factor=scale, locale="en-US",
        timezone_id="Europe/Berlin", is_mobile=mobile, has_touch=mobile, reduced_motion="reduce",
    )
    context.route("**/api/v1/status", tile_as_chart(context))
    page = context.new_page()
    page.goto("/login")
    page.get_by_label("User name").fill("demo")
    page.get_by_label("Password", exact=True).fill("@@PASSWORD@@")
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_url("**/app/**")
    return context, page


with sync_playwright() as p:
    browser = p.chromium.launch()
    for shot in SHOTS:
        viewport = {"width": shot["width"], "height": shot["height"]}
        context, page = signed_in(browser, shot["scheme"], viewport, shot["scale"], shot.get("mobile", False))
        page.goto(shot["path"])
        page.wait_for_timeout(shot.get("wait", 2500))
        if shot.get("view"):
            page.get_by_text(shot["view"], exact=True).first.scroll_into_view_if_needed()
            page.mouse.wheel(0, shot.get("down", 0))
            page.wait_for_timeout(1200)
        for key in shot.get("keys", []):
            if len(key) > 1 and key[0] == "=":
                page.keyboard.type(key[1:], delay=40)
            else:
                page.keyboard.press(key)
            page.wait_for_timeout(500)
        if shot.get("scroll"):
            page.mouse.wheel(0, shot["scroll"])
            page.wait_for_timeout(800)
        page.screenshot(path="/work/" + shot["name"] + ".png", full_page=shot.get("full", False))
        print("shot", shot["name"])
        context.close()
    browser.close()
"""


def _docker(
    *arguments: str, check: bool = True, stdin: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - docker with fixed arguments
        ["docker", *arguments],  # noqa: S607 - docker from PATH
        check=check,
        capture_output=True,
        text=True,
        input=stdin,
    )


def _container_options(volumes: tuple[str, str]) -> list[str]:
    """As `compose.yaml` starts the container, without a network to the outside.

    `volumes[1]` is a folder of the host on another file system than the volume of `/config`, as the
    program recommends (the backups outlive the disk of `/config`); else every page warns about it.
    """
    return [
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:size=128m",  # noqa: S108 - a tmpfs in the container
        "--tmpfs",
        "/run/aquarium:size=256m,mode=1777",
        "--shm-size",
        "1g",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "-e",
        "TZ=Europe/Berlin",
        "-v",
        f"{volumes[0]}:/config",
        "-v",
        f"{volumes[1]}:/data",
    ]


def _python_in_image(volumes: tuple[str, str], code: str) -> str:
    done = _docker(
        "run",
        "--rm",
        "-i",
        *_container_options(volumes),
        "--entrypoint",
        "python3",
        images().app,
        "-",
        stdin=code,
    )
    return done.stdout.strip()


def fill(volumes: tuple[str, str]) -> dict[str, object]:
    """Fills an empty installation through the program's commands; `serve` does not run meanwhile."""
    options = _container_options(volumes)
    _docker("run", "--rm", *options, images().app, "status")
    for name, role in (("demo", "admin"), ("anna", "operate"), ("ben", "read")):
        _docker(
            "run",
            "--rm",
            "-i",
            *options,
            images().app,
            "new",
            "user",
            name,
            "--role",
            role,
            stdin=PASSWORD + "\n",
        )
    _python_in_image(volumes, FILES.replace("@@FOLDERS@@", repr(FOLDERS)))
    for command in FILL:
        done = _docker("run", "--rm", *options, images().app, *command, check=False)
        if done.returncode != 0:
            sys.exit(f"{' '.join(command)}: {done.stdout}{done.stderr}")
    listed = json.loads(
        _docker("run", "--rm", *options, images().app, "dir", "backup", "--json").stdout
    )
    for backup in listed["backups"][:3]:  # the newest three are verified, the oldest not yet
        _docker("run", "--rm", *options, images().app, "verify", backup["name"])
    *report, last = _python_in_image(volumes, SEED).splitlines()
    _say("\n".join(report))
    seeded: dict[str, object] = json.loads(last)
    return seeded


def interface(target: Path, shots: list[dict[str, object]]) -> None:
    """Starts the filled program and takes the pictures of the pages of the list `shots`."""
    suffix = f"readme-pictures-{os.getpid()}"
    data = _data_folder(suffix)
    volumes = (f"{suffix}-config", str(data))
    try:
        _docker("volume", "create", volumes[0])
        seeded = fill(volumes)
        _docker(
            "run",
            "-d",
            "--name",
            suffix,
            "--memory",
            "2g",
            "--cpus",
            "4",
            *_container_options(volumes),
            images().app,
        )
        for _ in range(90):
            if _docker("exec", suffix, "aquarium", "health", check=False).returncode == 0:
                break
            time.sleep(1)
        else:
            sys.exit(_docker("logs", "--tail", "40", suffix, check=False).stderr)
        topup = TOPUP.replace("@@AFTER@@", repr(seeded["after"])).replace(
            "@@TOTAL@@", repr(seeded["total"])
        )
        _docker("exec", "-d", suffix, "python3", "-c", topup)
        time.sleep(70)  # one measured minute, so that the figures of the page are there
        for folder in RUNNING:
            _docker("exec", "-d", suffix, "aquarium", "run", "checksum", folder, "--yes")
            time.sleep(2)
        time.sleep(5)
        jobs = json.loads(
            _docker("exec", suffix, "aquarium", "dir", "job", "--limit", "1", "--json").stdout
        )
        running = str(jobs["jobs"][0]["id"])
        shots = [
            {**shot, "path": str(shot["path"]).replace("@@RUNNING@@", running)} for shot in shots
        ]
        with tempfile.TemporaryDirectory(prefix="readme-pictures-") as folder:
            work = Path(folder)
            script = SCREENS.replace("@@SHOTS@@", repr(json.dumps(shots))).replace(
                "@@PASSWORD@@", PASSWORD
            )
            (work / "screens.py").write_text(script, encoding="utf-8")
            done = subprocess.run(  # noqa: S603 - docker with fixed arguments
                [  # noqa: S607 - docker from PATH
                    "docker",
                    "run",
                    "--rm",
                    "--network",
                    f"container:{suffix}",
                    "--user",
                    f"{os.getuid()}:{os.getgid()}",
                    "-e",
                    "HOME=/tmp",
                    "-v",
                    f"{work}:/work",
                    images().dev,
                    "python3",
                    "/work/screens.py",
                ],
                check=False,
            )
            if done.returncode != 0:
                sys.exit("the screenshots are not complete; no picture was written")
            _copy_pictures(work, target)
    finally:
        _docker("rm", "-f", suffix, check=False)
        _docker("volume", "rm", volumes[0], check=False)
        # The files belong to the container's user: it removes them itself.
        _docker(
            "run",
            "--rm",
            "--network",
            "none",
            "-v",
            f"{data}:/gone",
            "--entrypoint",
            "python3",
            images().app,
            "-c",
            "import shutil, pathlib\nfor p in pathlib.Path('/gone').iterdir():\n"
            " shutil.rmtree(p) if p.is_dir() else p.unlink()",
            check=False,
        )
        try:
            data.rmdir()
        except OSError as error:
            _say(f"the data folder is left, remove it by hand: {data} ({error.strerror or error})")


def _data_folder(suffix: str) -> Path:
    """A folder for the data of the program, in memory where the host has /dev/shm."""
    memory = Path("/dev/shm")  # noqa: S108 - a folder of its own in it, removed after
    if memory.is_dir():
        data = memory / f"{suffix}-data"
        data.mkdir()
    else:
        data = Path(tempfile.mkdtemp(prefix=f"{suffix}-data-"))
    data.chmod(0o777)  # the container's user writes into it
    return data


def _copy_pictures(work: Path, target: Path) -> None:
    """Copies the pictures of a complete run, so that no failed run leaves half of them new."""
    target.mkdir(parents=True, exist_ok=True)
    for picture in sorted(work.glob("*.png")):
        shutil.copyfile(picture, target / picture.name)
        _say(f"written: {target / picture.name}")


def _shot(name: str, path: str, scheme: str, **more: object) -> dict[str, object]:
    return {
        "name": name,
        "path": path,
        "scheme": scheme,
        "width": 1280,
        "height": 800,
        "scale": 1.5,
        **more,
    }


# The pictures of the README: file, page, scheme; the first four are taken while the large jobs run. The README shows
# these: the main picture light and dark, and a grid of four. The pages of a job, the schedules, the backups and the
# settings are in `drafts`.
FINAL: list[dict[str, object]] = [
    _shot("aquarium-status-light", "/app/", "light", scale=2, height=734),
    _shot("aquarium-status-dark", "/app/", "dark", scale=2, height=734),
    _shot("aquarium-jobs", "/app/jobs", "dark"),
    _shot("aquarium-charts", "/app/", "light", view="The last 24 hours", down=310),
    _shot("aquarium-palette", "/app/", "dark", keys=["Control+k", "=back"]),
    {
        **_shot("aquarium-phone", "/app/", "light", scale=3),
        "width": 390,
        "height": 570,
        "mobile": True,
    },
]


# Every page as a draft, whole and light: to choose the parts to show.
DRAFTS: list[dict[str, object]] = [
    {
        "name": f"draft-{name}",
        "path": path,
        "scheme": "light",
        "width": 1280,
        "height": 800,
        "scale": 1,
        "full": True,
    }
    for name, path in (
        ("status", "/app/"),
        ("jobs", "/app/jobs"),
        ("job", "/app/jobs/3"),
        ("schedules", "/app/schedules"),
        ("backups", "/app/backups"),
        ("settings", "/app/admin/settings"),
        ("events", "/app/admin/events"),
        ("audit", "/app/admin/audit"),
        ("metrics", "/app/admin/metrics"),
        ("about", "/app/about"),
        ("users", "/app/admin/users"),
        ("admin", "/app/admin"),
    )
]


# --- The workbench ------------------------------------------------------------------------------

# The workbench (/app/styleguide) exists only in the development build. `serve` starts with the helpers of the
# browser tests on a free port; the first account comes from the setup page, as for a user.
WORKBENCH = """
import json, pathlib, sys, tempfile

sys.path[:0] = ["/app/src", "/app/scripts", "/app/tests", "/app/tests/support"]
import browsing
from playwright.sync_api import sync_playwright

SHOTS = json.loads(@@SHOTS@@)
root = pathlib.Path(tempfile.mkdtemp())
for name in ("config", "secrets", "data"):
    (root / name).mkdir()
with browsing.serving(root / "config", root / "data") as running, sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    state = None
    for shot in SHOTS:
        context = browser.new_context(
            base_url=running.base, storage_state=state, color_scheme=shot["scheme"],
            viewport={"width": shot["width"], "height": shot["height"]}, device_scale_factor=shot["scale"],
            locale="en-US", timezone_id="Europe/Berlin", reduced_motion="reduce",
        )
        page = context.new_page()
        if state is None:
            page.goto("/setup")
            page.get_by_label("One-time code").fill((running.config / "web" / "setup_code").read_text("ascii"))
            page.get_by_role("button", name="Check the code").click()
            page.get_by_label("User name").fill("demo")
            page.get_by_label("New password", exact=True).fill("@@PASSWORD@@")
            page.get_by_label("Repeat the new password").fill("@@PASSWORD@@")
            page.get_by_role("button", name="Create the user").click()
            page.wait_for_url("**/app/")
            state = context.storage_state()
        page.goto("/app/styleguide")
        page.wait_for_timeout(4000)
        if shot.get("section"):
            page.evaluate(
                "([id, above]) => window.scrollBy(0, document.getElementById(id).getBoundingClientRect().top - above)",
                [shot["section"], shot["above"]],
            )
            page.wait_for_timeout(1500)
        page.screenshot(path="/work/" + shot["name"] + ".png")
        print("shot", shot["name"])
        context.close()
    browser.close()
"""
# The pictures of the workbench: the head with the design tokens, and a section of components in the dark scheme.
WORKBENCH_SHOTS: list[dict[str, object]] = [
    {"name": "aquarium-workbench", "scheme": "light", "width": 1280, "height": 906, "scale": 1.5},
    {
        "name": "aquarium-components",
        "scheme": "dark",
        "width": 1280,
        "height": 906,
        "scale": 1.5,
        "section": "status",
        "above": 64,
    },
]


def workbench(target: Path, shots: list[dict[str, object]]) -> None:
    """Takes the pictures of the workbench of the development build; the repository is mounted read-only."""
    manifest = ROOT / "src/app/entrypoints/web/static/build/vue/.vite/manifest.json"
    build = "run `scripts/dev scripts/vue.py build` once"
    if not manifest.exists() or "WorkbenchView" not in manifest.read_text(encoding="utf-8"):
        sys.exit(f"the development build with the workbench is missing: {build}")
    sources = [*(ROOT / "frontend/src").rglob("*"), *(ROOT / "config/frontend").rglob("*")]
    if (
        max(source.stat().st_mtime for source in sources if source.is_file())
        > manifest.stat().st_mtime
    ):
        sys.exit(f"the development build is older than the sources of the interface: {build}")
    with tempfile.TemporaryDirectory(prefix="readme-pictures-") as folder:
        work = Path(folder)
        script = WORKBENCH.replace("@@SHOTS@@", repr(json.dumps(shots))).replace(
            "@@PASSWORD@@", PASSWORD
        )
        (work / "workbench.py").write_text(script, encoding="utf-8")
        done = subprocess.run(  # noqa: S603 - docker with fixed arguments
            [  # noqa: S607 - docker from PATH
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--user",
                f"{os.getuid()}:{os.getgid()}",
                "-e",
                "HOME=/tmp",
                "-e",
                "AQUARIUM_DEV_CONTAINER=1",
                "-e",
                "PYTHONDONTWRITEBYTECODE=1",
                "-e",
                "PYTHONPATH=/app/src:/app/variants/reef/src:/app/scripts:/app/tests:/app/tests/support",
                "-e",
                "TZ=Europe/Berlin",
                "--shm-size",
                "1g",
                "-v",
                f"{ROOT}:/app:ro",
                "-v",
                f"{work}:/work",
                "-w",
                "/app",
                images().dev,
                "python3",
                "/work/workbench.py",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if done.returncode != 0:
            sys.exit(
                "the pictures of the workbench are not complete; no picture was written:\n"
                f"{done.stdout[-2000:]}{done.stderr[-2000:]}"
            )
        _copy_pictures(work, target)


# Written to `.github/readme/` unless `--to` names another folder; the last three are not shipped.
SHIPPED = ("banner", "tank", "terminal", "interface", "all")
NOT_SHIPPED = ("social", "drafts", "workbench")


def main(argv: list[str] | None = None) -> int:
    """Write the pictures the command line names."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("picture", choices=[*SHIPPED, *NOT_SHIPPED])
    parser.add_argument("--to", type=Path, help="the folder instead of .github/readme")
    args = parser.parse_args(argv)
    if args.picture in NOT_SHIPPED and args.to is None:
        parser.error(f"{args.picture} is not shipped: name its folder with --to")
    target = args.to or ROOT / PICTURES
    if args.picture in ("banner", "all"):
        banner(target)
    if args.picture in ("tank", "all"):
        tank(target)
    if args.picture in ("terminal", "all"):
        terminal(target)
    if args.picture in ("interface", "all"):
        interface(target, FINAL)
    if args.picture == "social":
        social(target)
    if args.picture == "drafts":
        interface(target, DRAFTS)
    if args.picture == "workbench":
        workbench(target, WORKBENCH_SHOTS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
