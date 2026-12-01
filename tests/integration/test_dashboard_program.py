"""The layouts of the dashboards through the wired program and the CLI (block `dashboard`, UI-14).

They are kept in /config/documents/dashboard.tinydb (DAT-07), travel with the account's preferences
(FMT-07), come back with a restore (BAK-04) and go with the account.
"""

import io
import json
from collections.abc import Callable

from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.modules.dashboard.adapters.tinydb_layouts import TABLE, document_id
from app.platform.documents import Documents
from conftest import Run

type Cli = Callable[..., Run]
PHRASE = "a long phrase for the test\n"
JOBS = [{"id": "jobs", "x": 0, "y": 0, "w": 6, "h": 2}]
MOVED = [{"id": "jobs", "x": 6, "y": 1, "w": 6, "h": 2}]


def _layouts(cli: Cli, user: str) -> dict[str, object]:
    shown = cli("type", "layout", "--user", user, "--json")
    assert shown.code == ExitCode.SUCCESS, shown.stderr
    return json.loads(shown.stdout)  # type: ignore[no-any-return]  # JSON as it was read


def _places(cli: Cli, user: str) -> dict[str, object]:
    return {one["name"]: one["places"] for one in _layouts(cli, user)["dashboards"]}  # type: ignore[attr-defined]  # JSON as the CLI printed it


def test_the_layout_is_kept_with_the_documents_and_goes_with_the_account(
    cli: Cli, paths: AppPaths
) -> None:
    assert cli("new", "user", "anna", stdin=PHRASE).code == ExitCode.SUCCESS
    assert _layouts(cli, "anna")["version"] == 0
    edited = cli("edit", "layout", "workbench", json.dumps(JOBS), "--user", "anna")
    assert edited.code == ExitCode.SUCCESS, edited.stderr
    assert "workbench" in edited.stdout
    assert "jobs 0,0 6x2" in edited.stdout
    assert (paths.config / "documents" / "dashboard.tinydb").is_file()
    assert _places(cli, "anna") == {"workbench": JOBS}
    refused = cli("edit", "layout", "workbench", "[{}]", "--user", "anna")
    assert refused.code == ExitCode.INPUT
    assert cli("type", "layout", "--user", "nobody").code == ExitCode.INPUT
    assert cli("del", "layout", "workbench", "--user", "anna").code == ExitCode.SUCCESS
    assert _places(cli, "anna") == {}
    cli("edit", "layout", "workbench", json.dumps(JOBS), "--user", "anna")
    dashboard = paths.config / "documents" / "dashboard.tinydb"
    assert Documents.of(dashboard).get(TABLE, document_id("anna")) is not None
    assert cli("del", "user", "anna", "--yes").code == ExitCode.SUCCESS
    assert Documents.of(dashboard).get(TABLE, document_id("anna")) is None
    assert cli("type", "layout", "--user", "anna").code == ExitCode.INPUT


def test_the_layout_travels_with_the_preferences_and_comes_back_with_a_restore(
    cli: Cli,
) -> None:
    assert cli("new", "user", "anna", stdin=PHRASE).code == ExitCode.SUCCESS
    cli("edit", "layout", "workbench", json.dumps(JOBS), "--user", "anna")
    exported = cli("export", "preference", "--user", "anna")
    assert exported.code == ExitCode.SUCCESS, exported.stderr
    document = json.loads(exported.stdout)
    assert document["documents"] == {"anna": {"layouts": {"workbench": JOBS}}}
    made = json.loads(cli("backup", "--json").stdout)
    cli("edit", "layout", "workbench", json.dumps(MOVED), "--user", "anna")
    restored = cli("restore", made["name"], "--yes")
    assert restored.code == ExitCode.SUCCESS, restored.stderr
    assert _places(cli, "anna") == {"workbench": JOBS}
    cli("del", "layout", "workbench", "--user", "anna")
    piped = io.TextIOWrapper(io.BytesIO(exported.stdout.encode()))
    imported = cli("import", "preference", "-", "--user", "anna", "--yes", stdin=piped)
    assert imported.code == ExitCode.SUCCESS, imported.stderr
    assert "layouts" in imported.stdout
    assert _places(cli, "anna") == {"workbench": JOBS}
