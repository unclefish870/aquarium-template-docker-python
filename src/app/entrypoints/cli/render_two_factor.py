"""Human output of the two-factor commands (block `two-factor`)."""

from app.modules.accounts.two_factor import TwoFactorReport, TwoFactorSetup
from app.platform.i18n import Translator


def render_two_factor_setup(setup: TwoFactorSetup, t: Translator) -> list[str]:
    """`new two-factor`: the secret to type into the authenticator app, and its address.

    Args:
        setup: The result.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    return [
        t.text("accounts.two_factor_setup", user=setup.name),
        f"  {setup.secret}",
        f"  {setup.uri}",
        t.text("accounts.two_factor_next"),
    ]


def render_two_factor(report: TwoFactorReport, t: Translator) -> list[str]:
    """`edit two-factor`, `del two-factor`: the state, and the recovery codes once.

    Args:
        report: The result.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not report.enabled:
        return [t.text("accounts.two_factor_off", user=report.name)]
    lines = [t.text("accounts.two_factor_on", user=report.name)]
    if report.recovery_codes:
        lines.append(t.text("accounts.recovery_codes"))
        lines += [f"  {code}" for code in report.recovery_codes]
    return lines
