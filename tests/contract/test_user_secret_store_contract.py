"""The fake and the Django store of the users' secrets behave the same (QUA-09, SEC-05)."""

from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.errors import NotFoundError
from app.kernel.events import Event
from app.modules.vault import OpenedSecret, StoredSecret, UserSecretStore
from app.modules.vault.adapters.django_user_secrets import DjangoUserSecretStore
from app.platform.sealed import Sealer
from databases import core_database, live
from fakes.user_secrets import InMemoryUserSecrets

NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)


def _add_users(*names: str) -> None:
    from django.contrib.auth import get_user_model  # noqa: PLC0415 - Django is set up now

    for name in names:
        get_user_model().objects.create(username=name)


def _django(registered: list[str], key: bytes = b"k" * 50) -> DjangoUserSecretStore:
    return DjangoUserSecretStore(
        lambda: None, Sealer(lambda: key, "user-secrets"), registered.append
    )


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> UserSecretStore:
    if request.param == "fake":
        return InMemoryUserSecrets("ada", "bob")
    core_database(tmp_path / "core.sqlite", tmp_path)
    _add_users("ada", "bob")
    return _django([])


def test_an_entry_comes_back_for_its_user_alone(store: UserSecretStore) -> None:
    store.save("ada", "webmail", login="ada@example.org", secret="s3cret ", now=NOW)
    assert store.find("ada", "webmail") == StoredSecret("ada", "webmail", "ada@example.org", NOW)
    assert store.open("ada", "webmail") == OpenedSecret("ada@example.org", "s3cret ")
    assert store.find("bob", "webmail") is None
    assert store.open("bob", "webmail") is None
    assert store.secrets("bob") == ()


def test_the_entries_of_a_user_are_listed_by_name(store: UserSecretStore) -> None:
    store.save("ada", "webmail", login="a", secret="1", now=NOW)
    store.save("ada", "photos", login=None, secret="2", now=NOW)
    store.save("bob", "photos", login=None, secret="3", now=NOW)
    assert [entry.name for entry in store.secrets("ada")] == ["photos", "webmail"]


def test_a_second_save_replaces_the_entry(store: UserSecretStore) -> None:
    store.save("ada", "webmail", login="a", secret="old", now=NOW)
    store.save("ada", "webmail", login="b", secret="new", now=LATER)
    assert store.secrets("ada") == (StoredSecret("ada", "webmail", "b", LATER),)
    assert store.open("ada", "webmail") == OpenedSecret("b", "new")


def test_a_deleted_entry_is_gone_and_the_others_stay(store: UserSecretStore) -> None:
    store.save("ada", "webmail", login=None, secret="1", now=NOW)
    store.save("bob", "webmail", login=None, secret="2", now=NOW)
    assert store.delete("ada", "webmail")
    assert not store.delete("ada", "webmail")
    assert store.find("ada", "webmail") is None
    assert store.open("bob", "webmail") == OpenedSecret(None, "2")


def test_only_a_user_of_the_program_has_entries(store: UserSecretStore) -> None:
    assert store.known("ada")
    assert not store.known("eve")
    with pytest.raises(NotFoundError) as refused:
        store.save("eve", "webmail", login=None, secret="1", now=NOW)
    assert refused.value.message_key == "account_unknown"


# -- the table alone ---------------------------------------------------------------------------


@pytest.fixture
def core(tmp_path: Path) -> Path:
    core_database(tmp_path / "core.sqlite", tmp_path)
    _add_users("ada", "bob")
    return tmp_path / "core.sqlite"


def test_the_table_holds_no_secret_in_clear_text_and_the_log_masks_it(core: Path) -> None:
    registered: list[str] = []
    store = _django(registered)
    store.save("ada", "webmail", login="a", secret="geheim-4711", now=NOW)
    assert registered == ["geheim-4711"]
    with closing(live(core)) as connection:
        rows = connection.execute("SELECT * FROM user_secret").fetchall()
    assert len(rows) == 1
    assert b"geheim-4711" not in repr(rows).encode()
    fresh: list[str] = []
    assert _django(fresh).open("ada", "webmail") is not None
    assert fresh == ["geheim-4711"]


@pytest.mark.usefixtures("core")
def test_a_row_copied_to_another_user_or_entry_does_not_open() -> None:
    store = _django([])
    store.save("ada", "webmail", login=None, secret="hers", now=NOW)
    store.save("bob", "webmail", login=None, secret="his", now=NOW)
    store.save("ada", "photos", login=None, secret="pictures", now=NOW)
    from django.apps import apps  # noqa: PLC0415 - Django is set up now

    rows = apps.get_model("vault", "UserSecret").objects
    sealed = rows.get(user__username="ada", name="webmail").sealed_secret
    rows.exclude(user__username="ada", name="webmail").update(sealed_secret=sealed)
    assert store.open("bob", "webmail") is None
    assert store.open("ada", "photos") is None
    assert store.open("ada", "webmail") == OpenedSecret(None, "hers")


@pytest.mark.usefixtures("core")
def test_without_its_key_an_entry_is_listed_as_unreadable_and_logged(
    events: pytest.LogCaptureFixture,
) -> None:
    _django([]).save("ada", "webmail", login="a", secret="hers", now=NOW)
    other = _django([], key=b"x" * 50)
    assert other.open("ada", "webmail") is None
    assert other.secrets("ada") == (StoredSecret("ada", "webmail", "a", NOW, readable=False),)
    logged = [r for r in events.records if r.msg == Event.USER_SECRET_UNREADABLE]
    assert logged
    assert (vars(logged[0])["user"], vars(logged[0])["user_secret"]) == ("ada", "webmail")


@pytest.mark.usefixtures("core")
def test_a_deleted_user_takes_their_entries_along() -> None:
    store = _django([])
    store.save("ada", "webmail", login=None, secret="1", now=NOW)
    store.save("bob", "webmail", login=None, secret="2", now=NOW)
    from django.contrib.auth import get_user_model  # noqa: PLC0415 - Django is set up now

    get_user_model().objects.get(username="ada").delete()
    assert store.secrets("ada") == ()
    assert store.open("bob", "webmail") == OpenedSecret(None, "2")
