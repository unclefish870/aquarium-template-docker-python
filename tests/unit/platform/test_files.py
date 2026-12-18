"""Loaders of the shipped formats and atomic writing (FMT-01, FMT-07, FMT-12)."""

import contextlib
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from enum import Enum, IntEnum, StrEnum
from pathlib import Path
from typing import NamedTuple
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError
from app.platform.files import (
    JSON_DEPTH,
    JSON_INT_MAX,
    JSON_INT_MIN,
    decode_json,
    encode_json,
    parse_json,
    parse_received_json,
    read_json,
    read_toml,
    read_yaml,
    unreadable,
)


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
        reader(_file(tmp_path, name, content))  # type: ignore[operator]  # a parametrized function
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


# -- the program's own JSON (encode_json, decode_json) -----------------------------------------

_JSON_VALUES = st.recursive(
    st.none()
    | st.booleans()
    | st.integers(min_value=JSON_INT_MIN, max_value=JSON_INT_MAX)
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(),
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(), inner, max_size=4),
    max_leaves=20,
)


class _Color(Enum):
    RED = "red"


class _Size(IntEnum):
    BIG = 2


class _Kind(StrEnum):
    A = "a"


class _Huge(IntEnum):
    VALUE = 2**64


class _Holding(Enum):
    SET = frozenset[int]()


class _Point(NamedTuple):
    x: int
    y: int


@dataclass
class _Row:
    title: str = "row"
    _internal: str = "kept out"


@dataclass(slots=True)
class _SlottedRow:
    title: str = "row"
    _internal: str = "kept out"


@dataclass
class _Box:
    inner: object


@dataclass(slots=True)
class _Unset:
    title: str = "row"
    later: str = field(init=False)


class _Pair(tuple[int, int], Enum):
    ONE = (1, 2)


def _box_cycle() -> _Box:
    box = _Box(None)
    box.inner = box
    return box


def _inside(levels: int, value: object) -> object:
    for _ in range(levels):
        value = [value]
    return value


def _nested(levels: int) -> list[object]:
    value: list[object] = []
    for _ in range(levels - 1):
        value = [value]
    return value


def test_compact_json_is_utf8_without_spaces_in_the_values_order() -> None:
    assert encode_json({"b": [1, 2.5, None, True], "a": "Grüße €😀"}) == (
        '{"b":[1,2.5,null,true],"a":"Grüße €😀"}'.encode()
    )


def test_indented_json_is_indented_by_two_with_sorted_keys() -> None:
    assert encode_json({"b": {"y": [], "x": {}}, "a": [1]}, indented=True) == (
        b'{\n  "a": [\n    1\n  ],\n  "b": {\n    "x": {},\n    "y": []\n  }\n}'
    )


def test_json_holds_dates_uuids_enums_and_dataclasses_in_their_established_form() -> None:
    value = {
        "date": date(2026, 12, 11),
        "naive": datetime(2026, 12, 11, 8, 2, 1, 4),
        "utc": datetime(2026, 12, 11, 8, 2, 1, tzinfo=UTC),
        "offset": datetime(2026, 12, 11, 8, 2, tzinfo=timezone(timedelta(hours=5, minutes=30))),
        "time": time(8, 2, 1, 5),
        "id": UUID(int=5),
        "enums": [_Color.RED, _Size.BIG, _Kind.A],
        "rows": (_Row(), _SlottedRow()),
    }
    assert encode_json(value) == (
        b'{"date":"2026-12-11","naive":"2026-12-11T08:02:01.000004",'
        b'"utc":"2026-12-11T08:02:01+00:00","offset":"2026-12-11T08:02:00+05:30",'
        b'"time":"08:02:01.000005","id":"00000000-0000-0000-0000-000000000005",'
        b'"enums":["red",2,"a"],"rows":[{"title":"row"},{"title":"row"}]}'
    )


def test_json_keys_may_be_texts_of_a_subclass_such_as_a_str_enum() -> None:
    assert encode_json({_Kind.A: 1}) == b'{"a":1}'


