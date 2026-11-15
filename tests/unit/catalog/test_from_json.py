"""A stored result comes back as it was: `from_json` reverses `to_json`."""

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.catalog.commands import COMMANDS
from app.catalog.model import ErrorReport
from app.catalog.schema import from_json, json_schema, to_json
from app.kernel.json_value import JsonValue
from app.modules.jobs import Counts, JobReport, JobState

RESULTS = sorted({c.result for c in COMMANDS if c.result is not None}, key=lambda t: t.__name__)


@pytest.mark.parametrize("result", RESULTS, ids=lambda result: result.__name__)
@given(data=st.data())
def test_every_result_comes_back_from_its_json(result: type, data: st.DataObject) -> None:
    value = data.draw(st.from_type(result).filter(_valid_json))
    assert from_json(result, to_json(value, 1)) == value


def _valid_json(value: object) -> bool:
    """JSON has no NaN and no infinity, so a measured float is never one of them."""
    try:
        json.dumps(to_json(value, 1), allow_nan=False)
    except ValueError:
        return False
    return True


def test_a_job_report_comes_back_with_its_enum_and_tuples() -> None:
    report = JobReport(
        3, "scan", JobState.STOPPED, Counts(1, 2, 3, 4), interrupted=(1, 2), signal=True
    )
    back = from_json(JobReport, to_json(report, 1))
    assert back == report
    assert back.state is JobState.STOPPED
    assert isinstance(back.interrupted, tuple)


@pytest.mark.parametrize(
    "value",
    [[], {"message": 1, "exit_code": 2, "error_id": None, "argument": None}, {"message": "x"}],
)
def test_json_of_another_shape_is_refused(value: JsonValue) -> None:
    with pytest.raises(TypeError):
        from_json(ErrorReport, value)


def test_any_json_has_an_open_schema() -> None:
    assert json_schema(ErrorReport)["properties"]["message"] == {"type": "string"}


@pytest.mark.parametrize(
    ("hint", "value"),
    [
        (int, True),
        (float, "1"),
        (tuple[int, ...], {}),
        (dict[str, int], []),
        (int | None, "x"),
    ],
)
def test_a_value_of_another_type_is_refused(hint: type, value: JsonValue) -> None:
    from app.catalog.schema import _build  # noqa: PLC0415 - the inner builder

    with pytest.raises(TypeError):
        _build(hint, value)
