"""Two-factor sign-in: TOTP after RFC 6238, recovery codes, use cases (SEC-09, `two-factor`)."""

import base64
from dataclasses import replace

import pytest
import segno
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import DomainError, InvocationError, NotAllowedError
from app.kernel.requester import TERMINAL, Requester
from app.modules.accounts.domain import two_factor as totp
from app.modules.accounts.two_factor import (
    BeginTwoFactor,
    CheckSecondFactor,
    ConfirmTwoFactor,
    RemoveTwoFactor,
    SecondFactor,
)
from app.platform import qr
from fakes.accounts import InMemoryAccountStore

# RFC 6238, appendix B: the SHA-1 secret and its eight-digit codes; six digits are their end.
RFC_SECRET = b"12345678901234567890"
RFC_CODES = {
    59: "94287082",
    1111111109: "07081804",
    1111111111: "14050471",
    1234567890: "89005924",
    2000000000: "69279037",
    20000000000: "65353130",
}
ANNA = Requester("anna", "operate", frozenset(), session="s")
NOW = 1_800_000_000.0


@pytest.mark.parametrize(("seconds", "code"), sorted(RFC_CODES.items()))
def test_the_codes_are_those_of_rfc_6238(seconds: int, code: str) -> None:
    assert totp.code_at(RFC_SECRET, totp.step_of(seconds)) == code[-6:]


def test_a_code_counts_one_step_early_or_late_and_never_twice() -> None:
    step = totp.step_of(NOW)
    for offset in (-1, 0, 1):
        code = totp.code_at(RFC_SECRET, step + offset)
        assert totp.matching_step(RFC_SECRET, code, NOW, last_used=0) == step + offset
    late = totp.code_at(RFC_SECRET, step - 2)
    assert totp.matching_step(RFC_SECRET, late, NOW, last_used=0) is None
    used = totp.code_at(RFC_SECRET, step)
    assert totp.matching_step(RFC_SECRET, used, NOW, last_used=step) is None
    assert totp.matching_step(RFC_SECRET, used[:3] + " " + used[3:], NOW, last_used=0) == step


@given(st.text(max_size=8))
def test_anything_else_is_no_code(text: str) -> None:
    valid = {totp.code_at(RFC_SECRET, totp.step_of(NOW) + n) for n in (-1, 0, 1)}
    if "".join(text.split()) not in valid:
        assert totp.matching_step(RFC_SECRET, text, NOW, last_used=0) is None


def test_the_address_is_what_authenticator_apps_read() -> None:
    encoded = totp.base32(RFC_SECRET)
    assert base64.b32decode(encoded) == RFC_SECRET  # 20 bytes: 32 characters, no padding
    uri = totp.otpauth_uri("my prog", "anna@home", RFC_SECRET)
    assert uri == f"otpauth://totp/my%20prog%3Aanna%40home?secret={encoded}&issuer=my+prog&digits=6"


def test_recovery_codes_are_random_and_compared_loosely() -> None:
    codes = totp.new_recovery_codes()
    assert len(set(codes)) == totp.RECOVERY_CODES
    assert all(len(code) == 9 and code[4] == "-" for code in codes)
    assert totp.recovery_hash(codes[0]) == totp.recovery_hash(codes[0].upper().replace("-", " "))


class Factors:
    """The second factors in memory."""

    def __init__(self) -> None:
        self.stored: dict[str, SecondFactor] = {}

    def get(self, name: str) -> SecondFactor | None:
        return self.stored.get(name)

    def begin(self, name: str, secret: bytes) -> None:
        self.stored[name] = SecondFactor(secret, False, 0, frozenset())

    def enable(self, name: str, step: int, recovery: frozenset[str]) -> None:
        self.stored[name] = replace(
            self.stored[name], enabled=True, last_step=step, recovery=recovery
        )

    def used(self, name: str, step: int | None = None, recovery: str | None = None) -> bool:
        current = self.stored[name]
        if step is not None and step <= current.last_step:
            return False
        if recovery is not None and recovery not in current.recovery:
            return False
        self.stored[name] = replace(
            current,
            last_step=current.last_step if step is None else step,
            recovery=current.recovery - {recovery} if recovery else current.recovery,
        )
        return True

    def remove(self, name: str) -> None:
        self.stored.pop(name, None)


@pytest.fixture
def accounts() -> InMemoryAccountStore:
    store = InMemoryAccountStore()
    store.create("anna", "anna's long phrase", role="operate")
    store.create("root", "root's long phrase", role="admin")
    return store


