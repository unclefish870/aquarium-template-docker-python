"""Uploads in pieces (tus 1.0.0) and downloads with `Range` through the web (module `transfer`)."""

import base64
import logging
import subprocess  # aquarium:block example
from collections.abc import Mapping
from pathlib import Path

# Any (QUA-02): JSON answers.
from typing import TYPE_CHECKING, Any, cast

import pytest  # aquarium:block example

from app.kernel.events import Event  # aquarium:block example
from app.kernel.paths import AppPaths
from app.modules.backup import BackupReport, RestoreReport
from app.modules.system import StatusReport
from app.modules.transfer.adapters import config_uploads  # aquarium:block example
from conftest import program_with
from web_client import CODE, Web, WebFactory, account_model, web_factory

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

TUS = {"Tus-Resumable": "1.0.0"}
PIECE = "application/offset+octet-stream"


def _metadata(**values: str) -> str:
    return ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in values.items())


def _announce(  # noqa: PLR0913 - the parts of an announcement
    browser: Web,
    purpose: str,
    name: str,
    size: int,
    *,
    base: str = "/api/v1/uploads",
    headers: Mapping[str, str] | None = None,
) -> Response:
    sent = {
        **TUS,
        "Upload-Length": str(size),
        "Upload-Metadata": _metadata(purpose=purpose, filename=name),
        "X-CSRFToken": browser.token(),
        **(headers or {}),
    }
    return browser.client.post(base, b"", content_type="application/octet-stream", headers=sent)


def _piece(
    browser: Web, address: str, offset: int, data: bytes, headers: Mapping[str, str] | None = None
) -> Response:
    sent = {**TUS, "Upload-Offset": str(offset), "X-CSRFToken": browser.token(), **(headers or {})}
    return browser.client.generic("PATCH", address, data, content_type=PIECE, headers=sent)


