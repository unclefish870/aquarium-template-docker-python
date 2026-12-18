"""A reverse proxy with HTTPS in front of `serve`, as docs/installation.md sets one up (SEC-07).

    python3 https_proxy.py <cert> <key> <listen-port> <web host:port> [<mcp host:port>]
        [--base-path /aquarium]

Standard library only, so that it runs in the program's image (tests/e2e/serve) and in the dev
container (tests/browser). It ends TLS with the given certificate, sends `/mcp` and below to MCP
and everything else to the web, keeps the `Host` header, appends the client's address to
`X-Forwarded-For` and sets `X-Forwarded-Proto: https`, as Caddy, nginx and Traefik do. It reads
each answer whole: enough for the tests, no proxy for large files.

With a base path it serves the program on a host name it shares, as docs/installation.md sets it
up: only `/aquarium` and below, with the path as it came (`/aquarium/mcp` to MCP), and the
metadata of OAuth at the root with the path behind (RFC 8414, RFC 9728) to the web; any other
address is another program's, and answers 404.
"""

import http.client
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Headers that belong to one connection, never passed on (RFC 9110, 7.6.1).
_HOP = frozenset({
    "connection", "keep-alive", "proxy-connection", "transfer-encoding", "te", "trailer",
    "upgrade",
})  # fmt: skip


def _target(address: str) -> tuple[str, int]:
    host, _, port = address.rpartition(":")
    return host, int(port)


# The metadata a client looks for at the root of the host, with the base path behind.
_WELL_KNOWN = ("/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource")


def _below(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(f"{prefix}/")


def _ours(path: str, base: str) -> bool:
    """Whether the program serves this address: below the base path, or its metadata at the root."""
    return (
        not base or _below(path, base) or any(_below(path, f"{root}{base}") for root in _WELL_KNOWN)
    )


class Passing(BaseHTTPRequestHandler):
    """Passes each request on to the web or to MCP; `handler()` names where they listen."""

    protocol_version = "HTTP/1.1"
    web = ""
    mcp: str | None = None
    base = ""

    def _pass(self) -> None:
        path = self.path.split("?", 1)[0]
        if not _ours(path, self.base):
            self._send(404, "Not Found", [("Content-Type", "text/plain")], b"another program\n")
            return
        to_mcp = self.mcp is not None and _below(path, f"{self.base}/mcp")
        host, port = _target(self.mcp if to_mcp and self.mcp is not None else self.web)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in _HOP}
        forwarded = self.headers.get("X-Forwarded-For")
        client = self.client_address[0]
        headers["X-Forwarded-For"] = f"{forwarded}, {client}" if forwarded else client
        headers["X-Forwarded-Proto"] = "https"
        connection = http.client.HTTPConnection(host, port, timeout=30)
        try:
            connection.request(self.command, self.path, body=body, headers=headers)
            answer = connection.getresponse()
            content = answer.read()
        finally:
            connection.close()
        kept = [
            (name, value)
            for name, value in answer.getheaders()
            if name.lower() not in _HOP
            and name.lower() != "content-length"
            and not {"\r", "\n"} & set(name + value)  # a header never splits the answer
        ]
        self._send(answer.status, answer.reason, kept, content)

    def _send(
        self, status: int, reason: str, headers: list[tuple[str, str]], content: bytes
    ) -> None:
        self.send_response_only(status, reason)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def __getattr__(self, name: str) -> object:
        """Every method: the base class looks for `do_<METHOD>`."""
        if name.startswith("do_"):
            return self._pass
        raise AttributeError(name)

    def log_message(self, format: str, *args: object) -> None:
        """Quiet: the tests read the program's log, not the proxy's."""


def handler(web: str, mcp: str | None, base: str = "") -> type[BaseHTTPRequestHandler]:
    """The request handler that passes each request on to the web or to MCP, below `base`."""
    return type("Passing", (Passing,), {"web": web, "mcp": mcp, "base": base})


def start(  # noqa: PLR0913 - what a proxy is set up with
    cert: str, key: str, port: int, web: str, mcp: str | None = None, *, base: str = ""
) -> ThreadingHTTPServer:
    """Starts the proxy in a thread on all addresses; `shutdown()` ends it."""
    passing = handler(web, mcp, base)
    server = ThreadingHTTPServer(("0.0.0.0", port), passing)  # noqa: S104 - a test's proxy
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    arguments = sys.argv[1:]
    base_path = ""
    if "--base-path" in arguments:
        at = arguments.index("--base-path")
        base_path = arguments[at + 1].rstrip("/")
        del arguments[at : at + 2]
    cert, key, listen, web, *mcp = arguments
    start(cert, key, int(listen), web, mcp[0] if mcp else None, base=base_path)
    threading.Event().wait()
