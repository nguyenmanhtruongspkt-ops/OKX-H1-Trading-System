"""
OKX H1 V1.4 Unified Research

A. Strategy Performance Audit
B. In-Sample Strategy Selection
C. Out-of-Sample Evaluation

Research only.
No live orders.
"""

import argparse
import csv
import json

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.4"


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid decimal")

    if not result.is_finite():
        raise ValueError("Non-finite decimal")

    return result


def load_trades(path):
    with open(
        path,
        newline="",
        encoding="utf-8-sig"
    ) as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise ValueError("Empty decisions CSV")

    required = {
        "symbol",
        "strategy",
        "decision",
        "reason",
        "entry_ts",
        "exit_ts",
        "pnl_usdt",
    }

    missing = required - set(rows[0])

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    seen = set()

    for index, row in enumerate(rows):
        if row["decision"] not in ("ACCEPT", "REJECT"):
            raise ValueError("Invalid decision")

        if (
            row["decision"] == "ACCEPT"
            and row["reason"] != "OK"
        ):
            raise ValueError(
                "Inconsistent accepted decision"
            )

        if (
            row["decision"] == "REJECT"
            and row["reason"] == "OK"
        ):
            raise ValueError(
                "Inconsistent rejected decision"
            )

        entry = int(row["entry_ts"])
        exit_ts = int(row["exit_ts"])

        if entry < 10**12 or exit_ts < entry:
            raise ValueError("Invalid timestamps")

        row["_entry"] = entry
        row["_exit"] = exit_ts
        row["_pnl"] = D(row["pnl_usdt"])

        identity = (
            row["symbol"],
            row.get("source_row", str(index)),
            entry,
            exit_ts,
        )

        if identity in seen:
            raise ValueError(
                "Duplicate trade identifier"
            )

        seen.add(identity)

    return sorted(
        rows,
        key=lambda row: (
            row["_entry"],
            row["symbol"],
            row.get("source_row", ""),
        )
    )


def calculate_metrics(rows):
    accepted = [
        row for row in rows
        if row["decision"] == "ACCEPT"
    ]

    pnl = [
        row["_pnl"]
        for row in accepted
    ]

    count = len(pnl)

    wins = sum(
        value > 0
        for value in pnl
    )

    gross_profit = sum(
        (
            value
            for value in pnl
            if value > 0
        ),
        D("0")
    )

    gross_loss = -sum(
        (
            value
            for value in pnl
            if value < 0
        ),
        D("0")
    )

    total = sum(
        pnl,
        D("0")
    )

    if gross_loss > 0:
        profit_factor = str(
            gross_profit / gross_loss
        )
        profit_factor_note = None

    else:
        profit_factor = None

        profit_factor_note = (
            "NO_LOSSES"
            if gross_profit > 0
            else "NO_TRADES_OR_FLAT"
        )

    return {
        "signals": len(rows),
        "accepted": count,
        "rejected": len(rows) - count,

        "zero_duration_accepted": sum(
            row["_entry"] == row["_exit"]
            for row in accepted
        ),

        "win_rate": (
            str(D(wins) / D(count))
            if count
            else None
        ),

        "profit_factor": profit_factor,

        "profit_factor_note": profit_factor_note,

        "expectancy_usdt": (
            str(total / D(count))
            if count
            else None
        ),

        "net_pnl_usdt": str(total),
    }


def group_metrics(rows, field):
    groups = defaultdict(list)

    for row in rows:
        groups[row[field]].append(row)

    return {
        name: calculate_metrics(group)
        for name, group in sorted(groups.items())
    }