@pytest.mark.parametrize("leaf", [time(12), _Color.RED, _Kind.A, _Size.BIG, date(2026, 12, 11)])
def test_a_value_written_as_a_text_or_a_number_adds_no_level(leaf: object) -> None:
    assert encode_json(_inside(JSON_DEPTH, leaf)).count(b"[") == JSON_DEPTH


def test_a_dataclass_adds_one_level_as_the_object_it_is_written_as() -> None:
    assert encode_json(_inside(JSON_DEPTH - 1, _Row())).count(b"{") == 1
    with pytest.raises(TypeError):
        encode_json(_inside(JSON_DEPTH, _Row()))
    boxes: object = 1
    for _ in range(JSON_DEPTH):
        boxes = _Box(boxes)
    assert encode_json(boxes).count(b"{") == JSON_DEPTH
    with pytest.raises(TypeError):
        encode_json(_Box(boxes))


def test_json_holds_the_subclasses_of_its_types_and_the_bounds_of_64_bits() -> None:
    class Mapping(dict[str, int]):
        pass

    class Items(list[int]):
        pass

    value = [Mapping(a=1), Items([2]), JSON_INT_MIN, JSON_INT_MAX, -0.0, 5e-324, 1e308]
    assert encode_json(value) == (
        b'[{"a":1},[2],-9223372036854775808,18446744073709551615,-0.0,5e-324,1e+308]'
    )


def test_json_nests_as_deep_as_its_limit_and_no_deeper() -> None:
    assert decode_json(encode_json(_nested(JSON_DEPTH))) == _nested(JSON_DEPTH)
    with pytest.raises(TypeError):
        encode_json(_nested(JSON_DEPTH + 1))
    with pytest.raises(TypeError):
        encode_json({"a": _nested(JSON_DEPTH)})


def _cycle() -> list[object]:
    value: list[object] = []
    value.append(value)
    return value


def _dict_cycle() -> dict[str, object]:
    value: dict[str, object] = {}
    value["self"] = value
    return value


@pytest.mark.parametrize(
    "value",
    [
        {1},
        frozenset({1}),
        b"bytes",
        bytearray(b"bytes"),
        memoryview(b"bytes"),
        Decimal("1.5"),
        1j,
        object(),
        _Point(1, 2),
        time(8, tzinfo=UTC),
        timedelta(seconds=1),
        float("nan"),
        float("inf"),
        float("-inf"),
        {1: "a key that is no text"},
        {True: "a key that is no text"},
        {None: "a key that is no text"},
        {(1, 2): "a key that is no text"},
        JSON_INT_MAX + 1,
        JSON_INT_MIN - 1,
        _Huge.VALUE,
        _Holding.SET,
        _Row(title={1}),  # type: ignore[arg-type]  # a field that JSON cannot hold
        _Row,
        _Unset(),
        _Pair.ONE,
        _box_cycle(),
        "a lone surrogate \ud800",
        {"\udc00": "a key with a lone surrogate"},
        _cycle(),
        _dict_cycle(),
    ],
)
def test_a_value_this_json_cannot_hold_is_refused(value: object) -> None:
    for indented in (False, True):
        with pytest.raises(TypeError):
            encode_json([value], indented=indented)


