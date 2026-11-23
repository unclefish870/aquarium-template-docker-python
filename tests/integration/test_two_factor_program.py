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
from app.kernel.requester import TERMINAL, Requester
from app.modules.accounts import AccountReport
from app.modules.accounts.domain import two_factor as totp
from app.modules.accounts.two_factor import TwoFactorReport, TwoFactorSetup
from conftest import Run, logged
from web_client import Web, WebFactory, account_model

type Cli = Callable[..., Run]
ANNA = Requester("anna", "operate", frozenset())

# The second step of the sign-in island and the setup an administrator must do (sign_in.py).
CODE_STEP = "/api/v1/sign-in/code"
ENROLL_STEP = "/api/v1/sign-in/enroll"


def _start(paths: AppPaths) -> Application:
    return Bootstrap(paths, {}).start(StartOptions(None, None, check_volume=False))


def test_an_account_sets_up_its_second_factor_and_the_terminal_removes_it(
    cli: Cli, paths: AppPaths, events: pytest.LogCaptureFixture
) -> None:
    cli("new", "user", "anna", stdin="a long phrase for the test\n")
    app = _start(paths)
    setup = app.actions["new_two-factor"](requester=ANNA)
    assert isinstance(setup, TwoFactorSetup)
    assert setup.qr_side > 21  # with the quiet zone
    assert re.fullmatch(r"(M\d+ \d+h1v1h-1z)+", setup.qr_path)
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
    """Switches the user's second factor on; returns its secret and recovery codes."""
    own = Requester(name, "admin")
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
    first = browser.sign_in(next="/app/jobs")
    assert (first.status_code, first.json()["step"]) == (200, "code")
    assert browser.client.get("/app/").status_code == 302  # not signed in yet
    wrong = browser.call(CODE_STEP, {"code": "000000"})
    assert (wrong.status_code, wrong.json()["error"]["argument"]) == (401, "code")
    assert logged(events, Event.LOGIN_FAILED) == {"client": "127.0.0.1", "form": "second_factor"}
    # The right password again does not start the wrong codes' count anew.
    clock[0] += 10
    browser.sign_in()
    browser.call(CODE_STEP, {"code": "000000"})
    clock[0] += 1
    assert browser.site.throttle.wait("127.0.0.1") == 1  # the second failure waits 2 s
    clock[0] += 100
    browser.sign_in(next="/app/jobs")
    signed_in = browser.call(CODE_STEP, {"code": _code(secret, later=1)})
    assert signed_in.json()["step"] == "done"
    assert signed_in.json()["next"] == "/app/jobs"
    assert logged(events, Event.LOGIN_SUCCEEDED) == {"client": "127.0.0.1", "user": "anna"}
    assert browser.client.get("/app/").status_code == 200
    assert browser.client.get("/api/v1/session").json()["account"]["two_factor"] is True


def test_a_recovery_code_signs_in_once(web: WebFactory, events: pytest.LogCaptureFixture) -> None:
    browser = web()
    _, codes = _enable(browser)
    browser.sign_in()
    assert browser.call(CODE_STEP, {"code": codes[0].upper()}).json()["step"] == "done"
    assert logged(events, Event.RECOVERY_CODE_USED) == {"user": "anna", "left": 9}
    other = browser.browser()
    other.sign_in()
    assert other.call(CODE_STEP, {"code": codes[0]}).status_code == 401


def test_the_second_step_waits_only_a_few_minutes(web: WebFactory) -> None:
    browser = web()
    from app.entrypoints.web.sign_in import PENDING_SECONDS  # noqa: PLC0415 - after setup

    secret, _ = _enable(browser)
    without = browser.call(CODE_STEP, {"code": _code(secret)})
    assert (without.status_code, without.json()["error"]["argument"]) == (401, None)
    browser.sign_in()
    session = browser.client.session
    pending = session["aquarium_sign_in"]
    session["aquarium_sign_in"] = {**pending, "at": pending["at"] - PENDING_SECONDS - 1}
    session.save()
    late = browser.call(CODE_STEP, {"code": _code(secret, later=1)})
    error = late.json()["error"]
    assert (late.status_code, error["argument"]) == (401, None)
    assert error["message"] == "The sign-in took too long. Start again with your password."
    assert browser.client.get("/app/").status_code == 302


