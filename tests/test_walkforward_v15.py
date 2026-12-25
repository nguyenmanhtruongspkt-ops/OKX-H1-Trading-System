"""
OKX V1.5 Walk-Forward Regression Tests.
"""

from walkforward_v15 import (
    D,
    replay_portfolio,
    walkforward,
)


def make_trade(
    timestamp,
    strategy="S1",
    pnl="1",
    exit_ts=None,
):
    return {
        "start": timestamp,
        "end": (
            timestamp + 1
            if exit_ts is None
            else exit_ts
        ),
        "strategy": strategy,
        "symbol": "BTC",
        "id": timestamp,
        "margin": D("20"),
        "risk": D("1"),
        "pnl": D(pnl),
        "zero_duration": False,
    }


def test_portfolio_replay():
    trades = [
        make_trade(1),
        make_trade(2, pnl="-2"),
    ]

    result = replay_portfolio(
        trades,
        {"S1"},
        D("350"),
        D("0.8"),
        D("0.02"),
        3,
    )

    assert result["pnl_usdt"] == "-1"


def test_overlapping_positions():
    trades = [
        make_trade(
            1,
            exit_ts=5
        ),
        make_trade(2),
    ]

    result = replay_portfolio(
        trades,
        {"S1"},
        D("350"),
        D("0.8"),
        D("0.02"),
        3,
    )

    assert result["accepted"] == 1
    assert result["rejected"] == 1


def test_insufficient_data():
    config = {
        "train_days": 30,
        "test_days": 10,
        "min_train_trades": 1,
        "capital": "350",
        "max_margin_fraction": "0.8",
        "max_risk_fraction": "0.02",
        "max_positions": 3,
    }

    result = walkforward(
        [make_trade(1)],
        config
    )

    assert result["status"] == "INSUFFICIENT_DATA"
