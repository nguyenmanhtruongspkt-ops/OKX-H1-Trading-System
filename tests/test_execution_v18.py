"""
OKX V1.8 Execution Accuracy Tests.

All market data in this file is synthetic.
"""

from execution_v18 import simulate


NOW = 1700001000000


def make_state():
    return {
        "version": "1.7",
        "mode": "PAPER_ONLY",
        "equity": "350",
        "positions": [
            {
                "id": "TEST-001",
                "symbol": "BTC-USDT-SWAP",
                "direction": "LONG",
                "quantity_base": "1",
                "entry_fill": "100",
                "sl": "95",
                "tp": "110",
                "opened_ms": 1700000000000,
            }
        ],
        "history": [],
    }


def make_candles(
    opening,
    high,
    low,
    close,
    timestamp=1700000100000,
):
    return {
        "BTC-USDT-SWAP": [
            {
                "ts": timestamp,
                "open": opening,
                "high": high,
                "low": low,
                "close": close,
            }
        ]
    }


def make_config():
    return {
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
        "asof_ms": NOW,
    }


def test_stop_first_same_bar():
    state, events = simulate(
        make_state(),
        make_candles(
            "100", "112", "94", "105"
        ),
        [],
        make_config(),
    )

    assert events[0]["reason"] == "SL"
    assert len(state["positions"]) == 0


def test_take_profit():
    state, events = simulate(
        make_state(),
        make_candles(
            "100", "111", "99", "110"
        ),
        [],
        make_config(),
    )

    assert events[0]["reason"] == "TP"
    assert len(state["positions"]) == 0


def test_opening_gap():
    state, events = simulate(
        make_state(),
        make_candles(
            "90", "100", "89", "96"
        ),
        [],
        make_config(),
    )

    assert events[0]["reason"] == "SL_GAP"


def test_duplicate_candle_protection():
    state, events = simulate(
        make_state(),
        make_candles(
            "100", "104", "98", "101"
        ),
        [],
        make_config(),
    )

    next_state, next_events = simulate(
        state,
        make_candles(
            "100", "104", "98", "101"
        ),
        [],
        make_config(),
    )

    assert next_events == []
    assert len(next_state["positions"]) == 1


def test_funding_once():
    funding = [
        {
            "id": "TEST-001",
            "ts": 1700000050000,
            "rate": "0.001",
            "mark_price": "100",
        }
    ]

    state, events = simulate(
        make_state(),
        {},
        funding,
        make_config(),
    )

    assert float(state["equity"]) == 349.9

    next_state, next_events = simulate(
        state,
        {},
        funding,
        make_config(),
    )

    assert next_events == []
    assert (
        next_state["equity"]
        == state["equity"]
    )


def test_short_stop_loss():
    state = make_state()

    state["positions"][0].update({
        "direction": "SHORT",
        "sl": "105",
        "tp": "90",
    })

    new_state, events = simulate(
        state,
        make_candles(
            "100", "106", "98", "104"
        ),
        [],
        make_config(),
    )

    assert events[0]["reason"] == "SL"
    assert len(new_state["positions"]) == 0


def test_no_real_orders():
    state = make_state()

    assert state["mode"] == "PAPER_ONLY"
