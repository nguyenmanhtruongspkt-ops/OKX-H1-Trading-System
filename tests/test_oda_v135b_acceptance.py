from decimal import Decimal
import pytest

from oda.candidates.tick_size_v135b import (
    round_price,
    validate_trade,
    calculate_risk,
    normalize_trade,
    calculate_contracts,
)


D = Decimal


def test_round_price():
    assert round_price(
        D("100.123"),
        D("0.01")
    ) == D("100.12")


def test_invalid_tick():
    with pytest.raises(ValueError):
        round_price(D("100"), D("0"))


def test_invalid_side():
    with pytest.raises(ValueError):
        validate_trade(
            "INVALID",
            D("100"),
            D("95"),
            D("110")
        )


def test_valid_long():
    assert validate_trade(
        "LONG",
        D("100"),
        D("95"),
        D("110")
    ) is True


def test_valid_short():
    assert validate_trade(
        "SHORT",
        D("100"),
        D("105"),
        D("90")
    ) is True


def test_invalid_long():
    with pytest.raises(ValueError):
        validate_trade(
            "LONG",
            D("100"),
            D("105"),
            D("110")
        )


def test_invalid_short():
    with pytest.raises(ValueError):
        validate_trade(
            "SHORT",
            D("100"),
            D("95"),
            D("90")
        )


def test_risk_calculation():
    assert calculate_risk(
        D("100"),
        D("95"),
        D("0.2")
    ) == D("1.0")


def test_long_price_normalization():

    result = normalize_trade(
        side="LONG",
        entry=D("100.123"),
        stop=D("95.127"),
        target=D("110.128"),
        tick_size=D("0.01")
    )

    assert result["stop"] < result["entry"]
    assert result["entry"] < result["target"]

    for field in ("entry", "stop", "target"):
        assert result[field] % D("0.01") == 0


def test_short_price_normalization():

    result = normalize_trade(
        side="SHORT",
        entry=D("100.123"),
        stop=D("105.127"),
        target=D("90.128"),
        tick_size=D("0.01")
    )

    assert result["target"] < result["entry"]
    assert result["entry"] < result["stop"]

    for field in ("entry", "stop", "target"):
        assert result[field] % D("0.01") == 0


def test_contract_sizing():

    result = calculate_contracts(
        entry=D("100"),
        stop=D("95"),
        capital=D("350"),
        risk_fraction=D("0.005"),
        contract_size=D("0.01"),
        lot_size=D("1"),
        min_size=D("1"),
        leverage=D("3")
    )

    assert result["contracts"] >= D("1")

    assert result["risk_usdt"] <= D("1.75")

    assert result["initial_margin"] <= D("350")


def test_risk_budget_not_exceeded():

    result = calculate_contracts(
        entry=D("100"),
        stop=D("99.97"),
        capital=D("350"),
        risk_fraction=D("0.005"),
        contract_size=D("0.01"),
        lot_size=D("1"),
        min_size=D("1"),
        leverage=D("3")
    )

    assert result["risk_usdt"] <= D("1.75")

    assert result["initial_margin"] <= D("350")


def test_invalid_contract_size():

    with pytest.raises(ValueError):
        calculate_contracts(
            entry=D("100"),
            stop=D("95"),
            capital=D("350"),
            risk_fraction=D("0.005"),
            contract_size=D("0"),
            lot_size=D("1"),
            min_size=D("1"),
            leverage=D("3")
        )


def test_insufficient_margin():

    with pytest.raises(ValueError):
        calculate_contracts(
            entry=D("100000"),
            stop=D("99999"),
            capital=D("350"),
            risk_fraction=D("0.005"),
            contract_size=D("1"),
            lot_size=D("1"),
            min_size=D("1"),
            leverage=D("1")
        )


def test_invalid_leverage():

    with pytest.raises(ValueError):
        calculate_contracts(
            entry=D("100"),
            stop=D("95"),
            capital=D("350"),
            risk_fraction=D("0.005"),
            contract_size=D("0.01"),
            lot_size=D("1"),
            min_size=D("1"),
            leverage=D("0")
        )
