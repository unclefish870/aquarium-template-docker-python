"""A program that asks its users for access data, for the tests of the block `user-secrets`.

The template asks for nothing (`vault.needs` is empty); the program here asks for two things,
`webmail` with a login name and `photo_service` without one, as a built program would.
"""

import json
import re
from collections.abc import Mapping
from pathlib import Path

from app.kernel.paths import AppPaths
from conftest import ROOT, program_with

NAMES = {"webmail": "Webmail", "photo_service": "Photo service"}
PURPOSE = "Signs in for you."
# The section of app_config.yaml: empty in the template, the project's own needs in a program.
_VAULT = re.compile(r"^vault:\n(?:  .*\n)+", re.MULTILINE)


def asking_program(folder: Path, names: Mapping[str, str]) -> AppPaths:
    """A copy of the program that asks for the two secrets, with the texts of `names`."""
    config = (ROOT / "config" / "backend" / "app_config.yaml").read_text(encoding="utf-8")
    section = _VAULT.search(config)
    assert section is not None
    needs = "vault:\n  needs:\n    webmail: {login: true}\n    photo_service: {}\n"
    paths = program_with(folder, section.group(0), needs)
    for texts in sorted((paths.program / "config" / "frontend" / "i18n").glob("*.json")):
        data = json.loads(texts.read_text(encoding="utf-8"))
        data["user_secrets"]["name"] = dict(names)
        data["user_secrets"]["purpose"] = dict.fromkeys(names, PURPOSE)
        texts.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return paths