@pytest.mark.parametrize(
    ("content", "value"),
    [
        (b'{"a":1,"a":2}', {"a": 2}),
        (b'"\\ud83d\\ude00"', "😀"),
        (b'"\\\\ud800"', "\\ud800"),
        (b"[18446744073709551616, -9223372036854775809]", [2**64, -(2**63) - 1]),
        (b"[1e-400, 1.5e308, 1e-7, 0.0000125, 1e+16]", [0.0, 1.5e308, 1e-7, 1.25e-5, 1e16]),
        (b' \n{"a": [true, false, null]}\n ', {"a": [True, False, None]}),
    ],
)
def test_json_reads_what_json_holds_and_integers_exactly(content: bytes, value: object) -> None:
    assert decode_json(content) == value
    assert decode_json(memoryview(b"J" + content)[1:]) == value


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"{",
        b"[1,]",
        b"[01]",
        b"[1.]",
        b"// a comment\n{}",
        b'"\x01"',
        b"[NaN]",
        b"[Infinity]",
        b"[-Infinity]",
        b"[1e400]",
        b"[-1e400]",
        b"[1" + b"0" * 400 + b".0]",
        b"[1" + b"0" * 5000 + b"]",
        b'"\\ud800"',
        b'{"\\udc00": 1}',
        b'"\\uD800"',
        b'"\\ud800\\ud800"',
        b'"\\udc00\\ud800"',
        b'"\\ud83d\\ude00\\ud800"',
        b"{} {}",
        b'"\\ud83d"',
        b'"\xed\xa0\x80"',
        b"\xff",
        b"\xef\xbb\xbf{}",
        "{}".encode("utf-16"),
        b"[" * 100_000 + b"]" * 100_000,
    ],
)
def test_json_that_is_not_this_json_is_refused(content: bytes) -> None:
    with pytest.raises(json.JSONDecodeError):
        decode_json(content)


def test_json_nests_at_most_as_deep_as_it_is_written_whatever_the_stack() -> None:
    """The limit is the encoder's, not the stack of the computer: a large stack decodes deeper."""
    deepest: object = 0
    for _ in range(JSON_DEPTH):
        deepest = [deepest]
    assert decode_json(encode_json(deepest)) == deepest
    for opening, closing in ((b"[", b"]"), (b'{"a":', b"}")):
        too_deep = opening * (JSON_DEPTH + 1) + b"0" + closing * (JSON_DEPTH + 1)
        with pytest.raises(json.JSONDecodeError, match="deeper than"):
            decode_json(too_deep)


# Deeper than any stack allows: Python's decoder would end in a RecursionError.
_FAR_TOO_DEEP = "[" * 100_000 + "]" * 100_000


def test_every_reader_of_json_refuses_it_deeper_than_its_limit(tmp_path: Path) -> None:
    """FMT-12: the limit holds for stored JSON, received JSON, settings and files alike."""
    for text in (_FAR_TOO_DEEP, "[" * (JSON_DEPTH + 1) + "]" * (JSON_DEPTH + 1)):
        with pytest.raises(ValueError, match="deeper than"):
            parse_json(text)
        with pytest.raises(ValueError, match="deeper than"):
            parse_received_json(text.encode())
        with pytest.raises(ValueError, match="deeper than"):
            parse_received_json(text.encode("utf-16"))
        with pytest.raises(json.JSONDecodeError, match="deeper than"):
            decode_json(text.encode())
        assert "deeper than" in (unreadable(text, "json") or "")
        with pytest.raises(ConfigError) as refused:
            read_json(_file(tmp_path, "deep.json", '{"a":' + text + "}"))
        assert refused.value.message_key == "config_invalid"
        assert "deeper than" in str(refused.value.params["detail"])


def test_brackets_in_texts_do_not_count_as_nesting(tmp_path: Path) -> None:
    deepest = "[" * JSON_DEPTH + "]" * JSON_DEPTH
    # Texts full of brackets, one with escaped quotes, beside arrays as deep as the limit.
    texts = ["[" * 1000, '"[' * 1000, "{" * 1000]
    text = json.dumps(texts)[:-1] + "," + deepest[1:-1] + "]"
    assert parse_json(text)[:3] == texts
    assert parse_received_json(text.encode())[:3] == texts
    assert decode_json(text.encode())[:3] == texts
    assert unreadable(text, "json") is None
    inside = deepest[1:-1]  # in an object, as deep as the limit
    deep_file = _file(tmp_path, "texts.json", '{"a":' + inside + "}")
    assert read_json(deep_file)["a"] == json.loads(inside)
    assert parse_json(deepest) == json.loads(deepest)


