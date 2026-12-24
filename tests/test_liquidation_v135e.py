"""
V1.3.5E Liquidation Risk Tests.
"""

from decimal import Decimal

import pytest

from liquidation_v135e import (
    D,
    liquidation_price,
    stress_position,
    analyze_trade,
    run_analysis,
    build_report,
)


def make_decision():
    return {
        "symbol": "BTC-USDT-SWAP",
        "source_row": "0",
        "strategy": "S1",
        "direction": "LONG",
        "entry_ts": "1700000000000",
        "exit_ts": "1700010000000",
        "decision": "ACCEPT",
        "margin_usdt": "33.33333333333333333333333333",
        "risk_usdt": "5",
    }


def make_source():
    return {
        "direction": "LONG",
        "entry": "100",
        "sl": "95",
        "quantity_base": "1",
    }


def test_decimal():
    assert D("0.005") == Decimal("0.005")


def test_invalid_decimal():
    with pytest.raises(ValueError):
        D("NaN")


def test_long_liquidation_below_entry():
    result = liquidation_price(
        "LONG",
        "100",
        "1",
        "33",
        "0.005"
    )

    assert result < Decimal("100")


def test_short_liquidation_above_entry():
    result = liquidation_price(
        "SHORT",
        "100",
        "1",
        "33",
        "0.005"
    )

    assert result > Decimal("100")


def test_long_zero_price_not_liquidated():
    result = liquidation_price(
        "LONG",
        "100",
        "1",
        "110",
        "0.005"
    )

    assert result is None


def test_invalid_maintenance_rate():
    with pytest.raises(ValueError):
        liquidation_price(
            "LONG",
            "100",
            "1",
            "33",
            "1"
        )


def test_long_stress_loss():
    result = stress_position(
        "LONG",
        "100",
        "1",
        "33",
        "0.005",
        "0.10"
    )

    assert Decimal(
        result["unrealized_pnl"]
    ) == Decimal("-10")


def test_short_stress_loss():
    result = stress_position(
        "SHORT",
        "100",
        "1",
        "33",
        "0.005",
        "0.10"
    )

    assert Decimal(
        result["unrealized_pnl"]
    ) == Decimal("-10")


def test_stress_breach():
    result = stress_position(
        "LONG",
        "100",
        "1",
        "5",
        "0.005",
        "0.20"
    )

    assert result["maintenance_breach"] is True


def test_stop_before_liquidation():
    result = analyze_trade(
        make_decision(),
        make_source(),
        Decimal("0.005")
    )

    assert result["stop_before_liquidation"] is True


def test_zero_duration_flag():
    decision = make_decision()

    decision["exit_ts"] = decision["entry_ts"]

    result = analyze_trade(
        decision,
        make_source(),
        Decimal("0.005")
    )

    assert result["zero_duration"] is True


def test_rejected_trade_excluded():
    decision = make_decision()
    decision["decision"] = "REJECT"

    with pytest.raises(
        ValueError,
        match="No accepted trades"
    ):
        run_analysis(
            [decision],
            {"BTC-USDT-SWAP": [make_source()]},
            Decimal("0.005")
        )


def test_source_row_alignment():
    decision = make_decision()
    decision["source_row"] = "5"

    with pytest.raises(
        ValueError,
        match="Source row"
    ):
        run_analysis(
            [decision],
            {"BTC-USDT-SWAP": [make_source()]},
            Decimal("0.005")
        )


def test_report():
    result = analyze_trade(
        make_decision(),
        make_source(),
        Decimal("0.005")
    )

    report = build_report(
        [result],
        Decimal("0.005")
    )

    assert report["accepted_trades_analyzed"] == 1
    assert report["research_only"] is True