def test_the_second_step_outlasts_a_small_step_of_the_clock_back(web: WebFactory) -> None:
    browser = web()
    from app.entrypoints.web.accounts import CLOCK_STEP_SECONDS  # noqa: PLC0415 - after setup

    secret, _ = _enable(browser)
    for step, status in ((CLOCK_STEP_SECONDS + 5, 401), (30, 200)):  # the clock went back
        browser.sign_in()
        session = browser.client.session
        pending = session["aquarium_sign_in"]
        session["aquarium_sign_in"] = {**pending, "at": pending["at"] + step}
        session.save()
        assert browser.call(CODE_STEP, {"code": _code(secret, later=1)}).status_code == status


def test_the_second_step_takes_the_account_as_every_request_does(web: WebFactory) -> None:
    """DAT-18: from the process's cache per version of the accounts, never past it."""
    browser = web(accounts=("anna", "ben"))
    secret, codes = _enable(browser)
    other = browser.browser()
    other.sign_in()
    assert other.call(CODE_STEP, {"code": codes[0]}).json()["step"] == "done"
    assert other.client.get("/app/").status_code == 200  # the cache holds anna's account now
    browser.sign_in()
    account_model().objects.filter(username="anna").update(is_active=False)
    browser.site.call(
        AccountReport, "edit_user", "ben", role="read", requester=TERMINAL, confirmed=True
    )  # any change of an account raises the version the cache follows
    off = browser.call(CODE_STEP, {"code": _code(secret, later=1)})
    assert (off.status_code, off.json()["error"]["argument"]) == (401, None)
    assert browser.client.get("/app/").status_code == 302


def test_the_second_step_takes_only_the_backend_of_the_program(web: WebFactory) -> None:
    browser = web()
    secret, _ = _enable(browser)
    browser.sign_in()
    session = browser.client.session
    pending = session["aquarium_sign_in"]
    backend = "django.contrib.auth.backends.ModelBackend"
    session["aquarium_sign_in"] = {**pending, "backend": backend}
    session.save()
    assert browser.call(CODE_STEP, {"code": _code(secret, later=1)}).status_code == 401
    assert browser.client.get("/app/").status_code == 302


def test_an_administrator_sets_it_up_at_the_sign_in_when_it_is_required(
    web: WebFactory, events: pytest.LogCaptureFixture
) -> None:
    """SEC-09 with `web.two_factor_admins`: no session before the second factor is on."""
    browser = web(accounts=("anna", "ben"), two_factor_admins=True)
    assert browser.browser().sign_in("ben").json()["step"] == "done"  # no administrator
    first = browser.sign_in().json()
    assert first["step"] == "enroll"
    assert first["qr"]["side"] > 20
    assert first["qr"]["path"].startswith("M")
    secret = _decoded(first["secret"])
    assert browser.client.get("/app/").status_code == 302
    wrong = browser.call(ENROLL_STEP, {"code": "000000"})
    assert (wrong.status_code, wrong.json()["error"]["argument"]) == (401, "code")
    assert logged(events, Event.LOGIN_FAILED)["form"] == "two_factor_setup"
    browser.site.throttle.succeeded("127.0.0.1")
    right = browser.call(ENROLL_STEP, {"code": _code(secret)}).json()
    assert (right["step"], len(right["recovery_codes"])) == ("recovery", totp.RECOVERY_CODES)
    assert browser.client.get("/app/").status_code == 200
    assert logged(events, Event.TWO_FACTOR_ENABLED) == {"user": "anna"}
    later = browser.browser().sign_in()
    assert later.json()["step"] == "code"
