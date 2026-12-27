"""
V1.8 Forward Shadow Execution Tests.
Synthetic data only.
"""

from decimal import Decimal

import pytest

from shadow_state_v18 import initial, load
from shadow_execution_v18 import (
    update,
    parse_signal,
)


NOW = 1700003700000


def config():
    return {
        "mode": "PAPER_ONLY",
        "symbols": ["BTC-USDT-SWAP"],
        "risk_per_trade": "0.005",
        "max_portfolio_risk": "0.02",
        "max_margin_fraction": "0.8",
        "max_positions": 3,
        "leverage": "3",
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
        "max_entry_deviation": "0.005",
        "max_signal_age_minutes": 90,
    }


def signal(signal_id="TEST-001", strategy="S1"):
    return {
        "id": signal_id,
        "symbol": "BTC-USDT-SWAP",
        "strategy": strategy,
        "direction": "LONG",
        "entry": "100",
        "stop_loss": "95",
        "take_profit": "110",
        "candle_ts": 1700000000000,
        "timeframe": "1H",
    }


def markets():
    return {
        "BTC-USDT-SWAP": {
            "price": Decimal("100"),
            "ctVal": Decimal("0.01"),
            "lotSz": Decimal("1"),
            "minSz": Decimal("1"),
        }
    }


def test_open_and_duplicate():
    state = initial()

    events = update(
        state,
        [signal()],
        markets(),
        {},
        config(),
        NOW,
    )

    assert events[0]["type"] == "OPEN"
    assert len(state["positions"]) == 1

    repeated = update(
        state,
        [signal()],
        markets(),
        {},
        config(),
        NOW,
    )

    assert repeated == []


def test_monitor_only():
    state = initial()

    events = update(
        state,
        [signal(strategy="S2")],
        markets(),
        {},
        config(),
        NOW,
    )

    assert events[0]["type"] == "MONITOR_ONLY"


def test_close_position():
    state = initial()

    update(
        state,
        [signal()],
        markets(),
        {},
        config(),
        NOW,
    )

    candle = {
        "ts": NOW + 60000,
        "open": Decimal("100"),
        "high": Decimal("112"),
        "low": Decimal("94"),
    }

    events = update(
        state,
        [],
        markets(),
        {
            "BTC-USDT-SWAP": [candle]
        },
        config(),
        NOW + 120000,
    )

    assert events[0]["reason"] == "SL"
    assert len(state["positions"]) == 0


def test_missing_state(tmp_path):
    missing = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError):
        load(missing)


def test_invalid_bracket():
    invalid = signal()
    invalid["stop_loss"] = "105"

    with pytest.raises(ValueError):
        parse_signal(
            invalid,
            NOW,
            config(),
        )
