import pytest
from decimal import Decimal as D

from oda.candidates.tick_size_v135b import (
    round_price,
    validate_trade,
    normalize_trade,
    calculate_contracts
)


def test_rounding():
    assert round_price("100.123", "0.01") == D("100.12")


def test_invalid_direction():
    with pytest.raises(ValueError):
        validate_trade("INVALID", 100, 95, 110)


def test_long():
    result = normalize_trade(
        "LONG", "100.123", "95.127", "110.128", "0.01"
    )
    assert result["stop"] < result["entry"] < result["target"]
    assert all(v % D("0.01") == 0 for v in result.values())


def test_short():
    result = normalize_trade(
        "SHORT", "100.123", "105.127", "90.128", "0.01"
    )
    assert result["target"] < result["entry"] < result["stop"]


def test_contract_sizing():
    result = calculate_contracts(
        100, 95, 350, 0.005, 0.01, 1, 1, 3
    )
    assert result["risk_usdt"] <= D("1.75")
    assert result["initial_margin"] <= D("350")


def test_invalid_tick():
    with pytest.raises(ValueError):
        round_price(100, 0)