def _set_up(accounts: InMemoryAccountStore, factors: Factors) -> tuple[bytes, tuple[str, ...]]:
    setup = BeginTwoFactor(accounts, factors, "myprog", lambda uri: (len(uri), "M0 0h1v1h-1z"))(
        requester=ANNA
    )
    assert (setup.qr_side, setup.qr_path) == (len(setup.uri), "M0 0h1v1h-1z")
    secret = factors.stored["anna"].secret
    assert setup.secret == totp.base32(secret)
    code = totp.code_at(secret, totp.step_of(NOW))
    report = ConfirmTwoFactor(factors, lambda: NOW)(code, requester=ANNA)
    assert report.enabled
    return secret, report.recovery_codes


def test_setting_up_takes_the_first_code_and_gives_recovery_codes(
    accounts: InMemoryAccountStore,
) -> None:
    factors = Factors()
    _, codes = _set_up(accounts, factors)
    assert len(codes) == totp.RECOVERY_CODES
    assert factors.stored["anna"].recovery == frozenset(totp.recovery_hash(c) for c in codes)
    with pytest.raises(DomainError) as again:
        BeginTwoFactor(accounts, factors, "myprog", lambda _uri: (1, ""))(requester=ANNA)
    assert again.value.message_key == "two_factor_enabled"


def test_a_wrong_first_code_switches_nothing_on(accounts: InMemoryAccountStore) -> None:
    factors = Factors()
    confirm = ConfirmTwoFactor(factors, lambda: NOW)
    with pytest.raises(DomainError) as not_started:
        confirm("123456", requester=ANNA)
    assert not_started.value.message_key == "two_factor_not_started"
    BeginTwoFactor(accounts, factors, "myprog", lambda _uri: (1, ""))(requester=ANNA)
    secret, step = factors.stored["anna"].secret, totp.step_of(NOW)
    valid = {totp.code_at(secret, step + n) for n in (-1, 0, 1)}
    wrong_code = next(c for c in ("000000", "111111", "222222", "333333") if c not in valid)
    with pytest.raises(DomainError) as wrong:
        confirm(wrong_code, requester=ANNA)
    assert wrong.value.message_key == "two_factor_code_wrong"
    assert not factors.stored["anna"].enabled


def test_the_sign_in_takes_a_code_once_and_each_recovery_code_once(
    accounts: InMemoryAccountStore,
) -> None:
    factors = Factors()
    secret, codes = _set_up(accounts, factors)
    later = NOW + totp.STEP_SECONDS
    check = CheckSecondFactor(factors, lambda: later)
    assert check.required("anna")
    assert not check.required("root")
    code = totp.code_at(secret, totp.step_of(later))
    assert check("anna", code)
    assert not check("anna", code)  # replayed
    assert check("anna", codes[3].upper())
    assert not check("anna", codes[3])
    assert len(factors.stored["anna"].recovery) == totp.RECOVERY_CODES - 1
    assert not check("root", code)


def test_the_terminal_and_administrators_switch_off_another_accounts_factor(
    accounts: InMemoryAccountStore,
) -> None:
    factors = Factors()
    _set_up(accounts, factors)
    remove = RemoveTwoFactor(accounts, factors)
    with pytest.raises(NotAllowedError):
        remove("anna", requester=Requester("ben", "operate", frozenset()))
    with pytest.raises(InvocationError):
        remove(requester=TERMINAL)
    assert remove("anna", requester=TERMINAL, dry_run=True).enabled
    assert "anna" in factors.stored
    assert not remove("anna", requester=TERMINAL).enabled
    with pytest.raises(DomainError) as off:
        remove("anna", requester=ANNA)
    assert off.value.message_key == "two_factor_off"


def test_the_terminal_sets_up_nothing_of_its_own(accounts: InMemoryAccountStore) -> None:
    with pytest.raises(InvocationError) as refused:
        BeginTwoFactor(accounts, Factors(), "myprog", lambda _uri: (1, ""))(requester=TERMINAL)
    assert refused.value.message_key == "two_factor_own_account"


def test_the_qr_code_reaches_a_template_as_numbers_only() -> None:
    """The sign-in page draws the code itself, so that no markup is marked safe (SEC-08)."""
    side, dark = qr.path("otpauth://totp/aquarium:anna?secret=ABC")
    modules = [
        list(row)
        for row in segno.make("otpauth://totp/aquarium:anna?secret=ABC", error="m").matrix_iter(
            border=qr.BORDER
        )
    ]
    assert side == len(modules) == len(modules[0])
    assert dark.count("M") == sum(map(sum, modules))
    assert set(dark) <= set("0123456789 Mhvz-")
