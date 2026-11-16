"""The reverse proxies the program trusts, and what it takes from their headers (SEC-07).

Only a request whose own address is one of `web.trusted_proxies` may name the client's address
(`X-Forwarded-For`) and the scheme the client used (`X-Forwarded-Proto`); Granian's wrappers take
both into the request's `REMOTE_ADDR` and `wsgi.url_scheme` (MCP: `client` and `scheme`), so the
throttles, the audit, `request.is_secure()` and every address the program builds see the client,
not the proxy. Django's `SECURE_PROXY_SSL_HEADER` stays unset: it would believe the header from
any machine. Nothing else of a proxy is read, neither `X-Forwarded-Host` nor `Forwarded`.

A request with `X-Forwarded-For` from an address that is not trusted keeps its own address; the
program logs `proxy_not_trusted` once per process and address, the most common mistake when
setting up a proxy.
"""

import ipaddress
import logging
import threading
from collections.abc import Iterable
from wsgiref.types import StartResponse, WSGIApplication, WSGIEnvironment

from granian.utils.proxies import wrap_wsgi_with_proxy_headers

from app.kernel.errors import SettingsError
from app.kernel.events import Event

logger = logging.getLogger(__name__)

# The key of the environ (and of an ASGI scope) that tells a request came through a trusted proxy.
VIA_PROXY = "aquarium.via_proxy"
_SETTING = "web.trusted_proxies"

type Network = ipaddress.IPv4Network | ipaddress.IPv6Network


def trusted_proxies(entries: Iterable[str]) -> tuple[str, ...]:
    """Returns the entries of `web.trusted_proxies`, each an IP address or a network.

    Args:
        entries: The setting's list, for example `("172.18.0.0/16", "192.168.1.2")`.

    Returns:
        The entries in the form Python writes them; a host name or `*` is never one.

    Raises:
        SettingsError: An entry is no address and no network (`setting_invalid`).
    """
    found: list[str] = []
    for entry in entries:
        try:
            network = ipaddress.ip_network(entry.strip(), strict=False)
        except ValueError:
            allowed = "IP addresses and networks, for example 172.18.0.0/16"
            raise SettingsError(
                "setting_invalid", key=_SETTING, value=entry, allowed=allowed
            ) from None
        found.append(str(network.network_address) if _single(network) else str(network))
    return tuple(found)


def _single(network: Network) -> bool:
    return network.num_addresses == 1


# How many addresses a process tells about at most: many senders must not fill its memory.
NOTICED_MOST = 1000


class Proxies:
    """The trusted proxies of one process: whether an address is one, and the notice for others."""

    def __init__(self, trusted: tuple[str, ...]) -> None:
        self.trusted = trusted
        self._networks = tuple(ipaddress.ip_network(entry) for entry in trusted)
        self._noticed: set[str] = set()
        self._lock = threading.Lock()

    def trusts(self, address: str | None) -> bool:
        """Whether a request from this address may name the client and the scheme."""
        if not address or not self._networks:
            return False
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return False
        return any(ip in network for network in self._networks)

    def notice(self, address: str | None, forwarded: bool) -> bool:
        """Notes a request; logs a proxy that is not trusted once. Returns whether it is trusted."""
        if self.trusts(address):
            return True
        if forwarded:
            shown = address or "unknown"
            with self._lock:
                first = shown not in self._noticed and len(self._noticed) < NOTICED_MOST
                if first:
                    self._noticed.add(shown)
            if first:
                logger.warning(Event.PROXY_NOT_TRUSTED, extra={"client": shown})
        return False


def wsgi_behind_proxies(application: WSGIApplication, proxies: Proxies) -> WSGIApplication:
    """Django's application with the client's address and scheme from the trusted proxies.

    Without a trusted proxy the application stays as it is, apart from the notice.
    """
    inner: WSGIApplication = (
        wrap_wsgi_with_proxy_headers(application, list(proxies.trusted))
        if proxies.trusted
        else application
    )

    def behind(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        forwarded = "HTTP_X_FORWARDED_FOR" in environ
        environ[VIA_PROXY] = proxies.notice(environ.get("REMOTE_ADDR"), forwarded)
        return inner(environ, start_response)

    return behind
