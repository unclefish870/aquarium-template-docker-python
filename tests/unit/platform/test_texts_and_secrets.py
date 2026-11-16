"""Texts from i18n (UI-15) and the secrets reader (SEC-05)."""

import json
import logging
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError, InvocationError
from app.kernel.events import Event
from app.platform.i18n import Translator, load_texts
from app.platform.secrets import SecretRegistry, SecretsReader

TEXTS = {
    "en": {"a.b": "Hello {name}", "key": "{key} and {language}"},
    "de": {"a.b": "Hallo {name}"},
}


def test_texts_are_looked_up_by_dotted_key() -> None:
    t = Translator(TEXTS, "de")
    assert t.text("a.b", name="Anna") == "Hallo Anna"
    assert t.text_in("en", "a.b", name="Anna") == "Hello Anna"
    assert t.with_language("en").text("a.b", name="Anna") == "Hello Anna"
    assert t.languages == ("de", "en")
    assert t.has("a.b") is True
    assert t.has("a") is False


def test_placeholders_may_share_names_with_parameters() -> None:
    assert Translator(TEXTS, "en").text("key", key="k", language="l") == "k and l"


def test_an_unknown_language_is_rejected() -> None:
    with pytest.raises(InvocationError) as raised:
        Translator(TEXTS, "fr")
    assert raised.value.params == {"language": "fr", "available": "de, en"}


def test_text_files_are_flattened(tmp_path: Path) -> None:
    (tmp_path / "en.json").write_text(
        json.dumps({"a": {"b": "x", "c": {"d": "y"}}}), encoding="utf-8"
    )
    (tmp_path / "de.json").write_text(json.dumps({"a": {"b": "ü"}}), encoding="utf-8")
    assert load_texts(tmp_path) == {"de": {"a.b": "ü"}, "en": {"a.b": "x", "a.c.d": "y"}}


def test_a_text_that_is_no_string_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "en.json").write_text(json.dumps({"a": {"b": 1}}), encoding="utf-8")
    with pytest.raises(ConfigError) as raised:
        load_texts(tmp_path)
    assert raised.value.params["key"] == "a.b"


def test_english_texts_are_required(tmp_path: Path) -> None:
    (tmp_path / "de.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ConfigError) as raised:
        load_texts(tmp_path)
    assert raised.value.message_key == "config_missing"


@pytest.fixture
def registry() -> SecretRegistry:
    return SecretRegistry()


def test_a_docker_secret_is_read_from_its_file(tmp_path: Path, registry: SecretRegistry) -> None:
    (tmp_path / "api_token").write_text("s3cret\n", encoding="utf-8")
    assert SecretsReader(tmp_path, {}, registry).read("api_token") == "s3cret"
    assert registry.values() == {"s3cret"}


def test_the_file_named_in_the_variable_wins(tmp_path: Path, registry: SecretRegistry) -> None:
    (tmp_path / "api_token").write_text("from folder", encoding="utf-8")
    (tmp_path / "elsewhere").write_text("from variable\r\n", encoding="utf-8")
    environ = {"API_TOKEN_FILE": str(tmp_path / "elsewhere"), "API_TOKEN": "plain"}
    assert SecretsReader(tmp_path, environ, registry).read("api_token") == "from variable"


def test_an_empty_secret_file_is_used_as_it_is(tmp_path: Path, registry: SecretRegistry) -> None:
    (tmp_path / "api_token").write_text("", encoding="utf-8")
    assert SecretsReader(tmp_path, {"API_TOKEN": "plain"}, registry).read("api_token") == ""


def test_the_plain_variable_is_a_logged_fallback(
    tmp_path: Path, registry: SecretRegistry, events: pytest.LogCaptureFixture
) -> None:
    assert SecretsReader(tmp_path, {"API_TOKEN": "plain"}, registry).read("api_token") == "plain"
    assert registry.values() == {"plain"}
    record = events.records[-1]
    assert (record.msg, record.levelno, vars(record)["variable"]) == (
        Event.SECRET_FROM_ENVIRONMENT,
        logging.WARNING,
        "API_TOKEN",
    )


def test_a_variable_the_caller_allows_is_read_without_a_warning(
    tmp_path: Path, registry: SecretRegistry, events: pytest.LogCaptureFixture
) -> None:
    reader = SecretsReader(tmp_path, {"API_TOKEN": "plain"}, registry)
    assert reader.read("api_token", variable_allowed=True) == "plain"
    assert registry.values() == {"plain"}
    assert Event.SECRET_FROM_ENVIRONMENT not in [record.msg for record in events.records]


def test_a_missing_secret_is_none(tmp_path: Path, registry: SecretRegistry) -> None:
    assert SecretsReader(tmp_path, {}, registry).read("api_token") is None
    assert registry.values() == frozenset()


@pytest.mark.parametrize("allowed", [False, True])
def test_an_empty_variable_is_no_secret(
    tmp_path: Path, registry: SecretRegistry, events: pytest.LogCaptureFixture, allowed: bool
) -> None:
    """A field left empty in a NAS's form: never an empty password, and nothing to warn about."""
    reader = SecretsReader(tmp_path, {"API_TOKEN": ""}, registry)
    assert reader.read("api_token", variable_allowed=allowed) is None
    assert registry.values() == frozenset()
    assert Event.SECRET_FROM_ENVIRONMENT not in [record.msg for record in events.records]


def test_a_named_file_that_is_missing_is_an_error(tmp_path: Path, registry: SecretRegistry) -> None:
    with pytest.raises(ConfigError) as raised:
        SecretsReader(tmp_path, {"API_TOKEN_FILE": "/run/secrets/none"}, registry).read("api_token")
    assert raised.value.params == {"file": "/run/secrets/none"}


def test_an_unreadable_secret_is_an_error(tmp_path: Path, registry: SecretRegistry) -> None:
    (tmp_path / "api_token").mkdir()
    with pytest.raises(ConfigError):
        SecretsReader(tmp_path, {}, registry).read("api_token")
