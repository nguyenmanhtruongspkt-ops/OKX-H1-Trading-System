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

from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.8"


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("INVALID_NUMBER") from exc

    if not result.is_finite():
        raise ValueError("NON_FINITE_NUMBER")

    return result


def simulate(state, candles, funding, config):
    """
    Execute a deterministic paper-trading replay.

    Returns:
        new_state, events

    Does not mutate the input state.
    """

    if state.get("mode") != "PAPER_ONLY":
        raise ValueError("PAPER_ONLY_REQUIRED")

    if not isinstance(candles, dict):
        raise ValueError("INVALID_CANDLES")

    if not isinstance(funding, list):
        raise ValueError("INVALID_FUNDING")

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
    close_times = {}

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

    # ==================================================
    # 1. M1 EXECUTION REPLAY
    # ==================================================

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

        stop = D(position["sl"])
        target = D(position["tp"])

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
        processed_timestamps = []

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

            processed_timestamps.append(timestamp)

            # Do not infer the intrabar sequence
            # of the candle containing the entry.
            if timestamp < opened_ms + 60000:
                continue

            exit_price = None
            reason = None

            # ------------------------------------------
            # LONG
            # ------------------------------------------

            if direction == "LONG":

                if opening <= stop:
                    exit_price = opening
                    reason = "SL_GAP"

                elif opening >= target:
                    exit_price = opening
                    reason = "TP_GAP"

                elif low <= stop:
                    exit_price = stop
                    reason = "SL"

                elif high >= target:
                    exit_price = target
                    reason = "TP"

            # ------------------------------------------
            # SHORT
            # ------------------------------------------

            else:

                if opening >= stop:
                    exit_price = opening
                    reason = "SL_GAP"

                elif opening <= target:
                    exit_price = opening
                    reason = "TP_GAP"

                elif high >= stop:
                    exit_price = stop
                    reason = "SL"

                elif low <= target:
                    exit_price = target
                    reason = "TP"

            if exit_price is None:
                continue

            # ------------------------------------------
            # Execution slippage
            # ------------------------------------------

            if direction == "LONG":
                exit_fill = (
                    exit_price
                    * (D("1") - slippage)
                )
            else:
                exit_fill = (
                    exit_price
                    * (D("1") + slippage)
                )

            # ------------------------------------------
            # PnL and fees
            # ------------------------------------------

            gross_pnl = (
                (exit_fill - entry)
                * quantity
                * sign
            )

            exit_fee = (
                exit_fill
                * quantity
                * fee
            )

            net_pnl = gross_pnl - exit_fee

            equity += net_pnl

            close_times[position["id"]] = timestamp

            exit_event = {
                "type": "PAPER_CLOSE",
                "id": position["id"],
                "symbol": symbol,
                "timestamp": timestamp,
                "reason": reason,
                "exit_fill": str(exit_fill),
                "gross_pnl": str(gross_pnl),
                "exit_fee": str(exit_fee),
                "net_pnl": str(net_pnl),
            }

            events.append(exit_event)

            break

        # ----------------------------------------------
        # Update processed candle timestamp
        # ----------------------------------------------

        if processed_timestamps:
            if exit_event is not None:
                newest = exit_event["timestamp"]
            else:
                newest = processed_timestamps[-1]

            last_candle_ts[symbol] = max(
                previous_ts,
                newest,
            )

        if exit_event is None:
            remaining_positions.append(position)

    # ==================================================
    # 2. FUNDING ACCOUNTING
    # ==================================================

    for record in sorted(
        funding,
        key=lambda item: int(item["ts"])
    ):
        position_id = str(record["id"])
        timestamp = int(record["ts"])

        funding_key = (
            f"{position_id}:{timestamp}"
        )

        if funding_key in funding_seen:
            continue

        if timestamp > asof_ms:
            raise ValueError("FUTURE_FUNDING")

        matching_position = next(
            (
                position
                for position in positions
                if (
                    str(position["id"]) == position_id
                    and int(position["opened_ms"])
                    < timestamp
                )
            ),
            None,
        )

        if matching_position is None:
            continue

        if (
            position_id in close_times
            and timestamp >= close_times[position_id]
        ):
            continue

        rate = D(record["rate"])
        mark_price = D(record["mark_price"])

        if mark_price <= 0:
            raise ValueError("INVALID_MARK_PRICE")

        quantity = D(
            matching_position["quantity_base"]
        )

        direction_sign = (
            D("1")
            if matching_position["direction"] == "LONG"
            else D("-1")
        )

        funding_cost = (
            mark_price
            * quantity
            * rate
            * direction_sign
        )

        cashflow = -funding_cost

        equity += cashflow

        funding_seen.add(funding_key)

        events.append({
            "type": "FUNDING",
            "id": position_id,
            "timestamp": timestamp,
            "cashflow_usdt": str(cashflow),
        })

    # ==================================================
    # 3. EQUITY AND DRAWDOWN
    # ==================================================

    running_equity = D(state["equity"])

    for event in sorted(
        events,
        key=lambda item: item["timestamp"]
    ):

        if event["type"] == "PAPER_CLOSE":
            running_equity += D(
                event["net_pnl"]
            )

        elif event["type"] == "FUNDING":
            running_equity += D(
                event["cashflow_usdt"]
            )

        peak_equity = max(
            peak_equity,
            running_equity,
        )

        if peak_equity > 0:
            drawdown = (
                (peak_equity - running_equity)
                / peak_equity
                * D("100")
            )
        else:
            drawdown = D("0")

        max_drawdown = max(
            max_drawdown,
            drawdown,
        )

    # ==================================================
    # 4. BUILD NEW STATE
    # ==================================================

    new_state = dict(state)

    new_state.update({
        "execution_version": VERSION,
        "equity": str(equity),
        "peak_equity": str(peak_equity),
        "max_drawdown_pct": str(max_drawdown),
        "positions": remaining_positions,
        "last_candle_ts": last_candle_ts,
        "funding_seen": sorted(funding_seen),
        "history": (
            list(state.get("history", []))
            + events
        ),
    })

    # Mandatory return for integration tests.
    return new_state, events


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--state",
        required=True,
    )

    parser.add_argument(
        "--candles",
        required=True,
    )

    parser.add_argument(
        "--funding",
        required=True,
    )

    parser.add_argument(
        "--config",
        default="config_v18.json",
    )

    parser.add_argument(
        "--output",
        default="output/v18",
    )

    args = parser.parse_args()

    state = json.loads(
        Path(args.state).read_text(
            encoding="utf-8"
        )
    )

    candles = json.loads(
        Path(args.candles).read_text(
            encoding="utf-8"
        )
    )

    funding = json.loads(
        Path(args.funding).read_text(
            encoding="utf-8"
        )
    )

    config = json.loads(
        Path(args.config).read_text(
            encoding="utf-8"
        )
    )

    new_state, events = simulate(
        state,
        candles,
        funding,
        config,
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Keep V1.7 state untouched.
    (output / "portfolio_v18.json").write_text(
        json.dumps(
            new_state,
            indent=2,
        ),
        encoding="utf-8",
    )

    report = {
        "version": VERSION,
        "mode": "PAPER_ONLY",
        "events": events,
        "equity_usdt": new_state["equity"],
        "max_drawdown_pct": new_state[
            "max_drawdown_pct"
        ],
        "open_positions": len(
            new_state["positions"]
        ),
        "research_only": True,
    }

    (output / "report_v18.json").write_text(
        json.dumps(
            report,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            report,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
