"""Tests for input validation and error handling."""

from __future__ import annotations

import pytest

from bond_engine.cli import parse_json_payload
from bond_engine.models import BondInput, ValidationError


def _base_payload() -> dict:
    return {
        "face_value": 1000,
        "coupon_rate": 0.08,
        "frequency": 1,
        "issue_date": "2026-01-01",
        "settlement_date": "2026-01-01",
        "maturity_date": "2029-01-01",
        "day_count": "30/360",
        "business_day_convention": "unadjusted",
        "holidays": [],
        "compounding": "annual",
        "yield": 0.09,
    }


def test_valid_payload_succeeds() -> None:
    bond = BondInput.from_dict(_base_payload())
    assert str(bond.face_value) == "1000"
    assert bond.frequency == 1


@pytest.mark.parametrize("bad_face", [-1000, 0, "-0.01", "NaN", "Infinity", True, None, "abc"])
def test_bad_face_value_rejected(bad_face: object) -> None:
    payload = _base_payload()
    payload["face_value"] = bad_face
    with pytest.raises(ValidationError):
        BondInput.from_dict(payload)


def test_maturity_before_or_equal_settlement_rejected() -> None:
    payload = _base_payload()
    payload["maturity_date"] = "2025-12-31"
    with pytest.raises(ValidationError, match="maturity_date"):
        BondInput.from_dict(payload)

    payload["maturity_date"] = "2026-01-01"
    with pytest.raises(ValidationError, match="maturity_date"):
        BondInput.from_dict(payload)


def test_issue_after_settlement_rejected() -> None:
    payload = _base_payload()
    payload["issue_date"] = "2026-02-01"
    with pytest.raises(ValidationError, match="issue_date"):
        BondInput.from_dict(payload)


@pytest.mark.parametrize(
    "field,bad_val",
    [
        ("day_count", "30E/365"),
        ("business_day_convention", "next_tuesday"),
        ("compounding", "quarterly_weird"),
        ("frequency", 3),
        ("frequency", True),
        ("yield", "NaN"),
        ("yield", -1),
        ("coupon_rate", -0.01),
    ],
)
def test_unknown_conventions_and_invalid_values_rejected(field: str, bad_val: object) -> None:
    payload = _base_payload()
    payload[field] = bad_val
    with pytest.raises(ValidationError):
        BondInput.from_dict(payload)


def test_missing_required_field_rejected() -> None:
    payload = _base_payload()
    del payload["face_value"]
    with pytest.raises(ValidationError, match="face_value"):
        BondInput.from_dict(payload)


def test_raw_json_nan_infinity_rejected() -> None:
    with pytest.raises(ValidationError, match="Non-standard JSON constant"):
        parse_json_payload('{"face_value": NaN}')
    with pytest.raises(ValidationError, match="Non-standard JSON constant"):
        parse_json_payload('{"face_value": Infinity}')