def _upload(  # noqa: PLR0913 - the parts of an upload
    browser: Web,
    purpose: str,
    name: str,
    data: bytes,
    *,
    piece: int = 4096,
    base: str = "/api/v1/uploads",
    headers: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Uploads in pieces, asking for the offset after each one as after a broken line."""
    announced = _announce(browser, purpose, name, len(data), base=base, headers=headers)
    assert announced.status_code == 201, announced.content
    address = announced["Location"]
    assert address.startswith(f"{base}/")
    offset = 0
    while offset < len(data):
        sent = _piece(browser, address, offset, data[offset : offset + piece], headers)
        assert sent.status_code == 204, sent.content
        offset = int(sent["Upload-Offset"])
        asked = browser.client.head(address, headers={**TUS, **(headers or {})})
        assert (asked.status_code, int(asked["Upload-Offset"])) == (200, offset)
    info = browser.client.get(address, headers=headers)
    assert info.status_code == 200, info.content
    return cast("dict[str, Any]", info.json())


def test_a_backup_uploaded_in_pieces_restores(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    browser.sign_in()
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    archive = paths.data / "backups" / backup.name
    content = archive.read_bytes()
    archive.unlink()  # as a backup kept elsewhere, on another computer
    info = _upload(browser, "backup", "my-backup.tar.gz", content)
    assert info == {
        "schema_version": 1,
        "upload": info["upload"],
        "purpose": "backup",
        "name": "my-backup.tar.gz",
        "length": len(content),
        "offset": len(content),
        "complete": True,
        "result": {"backup": backup.name},  # named after its signed manifest
    }
    assert (paths.config / "inbox" / backup.name).read_bytes() == content
    assert list((paths.config / "inbox" / "uploads").iterdir()) == [
        paths.config / "inbox" / "uploads" / f"{info['upload']}.json"
    ]
    preview = browser.site.call(RestoreReport, "restore", name=backup.name, dry_run=True)
    assert preview.name == backup.name


def test_a_file_that_is_no_backup_is_refused_at_its_end(web: WebFactory, paths: AppPaths) -> None:
    browser = web()
    browser.sign_in()
    announced = _announce(browser, "backup", "fake.tar.gz", 5)
    refused = _piece(browser, announced["Location"], 0, b"hello")
    assert refused.status_code == 422
    assert refused["Tus-Resumable"] == "1.0.0"
    assert browser.client.head(announced["Location"], headers=TUS).status_code == 404
    assert list((paths.config / "inbox" / "uploads").iterdir()) == []


def test_the_protocol_is_checked(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    options = browser.client.options("/api/v1/uploads")
    assert (options.status_code, options["Tus-Version"], options["Tus-Extension"]) == (
        204,
        "1.0.0",
        "creation,termination",
    )
    assert int(options["Tus-Max-Size"]) == 10 * 1_000_000_000
    assert int(options["Aquarium-Piece-Size"]) == 8 * 1024 * 1024
    announced = _announce(browser, "backup", "b.tar.gz", 10)
    address = announced["Location"]
    old = browser.client.head(address, headers={"Tus-Resumable": "0.2.2"})
    assert (old.status_code, old["Tus-Version"]) == (412, "1.0.0")
    token = {**TUS, "Upload-Offset": "0", "X-CSRFToken": browser.token()}
    wrong = browser.client.generic("PATCH", address, b"x", content_type="text/plain", headers=token)
    assert wrong.status_code == 415
    assert _piece(browser, address, 3, b"abc").status_code == 409
    assert _piece(browser, address, 0, b"x" * 11).status_code == 413
    no_token = browser.client.generic(
        "PATCH", address, b"abc", content_type=PIECE, headers={**TUS, "Upload-Offset": "0"}
    )
    assert no_token.status_code == 403  # without the CSRF token (views.csrf_failure)
    assert _announce(browser, "backup", "b.tar.gz", 11 * 1_000_000_000).status_code == 413
    assert _announce(browser, "backup", "photo.jpg", 1).status_code == 400
    assert _announce(browser, "photos", "p.jpg", 1).status_code == 404
    missing = browser.client.post(
        "/api/v1/uploads", b"", content_type="application/octet-stream", headers=token
    )
    assert missing.status_code == 400
    other = browser.browser()
    other.sign_in("ben")
    assert other.client.head(address, headers=TUS).status_code == 404  # another's upload
    assert _announce(other, "backup", "b.tar.gz", 1).status_code == 403  # administrators only
    canceled = browser.client.delete(address, headers={**TUS, "X-CSRFToken": browser.token()})
    assert canceled.status_code == 204
    assert browser.client.head(address, headers=TUS).status_code == 404
    signed_out = browser.browser().client.head(address, headers=TUS)
    assert signed_out.status_code == 401


def test_a_backup_downloads_whole_and_in_parts(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    address = f"/api/v1/downloads/backup/{backup.name}"
    whole = browser.client.get(address)
    content = b"".join(whole.streaming_content)  # type: ignore[attr-defined]  # a streamed answer
    assert whole.status_code == 200
    assert len(content) == int(whole["Content-Length"]) == backup.size
    assert whole["Accept-Ranges"] == "bytes"
    assert whole["Content-Disposition"] == f'attachment; filename="{backup.name}"'
    assert whole["Cache-Control"] == "no-store"
    rest = browser.client.get(address, headers={"Range": "bytes=100-", "If-Range": whole["ETag"]})
    assert rest.status_code == 206
    assert rest["Content-Range"] == f"bytes 100-{len(content) - 1}/{len(content)}"
    assert b"".join(rest.streaming_content) == content[100:]  # type: ignore[attr-defined]  # a streamed answer
    changed = browser.client.get(address, headers={"Range": "bytes=100-", "If-Range": '"0-0"'})
    assert changed.status_code == 200
    # The steward continues with `If-Match`: the rest of the same file, or nothing.
    same = browser.client.get(address, headers={"Range": "bytes=100-", "If-Match": whole["ETag"]})
    assert same.status_code == 206
    another = browser.client.get(address, headers={"Range": "bytes=100-", "If-Match": '"0-0"'})
    assert another.status_code == 412
    head = browser.client.head(address)
    assert (head.status_code, head.content, head["Content-Length"]) == (200, b"", str(len(content)))
    outside = browser.client.get(address, headers={"Range": f"bytes={len(content)}-"})
    assert (outside.status_code, outside["Content-Range"]) == (416, f"bytes */{len(content)}")
    assert browser.client.get("/api/v1/downloads/backup/x.tar.gz").status_code == 404
    assert browser.client.get("/api/v1/downloads/photos/x").status_code == 404
    other = browser.browser()
    other.sign_in("ben")
    assert other.client.get(address).status_code == 403
    assert browser.browser().client.get(address).status_code == 401


def test_the_setup_uploads_a_backup_and_restores_it(web: WebFactory, paths: AppPaths) -> None:
    browser = web(accounts=("anna",))
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    content = (paths.data / "backups" / backup.name).read_bytes()
    (paths.data / "backups" / backup.name).unlink()
    account_model().objects.all().delete()  # a new computer: an empty /config
    base = "/api/v1/setup/uploads"
    wrong = {"Aquarium-Setup-Code": "WRONG"}
    assert _announce(browser, "backup", "b.tar.gz", 5, base=base, headers=wrong).status_code == 401
    assert _announce(browser, "backup", "b.tar.gz", 5, base=base).status_code == 429  # throttled
    browser.site.throttle.succeeded("127.0.0.1")  # as after the wait
    code = {"Aquarium-Setup-Code": CODE}
    # aquarium:begin block example
    assert _announce(browser, "files", "a.txt", 1, base=base, headers=code).status_code == 403
    # aquarium:end block example
    info = _upload(browser, "backup", "b.tar.gz", content, piece=65536, base=base, headers=code)
    assert info["result"] == {"backup": backup.name}
    unknown = browser.call("/api/v1/setup/restore", {"code": CODE, "upload": "f" * 32})
    assert unknown.status_code == 400
    # The preview: with `soft` (the default) no fingerprint to confirm.
    preview = browser.call("/api/v1/setup/preview", {"code": CODE, "upload": info["upload"]})
    assert (preview.status_code, preview.json()["backup"]) == (200, backup.name)
    assert preview.json()["signed_by"] is None
    assert (
        browser.call("/api/v1/setup/preview", {"code": CODE, "upload": "f" * 32}).status_code == 400
    )
    queued = browser.call("/api/v1/setup/restore", {"code": CODE, "upload": info["upload"]})
    assert queued.status_code == 202, queued.content
    queue = browser.site.app.queue
    assert queue is not None
    assert queue.executor(logging.WARNING).run_one(queued.json()["job"], lambda: False, tick=0.02)
    from django.db import connections  # noqa: PLC0415 - Django's, set up by the fixture

    connections.close_all()
    assert account_model().objects.filter(username="anna").exists()
    # Once an account exists, the setup's uploads are closed.
    assert _announce(browser, "backup", "b.tar.gz", 5, base=base, headers=code).status_code == 409


def test_strict_previews_an_uploaded_backup_and_restores_it_once_confirmed(tmp_path: Path) -> None:
    """BAK-03 strict: a backup uploaded on the setup page shows its key's fingerprint first."""
    paths = program_with(tmp_path, "signature: soft", "signature: strict")
    browser = web_factory(paths)(accounts=("anna",))
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    old = cast("StatusReport", browser.site.app.actions["status"]()).backup_key
    content = (paths.data / "backups" / backup.name).read_bytes()
    (paths.data / "backups" / backup.name).unlink()
    account_model().objects.all().delete()
    (paths.config / "keys" / "backup_signing.key").unlink()  # a new /config, a new key
    base, code = "/api/v1/setup/uploads", {"Aquarium-Setup-Code": CODE}
    info = _upload(browser, "backup", "b.tar.gz", content, piece=65536, base=base, headers=code)
    form = {"code": CODE, "upload": info["upload"]}
    assert browser.call("/api/v1/setup/preview", {**form, "code": "WRONG"}).status_code == 401
    browser.site.throttle.succeeded("127.0.0.1")  # as after the wait
    preview = browser.call("/api/v1/setup/preview", form)
    assert preview.json() == {
        "schema_version": 1,
        "backup": backup.name,
        "signed_by": old,
        "internal_only": False,
    }
    queue = browser.site.app.queue
    assert queue is not None
    # Without the confirmed fingerprint the restore refuses the backup and names the key.
    unconfirmed = browser.call("/api/v1/setup/restore", form).json()["job"]
    queue.executor(logging.WARNING).run_one(unconfirmed, lambda: False, tick=0.02)
    failed = browser.client.get(f"/api/v1/setup/restore/{unconfirmed}").json()
    assert (failed["state"], old in failed["error"]) == ("failed", True)
    job = browser.call("/api/v1/setup/restore", {**form, "signed_by": old}).json()["job"]
    assert queue.executor(logging.WARNING).run_one(job, lambda: False, tick=0.02)
    from django.db import connections  # noqa: PLC0415 - Django's, set up by the fixture

    connections.close_all()
    assert account_model().objects.filter(username="anna").exists()


# aquarium:begin block example
def test_the_example_module_takes_and_gives_files(
    web: WebFactory,
    paths: AppPaths,
    monkeypatch: pytest.MonkeyPatch,
    events: pytest.LogCaptureFixture,
) -> None:
    from conftest import logged  # noqa: PLC0415 - only this test of the example reads events

    def read_again(path: Path) -> str:
        raise AssertionError(f"read again only for its checksum: {path}")

    # The checksum comes from writing through the file gateway; nothing reads the upload again for
    # it.
    monkeypatch.setattr(config_uploads, "_sha256", read_again)
    browser = web()
    browser.sign_in()
    data = bytes(range(256)) * 100
    info = _upload(browser, "files", "../../notes.bin", data, piece=7000)
    target = paths.data / "files" / "notes.bin"
    sha256sum = subprocess.run(  # noqa: S603 - the coreutils tool on a file of the test
        ["/usr/bin/sha256sum", str(target)], capture_output=True, text=True, check=True
    ).stdout.split()[0]
    assert info["result"] == {"file": str(target), "sha256": sha256sum}
    assert logged(events, Event.UPLOAD_FINISHED)["sha256"] == sha256sum
    assert target.read_bytes() == data
    same = _upload(browser, "files", "notes.bin", data, piece=7000)
    assert same["result"] == {"file": str(target), "sha256": sha256sum}  # idempotent import
    checked = browser.call("/api/v1/check/file", {"path": str(target)})  # a job (DAT-10)
    assert checked.status_code == 202, checked.content
    browser.wait()
    ended = browser.client.get(checked["Location"]).json()
    assert ended["job"]["state"] == "finished"
    assert ended["result"]["status"] == "intact"
    again = _announce(browser, "files", "notes.bin", 3)
    assert _piece(browser, again["Location"], 0, b"new").status_code == 422  # never replaced
    got = browser.client.get("/api/v1/downloads/files/notes.bin", headers={"Range": "bytes=-10"})
    content = b"".join(got.streaming_content)  # type: ignore[attr-defined]  # a streamed answer
    assert (got.status_code, content) == (206, data[-10:])
    for outside in ("../../config/x", "%2E%2E/backups/x", "", "."):
        refused = browser.client.get(f"/api/v1/downloads/files/{outside}")
        assert refused.status_code in {404, 422}, outside  # path_not_allowed, or no such address


# aquarium:end block example


def test_a_list_exports_as_csv_that_only_its_account_downloads_once(web: WebFactory) -> None:
    """DAT-06: `export <object>` is a job; its file waits for its account and goes once sent."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    queued = browser.call("/api/v1/export/user")
    assert queued.status_code == 202
    browser.wait()
    done = browser.client.get(queued["Location"]).json()
    report = done["result"]
    assert (report["list"], report["rows"]) == ("user", 2)
    address = f"/api/v1/downloads/export/{report['file']}"
    other = browser.browser()
    other.sign_in("ben")
    assert other.client.get(address).status_code == 404  # another account's file is not even named
    first = browser.client.get(address, headers={"Range": "bytes=0-9"})
    assert first.status_code == 206
    assert b"".join(first.streaming_content) == b"\xef\xbb\xbfname,ro"  # type: ignore[attr-defined]  # a streamed answer
    whole = browser.client.get(address)
    content = b"".join(whole.streaming_content)  # type: ignore[attr-defined]  # a streamed answer
    lines = content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("name,role,")
    assert [line.split(",")[0] for line in lines[1:]] == ["anna", "ben"]
    assert len(content) == report["size"]
    gone = browser.client.get(address)
    assert gone.status_code == 404  # sent whole once: removed
    assert "export" in gone.json()["error"]["message"].lower()


# aquarium:begin language de
def test_a_german_account_gets_semicolons(web: WebFactory) -> None:
    browser = web(accounts=("anna",))
    browser.sign_in()
    read = browser.client.get("/api/v1/set", {"key": "ui.language", "user": "anna"})
    changed = browser.call(
        "/api/v1/set",
        {"key": "ui.language", "value": "de", "user": "anna"},
        HTTP_IF_MATCH=read["ETag"],
    )
    assert changed.status_code == 200, changed.content
    browser.call("/api/v1/export/user")
    browser.wait()
    files = list((browser.site.app.paths.config / "outbox" / "downloads").rglob("*.csv"))
    assert len(files) == 1
    assert files[0].read_text(encoding="utf-8-sig").startswith("name;role;")


# aquarium:end language de


def test_an_administrator_downloads_the_settings_and_imports_an_uploaded_document(
    web: WebFactory, paths: AppPaths
) -> None:
    """FMT-07: the document of /data/exports downloads; an upload goes there and imports."""
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    exported = browser.call("/api/v1/export/setting", {"name": "nas.json"})
    assert exported.status_code == 200, exported.content
    assert exported.json()["name"] == "nas.json"
    sent = browser.client.get("/api/v1/downloads/setting/nas.json")
    assert sent.status_code == 200
    content = b"".join(sent.streaming_content)  # type: ignore[attr-defined]  # a streamed answer
    assert content == (paths.data / "exports" / "nas.json").read_bytes()
    assert (paths.data / "exports" / "nas.json").is_file()  # kept: the administrators' copy
    edited = content.replace(b'"ui.theme": "system"', b'"ui.theme": "dark"', 1)
    info = _upload(browser, "setting", "nas.json", edited)
    assert info["result"] == {"setting": "nas-2.json"}  # never over the one there
    assert (paths.data / "exports" / "nas-2.json").read_bytes() == edited
    preview = browser.call("/api/v1/import/setting", {"name": "nas-2.json", "dry_run": True})
    changes = preview.json()["changes"]
    assert [(c["value"]["key"], c["before"], c["value"]["value"]) for c in changes] == [
        ("ui.theme", "system", "dark")
    ]
    imported = browser.call("/api/v1/import/setting", {"name": "nas-2.json", "confirm": True})
    assert imported.status_code == 200, imported.content
    assert (
        browser.client.get("/api/v1/set", {"key": "ui.theme"}).json()["entries"][0]["value"]
        == "dark"
    )
    other = browser.browser()
    other.sign_in("ben")  # no administrator
    assert other.client.get("/api/v1/downloads/setting/nas.json").status_code == 403
    refused = _announce(other, "setting", "nas.json", len(content))
    assert refused.status_code == 403


def test_an_account_takes_its_preferences_along_and_brings_them_back(
    web: WebFactory, paths: AppPaths
) -> None:
    """FMT-07: a user's preferences download once, never to /data; an upload of them imports."""
    browser = web(accounts=("anna", "ben"))
    ben = browser.browser()
    ben.sign_in("ben")
    read = ben.client.get("/api/v1/set", {"key": "ui.theme", "user": "ben"})
    ben.call(
        "/api/v1/set",
        {"key": "ui.theme", "value": "dark", "user": "ben"},
        HTTP_IF_MATCH=read["ETag"],
    )
    exported = ben.call("/api/v1/export/preference", {"user": "ben"})
    assert exported.status_code == 200, exported.content
    name = exported.json()["file"]
    assert ben.call("/api/v1/export/preference", {"user": "anna"}).status_code == 403
    address = f"/api/v1/downloads/export/{name}"
    content = b"".join(ben.client.get(address).streaming_content)  # type: ignore[attr-defined]  # a streamed answer
    assert ben.client.get(address).status_code == 404  # sent whole once: removed
    assert not list((paths.data / "exports").glob("*preferences*"))
    document = content.replace(b'"ui.theme": "dark"', b'"ui.theme": "light"', 1)
    info = _upload(ben, "preference", "mine.json", document)
    uploaded = info["result"]["preference"]
    preview = ben.call(
        "/api/v1/import/preference", {"name": uploaded, "user": "ben", "dry_run": True}
    )
    assert [c["value"]["value"] for c in preview.json()["changes"]] == ["light"]
    anna = browser.browser()
    anna.sign_in()
    stranger = anna.call("/api/v1/import/preference", {"name": uploaded, "confirm": True})
    assert stranger.status_code == 404  # waits for ben only
    imported = ben.call(
        "/api/v1/import/preference", {"name": uploaded, "user": "ben", "confirm": True}
    )
    assert imported.status_code == 200, imported.content
    shown = ben.client.get("/api/v1/set", {"key": "ui.theme", "user": "ben"}).json()
    assert shown["entries"][0]["value"] == "light"