@pytest.mark.parametrize("backslashes", [0, 1, 2, 3, 4])
def test_a_text_ends_at_a_quote_after_an_even_number_of_backslashes(backslashes: int) -> None:
    """Brackets after the text count; inside it, after an escaped quote, they do not."""
    text = '["' + "a" + "\\" * backslashes + '",' + "[" * JSON_DEPTH + "]" * (JSON_DEPTH + 1)
    if backslashes % 2:
        assert unreadable(text, "json")  # the text never ends: no nesting, but no JSON either
        assert "deeper than" not in (unreadable(text, "json") or "")
    else:
        with pytest.raises(ValueError, match="deeper than"):
            parse_json(text)


@pytest.mark.timeout(10)
def test_a_text_left_open_is_refused_in_time_that_grows_with_its_length() -> None:
    """Escaped quotes without a closing one before many brackets: one megabyte, read once."""
    for end in ("", "\\", "\\\n"):
        text = "[" + '\\"' * 500_000 + "[" * (JSON_DEPTH + 10) + end
        with pytest.raises(json.JSONDecodeError):
            parse_received_json(text.encode())
        assert unreadable(text, "json")
    # What CodeQL named for the search before (py/polynomial-redos): a text of `\"\a` repeated.
    for text in ('"\\a' + '\\"\\a' * 300_000, "[" * (JSON_DEPTH + 1) + '"\\a' + '\\"\\a' * 300_000):
        with pytest.raises(json.JSONDecodeError):
            parse_received_json(text.encode())
        assert unreadable(text, "json")


def test_json_keeps_keys_apart_whose_hashes_might_collide() -> None:
    """PYSEC-2026-4403: a key read before never stands for another key read later."""
    first = bytes.fromhex("e8beac3920044b3e2d41412cf481ad9c6162636465666768696a6b6c6d6e6f70")
    second = bytes.fromhex("e9beac3920044b3e2c41412cf481ad9c6162636465666768696a6b6c6d6e6f70")
    a, b = first.decode(), second.decode()
    assert decode_json(b'{"admin":false}') == {"admin": False}
    assert decode_json(b'{"group:tkim2bobgfja6gmln7n":true}') == {"group:tkim2bobgfja6gmln7n": True}
    assert decode_json(encode_json({a: 1})) == {a: 1}
    assert decode_json(encode_json({b: 2})) == {b: 2}
    assert decode_json(encode_json({a: 1, b: 2})) == {a: 1, b: 2}


def test_json_of_released_memory_is_refused_not_read() -> None:
    """PYSEC-2026-4405: a released memoryview is never read."""
    view = memoryview(bytearray(b'{"secret":"x"}'))
    view.release()
    with pytest.raises(json.JSONDecodeError):
        decode_json(view)
    with pytest.raises(json.JSONDecodeError):
        decode_json(memoryview(b"1x2x3")[::2])


@pytest.mark.parametrize("content", ["{}", None])
def test_json_is_read_from_bytes_only(content: object) -> None:
    with pytest.raises(TypeError):
        decode_json(content)  # type: ignore[arg-type]  # what a caller must never pass


@given(st.lists(st.text(), max_size=40), st.lists(_JSON_VALUES, max_size=40))
def test_compact_json_of_texts_and_numbers_reads_back_unchanged(
    texts: list[str], numbers: list[object]
) -> None:
    """PYSEC-2026-4404, 4406: long texts beside numbers and nesting never overrun the output."""
    value = [*texts, *numbers, [texts, [numbers]]]
    assert decode_json(encode_json(value)) == value


@given(_JSON_VALUES)
def test_any_json_value_reads_back_unchanged_and_as_python_writes_it(value: object) -> None:
    compact, indented = encode_json(value), encode_json(value, indented=True)
    assert decode_json(compact) == decode_json(indented) == value
    assert compact == json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    assert indented == json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode()


@given(st.binary())
def test_any_bytes_are_read_or_refused_as_json(content: bytes) -> None:
    with contextlib.suppress(json.JSONDecodeError):
        decode_json(content)
