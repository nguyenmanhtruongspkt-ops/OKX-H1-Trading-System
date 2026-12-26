"""
V1.7 Forward Monitor Unit Tests.
"""

from decimal import Decimal

import pytest

from forward_adapter_v17 import adapt
from forward_state_v17 import initial, load
from forward_monitor_v17 import update


NOW = 1700003700000


def make_signal(
    signal_id="TEST-001",
    strategy="S1",
):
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


def config():
    return {
        "symbols": ["BTC-USDT-SWAP"],
        "max_signal_age_minutes": 90,
        "max_entry_deviation_fraction": "0.005",
        "risk_per_trade": "0.005",
        "max_portfolio_risk": "0.02",
        "max_margin_fraction": "0.8",
        "max_positions": 3,
        "leverage": "3",
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
    }


def markets(price="100", timestamp=NOW):
    return {
        "BTC-USDT-SWAP": {
            "price": Decimal(price),
            "ts": timestamp,
            "tickSz": Decimal("0.01"),
            "ctVal": Decimal("0.01"),
            "lotSz": Decimal("1"),
            "minSz": Decimal("1"),
        }
    }


def test_adapter():
    signal = adapt(
        make_signal(),
        NOW,
        90,
    )

    assert signal["id"] == "TEST-001"
    assert signal["strategy"] == "S1"


def test_unclosed_candle():
    with pytest.raises(ValueError):
        adapt(
            make_signal(),
            1700000000000,
            90,
        )


def test_no_automatic_reset(tmp_path):
    missing = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError):
        load(missing)


def test_open_and_deduplicate():
    state = initial()

    events = update(
        state,
        [make_signal()],
        markets(),
        config(),
        NOW,
    )

    assert events[0]["type"] == "PAPER_OPEN"

    assert len(state["positions"]) == 1

    repeated = update(
        state,
        [make_signal()],
        markets(),
        config(),
        NOW,
    )

    assert repeated == []

    assert len(state["positions"]) == 1


def test_monitor_only_strategy():
    state = initial()

    signal = make_signal(strategy="S2")

    events = update(
        state,
        [signal],
        markets(),
        config(),
        NOW,
    )

    assert events[0]["type"] == "MONITOR_ONLY"

    assert len(state["positions"]) == 0


def test_stop_loss_close():
    state = initial()

    update(
        state,
        [make_signal()],
        markets(),
        config(),
        NOW,
    )

    events = update(
        state,
        [],
        markets(
            price="94",
            timestamp=NOW + 60000,
        ),
        config(),
        NOW + 60000,
    )

    assert events[0]["type"] == "PAPER_CLOSE"
    assert events[0]["reason"] == "SL"

    assert len(state["positions"]) == 0


def test_invalid_bracket():
    signal = make_signal()
    signal["stop_loss"] = "105"

    with pytest.raises(ValueError):
        adapt(signal, NOW, 90)


def test_reject_price_deviation():
    state = initial()

    events = update(
        state,
        [make_signal()],
        markets(price="105"),
        config(),
        NOW,
    )

    assert events[0]["reason"] == "ENTRY_PRICE_DEVIATION"


def test_state_initial_capital():
    state = initial()

    assert state["equity"] == "350"
    assert state["mode"] == "PAPER_ONLY"
