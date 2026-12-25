"""Texts from i18n (UI-15) and the secrets reader (SEC-05)."""

import json
import logging
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError, InvocationError
from app.kernel.events import Event
from app.platform.i18n import Translator, fill, load_texts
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


FILES = "{count, plural, one {# file} other {# files}}"


@pytest.mark.parametrize(("count", "shown"), [(0, "0 files"), (1, "1 file"), (2, "2 files")])
def test_a_counted_word_takes_the_form_of_its_number(count: int, shown: str) -> None:
    """UI-15: ICU's plural forms, `#` for the number; 1 is `one` in English and German."""
    assert fill(FILES, {"count": count}) == shown


def test_an_exact_number_wins_over_the_category_and_other_takes_the_rest() -> None:
    text = "{n, plural, =0 {nothing} one {# thing} other {# things}}"
    assert [fill(text, {"n": n}) for n in (0, 1, 2)] == ["nothing", "1 thing", "2 things"]
    assert fill(text, {"n": 1.0}).endswith(" thing")  # a whole number as float, as JSON gives it
    assert fill(text, {"n": "?"}) == "? things"  # no number: other
    assert fill(text, {"n": True}) == "True things"  # yes/no counts nothing


def test_several_counted_numbers_and_placeholders_in_one_text() -> None:
    text = (
        "{who}: {queue, plural, one {# change waits} other {# changes wait}}, "
        "{freezes, plural, one {# freeze} other {# freezes}}"
    )
    assert fill(text, {"who": "Steward", "queue": 1, "freezes": 3}) == (
        "Steward: 1 change waits, 3 freezes"
    )
    assert Translator({"en": {"k": FILES}}, "en").text("k", count=1) == "1 file"


@pytest.mark.parametrize(
    "broken",
    [
        "{n, plural, one {# file}}",
        "{n, plural, one {# file} other {# files}",
        "{n, plural, other {x",
    ],
)
def test_a_plural_block_without_other_or_unclosed_is_refused(broken: str) -> None:
    with pytest.raises(ValueError, match="plural"):
        fill(broken, {"n": 1})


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
