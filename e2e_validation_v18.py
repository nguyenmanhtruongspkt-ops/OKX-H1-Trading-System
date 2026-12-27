"""
OKX H1 V1.8
End-to-End Forward Execution Validation

Research only.
Synthetic paper positions.
No real orders.
No portfolio baseline modification.
"""

import argparse
import copy
import json

from decimal import Decimal
from pathlib import Path

from execution_v18 import simulate


VERSION = "1.8"

START = 1700000000000
CANDLE_TS = START + 120000

CONFIG = {
    "fee_bps_per_side": "5",
    "slippage_bps": "5",
    "asof_ms": START + 600000,
}


def make_position(
    direction="LONG",
    signal_id="E2E-001",
):
    if direction == "LONG":
        stop = "95"
        target = "110"
    else:
        stop = "105"
        target = "90"

    return {
        "id": signal_id,
        "symbol": "BTC-USDT-SWAP",
        "strategy": "S1",
        "direction": direction,
        "quantity_base": "1",
        "entry_fill": "100",
        "sl": stop,
        "tp": target,
        "opened_ms": START,
        "status": "PAPER_OPEN",
    }


def make_state(position=None):
    return {
        "version": "1.7",
        "mode": "PAPER_ONLY",
        "initial_capital": "350",
        "equity": "350",
        "positions": [
            position or make_position()
        ],
        "history": [],
        "seen": [],
    }


def make_candles(
    opening="100",
    high="112",
    low="94",
    close="105",
):
    return {
        "BTC-USDT-SWAP": [
            {
                "ts": CANDLE_TS,
                "open": opening,
                "high": high,
                "low": low,
                "close": close,
            }
        ]
    }


def make_scenario(name):
    state = make_state()
    candles = make_candles()
    funding = []

    if name == "sl_tp_same_m1":
        pass

    elif name == "take_profit":
        candles = make_candles(
            "100", "111", "99", "110"
        )

    elif name == "opening_gap":
        candles = make_candles(
            "90", "100", "89", "96"
        )

    elif name == "short_stop_loss":
        state = make_state(
            make_position("SHORT")
        )

        candles = make_candles(
            "100", "106", "98", "104"
        )

    elif name == "funding":
        candles = {}

        funding = [
            {
                "id": "E2E-001",
                "ts": START + 60000,
                "rate": "0.001",
                "mark_price": "100",
            }
        ]

    elif name == "no_exit":
        candles = make_candles(
            "100", "104", "98", "101"
        )

    else:
        raise ValueError(
            "UNKNOWN_SCENARIO"
        )

    return state, candles, funding


def run_case(name):
    state, candles, funding = make_scenario(name)

    original_state = copy.deepcopy(state)

    new_state, events = simulate(
        state,
        candles,
        funding,
        CONFIG,
    )

    # Baseline must remain unchanged.
    assert state == original_state, (
        "BASELINE_MUTATED"
    )

    assert isinstance(new_state, dict)
    assert isinstance(events, list)

    expected_exit = {
        "sl_tp_same_m1": "SL",
        "take_profit": "TP",
        "opening_gap": "SL_GAP",
        "short_stop_loss": "SL",
    }

    if name in expected_exit:
        assert len(events) == 1

        event = events[0]

        assert event["type"] == "PAPER_CLOSE"

        assert event["reason"] == (
            expected_exit[name]
        )

        assert len(new_state["positions"]) == 0

        expected_equity = (
            Decimal("350")
            + Decimal(event["net_pnl"])
        )

        assert Decimal(
            new_state["equity"]
        ) == expected_equity

    elif name == "funding":
        assert len(events) == 1

        assert events[0]["type"] == "FUNDING"

        assert Decimal(
            new_state["equity"]
        ) == Decimal("349.9")

        assert len(
            new_state["positions"]
        ) == 1

    elif name == "no_exit":
        assert events == []

        assert len(
            new_state["positions"]
        ) == 1

    # Serialize and restore paper state.
    restored = json.loads(
        json.dumps(new_state)
    )

    replay_state, repeated_events = simulate(
        restored,
        candles,
        funding,
        CONFIG,
    )

    assert repeated_events == [], (
        "DUPLICATE_EVENTS"
    )

    assert (
        replay_state["equity"]
        == new_state["equity"]
    ), "EQUITY_CHANGED_ON_REPLAY"

    return {
        "scenario": name,
        "status": "PASS",
        "events": events,
        "equity_usdt": new_state["equity"],
        "open_positions": len(
            new_state["positions"]
        ),
    }


def run_all():
    scenarios = [
        "sl_tp_same_m1",
        "take_profit",
        "opening_gap",
        "short_stop_loss",
        "funding",
        "no_exit",
    ]

    results = [
        run_case(name)
        for name in scenarios
    ]

    return {
        "version": VERSION,
        "mode": "SYNTHETIC_E2E_NO_ORDERS",
        "status": "PASS",
        "scenario_count": len(results),
        "results": results,
        "limitations": [
            "Synthetic market data",
            "No actual exchange fills",
            "No live funding valuation",
            "No continuous mark-to-market",
            "No real trading orders",
        ],
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output",
        default="output/v18_e2e",
    )

    args = parser.parse_args()

    report = run_all()

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    (output / "e2e_report.json").write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "status": report["status"],
                "scenarios": report["scenario_count"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
