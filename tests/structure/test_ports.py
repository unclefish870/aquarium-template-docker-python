"""The ports of the servers tests start (tests/support/ports.py, QUA-09).

A port from a bind to port 0 lies in the kernel's ephemeral range, where an outgoing connection can
take it before the server binds it; then `serve` never gets its port and the test fails at random.
"""

import re

import ports
from conftest import ROOT


def test_a_free_port_lies_below_the_ephemeral_range_and_is_never_handed_out_twice() -> None:
    given = [ports.free_port() for _ in range(50)]
    assert len(set(given)) == len(given)
    assert all(port < ports._ephemeral_start() for port in given)


def test_a_browser_opens_every_port_a_test_gets() -> None:
    """Browsers refuse some ports (`ERR_UNSAFE_PORT`); 10080 is the highest of them."""
    assert ports._LOWEST > 10080


def test_no_test_picks_a_port_for_a_server_of_its_own() -> None:
    own = re.compile(r"^def _?free_port\(", re.MULTILINE)
    found = [
        str(path.relative_to(ROOT))
        for path in sorted((ROOT / "tests").rglob("*.py"))
        if path.name != "ports.py" and own.search(path.read_text(encoding="utf-8"))
    ]
    assert found == []
