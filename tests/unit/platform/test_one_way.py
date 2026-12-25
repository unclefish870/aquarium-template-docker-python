"""The one way out (UI-20): no other HTTP than `outgoing.py`, never `verify=False`.

That `httpx2` is imported only there, and by the steward toward the program's own web workers
over their Unix sockets, checks tests/structure/test_data_worlds.py.
"""

import ast
from pathlib import Path

from blocks import ROOT

ONE_WAY = "src/app/platform/outgoing.py"
BRIDGES = (
    ONE_WAY,
    "src/app/platform/outgoing_requests.py",
    "src/app/platform/outgoing_httpx.py",
)
# Ways to the network, of the standard library and the usual packages; the program calls services
# only through the one way (and its library bridges, STK-06).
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
    "asyncssh",
    "sshfs",
    "webdav4",
)
# The other ways the program has, each to a place an administrator set: the probe of `health` asks
# the program's own web server on the loopback; the command line speaks to its own steward over a
# Unix socket, the watcher to each Granian of its own program over its socket, every process to the
# writer of its documents over its Unix socket, where the writer listens; the one way resolves
# names itself; its library bridges adapt `requests` and classic `httpx` through `Outgoing.relay`;
# notifications go through Apprise to the services of `notifications`; a remote area of the file
# gateway reaches its connection's SFTP server through asyncssh and sshfs, its WebDAV server through
# webdav4 on the httpx bridge (docs/security.md names each way).
OWN_SERVER = {
    "src/app/modules/system/adapters/machine.py": {"http.client"},
    "src/app/entrypoints/cli/calls.py": {"http.client", "socket"},
    "src/app/entrypoints/watcher.py": {"http.client", "socket"},
    "variants/reef/src/app/platform/document_writer.py": {"socket"},
    ONE_WAY: {"socket"},
    "src/app/platform/outgoing_requests.py": {"requests"},
    "src/app/platform/outgoing_httpx.py": {"httpx"},
    "src/app/platform/notify.py": {"apprise"},
    "src/app/platform/gateways/file_gateway/sftp.py": {"asyncssh", "sshfs"},
    "src/app/platform/gateways/file_gateway/webdav.py": {"webdav4"},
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


def test_the_program_has_no_other_way_to_the_network() -> None:
    found = [
        f"{path.relative_to(ROOT)}: {name}"
        for path in _program()
        for name in _imports(path)
        if any(name == way or name.startswith(f"{way}.") for way in OTHER_WAYS)
        and not any(
            name == allowed or name.startswith(f"{allowed}.")
            for allowed in OWN_SERVER.get(str(path.relative_to(ROOT)), ())
        )
    ]
    assert found == []


def test_no_call_switches_off_the_certificate_check() -> None:
    off = [
        f"{bridge}:{node.value.lineno}"
        for bridge in BRIDGES
        for node in ast.walk(ast.parse((ROOT / bridge).read_text(encoding="utf-8")))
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
