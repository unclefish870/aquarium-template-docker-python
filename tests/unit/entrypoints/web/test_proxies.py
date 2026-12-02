"""The trusted reverse proxies and what the web takes from their headers (SEC-07)."""

import logging
from collections.abc import Iterable
from typing import Any

import pytest

from app.entrypoints.web import proxies as proxies_module
from app.entrypoints.web.proxies import (
    VIA_PROXY,
    Proxies,
    trusted_proxies,
    wsgi_behind_proxies,
)
from app.entrypoints.web.wsgi import without_process_environment
from app.kernel.errors import SettingsError

PROXY = "172.18.0.5"
CLIENT = "192.168.1.20"


def test_trusted_proxies_are_addresses_and_networks() -> None:
    entries = (" 172.18.0.0/16", "192.168.1.2", "fd00::/8", "::1", "10.0.0.7/32")
    assert trusted_proxies(entries) == (
        "172.18.0.0/16",
        "192.168.1.2",
        "fd00::/8",
        "::1",
        "10.0.0.7",
    )
    assert trusted_proxies(()) == ()


@pytest.mark.parametrize("entry", ["*", "proxy.local", "999.1.1.1", "10.0.0.0/40", ""])
def test_a_host_name_a_star_or_nonsense_is_no_trusted_proxy(entry: str) -> None:
    with pytest.raises(SettingsError) as raised:
        trusted_proxies((entry,))
    assert raised.value.message_key == "setting_invalid"


def test_only_a_listed_address_or_one_of_a_listed_network_is_trusted() -> None:
    proxies = Proxies(trusted_proxies(("172.18.0.0/16", "192.168.1.2")))
    assert proxies.trusts(PROXY)
    assert proxies.trusts("192.168.1.2")
    assert not proxies.trusts("192.168.1.3")
    assert not proxies.trusts("proxy")
    assert not proxies.trusts(None)
    assert not Proxies(()).trusts("127.0.0.1")


def _seen(proxies: Proxies, **environ: str) -> dict[str, Any]:
    """The environ Django would get behind the proxies."""
    seen: dict[str, Any] = {}

    def inner(given: dict[str, Any], _start: object) -> Iterable[bytes]:
        seen.update(given)
        return [b""]

    behind = wsgi_behind_proxies(inner, proxies)
    behind({"wsgi.url_scheme": "http", **environ}, lambda *_: None)  # type: ignore[arg-type]
    return seen


def test_a_trusted_proxy_names_the_client_and_https() -> None:
    proxies = Proxies(trusted_proxies(("172.18.0.0/16",)))
    seen = _seen(
        proxies,
        REMOTE_ADDR=PROXY,
        HTTP_X_FORWARDED_FOR=CLIENT,
        HTTP_X_FORWARDED_PROTO="https",
    )
    assert seen["REMOTE_ADDR"] == CLIENT
    assert seen["wsgi.url_scheme"] == "https"
    assert seen[VIA_PROXY] is True


def test_a_client_cannot_put_an_address_of_its_own_in_front() -> None:
    # The proxy appends the address it saw; whatever the client sent comes before it.
    proxies = Proxies(trusted_proxies(("172.18.0.0/16",)))
    seen = _seen(proxies, REMOTE_ADDR=PROXY, HTTP_X_FORWARDED_FOR=f"10.9.9.9, {CLIENT}")
    assert seen["REMOTE_ADDR"] == CLIENT


def test_another_machine_cannot_name_a_client_or_https(caplog: pytest.LogCaptureFixture) -> None:
    proxies = Proxies(trusted_proxies(("172.18.0.0/16",)))
    caplog.set_level(logging.WARNING)
    for _ in range(2):
        seen = _seen(
            proxies,
            REMOTE_ADDR=CLIENT,
            HTTP_X_FORWARDED_FOR="10.9.9.9",
            HTTP_X_FORWARDED_PROTO="https",
        )
        assert seen["REMOTE_ADDR"] == CLIENT
        assert seen["wsgi.url_scheme"] == "http"
        assert seen[VIA_PROXY] is False
    notices = [r for r in caplog.records if r.getMessage() == "proxy_not_trusted"]
    assert [r.__dict__["client"] for r in notices] == [CLIENT]  # once per address


def test_the_notices_stop_at_a_bound(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proxies_module, "NOTICED_MOST", 2)
    proxies = Proxies(trusted_proxies(("172.18.0.0/16",)))
    caplog.set_level(logging.WARNING)
    for last in (1, 2, 3, 1):
        assert proxies.notice(f"192.168.1.{last}", forwarded=True) is False
    notices = [r.__dict__["client"] for r in caplog.records]
    assert notices == ["192.168.1.1", "192.168.1.2"]  # the third is no longer kept


def test_without_trusted_proxies_nothing_changes(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    seen = _seen(Proxies(()), REMOTE_ADDR=PROXY, HTTP_X_FORWARDED_PROTO="https")
    assert seen["REMOTE_ADDR"] == PROXY
    assert seen["wsgi.url_scheme"] == "http"
    assert seen[VIA_PROXY] is False
    assert not caplog.records  # no X-Forwarded-For: nothing to notice


def test_https_counts_only_with_the_client_s_address() -> None:
    # Granian takes X-Forwarded-Proto only together with X-Forwarded-For (docs/installation.md).
    proxies = Proxies(trusted_proxies(("172.18.0.0/16",)))
    seen = _seen(proxies, REMOTE_ADDR=PROXY, HTTP_X_FORWARDED_PROTO="https")
    assert seen["wsgi.url_scheme"] == "http"
    assert seen[VIA_PROXY] is True


def test_the_process_environment_leaves_every_request() -> None:
    process = {"BACKUP_PASSWORD": "secret", "PATH": "/usr/bin", "SERVER_NAME": "app"}
    environ: dict[str, Any] = {
        **process,
        "REQUEST_METHOD": "GET",
        "SERVER_NAME": "app",
        "HTTP_HOST": "nas.local",
    }
    without_process_environment(environ, process)
    assert environ == {"REQUEST_METHOD": "GET", "SERVER_NAME": "app", "HTTP_HOST": "nas.local"}


def test_a_header_with_its_own_value_stays_though_the_process_has_that_name() -> None:
    environ: dict[str, Any] = {"HTTP_PROXY": "sent by the client"}
    without_process_environment(environ, {"HTTP_PROXY": "http://proxy:3128"})
    assert environ == {"HTTP_PROXY": "sent by the client"}
