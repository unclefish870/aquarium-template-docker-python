"""The one way out (UI-20): `httpx2` only in `outgoing.py`, no other HTTP, never `verify=False`.

The broker uses `httpx2` too, but only towards the program's own web workers over their Unix
sockets (entrypoints/web/broker.py): never a way out.
"""

import ast
from pathlib import Path

from blocks import ROOT

ONE_WAY = "src/app/platform/outgoing.py"
BROKER = "src/app/entrypoints/web/broker.py"
# Ways to the network, of the standard library and the usual packages; the program calls services
# only through the one way.
OTHER_WAYS = (
    "urllib.request",
    "http.client",
    "ftplib",
    "smtplib",
    "xmlrpc.client",
    "socket",
    "requests",
    "urllib3",
    "httpx",
    "aiohttp",
    "apprise",
)
# The other ways the program has, each to a place an administrator set: the probe of `health` asks
# the program's own web server on the loopback; the command line speaks to its own broker over a
# Unix socket, the watcher to each Granian of its own program over its socket, every process to the
# planner of its documents over its Unix socket, where the planner listens; the one way resolves
# names itself; notifications go through Apprise to the services
# of `notifications` (docs/security.md names each way).
OWN_SERVER = {
    "src/app/modules/system/adapters/machine.py": {"http.client"},
    "src/app/entrypoints/cli/calls.py": {"http.client", "socket"},
    "src/app/entrypoints/watcher.py": {"http.client", "socket"},
    "src/app/platform/planner.py": {"socket"},
    ONE_WAY: {"socket"},
    "src/app/platform/notify.py": {"apprise"},
}


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
    return names


def _program() -> list[Path]:
    return sorted((ROOT / "src").rglob("*.py"))


def test_only_the_one_way_imports_httpx2() -> None:
    found = [
        str(path.relative_to(ROOT))
        for path in _program()
        if any(name.split(".")[0] == "httpx2" for name in _imports(path))
    ]
    assert found == sorted([BROKER, ONE_WAY])


def test_the_program_has_no_other_way_to_the_network() -> None:
    found = [
        f"{path.relative_to(ROOT)}: {name}"
        for path in _program()
        for name in _imports(path)
        if any(name == way or name.startswith(f"{way}.") for way in OTHER_WAYS)
        and name not in OWN_SERVER.get(str(path.relative_to(ROOT)), ())
    ]
    assert found == []


def test_no_call_switches_off_the_certificate_check() -> None:
    one_way = ast.parse((ROOT / ONE_WAY).read_text(encoding="utf-8"))
    off = [
        node.value.lineno
        for node in ast.walk(one_way)
        if isinstance(node, ast.keyword)
        and node.arg == "verify"
        and isinstance(node.value, ast.Constant)
        and node.value.value is False
    ]
    assert off == []
    unchecked = ("_create_unverified_context", "CERT_NONE", "check_hostname = False")
    found = [
        str(path.relative_to(ROOT))
        for path in _program()
        if any(word in path.read_text(encoding="utf-8") for word in unchecked)
    ]
    assert found == []
