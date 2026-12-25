"""
OKX H1 V1.5 Unified Walk-Forward Validation.

Research only. No live orders.

Rolling strategy selection using historical trades.
OOS portfolio is replayed with shared capital.
"""

import argparse
import csv
import json

from decimal import Decimal
from pathlib import Path


VERSION = "1.5"

SYMBOLS = (
    "BTC",
    "ETH",
    "SOL",
    "BNB",
    "OKB",
)

DAY_MS = 86400000


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("Non-finite number")

    return result


def load_trades(folder):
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
                    "Invalid trade timestamps"
                )

            if row["direction"] not in (
                "LONG",
                "SHORT"
            ):
                raise ValueError(
                    "Invalid direction"
                )

            for field in (
                "invalid_tick",
                "risk_violation",
                "margin_violation",
            ):
                if row[field].lower() == "true":
                    raise ValueError(
                        f"Invalid trade: {field}"
                    )

            margin = D(
                row["initial_margin_usdt"]
            )

            risk = D(
                row["risk_usdt"]
            )

            pnl = D(
                row["net_usdt_incl_funding"]
            )

            if margin <= 0 or risk <= 0:
                raise ValueError(
                    "Invalid margin or risk"
                )

            trades.append({
                "symbol": symbol,
                "id": index,
                "strategy": row["strategy"],
                "start": start,
                "end": end,
                "margin": margin,
                "risk": risk,
                "pnl": pnl,
                "zero_duration": start == end,
            })

    return sorted(
        trades,
        key=lambda row: (
            row["start"],
            row["symbol"],
            row["id"],
        )
    )


def replay_portfolio(
    trades,
    selected_strategies,
    capital,
    margin_fraction,
    risk_fraction,
    max_positions,
):
    equity = D(capital)

    active = []
    accepted = []
    rejected = []

    peak = equity
    max_drawdown = D("0")

    def close_positions(timestamp):
        nonlocal equity
        nonlocal peak
        nonlocal max_drawdown

        closing = sorted(
            [
                trade
                for trade in active
                if trade["end"] <= timestamp
            ],
            key=lambda row: (
                row["end"],
                row["symbol"],
                row["id"],
            )
        )

        for trade in closing:
            equity += trade["pnl"]

            peak = max(peak, equity)

            drawdown = (
                peak - equity
            ) / peak

            max_drawdown = max(
                max_drawdown,
                drawdown
            )

            active.remove(trade)

    for trade in trades:
        close_positions(trade["start"])

        if (
            trade["strategy"]
            not in selected_strategies
        ):
            continue

        reason = None

        used_margin = sum(
            (
                position["margin"]
                for position in active
            ),
            D("0")
        )

        used_risk = sum(
            (
                position["risk"]
                for position in active
            ),
            D("0")
        )

        if equity <= 0:
            reason = "EQUITY_DEPLETED"

        elif any(
            position["symbol"] == trade["symbol"]
            for position in active
        ):
            reason = "DUPLICATE_SYMBOL"

        elif len(active) >= max_positions:
            reason = "MAX_POSITIONS"

        elif (
            used_margin + trade["margin"]
            > equity * margin_fraction
        ):
            reason = "MARGIN_LIMIT"

        elif (
            used_risk + trade["risk"]
            > equity * risk_fraction
        ):
            reason = "RISK_LIMIT"

        if reason:
            rejected.append(reason)

        else:
            active.append(trade)
            accepted.append(trade)

    close_positions(10**16)

    return {
        "accepted": len(accepted),
        "rejected": len(rejected),

        "pnl_usdt": str(
            equity - D(capital)
        ),

        "end_equity_usdt": str(equity),

        "max_drawdown_fraction": str(
            max_drawdown
        ),

        "zero_duration_accepted": sum(
            trade["zero_duration"]
            for trade in accepted
        ),
    }


def walkforward(trades, config):
    train_days = int(
        config["train_days"]
    )

    test_days = int(
        config["test_days"]
    )

    train_ms = train_days * DAY_MS
    test_ms = test_days * DAY_MS

    if train_ms <= 0 or test_ms <= 0:
        raise ValueError(
            "Invalid window length"
        )

    capital = D(config["capital"])

    margin_fraction = D(
        config["max_margin_fraction"]
    )

    risk_fraction = D(
        config["max_risk_fraction"]
    )

    max_positions = int(
        config["max_positions"]
    )

    if (
        capital <= 0
        or not 0 < margin_fraction <= 1
        or not 0 < risk_fraction <= 1
        or max_positions < 1
    ):
        raise ValueError(
            "Invalid portfolio limits"
        )

    first = min(
        trade["start"]
        for trade in trades
    )

    last = max(
        trade["end"]
        for trade in trades
    )

    boundary = first + train_ms

    windows = []
    aggregate_pnl = []

    while boundary + test_ms <= last:
        in_sample = [
            trade
            for trade in trades
            if (
                boundary - train_ms
                <= trade["start"]
                and trade["end"] < boundary
            )
        ]

        out_of_sample = [
            trade
            for trade in trades
            if (
                boundary <= trade["start"]
                and trade["end"] < boundary + test_ms
            )
        ]

        scores = []

        for strategy in (
            "S1",
            "S2",
            "S3"
        ):
            metrics = replay_portfolio(
                in_sample,
                {strategy},
                capital,
                margin_fraction,
                risk_fraction,
                max_positions,
            )

            accepted = metrics["accepted"]

            if accepted >= int(
                config["min_train_trades"]
            ):
                expectancy = (
                    D(metrics["pnl_usdt"])
                    / D(accepted)
                )

                scores.append((
                    expectancy,
                    strategy
                ))

        if scores and out_of_sample:
            selected = max(scores)[1]

            result = replay_portfolio(
                out_of_sample,
                {selected},
                capital,
                margin_fraction,
                risk_fraction,
                max_positions,
            )

            windows.append({
                "train_end": boundary,
                "test_end": boundary + test_ms,
                "selected": selected,
                **result,
            })

            aggregate_pnl.append(
                D(result["pnl_usdt"])
            )

        else:
            windows.append({
                "train_end": boundary,
                "test_end": boundary + test_ms,
                "status": "INSUFFICIENT_DATA",
            })

        boundary += test_ms

    if not windows or not aggregate_pnl:
        return {
            "status": "INSUFFICIENT_DATA",
            "windows": windows,
        }

    return {
        "status": "EXPLORATORY_WALKFORWARD",

        "windows": windows,

        "sum_window_pnl_usdt": str(
            sum(aggregate_pnl, D("0"))
        ),

        "limitations": [
            "Equity resets at each test window",
            "Results are not compounded",
            "Uses precomputed signals and sizing",
            "OOS is not used for window selection",
            "No intratrade mark-to-market",
            "No historical liquidation simulation",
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
        default="walkforward_v15.json"
    )

    parser.add_argument(
        "--output",
        default="output/v15"
    )

    args = parser.parse_args()

    config = json.loads(
        Path(args.config).read_text(
            encoding="utf-8"
        )
    )

    trades = load_trades(
        args.input
    )

    result = walkforward(
        trades,
        config
    )

    report = {
        "version": VERSION,
        "research_only": True,
        **result,
    }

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
        "status": result["status"],
        "windows": len(result["windows"]),
    }, indent=2))


if __name__ == "__main__":
    main()
