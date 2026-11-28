"""Encrypted backups through the wired program (building block `backup-encryption`, BAK-07)."""

import io
import json
import shutil
from pathlib import Path

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Terminal
from app.entrypoints.cli.run import main
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from conftest import ROOT, Run


@pytest.fixture
def program(tmp_path: Path) -> AppPaths:
    """A copy of the program with `backup.encrypt: true` and the password as a Docker secret."""
    folder = tmp_path / "app"
    for name in ("config", "reference"):
        shutil.copytree(ROOT / name, folder / name, ignore=shutil.ignore_patterns("*.sqlite"))
    shutil.copy(ROOT / "pyproject.toml", folder)
    (folder / ".git").mkdir()  # the dev container builds the reference database
    config = folder / "config" / "backend" / "app_config.yaml"
    text = config.read_text(encoding="utf-8")
    config.write_text(text.replace("encrypt: false", "encrypt: true"), encoding="utf-8")
    for name in ("config", "data", "secrets"):
        (tmp_path / name).mkdir()
    (tmp_path / "secrets" / "backup_password").write_text("geheim\n", encoding="utf-8")
    return AppPaths(folder, tmp_path / "config", tmp_path / "data", tmp_path / "secrets")


def _run(paths: AppPaths, *argv: str) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = main(list(argv), Bootstrap(paths, {}), Terminal(io.StringIO(), stdout, stderr))
    return Run(code, stdout.getvalue(), stderr.getvalue())


def test_an_encrypted_backup_verifies_and_restores(program: AppPaths) -> None:
    _run(program, "set", "ui.theme", "dark")
    made = _run(program, "backup", "--json")
    assert made.code == ExitCode.SUCCESS, made.stderr
    name = json.loads(made.stdout)["name"]
    assert name.endswith(".tar.gz.enc")
    blob = (program.backups / name).read_bytes()
    assert blob.startswith(b"AQBK")
    assert b"manifest.json" not in blob
    assert _run(program, "verify", name).code == ExitCode.SUCCESS
    _run(program, "set", "ui.theme", "system")
    assert _run(program, "restore", name, "--yes").code == ExitCode.SUCCESS
    assert (
        json.loads(_run(program, "set", "ui.theme", "--json").stdout)["entries"][0]["value"]
        == "dark"
    )


def test_a_wrong_or_missing_password_is_reported(program: AppPaths) -> None:
    name = json.loads(_run(program, "backup", "--json").stdout)["name"]
    secret = program.secrets / "backup_password"
    secret.write_text("falsch\n", encoding="utf-8")
    run = _run(program, "verify", name)
    assert run.code == ExitCode.INPUT
    assert "password" in run.stderr
    _run(program, "set", "ui.theme", "dark")
    run = _run(program, "restore", name, "--yes")
    assert run.code == ExitCode.INPUT
    # nothing was replaced
    assert (
        json.loads(_run(program, "set", "ui.theme", "--json").stdout)["entries"][0]["value"]
        == "dark"
    )
    secret.unlink()
    run = _run(program, "restore", name, "--yes", "--lang", "en")
    assert run.code == ExitCode.CONFIGURATION
    assert "backup_password is missing" in run.stderr
