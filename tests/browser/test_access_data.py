"""The page "My access data" in a real browser, in a program that asks for some (SEC-05, UI-14).

Building block `user-secrets`. The template asks its users for nothing, so there the page is only
ever empty; here the program names two needs. A user adds an entry, replaces it and removes it,
each time after confirming the password; no page and no answer shows the secret again, and axe
finds nothing on the page with entries and with its form open.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, Response, expect

from asking_program import NAMES, asking_program
from browsing import (
    PASSWORD,
    Running,
    accessibility_violations,
    run,
    serving,
    set_up,
    watched,
    with_axe,
)

pytestmark = pytest.mark.heavy  # its own serve and browser, with waits that count

PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 900}
FIRST, SECOND = "the first secret of the test", "another secret of the test"


@pytest.fixture
def asking(tmp_path: Path, vue_build: None) -> Iterator[Running]:  # noqa: ARG001 - built first
    """`serve` of a program with entries in `vault.needs`."""
    paths = asking_program(tmp_path, NAMES)
    with serving(paths.config, paths.data, paths.program) as running:
        yield running


def _confirm(page: Page, title: str, action: str) -> None:
    """Confirms the dialog with the user's password."""
    dialog = page.get_by_role("dialog", name=title)
    dialog.get_by_label("Your password").fill(PASSWORD)
    dialog.get_by_role("button", name=action, exact=True).click()
    expect(dialog).to_be_hidden()


def _store(page: Page, button: str, login: str, secret: str) -> None:
    page.get_by_role("button", name=button).click()
    page.get_by_label("Login name", exact=True).fill(login)
    page.get_by_label("Password, token or key").fill(secret)
    page.get_by_role("button", name="Store", exact=True).click()
    _confirm(page, "Webmail", "Store")
    expect(page.get_by_label("Password, token or key")).to_be_hidden()  # the form is gone


def _axe_finds_nothing(page: Page) -> None:
    """Against WCAG 2.2 AA and the best practices, light, dark and on a phone."""
    page.wait_for_load_state("networkidle")
    for scheme, viewport in (("light", DESKTOP), ("dark", DESKTOP), ("light", PHONE)):
        page.emulate_media(color_scheme="dark" if scheme == "dark" else "light")
        page.set_viewport_size({"width": viewport["width"], "height": viewport["height"]})
        assert accessibility_violations(page) == [], f"{scheme} {viewport['width']}px"
    page.emulate_media(color_scheme="light")
    page.set_viewport_size({"width": DESKTOP["width"], "height": DESKTOP["height"]})


class _Shown:
    """Everything the page showed and got from the API about access data."""

    def __init__(self, page: Page) -> None:
        self._page = page
        self._answers: list[Response] = []
        self._texts: list[str] = []
        page.on("response", self._got)

    def _got(self, answer: Response) -> None:
        if "user-secret" in answer.url:
            self._answers.append(answer)

    def reload(self) -> None:
        """Keeps what is there, then loads anew: a navigation drops the answers' bodies."""
        self._page.wait_for_load_state("networkidle")
        self._texts.append(self._page.content())
        self._texts.extend(answer.text() for answer in self._answers if answer.ok)
        self._answers.clear()
        self._page.reload()

    def all(self) -> str:
        return "".join(self._texts)


def test_a_user_adds_replaces_and_removes_an_entry_and_never_sees_its_secret_again(
    browser: Browser, asking: Running
) -> None:
    pages = watched(browser, asking, reduced_motion="reduce")
    page = with_axe(next(pages))
    shown = _Shown(page)
    set_up(page, asking)
    page.goto("/app/account")
    page.get_by_role("link", name="Manage access data").click()
    row = page.get_by_role("row", name="Webmail")
    expect(row).to_contain_text("Not stored")
    expect(page.get_by_role("row", name="Photo service")).to_contain_text("Not stored")

    _store(page, "Add Webmail", "ada@example.org", FIRST)
    expect(row).to_contain_text("ada@example.org")
    expect(row.get_by_text("Stored", exact=True)).to_be_visible()
    _axe_finds_nothing(page)

    shown.reload()
    page.get_by_role("button", name="Replace Webmail").click()
    expect(page.get_by_label("Login name", exact=True)).to_have_value("ada@example.org")
    expect(page.get_by_label("Password, token or key")).to_have_value("")
    _axe_finds_nothing(page)
    page.get_by_role("button", name="Cancel", exact=True).click()
    _store(page, "Replace Webmail", "grace@example.org", SECOND)
    expect(row).to_contain_text("grace@example.org")
    expect(row).not_to_contain_text("ada@example.org")
    assert "grace@example.org" in run(asking, "dir", "user-secret", "--user", "admin")

    shown.reload()
    expect(row).to_contain_text("grace@example.org")
    shown.reload()
    everything = shown.all()
    assert "ada@example.org" in everything
    assert "grace@example.org" in everything
    assert not {secret for secret in (FIRST, SECOND) if secret in everything}

    page.get_by_role("button", name="Remove Webmail").click()
    _confirm(page, "Remove the access data", "Remove")
    expect(row).to_contain_text("Not stored")
    expect(page.get_by_role("button", name="Add Webmail")).to_be_visible()
    expect(page.get_by_role("button", name="Remove Webmail")).to_have_count(0)
    next(pages, None)
