"""The stability gate of the API (UI-18, block `external-access`): scripts/api_stability.py.

The last stable version is chosen from the tags; the comparison runs oasdiff, in a Git repository of
its own in a temporary folder, as the fast gate runs it in a project.
"""

import json
import os
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

import api_stability

_NUMBER = st.integers(min_value=0, max_value=200)
_STABLE = st.tuples(st.integers(min_value=1, max_value=200), _NUMBER, _NUMBER)
_ZERO = st.tuples(st.just(0), _NUMBER, _NUMBER)


@given(st.lists(_STABLE, min_size=1), st.lists(_ZERO), st.lists(st.text(max_size=12)))
def test_the_last_stable_version_is_the_highest_whatever_else_is_tagged(
    versions: list[tuple[int, int, int]], zeros: list[tuple[int, int, int]], others: list[str]
) -> None:
    tags = [f"v{a}.{b}.{c}" for a, b, c in versions + zeros] + [f"{tag}-beta" for tag in others]
    tags += [f"v{a}.{b}.{c}-beta.1" for a, b, c in versions] + ["toolchain-2026-10-21"]
    a, b, c = max(versions)
    assert api_stability.last_stable(tags) == f"v{a}.{b}.{c}"


@pytest.mark.parametrize(
    "tags",
    [
        [],
        ["toolchain-2026-10-21", "v1.0.0-beta.2", "v1.0", "1.0.0", "v1.0.0x", "release-v1.0.0"],
        ["v0.1.0", "v0.9.3", "v0.12.0"],
    ],
)
def test_without_a_stable_version_there_is_none(tags: list[str]) -> None:
    assert api_stability.last_stable(tags) is None


def test_versions_compare_as_numbers_not_as_text() -> None:
    assert api_stability.last_stable(["v1.9.0", "v1.10.0", "v1.2.0"]) == "v1.10.0"


def _document(paths: dict[str, Any]) -> dict[str, Any]:
    return {"openapi": "3.1.0", "info": {"title": "t", "version": "1"}, "paths": paths}


def _operation(*required: str) -> dict[str, Any]:
    body = {
        "type": "object",
        "properties": {name: {"type": "string"} for name in ("name", "note")},
        "required": list(required),
    }
    return {
        "post": {
            "operationId": "set",
            "requestBody": {"required": True, "content": {"application/json": {"schema": body}}},
            "responses": {"200": {"description": "done"}},
        }
    }


def _git(folder: Path, *arguments: str) -> None:
    subprocess.run(  # noqa: S603 - fixed arguments
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *arguments],  # noqa: S607
        cwd=folder,
        check=True,
        capture_output=True,
    )


def _project(
    folder: Path, monkeypatch: pytest.MonkeyPatch, released: dict[str, Any] | None
) -> Path:
    """A repository whose first commit is tagged v1.0.0, with `released` as its document.

    Git hands a commit's hooks `GIT_INDEX_FILE`, the index of the template; inherited, `git add`
    here would write this throwaway repository's files into it. Its git and the script see none.
    """
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    _git(folder, "init", "--quiet")
    document = folder / api_stability.DOCUMENT
    document.parent.mkdir()
    if released is not None:
        document.write_text(json.dumps(released), encoding="utf-8")
    (folder / "README.md").write_text("x", encoding="utf-8")
    _git(folder, "add", "--all")
    _git(folder, "commit", "--quiet", "-m", "first")
    _git(folder, "tag", "v1.0.0")
    monkeypatch.chdir(folder)
    return document


def test_the_index_of_a_commit_s_hook_stays_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = tmp_path / "index"
    index.write_bytes(b"the template's index")
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    (tmp_path / "project").mkdir()
    _project(tmp_path / "project", monkeypatch, None)
    assert index.read_bytes() == b"the template's index"


def test_a_change_that_only_adds_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = _project(tmp_path, monkeypatch, _document({"/api/v1/set": _operation("name")}))
    grown = _document({"/api/v1/set": _operation("name"), "/api/v1/dir/file": _operation()})
    document.write_text(json.dumps(grown), encoding="utf-8")
    assert api_stability.main() == 0


def _answer(**fields: dict[str, Any]) -> dict[str, Any]:
    """An operation whose answer has these fields, all required and no other allowed, as ours."""
    schema = {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
    answer = {"description": "done", "content": {"application/json": {"schema": schema}}}
    return {"get": {"operationId": "dir", "responses": {"200": answer}}}


_TEXT, _NUMBER_FIELD = {"type": "string"}, {"type": "integer"}


@pytest.mark.parametrize(
    ("fields", "result"),
    [
        ({"name": _TEXT, "note": _TEXT}, 0),  # a new field: the API grows
        ({"note": _TEXT}, 1),  # a field gone, another new
        ({"name": _NUMBER_FIELD, "note": _TEXT}, 1),  # another type beside a new field
    ],
    ids=["grown", "replaced", "retyped"],
)
def test_an_answer_may_get_a_new_field_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fields: dict[str, Any], result: int
) -> None:
    document = _project(tmp_path, monkeypatch, _document({"/api/v1/dir": _answer(name=_TEXT)}))
    document.write_text(json.dumps(_document({"/api/v1/dir": _answer(**fields)})), encoding="utf-8")
    assert api_stability.main() == result


