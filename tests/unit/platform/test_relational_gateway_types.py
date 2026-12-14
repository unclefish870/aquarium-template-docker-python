"""The gateway's exact decimals read back only what they could have written (DAT-13)."""

from decimal import Decimal

import pytest
import sqlalchemy as sa

from app.platform.gateways.relational_gateway.types import Exact, UnfitValueError

# The dialect plays no part in reading a value back.
DIALECT = sa.create_engine("sqlite://").dialect


@pytest.mark.parametrize(
    "value", [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity"), "NaN", "Infinity", "sNaN"]
)
def test_a_value_another_program_wrote_that_is_no_finite_number_is_refused(value: object) -> None:
    """Formatting keeps NaN and Infinity as they are: without the check they reached the code."""
    with pytest.raises(UnfitValueError) as raised:
        Exact(18, 2).process_result_value(value, DIALECT)
    assert raised.value.message_key == "external_db_value"


def test_a_finite_number_comes_back_with_its_digits_after_the_point() -> None:
    dialect = DIALECT
    assert str(Exact(18, 2).process_result_value(1.5, dialect)) == "1.50"
    assert str(Exact(18, 2).process_result_value("-0.10", dialect)) == "-0.10"
    assert Exact(18, 2).process_result_value(None, dialect) is None
    with pytest.raises(UnfitValueError):
        Exact(18, 2).process_result_value("twelve", dialect)
