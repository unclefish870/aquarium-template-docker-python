"""The fetch stage takes only verified files (CTR-04, CTR-05, REL-03)."""

import hashlib
import io
import ssl
import subprocess
import sys
import urllib.error
from email.message import Message
from pathlib import Path

# Any (QUA-02): entries as tomllib reads them.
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
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    entries: list[dict[str, Any]],
    *options: str,
    head: str = "",
) -> None:
    lines = [head]
    for entry in entries:
        lines.append("[[file]]")
        lines += [f"{k} = {v}" if isinstance(v, int) else f'{k} = "{v}"' for k, v in entry.items()]
    (tmp_path / "targets.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    argv = ["fetch_toolchain.py", "--arch", "x86_64", "--targets", str(tmp_path / "targets.toml")]
    argv += ["--toolchain", str(tmp_path / "toolchain"), "--out", str(tmp_path / "out"), *options]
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


GROUPS = '[debian_packages]\nsnapshot = "1"\nruntime = ["ca-certificates"]\ngit = ["git"]\n'
# What apt downloads for these packages onto the base image: a dependency of git comes with it.
BRINGS = {
    "ca-certificates": ["ca-certificates_1_all.deb", "openssl_3_amd64.deb"],
    "git": ["git_1%3a2.47_amd64.deb", "libcurl_8_amd64.deb"],
}


@pytest.fixture
def apt(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """apt-get as the snapshot answers; every call is recorded."""
    calls: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        archives = Path(
            next(o for o in command if o.startswith("-oDir::Cache::archives=")).split("=")[1]
        )
        for package in command[command.index("--yes") + 1 :]:
            for name in BRINGS.get(package, []):
                (archives / name).write_bytes(name.encode())
        missing = [p for p in command[command.index("--yes") + 1 :] if p not in BRINGS]
        return subprocess.CompletedProcess(command, 100 if missing else 0, "", "E: no candidate")

    monkeypatch.setattr(subprocess, "run", run)
    return calls


def test_runtime_debian_packages_go_where_the_system_stage_installs_them(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, apt: list[list[str]]
) -> None:
    """CTR-05: the group `runtime` goes into the final image, the others only into the dev stage.

    Each group is resolved against the untouched base image, and a later group gets only what the
    earlier ones do not bring.
    """
    status = tmp_path / "status"
    _run_main(monkeypatch, tmp_path, [], "--base-status", str(status), head=GROUPS)
    out = tmp_path / "out" / "debs"
    assert sorted(p.name for p in (out / "runtime").iterdir()) == [
        "ca-certificates_1_all.deb",
        "openssl_3_amd64.deb",
    ]
    assert sorted(p.name for p in out.iterdir() if p.is_file()) == [
        "git_2.47_amd64.deb",
        "libcurl_8_amd64.deb",
    ]
    assert all(f"-oDir::State::status={status}" in call for call in apt)
    assert [call[call.index("--yes") + 1 :] for call in apt] == [
        ["ca-certificates"],
        ["ca-certificates", "git"],
    ]


def test_the_compiler_group_is_resolved_on_the_runtime_alone_and_kept_apart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, apt: list[list[str]]
) -> None:
    """CTR-04: `native` goes only to the stage that compiles; the dev stage never installs it.

    That stage builds on `system`, so the group is resolved on top of `runtime` alone, also when it
    comes after other groups, and a later group still gets what it shares with `native`.
    """
    head = GROUPS + 'native = ["gcc"]\nlate = ["curl"]\n'
    BRINGS["gcc"] = ["gcc_14_amd64.deb", "libcurl_8_amd64.deb"]
    BRINGS["curl"] = ["curl_8_amd64.deb", "libcurl_8_amd64.deb"]
    try:
        _run_main(monkeypatch, tmp_path, [], "--base-status", str(tmp_path / "s"), head=head)
    finally:
        del BRINGS["gcc"], BRINGS["curl"]
    out = tmp_path / "out" / "debs"
    assert sorted(p.name for p in (out / "native").iterdir()) == [
        "gcc_14_amd64.deb",
        "libcurl_8_amd64.deb",
    ]
    assert sorted(p.name for p in out.iterdir() if p.is_file()) == [
        "curl_8_amd64.deb",
        "git_2.47_amd64.deb",
        "libcurl_8_amd64.deb",
    ]
    assert [call[call.index("--yes") + 1 :] for call in apt] == [
        ["ca-certificates"],
        ["ca-certificates", "git"],
        ["ca-certificates", "gcc"],
        ["ca-certificates", "git", "curl"],
    ]


def test_a_package_apt_cannot_install_stops_the_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, apt: list[list[str]]
) -> None:
    head = GROUPS.replace('git = ["git"]', 'git = ["gti"]')
    with pytest.raises(SystemExit, match="apt cannot install ca-certificates gti"):
        _run_main(monkeypatch, tmp_path, [], "--base-status", str(tmp_path / "s"), head=head)
    assert len(apt) == 2