@pytest.mark.parametrize(
    "changed",
    [
        _document({}),  # an endpoint removed
        _document({"/api/v1/set": _operation("name", "note")}),  # a field now required
    ],
    ids=["removed", "required"],
)
def test_a_breaking_change_against_the_last_stable_version_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    changed: dict[str, Any],
) -> None:
    document = _project(tmp_path, monkeypatch, _document({"/api/v1/set": _operation("name")}))
    document.write_text(json.dumps(changed), encoding="utf-8")
    assert api_stability.main() == 1
    assert "/api/v2/" in capsys.readouterr().err


def test_without_a_stable_version_or_its_document_there_is_nothing_to_compare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    document = _project(tmp_path, monkeypatch, None)
    document.write_text(json.dumps(_document({})), encoding="utf-8")
    assert api_stability.main() == 0
    assert "v1.0.0 has no docs/openapi.json" in capsys.readouterr().out
    _git(tmp_path, "tag", "--delete", "v1.0.0")
    assert api_stability.main() == 0
    assert "no version from 1.0.0 on yet" in capsys.readouterr().out


def test_a_tag_on_the_current_commit_is_the_version_itself_until_the_document_changes() -> None:
    tags = ["v1.0.0", "v1.1.0"]
    assert api_stability.earlier(tags, ["v1.1.0"], document_changed=False) == ["v1.0.0"]
    assert api_stability.earlier(tags, ["v1.1.0"], document_changed=True) == tags
    assert api_stability.earlier(tags, [], document_changed=False) == tags


@pytest.mark.parametrize(("grows", "result"), [(True, 0), (False, 1)], ids=["grows", "breaks"])
def test_a_release_checks_its_own_tag_against_the_version_before_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    grows: bool,
    result: int,
) -> None:
    document = _project(tmp_path, monkeypatch, _document({"/api/v1/set": _operation("name")}))
    paths = {"/api/v1/set": _operation("name"), "/api/v1/more": _operation()} if grows else {}
    document.write_text(json.dumps(_document(paths)), encoding="utf-8")
    _git(tmp_path, "commit", "--quiet", "--all", "-m", "second")
    _git(tmp_path, "tag", "v1.1.0")
    assert api_stability.main() == result
    assert "against v1.0.0" in capsys.readouterr().out


@pytest.mark.parametrize(("tag", "result"), [("v1.0.0", 0), ("v0.9.0", 1)], ids=["its", "another"])
def test_a_breaking_change_decided_on_purpose_passes_only_against_its_version(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tag: str,
    result: int,
) -> None:
    document = _project(tmp_path, monkeypatch, _document({"/api/v1/set": _operation("name")}))
    document.write_text(
        json.dumps(_document({"/api/v1/set": _operation("name", "note")})), encoding="utf-8"
    )
    api_stability.EXCEPTIONS.parent.mkdir()
    api_stability.EXCEPTIONS.write_text(
        f'["{tag}"]\nchanges = ["POST /api/v1/set the request property `note` became required"]\n',
        encoding="utf-8",
    )
    assert api_stability.main() == result
    assert ("1 breaking changes against v1.0.0 decided on purpose" in capsys.readouterr().out) is (
        result == 0
    )


def test_a_decided_change_lets_no_other_breaking_change_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = _project(tmp_path, monkeypatch, _document({"/api/v1/set": _operation("name")}))
    document.write_text(json.dumps(_document({})), encoding="utf-8")
    api_stability.EXCEPTIONS.parent.mkdir()
    api_stability.EXCEPTIONS.write_text(
        '["v1.0.0"]\nchanges = ["POST /api/v1/set the request property `note` became required"]\n',
        encoding="utf-8",
    )
    assert api_stability.main() == 1


def test_the_template_s_decided_changes_name_released_versions() -> None:
    """Each table of scripts/api_exceptions.toml is a stable version with its reason and changes."""
    listed = Path(__file__).resolve().parents[5] / api_stability.EXCEPTIONS
    if not listed.is_file():
        pytest.skip("only the template keeps scripts/api_exceptions.toml")
    for tag, decided in tomllib.loads(listed.read_text(encoding="utf-8")).items():
        assert api_stability.last_stable([tag]) == tag
        assert decided["why"]
        assert all(change.split(" ", 2)[1].startswith("/api/v1/") for change in decided["changes"])
