"""Two-factor sign-in through the wired program (SEC-09; block `two-factor`)."""

import base64
import time
from collections.abc import Callable

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import Requester
from app.modules.accounts.domain import two_factor as totp
from app.modules.accounts.two_factor import TwoFactorReport, TwoFactorSetup
from conftest import Run, logged

type Cli = Callable[..., Run]
ANNA = Requester("anna", admin=False)


def _start(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))


def test_an_account_sets_up_its_second_factor_and_the_terminal_removes_it(
    cli: Cli, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    cli("new", "user", "anna", stdin="a long phrase for the test\n")
    app = _start(paths)
    setup = app.actions["new_two-factor"](requester=ANNA)
    assert isinstance(setup, TwoFactorSetup)
    assert setup.qr_svg.startswith("<svg")
    secret = _decoded(setup.secret)
    code = totp.code_at(secret, totp.step_of(time.time()))
    report = app.actions["edit_two-factor"](code, requester=ANNA)
    assert isinstance(report, TwoFactorReport)
    assert len(report.recovery_codes) == totp.RECOVERY_CODES
    assert logged(events, Event.TWO_FACTOR_ENABLED) == {"user": "anna"}
    assert "two-factor" in cli("dir", "user").stdout
    assert cli("new", "two-factor").code == ExitCode.USAGE  # the terminal has no account
    removed = cli("del", "two-factor", "anna", "--yes")
    assert removed.stdout == "Two-factor sign-in is off for anna.\n"
    assert "two-factor" not in cli("dir", "user").stdout


def test_a_secret_from_another_key_counts_as_off(
    cli: Cli, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    """SEC-09: after a restore without the key, the second factor cannot be decrypted."""
    cli("new", "user", "anna", stdin="a long phrase for the test\n")
    app = _start(paths)
    setup = app.actions["new_two-factor"](requester=ANNA)
    assert isinstance(setup, TwoFactorSetup)
    secret = _decoded(setup.secret)
    app.actions["edit_two-factor"](totp.code_at(secret, totp.step_of(time.time())), requester=ANNA)
    (paths.web / "secret_key").write_text("another key " * 6)
    listed = cli("dir", "user")
    assert "two-factor" not in listed.stdout
    assert logged(events, Event.TWO_FACTOR_UNREADABLE) == {"user": "anna"}


def _decoded(text: str) -> bytes:
    return base64.b32decode(text + "=" * (-len(text) % 8))
