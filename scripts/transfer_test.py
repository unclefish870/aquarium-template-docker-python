"""Transfer test of a running program (module `transfer`): large files in pieces and as streams.

    python3 transfer_test.py <base-url> --download <backup name> --size <bytes> [--upload-mb 512]
    python3 transfer_test.py <base-url> --download <backup name> --size <bytes> --sha256 <hex>

`tests/e2e/serve` runs it next to the image's `serve` after the load test, or the step that
stands in for it, created the account it signs in with (load_test.py), and measures the container's
memory meanwhile: the web workers never hold a file whole, so their memory stays flat. Standard
library only.

Checked: an upload of `--upload-mb` of zeros in pieces of `transfer.chunk_mb` reaches its end,
where the purpose `backup` refuses it (no backup) with 422 and removes it; the download of the
backup that `tests/e2e/serve` put on the data volume arrives whole, and its last mebibyte again as
a range (206). The speeds go to stdout.

With `--sha256` it only downloads, slowly, and checks the bytes: meanwhile `tests/e2e/serve` ends
the web worker that sends them, and the steward continues the download on another one with `Range`
and `If-Match` (DAT-11); the caller must get the file whole, once, in one answer.
"""

import argparse
import base64
import hashlib
import http.client
import sys
import time
import urllib.parse

from load_test import Browser

PIECE = 8 * 1024 * 1024  # transfer.chunk_mb
_READ = 1024 * 1024


def _connection(base: str) -> http.client.HTTPConnection:
    address = urllib.parse.urlsplit(base)
    return http.client.HTTPConnection(address.hostname or "127.0.0.1", address.port or 80, 300)


def _metadata(**values: str) -> str:
    return ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in values.items())


def upload(base: str, browser: Browser, size: int) -> float:
    """Uploads `size` zeros to the purpose `backup`, which refuses them at the end; the seconds."""
    headers = {
        "Host": "localhost",
        "Cookie": browser.cookies(),
        "X-CSRFToken": browser.csrf(),
        "Tus-Resumable": "1.0.0",
    }
    connection = _connection(base)
    announce = {**headers, "Upload-Length": str(size), "Upload-Metadata": _metadata(
        purpose="backup", filename="large.tar.gz")}  # fmt: skip
    connection.request("POST", "/api/v1/uploads", b"", announce)
    answer = connection.getresponse()
    answer.read()
    if answer.status != 201:  # noqa: PLR2004 - 201 Created
        raise SystemExit(f"FAIL  announcing the upload answered {answer.status}")
    address = answer.getheader("Location") or ""
    started = time.monotonic()
    zeros = bytes(PIECE)
    offset = 0
    while offset < size:
        piece = zeros[: min(PIECE, size - offset)]
        connection.request("PATCH", address, piece, {
            **headers, "Upload-Offset": str(offset),
            "Content-Type": "application/offset+octet-stream",
        })  # fmt: skip
        answer = connection.getresponse()
        answer.read()
        last = offset + len(piece) == size
        if answer.status != (422 if last else 204):  # the end: no backup, refused and removed
            raise SystemExit(f"FAIL  the piece at {offset} answered {answer.status}")
        offset += len(piece)
    connection.close()
    return time.monotonic() - started


def download(base: str, browser: Browser, name: str, size: int) -> float:
    """Downloads the backup whole, then its last mebibyte as a range; the seconds of the whole."""
    headers = {"Host": "localhost", "Cookie": browser.cookies()}
    connection = _connection(base)
    started = time.monotonic()
    connection.request("GET", f"/api/v1/downloads/backup/{name}", headers=headers)
    answer = connection.getresponse()
    received = 0
    while chunk := answer.read(_READ):
        received += len(chunk)
    seconds = time.monotonic() - started
    if (answer.status, received) != (200, size):
        raise SystemExit(f"FAIL  the download answered {answer.status} with {received} bytes")
    ranged = {**headers, "Range": f"bytes={size - _READ}-"}
    connection.request("GET", f"/api/v1/downloads/backup/{name}", headers=ranged)
    answer = connection.getresponse()
    part = answer.read()
    if (answer.status, len(part)) != (206, _READ):
        raise SystemExit(f"FAIL  the range answered {answer.status} with {len(part)} bytes")
    connection.close()
    return seconds


def slow_download(base: str, browser: Browser, name: str, size: int, sha256: str) -> None:
    """Downloads the backup slowly in one answer and checks its length and its SHA-256."""
    headers = {"Host": "localhost", "Cookie": browser.cookies()}
    connection = _connection(base)
    connection.request("GET", f"/api/v1/downloads/backup/{name}", headers=headers)
    answer = connection.getresponse()
    digest = hashlib.sha256()
    received = 0
    while chunk := answer.read(_READ):
        received += len(chunk)
        digest.update(chunk)
        time.sleep(0.02)  # slow enough that the worker ends in the middle of it
    if (answer.status, received, digest.hexdigest()) != (200, size, sha256):
        raise SystemExit(f"FAIL  the download answered {answer.status} with {received} bytes")
    sys.stdout.write(f"Download continued: {received} bytes, SHA-256 matches\n")


def main() -> int:
    """Runs both directions and prints the speeds."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base")
    parser.add_argument("--download", required=True, help="the name of a backup on /data")
    parser.add_argument("--size", type=int, required=True, help="its size in bytes")
    parser.add_argument("--upload-mb", type=int, default=512)
    parser.add_argument("--sha256", help="only the slow download, checked against this")
    arguments = parser.parse_args()
    browser = Browser(arguments.base)
    if browser.sign_in().status != 200:  # noqa: PLR2004 - 200 OK
        raise SystemExit("FAIL  sign-in")
    if arguments.sha256:
        slow_download(arguments.base, browser, arguments.download, arguments.size, arguments.sha256)
        return 0
    size = arguments.upload_mb * 1024 * 1024
    up = upload(arguments.base, browser, size)
    down = download(arguments.base, browser, arguments.download, arguments.size)
    mib = 1024 * 1024
    sys.stdout.write(
        f"Transfer: upload {size // mib} MiB in {up:.1f} s ({size / mib / up:.0f} MiB/s), "
        f"download {arguments.size // mib} MiB in {down:.1f} s "
        f"({arguments.size / mib / down:.0f} MiB/s)\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
