"""Stage 1 known-answer and property tests for fixed-coupon pricing."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import json

from hypothesis import given, strategies as st
import pytest

from bond_engine.models import BondInput, ValidationError
from bond_engine.pricing import price_bond_from_yield


@pytest.mark.parametrize(
    "coupon_rate,years,yield_rate,expected_price",
    [
        ("0.08", 3, "0.09", "974.69"),
        ("0.08", 3, "0.08", "1000.00"),
        ("0.08", 3, "0.07", "1026.24"),
        ("0.00", 2, "0.10", "826.45"),
    ],
)
def test_known_answers_stage1(
    coupon_rate: str, years: int, yield_rate: str, expected_price: str
) -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal(coupon_rate),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2026 + years, 1, 1),
        yield_rate=Decimal(yield_rate),
        compounding="annual",
    )
    result = price_bond_from_yield(bond)
    assert result.clean_price == Decimal(expected_price)
    assert result.dirty_price == Decimal(expected_price)
    assert result.accrued_interest == Decimal("0.00")
    assert len(result.cash_flows) == years


def test_non_whole_period_rejected_in_stage1() -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2027, 6, 15),
        yield_rate=Decimal("0.08"),
    )
    with pytest.raises(ValidationError, match="whole coupon periods"):
        price_bond_from_yield(bond)


@given(
    face=st.decimals(min_value="100", max_value="100000", places=2, allow_nan=False, allow_infinity=False),
    coupon=st.decimals(min_value="0.00", max_value="0.20", places=4, allow_nan=False, allow_infinity=False),
    years=st.integers(min_value=1, max_value=30),
    y_low=st.decimals(min_value="0.001", max_value="0.15", places=4, allow_nan=False, allow_infinity=False),
    delta=st.decimals(min_value="0.005", max_value="0.10", places=4, allow_nan=False, allow_infinity=False),
    freq=st.sampled_from([1, 2, 4, 12]),
)
def test_higher_yield_gives_lower_price(
    face: Decimal,
    coupon: Decimal,
    years: int,
    y_low: Decimal,
    delta: Decimal,
    freq: int,
) -> None:
    y_high = y_low + delta
    b_low = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2026 + years, 1, 1),
        yield_rate=y_low,
    )
    b_high = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2026 + years, 1, 1),
        yield_rate=y_high,
    )
    p_low = price_bond_from_yield(b_low).dirty_price
    p_high = price_bond_from_yield(b_high).dirty_price
    assert p_high <= p_low


@given(
    face=st.decimals(min_value="100", max_value="10000", places=2, allow_nan=False, allow_infinity=False),
    coupon=st.decimals(min_value="0.00", max_value="0.15", places=4, allow_nan=False, allow_infinity=False),
    years=st.integers(min_value=1, max_value=20),
    y=st.decimals(min_value="0.01", max_value="0.20", places=4, allow_nan=False, allow_infinity=False),
)
def test_deterministic_byte_identical_output(
    face: Decimal, coupon: Decimal, years: int, y: Decimal
) -> None:
    bond = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=2,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2026 + years, 1, 1),
        yield_rate=y,
    )
    out1 = json.dumps(price_bond_from_yield(bond).to_dict(), sort_keys=True)
    out2 = json.dumps(price_bond_from_yield(bond).to_dict(), sort_keys=True)
    assert out1 == out2
