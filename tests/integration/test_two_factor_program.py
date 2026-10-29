"""Two-factor sign-in through the wired program (SEC-09; block `two-factor`)."""

import base64
import re
import time
from collections.abc import Callable

import pytest

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web.protection import LoginThrottle
from app.entrypoints.web.throttle_store import DatabaseThrottleStore
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.requester import Requester
from app.modules.accounts.domain import two_factor as totp
from app.modules.accounts.two_factor import TwoFactorReport, TwoFactorSetup
from conftest import Run, logged
from web_client import Web, WebFactory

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


def _enable(browser: Web, name: str = "anna") -> tuple[bytes, tuple[str, ...]]:
    """Switches the account's second factor on; returns its secret and recovery codes."""
    own = Requester(name, admin=True)
    setup = browser.site.app.actions["new_two-factor"](requester=own)
    assert isinstance(setup, TwoFactorSetup)
    secret = _decoded(setup.secret)
    report = browser.site.app.actions["edit_two-factor"](_code(secret), requester=own)
    assert isinstance(report, TwoFactorReport)
    return secret, report.recovery_codes


def _code(secret: bytes, later: int = 0) -> str:
    """The code of now or of a later step; the one that switched the factor on counts no more."""
    return totp.code_at(secret, totp.step_of(time.time()) + later)


def test_an_account_with_a_second_factor_signs_in_with_its_code(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    browser = web()
    secret, _ = _enable(browser)
    clock = [1000.0]
    browser.site.throttle = LoginThrottle(DatabaseThrottleStore(), clock=lambda: clock[0])
    first = browser.sign_in()
    assert first.status_code == 200
    assert '<input type="hidden" name="step" value="code">' in first.text
    assert browser.client.get("/status").status_code == 302  # not signed in yet
    assert browser.post("/login", {"step": "code", "code": "000000"}).status_code == 401
    assert logged(events, Event.LOGIN_FAILED) == {"client": "127.0.0.1", "form": "second_factor"}
    # The right password again does not start the wrong codes' count anew.
    clock[0] += 10
    browser.sign_in()
    browser.post("/login", {"step": "code", "code": "000000"})
    clock[0] += 1
    assert browser.site.throttle.wait("127.0.0.1") == 1  # the second failure waits 2 s
    clock[0] += 100
    browser.sign_in()
    signed_in = browser.post("/login", {"step": "code", "code": _code(secret, later=1)})
    assert signed_in["Location"] == "/app/"
    assert logged(events, Event.LOGIN_SUCCEEDED) == {"client": "127.0.0.1", "user": "anna"}
    assert browser.client.get("/status").status_code == 200


def test_a_recovery_code_signs_in_once(web: WebFactory, events: pytest.LogCaptureFixture) -> None:
    browser = web()
    _, codes = _enable(browser)
    browser.sign_in()
    assert browser.post("/login", {"step": "code", "code": codes[0].upper()}).status_code == 302
    assert logged(events, Event.RECOVERY_CODE_USED) == {"user": "anna", "left": 9}
    other = browser.browser()
    other.sign_in()
    assert other.post("/login", {"step": "code", "code": codes[0]}).status_code == 401


def test_the_second_step_waits_only_a_few_minutes(web: WebFactory) -> None:
    browser = web()
    from app.entrypoints.web.sign_in import PENDING_SECONDS  # noqa: PLC0415 - after setup

    secret, _ = _enable(browser)
    assert browser.post("/login", {"step": "code", "code": _code(secret)}).status_code == 401
    browser.sign_in()
    session = browser.client.session
    pending = session["aquarium_sign_in"]
    late_at = pending["at"] - PENDING_SECONDS - 1
    session["aquarium_sign_in"] = {**pending, "at": late_at, "next": "/app/events"}
    session.save()
    late = browser.post("/login", {"step": "code", "code": _code(secret, later=1)})
    assert late.status_code == 401
    assert "The sign-in took too long." in late.text
    assert 'name="password"' in late.text
    # Signing in again still goes where the first sign-in was going.
    assert '<input type="hidden" name="next" value="/app/events">' in late.text
    assert browser.client.get("/status").status_code == 302


def test_an_administrator_sets_it_up_at_the_sign_in_when_it_is_required(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    """SEC-09 with `web.two_factor_admins`: no session before the second factor is on."""
    browser = web(accounts=("anna", "ben"), two_factor_admins=True)
    assert browser.browser().sign_in("ben")["Location"] == "/app/"  # no administrator
    first = browser.sign_in()
    assert first.status_code == 200
    assert '<svg viewBox="0 0 ' in first.text
    found = re.search(r"<p><code>([A-Z2-7]+)</code></p>", first.text)
    assert found
    secret = _decoded(found[1])
    assert browser.client.get("/status").status_code == 302
    htmx = {"HTTP_HX_REQUEST": "true"}
    wrong = browser.post("/login", {"step": "enroll", "code": "000000"}, **htmx)
    assert wrong.status_code == 401
    assert ('<form id="enroll-code"' in wrong.text, "<svg viewBox" in wrong.text) == (True, False)
    assert logged(events, Event.LOGIN_FAILED)["form"] == "two_factor_setup"
    browser.site.throttle.succeeded("127.0.0.1")
    right = browser.post("/login", {"step": "enroll", "code": _code(secret)}, **htmx)
    assert (right.status_code, right["HX-Retarget"], right["HX-Reselect"]) == (
        200,
        "#sign-in",
        "#sign-in",
    )
    assert right.text.count("<li><code>") == totp.RECOVERY_CODES
    assert browser.client.get("/status").status_code == 200
    assert logged(events, Event.TWO_FACTOR_ENABLED) == {"user": "anna"}
    later = browser.browser().sign_in()
    assert '<input type="hidden" name="step" value="code">' in later.text
