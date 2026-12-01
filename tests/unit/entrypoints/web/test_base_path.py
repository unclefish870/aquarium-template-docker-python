"""The program under a path of its host name behind a reverse proxy (SEC-07): `web.base_path`."""

from collections.abc import Iterable
from typing import Any

import pytest

from app.entrypoints.web.base_path import (
    base_path,
    below,
    refuse_taken,
    split,
    wsgi_under_base_path,
)
from app.kernel.errors import SettingsError

BASE = "/aquarium"


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("", ""),
        ("  ", ""),
        ("/", ""),
        ("/aquarium", "/aquarium"),
        ("aquarium", "/aquarium"),
        ("/aquarium/", "/aquarium"),
        (" /tools/aquarium-2.v1~x_y ", "/tools/aquarium-2.v1~x_y"),
    ],
)
def test_the_base_path_is_kept_with_a_leading_slash_and_none_at_its_end(
    given: str, kept: str
) -> None:
    assert base_path(given) == kept


@pytest.mark.parametrize(
    "given", ["/a//b", "/a/./b", "/../a", "/a b", "/a%2Fb", "/ä", "/a?b", "/a#b", "/a;b"]
)
def test_a_base_path_with_another_character_or_an_empty_or_dot_segment_is_refused(
    given: str,
) -> None:
    with pytest.raises(SettingsError) as raised:
        base_path(given)
    assert raised.value.message_key == "setting_invalid"


def test_the_first_segment_of_the_base_path_is_never_one_of_the_program_s_own_addresses() -> None:
    own = ("app", "api", "static", ".well-known", "health")
    refuse_taken("/aquarium", own)
    refuse_taken("/tools/app", own)  # only the first segment meets the program's addresses
    refuse_taken("", own)
    for taken in ("/app", "/api/x", "/static", "/.well-known", "/health"):
        with pytest.raises(SettingsError) as raised:
            refuse_taken(taken, own)
        assert raised.value.message_key == "setting_invalid"


@pytest.mark.parametrize(
    ("path", "parts"),
    [
        ("/aquarium/app/jobs", ("/aquarium", "/app/jobs")),
        ("/aquarium/", ("/aquarium", "/")),
        ("/aquarium", ("/aquarium", "")),
        ("/aquarium/api/v1/uploads/x", ("/aquarium", "/api/v1/uploads/x")),
        # RFC 8414 and RFC 9728: the root form becomes the form below the path
        (
            "/.well-known/oauth-authorization-server/aquarium",
            ("/aquarium", "/.well-known/oauth-authorization-server"),
        ),
        (
            "/.well-known/oauth-protected-resource/aquarium",
            ("/aquarium", "/.well-known/oauth-protected-resource"),
        ),
        (
            "/.well-known/oauth-protected-resource/aquarium/mcp",
            ("/aquarium", "/.well-known/oauth-protected-resource/mcp"),
        ),
    ],
)
def test_a_path_below_the_base_path_moves_it_into_the_script_name(
    path: str, parts: tuple[str, str]
) -> None:
    assert split(BASE, path) == parts


@pytest.mark.parametrize(
    "path",
    [
        "/health",  # Docker's health check, at the container
        "/app/",  # directly in the home network
        "/",
        "/aquariumx/app/",  # whole segments only
        "/aquarium-old",
        "/.well-known/oauth-authorization-server",
        "/.well-known/oauth-authorization-server/aquariumx",
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/openid-configuration/aquarium",
        "/x/aquarium/app/",
    ],
)
def test_any_other_path_stays_as_it_is(path: str) -> None:
    assert split(BASE, path) is None


def _seen(base: str, **environ: str) -> dict[str, Any]:
    """The environ Django would get below the base path."""
    seen: dict[str, Any] = {}

    def inner(given: dict[str, Any], _start: object) -> Iterable[bytes]:
        seen.update(given)
        return [b""]

    under = wsgi_under_base_path(inner, base)
    under({"SCRIPT_NAME": "", **environ}, lambda *_: None)  # type: ignore[arg-type]
    return seen


def test_the_wsgi_wrapper_hands_django_the_path_without_the_base_path() -> None:
    seen = _seen(BASE, PATH_INFO="/aquarium/app/jobs", QUERY_STRING="tab=1")
    assert (seen["SCRIPT_NAME"], seen["PATH_INFO"]) == ("/aquarium", "/app/jobs")
    assert seen["QUERY_STRING"] == "tab=1"
    direct = _seen(BASE, PATH_INFO="/health")
    assert (direct["SCRIPT_NAME"], direct["PATH_INFO"]) == ("", "/health")


def test_without_a_base_path_there_is_no_wrapper() -> None:
    def inner(_environ: object, _start: object) -> Iterable[bytes]:
        return [b""]

    assert wsgi_under_base_path(inner, "") is inner


def test_an_address_of_the_program_gets_the_base_path_the_request_came_with() -> None:
    assert below("/aquarium", "/app/") == "/aquarium/app/"
    assert below("", "/app/") == "/app/"
    assert below("/aquarium/", "/login?next=%2Fapp%2F") == "/aquarium/login?next=%2Fapp%2F"
