"""
OKX V1.3.5D Portfolio Regression Tests.
"""

from decimal import Decimal

import pytest

from portfolio_v135d import simulate, D


def make_trade(
    symbol,
    start,
    end,
    margin="50",
    risk="1",
    pnl="2"
):
    return {
        "symbol": symbol,
        "start": start,
        "end": end,
        "margin": D(margin),
        "risk": D(risk),
        "pnl": D(pnl),
        "source_row": 0,
        "strategy": "S1",
        "direction": "LONG",
    }


def test_shared_margin():
    trades = [
        make_trade(
            "BTC-USDT-SWAP",
            1,
            10,
            margin="200"
        ),
        make_trade(
            "ETH-USDT-SWAP",
            2,
            11,
            margin="100"
        ),
    ]

    decisions, _, _ = simulate(trades)

    assert decisions[0]["decision"] == "ACCEPT"
    assert decisions[1]["decision"] == "REJECT"
    assert decisions[1]["reason"] == "MARGIN_LIMIT"


def test_duplicate_symbol():
    trades = [
        make_trade("BTC-USDT-SWAP", 1, 10),
        make_trade("BTC-USDT-SWAP", 2, 11),
    ]

    decisions, _, _ = simulate(trades)

    assert decisions[1]["reason"] == "DUPLICATE_SYMBOL"


def test_exit_before_entry():
    trades = [
        make_trade(
            "BTC-USDT-SWAP",
            1,
            2,
            pnl="-5"
        ),
        make_trade(
            "BTC-USDT-SWAP",
            2,
            3,
            pnl="10"
        ),
    ]

    decisions, _, report = simulate(trades)

    assert all(
        row["decision"] == "ACCEPT"
        for row in decisions
    )

    assert D(
        report["final_equity_usdt"]
    ) == Decimal("355")


def test_risk_limit():
    trades = [
        make_trade(
            "BTC-USDT-SWAP",
            1,
            10,
            risk="5"
        ),
        make_trade(
            "ETH-USDT-SWAP",
            2,
            11,
            risk="5"
        ),
    ]

    decisions, _, _ = simulate(trades)

    assert decisions[1]["reason"] == "RISK_LIMIT"


def test_drawdown():
    trades = [
        make_trade(
            "BTC-USDT-SWAP",
            1,
            2,
            pnl="-35"
        )
    ]

    _, _, report = simulate(trades)

    assert D(
        report["max_drawdown_fraction"]
    ) == Decimal("0.1")


def test_invalid_limits():
    with pytest.raises(ValueError):
        simulate([], max_positions=0)


def test_max_positions():
    trades = [
        make_trade("BTC-USDT-SWAP", 1, 10),
        make_trade("ETH-USDT-SWAP", 2, 11),
        make_trade("SOL-USDT-SWAP", 3, 12),
        make_trade("BNB-USDT-SWAP", 4, 13),
    ]

    decisions, _, _ = simulate(trades)

    assert decisions[3]["reason"] == "MAX_POSITIONS"
