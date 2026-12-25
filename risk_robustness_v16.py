"""
OKX H1 V1.6
Risk & Execution Robustness

Research only. No live orders.

Incremental execution-cost stress testing.
"""

import argparse
import csv
import json

from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.6"

SYMBOLS = (
    "BTC",
    "ETH",
    "SOL",
    "BNB",
    "OKB",
)


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid numeric value")

    if not result.is_finite():
        raise ValueError("Non-finite value")

    return result


def read_trades(folder):
    trades = []

    for symbol in SYMBOLS:
        path = Path(folder) / (
            symbol + "-USDT-SWAP.csv"
        )

        with path.open(
            newline="",
            encoding="utf-8-sig"
        ) as file:
            rows = list(csv.DictReader(file))

        if not rows:
            raise ValueError(
                f"Empty trade file: {path}"
            )

        for index, row in enumerate(rows):
            start = int(row["entry_ts"])
            end = int(row["exit_ts"])

            if start < 10**12 or end < start:
                raise ValueError(
                    "Invalid timestamps"
                )

            direction = row["direction"]

            if direction not in (
                "LONG",
                "SHORT"
            ):
                raise ValueError(
                    "Invalid direction"
                )

            quantity = D(
                row["quantity_base"]
            )

            entry = D(
                row["entry"]
            )

            exit_price = D(
                row["exit"]
            )

            if min(
                quantity,
                entry,
                exit_price
            ) <= 0:
                raise ValueError(
                    "Invalid trade parameters"
                )

            net = D(
                row["net_usdt_incl_funding"]
            )

            fees = D(
                row["fees_usdt"]
            )

            funding = D(
                row["funding_usdt"]
            )

            if fees < 0:
                raise ValueError(
                    "Invalid trading fees"
                )

            trades.append({
                "symbol": symbol,
                "source_row": index,
                "strategy": row["strategy"],
                "direction": direction,
                "entry_ts": start,
                "exit_ts": end,
                "quantity": quantity,
                "entry": entry,
                "exit": exit_price,
                "net": net,
                "fees": fees,
                "funding": funding,
                "zero_duration": start == end,
            })

    return trades


def stress_trade(
    trade,
    extra_fee_bps,
    extra_slippage_bps,
    stop_gap_bps
):
    """
    Incremental costs beyond those already
    included in V1.3.5C.

    Stop gap is applied to every trade as
    a hypothetical worst-case penalty.
    """

    entry = trade["entry"]
    exit_price = trade["exit"]
    quantity = trade["quantity"]

    round_trip_notional = (
        entry + exit_price
    ) * quantity

    additional_fees = (
        round_trip_notional
        * extra_fee_bps
        / D("10000")
    )

    additional_slippage = (
        round_trip_notional
        * extra_slippage_bps
        / D("10000")
    )

    additional_gap = (
        exit_price
        * quantity
        * stop_gap_bps
        / D("10000")
    )

    stressed_pnl = (
        trade["net"]
        - additional_fees
        - additional_slippage
        - additional_gap
    )

    return stressed_pnl


def analyze(trades, config):
    scenarios = config["scenarios"]

    if not scenarios:
        raise ValueError(
            "No stress scenarios"
        )

    results = []

    for scenario in scenarios:
        fee = D(
            scenario["extra_fee_bps"]
        )

        slippage = D(
            scenario["extra_slippage_bps"]
        )

        gap = D(
            scenario["stop_gap_bps"]
        )

        if min(fee, slippage, gap) < 0:
            raise ValueError(
                "Negative stress parameter"
            )

        pnl = [
            stress_trade(
                trade,
                fee,
                slippage,
                gap
            )
            for trade in trades
        ]

        by_strategy = {}

        strategies = sorted(
            set(
                trade["strategy"]
                for trade in trades
            )
        )

        for strategy in strategies:
            values = [
                value
                for trade, value in zip(
                    trades,
                    pnl
                )
                if trade["strategy"] == strategy
            ]

            by_strategy[strategy] = {
                "trades": len(values),

                "net_usdt": str(
                    sum(values, D("0"))
                ),
            }

        results.append({
            "name": scenario["name"],
            "trades": len(trades),

            "net_usdt": str(
                sum(pnl, D("0"))
            ),

            "losing_trades": sum(
                value < 0
                for value in pnl
            ),

            "by_strategy": by_strategy,
        })

    return {
        "version": VERSION,

        "status": "RESEARCH_ONLY_NOT_VALIDATED",

        "trade_count": len(trades),

        "zero_duration_count": sum(
            trade["zero_duration"]
            for trade in trades
        ),

        "scenarios": results,

        "limitations": [
            "Stress costs are incremental to V1.3.5C",
            "Stop gap is hypothetical for every exit",
            "Portfolio allocation is not rerun",
            "No intrabar price path",
            "No mark-to-market liquidation",
            "No real execution fill simulation",
        ],
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        required=True
    )

    parser.add_argument(
        "--config",
        default="risk_scenarios_v16.json"
    )

    parser.add_argument(
        "--output",
        default="output/v16"
    )

    args = parser.parse_args()

    config = json.loads(
        Path(args.config).read_text(
            encoding="utf-8"
        )
    )

    trades = read_trades(
        args.input
    )

    report = analyze(
        trades,
        config
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True
    )

    (output / "report.json").write_text(
        json.dumps(
            report,
            indent=2
        ),
        encoding="utf-8"
    )

    print(json.dumps({
        "status": report["status"],
        "trades": report["trade_count"],
    }, indent=2))


if __name__ == "__main__":
    main()
