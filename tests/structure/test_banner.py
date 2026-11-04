"""The ASCII banner `src/app/banner.txt` keeps its fixed form (CLI-05, CLI-09, SET-10)."""

import hashlib
import tomllib

from blocks import ROOT

BANNER = ROOT / "src" / "app" / "banner.txt"
# The last line of every program's banner, unchanged by the agent (SET-10).
LAST = "><(((o> built with Aquarium"
# SHA-256 of the template's picture, every line above the last with its LF; a program of its own
# draws its name instead.
TEMPLATE_PICTURE = "ca31c7545bfef977c30b48801e04877162a453debe0a908428e36f38949172f3"


def test_the_banner_is_printable_ascii_of_at_most_60_by_10_with_the_fixed_last_line() -> None:
    data = BANNER.read_bytes()
    assert data.endswith(b"\n")
    assert b"\r" not in data
    assert b"\t" not in data
    assert all(0x20 <= byte <= 0x7E for byte in data.replace(b"\n", b""))
    lines = data.decode("ascii").removesuffix("\n").split("\n")
    assert len(lines) <= 10
    assert max(len(line) for line in lines) <= 60
    assert [line for line in lines if line != line.rstrip()] == []
    assert lines[-1] == LAST
    assert LAST not in "\n".join(lines[:-1])  # above it a picture or the name, no more words
    assert lines[0].strip()  # it starts with the picture, not a blank line


def test_a_program_of_its_own_shows_its_name_not_the_templates_picture() -> None:
    """SET-10: the agent draws the program's name; only the template itself keeps the aquarium."""
    name = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["name"]
    picture = BANNER.read_bytes().removesuffix(b"\n").rsplit(b"\n", 1)[0] + b"\n"
    own = hashlib.sha256(picture).hexdigest() != TEMPLATE_PICTURE
    assert own or name == "aquarium", (
        f"{name}: src/app/banner.txt still shows the template's picture"
    )
