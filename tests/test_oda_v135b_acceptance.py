import pytest
from decimal import Decimal

from oda.candidates.tick_size_v135b import (
    round_price,
    validate_trade,
    calculate_risk
)


def test_round_price():
    result = round_price(
        Decimal("100.123"),
        Decimal("0.01")
    )

    assert result == Decimal("100.12")


def test_invalid_tick():
    with pytest.raises(ValueError):
        round_price(
            Decimal("100"),
            Decimal("0")
        )


def test_invalid_side():
    with pytest.raises(ValueError):
        validate_trade(
            "INVALID",
            Decimal("100"),
            Decimal("95"),
            Decimal("110")
        )


def test_valid_long():
    assert validate_trade(
        "LONG",
        Decimal("100"),
        Decimal("95"),
        Decimal("110")
    ) is True


def test_valid_short():
    assert validate_trade(
        "SHORT",
        Decimal("100"),
        Decimal("105"),
        Decimal("90")
    ) is True


def test_invalid_long():
    with pytest.raises(ValueError):
        validate_trade(
            "LONG",
            Decimal("100"),
            Decimal("105"),
            Decimal("110")
        )


def test_invalid_short():
    with pytest.raises(ValueError):
        validate_trade(
            "SHORT",
            Decimal("100"),
            Decimal("95"),
            Decimal("90")
        )


def test_risk_calculation():
    result = calculate_risk(
        Decimal("100"),
        Decimal("95"),
        Decimal("0.2")
    )

    assert result == Decimal("1.0")
