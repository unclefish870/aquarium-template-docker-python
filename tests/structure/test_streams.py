"""Every answer that flows can be continued by the steward (DAT-11).

A worker may end in the middle of an answer it streams; the steward then continues a download with
`Range` and `If-Match`, a stream of events with `Last-Event-ID`
(entrypoints/web/steward_streams.py). An answer that allows neither would end the caller's
connection. So the program streams in few, known places, each of which allows it; what cannot, an
export made while it is sent, is a job that writes a file, which is then downloaded.
"""

import ast
from pathlib import Path

from blocks import ROOT

_SOURCE = ROOT / "src" / "app"
# The answers that flow: Django's and Starlette's.
_STREAMING = {"StreamingHttpResponse", "FileResponse", "StreamingResponse", "EventSourceResponse"}
# The places that stream, and what each must handle so that the steward can continue it.
_RESUMABLE = {
    "entrypoints/web/transfer.py": ("Range", "If-Match", "Accept-Ranges", "ETag"),
}
# The steward reads streams of events, it sends none.
_READS_EVENTS = {"entrypoints/web/steward_streams.py"}
_EVENT_STREAM = "text/event-stream"


def _sources() -> list[tuple[str, Path]]:
    return sorted(
        (path.relative_to(_SOURCE).as_posix(), path)
        for path in _SOURCE.rglob("*.py")
        if "__pycache__" not in path.parts
    )


def _names(tree: ast.Module) -> set[str]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.alias):
            found.add(node.name.rsplit(".", 1)[-1])
    return found


def test_only_known_places_stream_and_each_can_be_continued() -> None:
    streaming = {}
    for name, path in _sources():
        used = _names(ast.parse(path.read_text(encoding="utf-8"))) & _STREAMING
        if used:
            streaming[name] = used
    assert set(streaming) == set(_RESUMABLE), (
        "an answer that flows outside the known places; the steward could not continue it: "
        f"{sorted(set(streaming) - set(_RESUMABLE))}"
    )
    for name, needed in _RESUMABLE.items():
        text = (_SOURCE / name).read_text(encoding="utf-8")
        missing = [header for header in needed if f'"{header}"' not in text]
        assert not missing, f"{name} streams without {missing}"


def test_no_stream_of_events_without_its_numbers() -> None:
    for name, path in _sources():
        if name in _READS_EVENTS:
            continue
        text = path.read_text(encoding="utf-8")
        if _EVENT_STREAM in text:
            assert "Last-Event-ID" in text, f"{name} sends events the steward cannot continue"
            assert '"id: ' in text or "'id: " in text, f"{name} sends events without numbers"


# aquarium:begin block external-access
def test_mcp_over_the_network_answers_json_and_holds_no_stream() -> None:
    """The SDK would answer with a stream of events without `json_response`."""
    tree = ast.parse((_SOURCE / "entrypoints" / "mcp" / "http.py").read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "streamable_http_app"
    ]
    assert len(calls) == 1
    options = {
        keyword.arg: keyword.value.value
        for keyword in calls[0].keywords
        if isinstance(keyword.value, ast.Constant)
    }
    assert options.get("json_response") is True
    assert options.get("stateless_http") is True


# aquarium:end block external-access
