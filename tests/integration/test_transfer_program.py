"""Uploads in pieces (tus 1.0.0) and downloads with `Range` through the web (module `transfer`)."""

import base64
import logging
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest

from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.modules.backup import BackupReport, RestoreReport
from app.modules.system import StatusReport
from app.modules.transfer.adapters import config_uploads
from conftest import logged, program_with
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
    assert no_token.status_code == 400  # without the CSRF token (views.csrf_failure)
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
    cancelled = browser.client.delete(address, headers={**TUS, "X-CSRFToken": browser.token()})
    assert cancelled.status_code == 204
    assert browser.client.head(address, headers=TUS).status_code == 404
    signed_out = browser.browser().client.head(address, headers=TUS)
    assert signed_out.status_code == 401


def test_a_backup_downloads_whole_and_in_parts(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    backup = cast("BackupReport", browser.site.app.actions["backup"]())
    address = f"/api/v1/downloads/backup/{backup.name}"
    whole = browser.client.get(address)
    content = b"".join(whole.streaming_content)  # type: ignore[attr-defined]
    assert whole.status_code == 200
    assert len(content) == int(whole["Content-Length"]) == backup.size
    assert whole["Accept-Ranges"] == "bytes"
    assert whole["Content-Disposition"] == f'attachment; filename="{backup.name}"'
    assert whole["Cache-Control"] == "no-store"
    rest = browser.client.get(address, headers={"Range": "bytes=100-", "If-Range": whole["ETag"]})
    assert rest.status_code == 206
    assert rest["Content-Range"] == f"bytes 100-{len(content) - 1}/{len(content)}"
    assert b"".join(rest.streaming_content) == content[100:]  # type: ignore[attr-defined]
    changed = browser.client.get(address, headers={"Range": "bytes=100-", "If-Range": '"0-0"'})
    assert changed.status_code == 200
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
    assert _announce(browser, "files", "a.txt", 1, base=base, headers=code).status_code == 403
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
    assert preview.json() == {"schema_version": 1, "backup": backup.name, "signed_by": old}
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


def test_the_example_module_takes_and_gives_files(
    web: WebFactory,
    paths: AppPaths,
    monkeypatch: pytest.MonkeyPatch,
    events: pytest.LogCaptureFixture,
) -> None:
    def read_again(path: Path) -> str:
        raise AssertionError(f"read again only for its checksum: {path}")

    # The checksum comes from writing through the file arm; nothing reads the upload again for it.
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
    again = _announce(browser, "files", "notes.bin", 3)
    assert _piece(browser, again["Location"], 0, b"new").status_code == 422  # never replaced
    got = browser.client.get("/api/v1/downloads/files/notes.bin", headers={"Range": "bytes=-10"})
    content = b"".join(got.streaming_content)  # type: ignore[attr-defined]
    assert (got.status_code, content) == (206, data[-10:])
    for outside in ("../../config/x", "%2E%2E/backups/x", "", "."):
        refused = browser.client.get(f"/api/v1/downloads/files/{outside}")
        assert refused.status_code in {404, 422}, outside  # path_not_allowed, or no such address
