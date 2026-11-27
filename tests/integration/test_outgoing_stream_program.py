"""Heavy integration test: 256 MiB streamed down and up against a real local HTTP server."""

import gc
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.platform.outgoing import Outgoing, Target

TOTAL_BYTES = 256 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024
CHUNK = b"x" * CHUNK_SIZE
# Generous ceiling for RSS growth during a 256 MiB transfer (buffer threshold is 10 MiB).
MAX_RSS_GROWTH_BYTES = 48 * 1024 * 1024


def _rss_bytes() -> int:
    for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    raise AssertionError("VmRSS not found in /proc/self/status")


class _StreamHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        _ = (format, args)

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(TOTAL_BYTES))
        self.send_header("Content-Type", "application/octet-stream")
        self.end_headers()
        for _ in range(TOTAL_BYTES // CHUNK_SIZE):
            self.wfile.write(CHUNK)

    def do_POST(self) -> None:
        remaining = int(self.headers.get("Content-Length", "0"))
        received = 0
        while remaining > 0:
            piece = self.rfile.read(min(CHUNK_SIZE, remaining))
            if not piece:
                break
            received += len(piece)
            remaining -= len(piece)
        payload = str(received).encode("ascii")
        self.send_response(201)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def _upload_chunks() -> Iterator[bytes]:
    for _ in range(TOTAL_BYTES // CHUNK_SIZE):
        yield CHUNK


def _download_with_peak(caller: Outgoing, peak: int) -> tuple[int, int]:
    downloaded = 0
    with caller.stream("GET", "download") as answer:
        assert answer.status == 200
        assert answer.buffered is False
        for index, piece in enumerate(answer.chunks()):
            downloaded += len(piece)
            if index % 64 == 0:
                peak = max(peak, _rss_bytes())
    return downloaded, peak


@pytest.mark.heavy
def test_streaming_256_mib_down_and_up_keeps_rss_flat() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StreamHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # Resolver returns a non-refused address so `_check_host` passes while TCP hits 127.0.0.1.
        caller = Outgoing(
            Target("local-stream", f"http://127.0.0.1:{port}/", read_seconds=60.0),
            resolve=lambda _h, _p: ("192.0.2.1",),
            attempts=1,
        )
        gc.collect()
        before = _rss_bytes()
        downloaded, peak = _download_with_peak(caller, before)
        assert downloaded == TOTAL_BYTES

        with caller.stream(
            "POST",
            "upload",
            content=_upload_chunks(),
            headers={"Content-Length": str(TOTAL_BYTES)},
        ) as uploaded:
            assert uploaded.status == 201
            assert b"".join(uploaded.chunks()) == str(TOTAL_BYTES).encode("ascii")
            peak = max(peak, _rss_bytes())

        gc.collect()
        after = _rss_bytes()
        assert max(peak, after) - before < MAX_RSS_GROWTH_BYTES
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5.0)