def test_only_the_chosen_kinds_are_collected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The browser is for the dev stage, which collects it on its own."""
    (tmp_path / "toolchain/browsers").mkdir(parents=True)
    (tmp_path / "toolchain/browsers/shell.zip").write_bytes(CONTENT)
    browser = _entry(name="shell.zip", kind="browser", **{"from": "release"})
    _run_main(monkeypatch, tmp_path, [browser])
    assert not (tmp_path / "out").exists()
    _run_main(monkeypatch, tmp_path, [browser], "--kinds", "browser")
    assert (tmp_path / "out/browsers/shell.zip").read_bytes() == CONTENT
    with pytest.raises(SystemExit):
        _run_main(monkeypatch, tmp_path, [browser], "--kinds", "deb")


def test_self_provided_wheels_and_licenses_are_verified_from_local_toolchain(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "toolchain/wheels").mkdir(parents=True)
    (tmp_path / "toolchain/wheels/pkg-1.0-py3-none-any.whl").write_bytes(CONTENT)
    (tmp_path / "toolchain/wheels/pkg-1.0.LICENSE").write_bytes(CONTENT)
    entries = [
        _entry(name="pkg-1.0-py3-none-any.whl", kind="wheel", tool="pkg", **{"from": "release"}),
        _entry(name="pkg-1.0.LICENSE", kind="license", tool="pkg", **{"from": "release"}),
    ]
    _run_main(monkeypatch, tmp_path, entries)
    assert sorted(p.name for p in (tmp_path / "out/wheels").iterdir()) == [
        "pkg-1.0-py3-none-any.whl",
        "pkg-1.0.LICENSE",
    ]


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


def _python_tree(root: Path) -> Path:
    for name in (
        "bin/python3",
        "bin/idle3",
        "bin/idle3.15",
        "lib/libtcl9.0.so",
        "lib/tcl9.0/init.tcl",
        "lib/python3.15/lib-dynload/_dbm.cpython-315-x86_64-linux-gnu.so",
        "lib/python3.15/lib-dynload/_tkinter.cpython-315-x86_64-linux-gnu.so",
        "lib/python3.15/tkinter/__init__.py",
        "lib/python3.15/dbm/sqlite3.py",
    ):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b"x")
    return root


def test_the_runtime_leaves_out_the_parts_python_does_not_need(tmp_path: Path) -> None:
    """LIC-05: Berkeley DB (Sleepycat) and the Tk stack never reach the runtime image."""
    python = _python_tree(tmp_path / "python")
    section = {
        "leave_out_modules": ["_dbm", "_tkinter"],
        "leave_out_paths": ["bin/idle3*", "lib/libtcl*", "lib/tcl*", "lib/python3.*/tkinter"],
    }
    removed, unmatched = fetch_toolchain.leave_out(python, section)
    assert (removed, unmatched) == (7, [])
    left = sorted(str(p.relative_to(python)) for p in python.rglob("*") if p.is_file())
    assert left == ["bin/python3", "lib/python3.15/dbm/sqlite3.py"]


def test_a_part_to_leave_out_that_python_lacks_stops_the_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    python = _python_tree(tmp_path / "python")
    (tmp_path / "targets.toml").write_text(
        '[python]\nleave_out_modules = ["_gdbm"]\nleave_out_paths = ["bin/idle3*"]\n',
        encoding="utf-8",
    )
    argv = ["fetch_toolchain.py", "--targets", str(tmp_path / "targets.toml")]
    monkeypatch.setattr(sys, "argv", [*argv, "--leave-out", str(python)])
    with pytest.raises(
        SystemExit, match=r"nothing in Python matches lib/python3\.\*/lib-dynload/_gdbm"
    ):
        fetch_toolchain.main()
