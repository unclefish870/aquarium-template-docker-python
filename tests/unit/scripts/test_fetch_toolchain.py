"""The fetch stage takes only verified files (CTR-04, CTR-05, REL-03)."""

import hashlib
import io
import ssl
import sys
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

import fetch_toolchain

CONTENT = b"a toolchain file"
URL = "https://example.org/tool.tar.gz"
TLS = ssl.create_default_context()


def _entry(**changes: Any) -> dict[str, Any]:
    entry = {
        "name": "tool.tar.gz",
        "kind": "tool",
        "arch": "any",
        "sha256": hashlib.sha256(CONTENT).hexdigest(),
        "size": len(CONTENT),
        "source": URL,
        "from": "source",
    }
    return entry | changes


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(URL, code, "error", Message(), None)


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> list[bytes | Exception]:
    """Answers of the source, one per request; each request takes the next."""
    answers: list[bytes | Exception] = []

    def urlopen(url: str, context: ssl.SSLContext, timeout: float) -> io.BytesIO:
        assert url == URL
        assert isinstance(context, ssl.SSLContext)
        assert timeout > 0
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr("time.sleep", lambda _: None)
    return answers


def test_a_file_from_its_source_is_taken_when_its_checksum_matches(
    served: list[bytes | Exception], tmp_path: Path
) -> None:
    served.append(CONTENT)
    assert fetch_toolchain.download(_entry(), tmp_path / "tool.tar.gz", TLS) is None
    assert (tmp_path / "tool.tar.gz").read_bytes() == CONTENT


def test_a_file_from_its_source_with_a_wrong_checksum_is_rejected(
    served: list[bytes | Exception], tmp_path: Path
) -> None:
    served.append(CONTENT.upper())
    reason = fetch_toolchain.download(_entry(), tmp_path / "tool.tar.gz", TLS)
    assert reason is not None
    assert "SHA-256" in reason
    assert list(tmp_path.iterdir()) == []


def test_an_oversized_download_is_rejected_after_one_byte_too_many(
    served: list[bytes | Exception], tmp_path: Path
) -> None:
    served.append(CONTENT + b"x" * 10_000_000)
    reason = fetch_toolchain.download(_entry(), tmp_path / "tool.tar.gz", TLS)
    assert reason == f"size {len(CONTENT) + 1} instead of {len(CONTENT)} (source {URL})"


def test_only_https_sources_are_allowed(tmp_path: Path) -> None:
    entry = _entry(source="http://example.org/tool.tar.gz")
    reason = fetch_toolchain.download(entry, tmp_path / "tool.tar.gz", TLS)
    assert reason is not None
    assert "only https" in reason


def test_server_errors_and_lost_connections_are_retried(
    served: list[bytes | Exception], tmp_path: Path
) -> None:
    served.extend([_http_error(503), urllib.error.URLError("reset"), CONTENT])
    assert fetch_toolchain.download(_entry(), tmp_path / "tool.tar.gz", TLS) is None
    assert served == []


def test_a_missing_file_at_the_source_is_not_retried(
    served: list[bytes | Exception], tmp_path: Path
) -> None:
    served.extend([_http_error(404), CONTENT])
    reason = fetch_toolchain.download(_entry(), tmp_path / "tool.tar.gz", TLS)
    assert reason == f"HTTP 404 (source {URL})"
    assert len(served) == 1


def _run_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entries: list[dict[str, Any]]
) -> None:
    lines = []
    for entry in entries:
        lines.append("[[file]]")
        lines += [f"{k} = {v}" if isinstance(v, int) else f'{k} = "{v}"' for k, v in entry.items()]
    (tmp_path / "targets.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    argv = ["fetch_toolchain.py", "--arch", "x86_64", "--targets", str(tmp_path / "targets.toml")]
    argv += ["--toolchain", str(tmp_path / "toolchain"), "--out", str(tmp_path / "out")]
    monkeypatch.setattr(sys, "argv", argv)
    fetch_toolchain.main()


def test_the_build_takes_verified_files_of_its_architecture_and_never_the_sources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "toolchain/tools").mkdir(parents=True)
    (tmp_path / "toolchain/tools/tool.tar.gz").write_bytes(CONTENT)
    _run_main(
        monkeypatch,
        tmp_path,
        [
            _entry(**{"from": "release"}),
            _entry(name="other-arch.tar.gz", arch="aarch64", **{"from": "release"}),
            _entry(name="pkg.dsc", kind="source", **{"from": "sources"}),
        ],
    )
    assert [p.name for p in (tmp_path / "out").rglob("*") if p.is_file()] == ["tool.tar.gz"]


def test_runtime_debian_packages_go_where_the_system_stage_installs_them(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CTR-05: the group `runtime` goes into the final image, the others only into the dev stage."""
    (tmp_path / "toolchain/debs").mkdir(parents=True)
    for name in ("ca.deb", "git.deb"):
        (tmp_path / "toolchain/debs" / name).write_bytes(CONTENT)
    debs = [
        _entry(name="ca.deb", kind="deb", tool="runtime", **{"from": "release"}),
        _entry(name="git.deb", kind="deb", tool="git", **{"from": "release"}),
    ]
    _run_main(monkeypatch, tmp_path, debs)
    out = tmp_path / "out" / "debs"
    assert (out / "runtime" / "ca.deb").read_bytes() == CONTENT
    assert sorted(p.name for p in out.iterdir() if p.is_file()) == ["git.deb"]


def test_a_damaged_local_file_stops_the_build_with_every_problem_named(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "toolchain/tools").mkdir(parents=True)
    (tmp_path / "toolchain/tools/tool.tar.gz").write_bytes(CONTENT.upper())
    entries = [_entry(**{"from": "release"}), _entry(name="gone.tar.gz", **{"from": "release"})]
    with pytest.raises(SystemExit) as stop:
        _run_main(monkeypatch, tmp_path, entries)
    assert stop.value.code == 1
    message = capsys.readouterr().err
    assert "tool.tar.gz: SHA-256 does not match" in message
    assert "gone.tar.gz: not in the local toolchain" in message
