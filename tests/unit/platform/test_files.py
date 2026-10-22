"""Loaders of the shipped formats and atomic writing (FMT-01, FMT-07, FMT-12)."""

import contextlib
import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError
from app.platform.files import read_json, read_toml, read_yaml, write_atomic


def _file(tmp_path: Path, name: str, content: str | bytes) -> Path:
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def test_yaml_is_read_as_a_mapping(tmp_path: Path) -> None:
    assert read_yaml(_file(tmp_path, "a.yaml", "schema_version: 1\nname: Ä\n")) == {
        "schema_version": 1,
        "name": "Ä",
    }


@pytest.mark.parametrize(
    "content",
    ["- a\n- b\n", "name: x\n", "schema_version: '1'\n", "schema_version: true\n", "a: [\n"],
)
def test_yaml_without_mapping_or_schema_version_is_rejected(tmp_path: Path, content: str) -> None:
    with pytest.raises(ConfigError) as raised:
        read_yaml(_file(tmp_path, "a.yaml", content))
    assert raised.value.message_key == "config_invalid"


def test_yaml_never_builds_python_objects(tmp_path: Path) -> None:
    content = "schema_version: 1\nx: !!python/object/apply:os.system ['true']\n"
    with pytest.raises(ConfigError):
        read_yaml(_file(tmp_path, "a.yaml", content))


def test_toml_and_json_are_read(tmp_path: Path) -> None:
    assert read_toml(_file(tmp_path, "a.toml", 'name = "x"\n')) == {"name": "x"}
    assert read_json(_file(tmp_path, "a.json", '{"a": {"b": "ü"}}')) == {"a": {"b": "ü"}}


@pytest.mark.parametrize(
    ("reader", "name", "content"),
    [(read_toml, "a.toml", "name = \n"), (read_json, "a.json", "{"), (read_json, "a.json", "[1]")],
)
def test_invalid_files_are_rejected(
    tmp_path: Path, reader: object, name: str, content: str
) -> None:
    with pytest.raises(ConfigError) as raised:
        reader(_file(tmp_path, name, content))  # type: ignore[operator]
    assert raised.value.message_key == "config_invalid"


def test_a_missing_file_is_named(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as raised:
        read_json(tmp_path / "missing.json")
    assert raised.value.message_key == "config_missing"
    assert raised.value.params == {"file": str(tmp_path / "missing.json")}


def test_a_file_that_is_not_utf8_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as raised:
        read_json(_file(tmp_path, "a.json", b'{"a": "\xe4"}'))
    assert raised.value.params["detail"] == "not UTF-8"


@given(st.dictionaries(st.text(), st.text() | st.integers() | st.booleans()))
def test_any_json_object_reads_back(
    tmp_path_factory: pytest.TempPathFactory, content: dict[str, object]
) -> None:
    path = tmp_path_factory.mktemp("json") / "a.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    assert read_json(path) == content


@given(st.binary())
def test_any_bytes_are_loaded_or_rejected_cleanly(
    tmp_path_factory: pytest.TempPathFactory, content: bytes
) -> None:
    path = tmp_path_factory.mktemp("bytes") / "a"
    path.write_bytes(content)
    for reader in (read_yaml, read_json, read_toml):
        with contextlib.suppress(ConfigError):
            reader(path)


def test_atomic_writing_creates_folders_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    target = tmp_path / "new" / "file.xml"
    write_atomic(target, b"first")
    write_atomic(target, b"second")
    assert target.read_bytes() == b"second"
    assert [path.name for path in target.parent.iterdir()] == ["file.xml"]
    assert target.stat().st_mode & 0o777 == 0o660


def test_a_failed_atomic_write_keeps_the_old_content(tmp_path: Path) -> None:
    target = tmp_path / "file.xml"
    target.write_bytes(b"old")
    with pytest.raises(TypeError):
        write_atomic(target, "not bytes")  # type: ignore[arg-type]
    assert target.read_bytes() == b"old"
    assert [path.name for path in tmp_path.iterdir()] == ["file.xml"]
