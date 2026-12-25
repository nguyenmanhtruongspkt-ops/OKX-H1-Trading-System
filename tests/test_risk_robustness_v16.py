"""
OKX V1.6 Risk Robustness Tests.
"""

from decimal import Decimal

import pytest

from risk_robustness_v16 import (
    D,
    stress_trade,
    analyze,
)


def make_trade():
    return {
        "entry": D("100"),
        "exit": D("110"),
        "quantity": D("1"),
        "net": D("9"),
        "strategy": "S1",
        "zero_duration": False,
    }


def test_baseline():
    result = stress_trade(
        make_trade(),
        D("0"),
        D("0"),
        D("0"),
    )

    assert result == Decimal("9")


def test_incremental_fee():
    result = stress_trade(
        make_trade(),
        D("10"),
        D("0"),
        D("0"),
    )

    assert result == Decimal("8.79")


def test_stress_monotonic():
    trade = make_trade()

    moderate = stress_trade(
        trade,
        D("2"),
        D("2"),
        D("2"),
    )

    severe = stress_trade(
        trade,
        D("5"),
        D("5"),
        D("5"),
    )

    assert severe < moderate


def test_negative_stress_rejected():
    config = {
        "scenarios": [
            {
                "name": "invalid",
                "extra_fee_bps": "-1",
                "extra_slippage_bps": "0",
                "stop_gap_bps": "0",
            }
        ]
    }

    with pytest.raises(ValueError):
        analyze(
            [make_trade()],
            config
        )


def test_nonfinite_decimal():
    with pytest.raises(ValueError):
        D("NaN")
