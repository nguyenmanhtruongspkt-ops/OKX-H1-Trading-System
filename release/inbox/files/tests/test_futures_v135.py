"""
Regression tests for Futures Simulation Engine V1.3.5B.
Research only.
"""

from decimal import Decimal

import pytest

from futures_v135 import (
    D,
    floor_step,
    normalize_prices,
    calculate_position,
    simulate_trade,
)


META = {
    "tickSz": "0.01",
    "ctVal": "0.01",
    "lotSz": "1",
    "minSz": "1",
}


def make_trade():
    return {
        "strategy": "S1",
        "setup": "TEST",
        "direction": "LONG",
        "signal_ts": "1000",
        "entry_ts": "2000",
        "exit_ts": "3000",
        "entry": "100",
        "sl": "95",
        "tp": "110",
        "exit": "105",
    }


def test_decimal_conversion():
    assert D("1.25") == Decimal("1.25")


def test_invalid_decimal():
    with pytest.raises(ValueError):
        D("NaN")


def test_lot_rounding():
    assert floor_step(
        Decimal("12.7"),
        Decimal("1")
    ) == Decimal("12")


def test_long_normalization():
    entry, stop, target = normalize_prices(
        "LONG",
        Decimal("100.123"),
        Decimal("95.127"),
        Decimal("110.128"),
        Decimal("0.01"),
    )

    assert stop < entry < target

    for price in (entry, stop, target):
        assert price % Decimal("0.01") == 0


def test_short_normalization():
    entry, stop, target = normalize_prices(
        "SHORT",
        Decimal("100.123"),
        Decimal("105.127"),
        Decimal("90.128"),
        Decimal("0.01"),
    )

    assert target < entry < stop


def test_contract_risk():
    result = calculate_position(
        entry=Decimal("100"),
        stop=Decimal("95"),
        capital=Decimal("350"),
        risk_fraction=Decimal("0.005"),
        leverage=Decimal("3"),
        ct_val=Decimal("0.01"),
        lot_size=Decimal("1"),
        min_size=Decimal("1"),
    )

    assert result["risk_usdt"] <= Decimal("1.75")
    assert result["initial_margin"] <= Decimal("350")


def test_invalid_contract_parameters():
    with pytest.raises(ValueError):
        calculate_position(
            entry=Decimal("100"),
            stop=Decimal("95"),
            capital=Decimal("350"),
            risk_fraction=Decimal("0.005"),
            leverage=Decimal("0"),
            ct_val=Decimal("0.01"),
            lot_size=Decimal("1"),
            min_size=Decimal("1"),
        )


def test_futures_simulation():
    result = simulate_trade(
        trade=make_trade(),
        metadata=META,
        mode="candidate",
        capital=Decimal("350"),
        risk_fraction=Decimal("0.005"),
        leverage=Decimal("3"),
        fee_bps=Decimal("5"),
        funding_events=None,
    )

    assert result["risk_violation"] is False
    assert result["margin_violation"] is False
    assert result["invalid_tick"] is False


def test_invalid_direction():
    trade = make_trade()
    trade["direction"] = "INVALID"

    with pytest.raises(ValueError):
        simulate_trade(
            trade=trade,
            metadata=META,
            mode="candidate",
            capital=Decimal("350"),
            risk_fraction=Decimal("0.005"),
            leverage=Decimal("3"),
            fee_bps=Decimal("5"),
            funding_events=None,
        )