def chronological_split(rows, fraction):
    fraction = D(fraction)

    if not 0 < fraction < 1:
        raise ValueError(
            "Invalid in-sample fraction"
        )

    timestamps = sorted(
        set(row["_entry"] for row in rows)
    )

    cutoff_index = int(
        len(timestamps) * fraction
    )

    if (
        cutoff_index < 1
        or cutoff_index >= len(timestamps)
    ):
        raise ValueError(
            "INSUFFICIENT_OOS_DATA"
        )

    boundary = timestamps[cutoff_index]

    # Purge trades crossing the split boundary.
    in_sample = [
        row for row in rows
        if row["_exit"] < boundary
    ]

    out_of_sample = [
        row for row in rows
        if row["_entry"] >= boundary
    ]

    if not in_sample or not out_of_sample:
        raise ValueError(
            "INSUFFICIENT_OOS_DATA"
        )

    return (
        in_sample,
        out_of_sample,
        boundary,
    )


def filter_strategies(rows, allowed):
    return [
        row for row in rows
        if row["strategy"] in allowed
    ]


def run_research(rows, config):
    in_sample, out_of_sample, boundary = (
        chronological_split(
            rows,
            config["in_sample_fraction"]
        )
    )

    candidates = config[
        "candidate_strategy_sets"
    ]

    minimum_trades = int(
        config["minimum_is_accepted"]
    )

    scored = []

    for candidate in candidates:
        if (
            not candidate
            or len(candidate) != len(set(candidate))
        ):
            raise ValueError(
                "Invalid candidate strategy set"
            )

        selected = filter_strategies(
            in_sample,
            candidate
        )

        metrics = calculate_metrics(selected)

        if metrics["accepted"] >= minimum_trades:
            scored.append((
                D(metrics["expectancy_usdt"]),
                D(metrics["net_pnl_usdt"]),
                tuple(candidate),
                metrics,
            ))

    if not scored:
        return {
            "status": "INSUFFICIENT_IS_DATA",
            "boundary_ts": boundary,
            "is_audit": calculate_metrics(in_sample),
            "oos_audit": calculate_metrics(out_of_sample),
        }

    # Selection uses only in-sample performance.
    # OOS data is not used to choose the winner.
    winner = max(
        scored,
        key=lambda item: (
            item[0],
            item[1],
            item[2],
        )
    )

    chosen = list(winner[2])

    oos_selected = filter_strategies(
        out_of_sample,
        chosen
    )

    return {
        "status": "EXPLORATORY_FILTER_ONLY",

        "boundary_ts": boundary,

        "selected_strategies": chosen,

        "is_selected": winner[3],

        "oos_selected": calculate_metrics(
            oos_selected
        ),

        "is_all": calculate_metrics(
            in_sample
        ),

        "oos_all": calculate_metrics(
            out_of_sample
        ),

        "oos_by_strategy": group_metrics(
            out_of_sample,
            "strategy"
        ),

        "caveat": (
            "Selection uses previously executed trades. "
            "Capital allocation, rejected trades and "
            "S1/S2/S3 signal generation are not resimulated."
        ),
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--decisions",
        required=True
    )

    parser.add_argument(
        "--config",
        default="strategy_parameters_v14.json"
    )

    parser.add_argument(
        "--output",
        default="output/v14"
    )

    args = parser.parse_args()

    rows = load_trades(
        args.decisions
    )

    config = json.loads(
        Path(args.config).read_text(
            encoding="utf-8"
        )
    )

    audit = {
        "overall": calculate_metrics(rows),

        "by_strategy": group_metrics(
            rows,
            "strategy"
        ),

        "by_symbol": group_metrics(
            rows,
            "symbol"
        ),
    }

    research = run_research(
        rows,
        config
    )

    report = {
        "version": VERSION,

        "status": "RESEARCH_ONLY_NOT_VALIDATED",

        "audit": audit,

        "research": research,

        "limitations": [
            "PnL uses V1.3.5D accepted positions only",
            "OOS is exploratory, not a new portfolio backtest",
            "Signal-generation parameters are not optimized",
            "Zero-duration trades are retained",
        ],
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
        "version": VERSION,
        "research_status": research["status"],
        "audit": audit["overall"],
    }, indent=2))


if __name__ == "__main__":
    main()
