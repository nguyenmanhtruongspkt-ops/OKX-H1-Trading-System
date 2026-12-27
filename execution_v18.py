"""
OKX H1 Trading System V1.8
Forward Execution Accuracy

Research and paper trading only.
No real orders.
No API credentials.

Features:
- M1 candle execution replay
- Stop Loss / Take Profit
- Conservative same-candle SL priority
- Opening gap handling
- Execution fees and slippage
- Funding ledger
- Equity and drawdown tracking
- Duplicate candle and funding protection
"""

import argparse
import json

from decimal import Decimal
from pathlib import Path


VERSION = "1.8"


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("NON_FINITE_NUMBER")

    return result


def simulate(state, candles, funding, config):
    if state.get("mode") != "PAPER_ONLY":
        raise ValueError("PAPER_ONLY_REQUIRED")

    equity = D(state["equity"])

    peak_equity = D(
        state.get("peak_equity", equity)
    )

    max_drawdown = D(
        state.get("max_drawdown_pct", "0")
    )

    last_candle_ts = dict(
        state.get("last_candle_ts", {})
    )

    funding_seen = set(
        state.get("funding_seen", [])
    )

    positions = list(state["positions"])
    remaining_positions = []

    events = []

    fee = (
        D(config["fee_bps_per_side"])
        / D("10000")
    )

    slippage = (
        D(config["slippage_bps"])
        / D("10000")
    )

    asof_ms = int(config["asof_ms"])

    if not D("0") <= fee < D("1"):
        raise ValueError("INVALID_FEE")

    if not D("0") <= slippage < D("1"):
        raise ValueError("INVALID_SLIPPAGE")

    # --------------------------------------------------
    # 1. M1 execution replay
    # --------------------------------------------------

    for position in positions:
        symbol = position["symbol"]
        direction = position["direction"]

        if direction not in ("LONG", "SHORT"):
            raise ValueError("INVALID_DIRECTION")

        sign = (
            D("1")
            if direction == "LONG"
            else D("-1")
        )

        quantity = D(
            position["quantity_base"]
        )

        entry = D(
            position["entry_fill"]
        )

        stop = D(
            position["sl"]
        )

        target = D(
            position["tp"]
        )

        opened_ms = int(
            position["opened_ms"]
        )

        if quantity <= 0 or entry <= 0:
            raise ValueError("INVALID_POSITION")

        if direction == "LONG":
            valid = stop < entry < target
        else:
            valid = target < entry < stop

        if not valid:
            raise ValueError("INVALID_POSITION_BRACKET")

        rows = sorted(
            candles.get(symbol, []),
            key=lambda row: int(row["ts"])
        )

        previous_ts = int(
            last_candle_ts.get(symbol, 0)
        )

        exit_event = None

        for row in rows:
            timestamp = int(row["ts"])

            if timestamp <= previous_ts:
                continue

            if timestamp + 60000 > asof_ms:
                raise ValueError("UNCLOSED_M1_CANDLE")

            opening = D(row["open"])
            high = D(row["high"])
            low = D(row["low"])
            close = D(row["close"])

            if not (
                D("0") < low
                <= min(opening, close)
                <= max(opening, close)
                <= high
            ):
                raise ValueError("INVALID_OHLC")

