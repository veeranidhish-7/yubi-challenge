"""Tests for input validation and error handling (Section 11)."""

from __future__ import annotations

import pytest

from bond_engine.cli import parse_json_payload
from bond_engine.models import BondInput, ValidationError


def _base_payload() -> dict:
    return {
        "face_value": "1000",
        "coupon_rate": "0.08",
        "frequency": 1,
        "issue_date": "2026-01-01",
        "settlement_date": "2026-01-01",
        "maturity_date": "2029-01-01",
        "day_count": "30/360_BOND_BASIS",
        "business_day_convention": "UNADJUSTED",
        "holidays": [],
        "compounding": "PERIODIC",
        "compounding_frequency": 1,
        "yield": "0.09",
    }


def test_valid_payload_succeeds() -> None:
    bond = BondInput.from_dict(_base_payload())
    assert str(bond.face_value) == "1000"
    assert bond.frequency == 1
    assert bond.compounding_frequency == 1


@pytest.mark.parametrize("bad_face", ["-1000", "0", "-0.01", "NaN", "Infinity", 1000, True, None, "abc"])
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
        ("compounding", "annual"),
        ("compounding_frequency", 3),
        ("frequency", 3),
        ("frequency", True),
        ("yield", "NaN"),
        ("yield", 0.09),
        ("yield", "-1"),
        ("coupon_rate", "-0.01"),
    ],
)
def test_unknown_conventions_and_invalid_values_rejected(field: str, bad_val: object) -> None:
    payload = _base_payload()
    payload[field] = bad_val
    with pytest.raises(ValidationError):
        BondInput.from_dict(payload)


def test_unknown_field_rejected() -> None:
    payload = _base_payload()
    payload["extra_field"] = "oops"
    with pytest.raises(ValidationError, match="Unknown input field"):
        BondInput.from_dict(payload)


def test_exactly_one_quote_field_required() -> None:
    payload = _base_payload()
    payload["clean_price"] = "1000"
    with pytest.raises(ValidationError, match="exactly one"):
        BondInput.from_dict(payload)

    payload["clean_price"] = None
    with pytest.raises(ValidationError, match="exactly one"):
        BondInput.from_dict(payload)

    del payload["yield"]
    del payload["clean_price"]
    payload["zero_curve"] = []
    with pytest.raises(ValidationError, match="at least one"):
        BondInput.from_dict(payload)


def test_bad_clean_price_rejected() -> None:
    payload = _base_payload()
    del payload["yield"]
    for bad in ("0", "-100", "NaN", 1000):
        payload["clean_price"] = bad
        with pytest.raises(ValidationError):
            BondInput.from_dict(payload)


def test_zero_coupon_requires_compounding_frequency_for_periodic() -> None:
    payload = _base_payload()
    payload["frequency"] = 0
    payload["coupon_rate"] = "0"
    del payload["compounding_frequency"]
    with pytest.raises(ValidationError, match="compounding_frequency"):
        BondInput.from_dict(payload)


def test_amortisation_bad_sum_rejected() -> None:
    payload = _base_payload()
    payload["amortisation"] = [{"date": "2027-01-01", "principal": "500"}]
    with pytest.raises(ValidationError, match="sum to face_value"):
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


def test_duplicate_json_keys_rejected(tmp_path: Path) -> None:
    from bond_engine.cli import parse_json_value, run_cli

    with pytest.raises(ValidationError, match="Duplicate JSON key"):
        parse_json_value('{"face_value": "1000", "face_value": "2000"}')

    with pytest.raises(ValidationError, match="Duplicate JSON key"):
        parse_json_value('{"items": [{"a": "1", "a": "2"}]}')

    dup_file = tmp_path / "dup.json"
    dup_file.write_text(
        '{"face_value": "1000", "face_value": "2000", "coupon_rate": "0.08", '
        '"frequency": 1, "settlement_date": "2026-01-01", "maturity_date": "2029-01-01", "yield": "0.08"}',
        encoding="utf-8",
    )
    assert run_cli(["price", "--input", str(dup_file)]) == 2


def test_extreme_numbers_return_validation_error_exit_code_2(tmp_path: Path) -> None:
    from bond_engine.cli import run_cli

    extreme_cases = [
        '{"face_value": "1000", "coupon_rate": "0.08", "frequency": 1, "compounding": "CONTINUOUS", '
        '"settlement_date": "2026-01-01", "maturity_date": "2029-01-01", "yield": "1e50"}',
        '{"face_value": "1e1000000000", "coupon_rate": "0.08", "frequency": 1, '
        '"settlement_date": "2026-01-01", "maturity_date": "2029-01-01", "yield": "0.08"}',
        '{"face_value": "1000", "coupon_rate": "0.08", "frequency": 1, '
        '"settlement_date": "2026-01-01", "maturity_date": "2029-01-01", "clean_price": "1e100"}',
        '{"face_value": "1e30", "coupon_rate": "0.08", "frequency": 1, '
        '"settlement_date": "2026-01-01", "maturity_date": "2029-01-01", "yield": "0.08"}',
    ]
    for idx, raw in enumerate(extreme_cases):
        p = tmp_path / f"extreme_{idx}.json"
        p.write_text(raw, encoding="utf-8")
        assert run_cli(["price", "--input", str(p)]) == 2
