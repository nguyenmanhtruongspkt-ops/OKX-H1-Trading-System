"""
OKX H1 V1.3.5D
Portfolio Risk & Capital Allocation

Research only. No live orders.
"""

import argparse
import csv
import json

from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.3.5D"

SYMBOLS = (
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "BNB-USDT-SWAP",
    "OKB-USDT-SWAP",
)


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid decimal")

    if not result.is_finite():
        raise ValueError("Non-finite decimal")

    return result


def load_trades(folder):
    trades = []

    for symbol in SYMBOLS:
        path = Path(folder) / f"{symbol}.csv"

        if not path.is_file():
            raise ValueError(f"Missing file: {path}")

        with path.open(
            newline="",
            encoding="utf-8-sig"
        ) as file:
            rows = list(csv.DictReader(file))

        if not rows:
            raise ValueError(f"Empty file: {path}")

        for index, row in enumerate(rows):
            start = int(row["entry_ts"])
            end = int(row["exit_ts"])

            if start < 10**12 or end < start:
                raise ValueError("Invalid timestamps")

            margin = D(row["initial_margin_usdt"])
            risk = D(row["risk_usdt"])
            pnl = D(row["net_usdt_incl_funding"])

            if margin <= 0 or risk <= 0:
                raise ValueError("Invalid margin or risk")

            if row["direction"] not in ("LONG", "SHORT"):
                raise ValueError("Invalid direction")

            for field in (
                "invalid_tick",
                "risk_violation",
                "margin_violation",
            ):
                if row[field].lower() == "true":
                    raise ValueError(
                        f"Invalid candidate trade: {field}"
                    )

            trades.append({
                "symbol": symbol,
                "source_row": index,
                "strategy": row["strategy"],
                "direction": row["direction"],
                "start": start,
                "end": end,
                "margin": margin,
                "risk": risk,
                "pnl": pnl,
            })

    return sorted(
        trades,
        key=lambda trade: (
            trade["start"],
            trade["symbol"],
            trade["source_row"],
        )
    )


def simulate(
    trades,
    capital="350",
    max_margin_fraction="0.8",
    max_risk_fraction="0.02",
    max_positions=3,
):
    capital = D(capital)
    margin_limit = D(max_margin_fraction)
    risk_limit = D(max_risk_fraction)

    if (
        capital <= 0
        or not 0 < margin_limit <= 1
        or not 0 < risk_limit <= 1
        or max_positions < 1
    ):
        raise ValueError("Invalid portfolio limits")

    equity = capital
    peak = capital
    max_drawdown = D("0")

    active = []
    decisions = []
    ledger = []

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
            key=lambda trade: (
                trade["end"],
                trade["symbol"],
                trade["source_row"],
            )
        )

        for trade in closing:
            equity += trade["pnl"]

            peak = max(peak, equity)

            drawdown = (
                (peak - equity) / peak
            )

            max_drawdown = max(
                max_drawdown,
                drawdown
            )

            ledger.append({
                "ts": trade["end"],
                "symbol": trade["symbol"],
                "pnl_usdt": str(trade["pnl"]),
                "equity_usdt": str(equity),
                "drawdown_fraction": str(drawdown),
            })

            active.remove(trade)

    for trade in trades:
        close_positions(trade["start"])

        reason = None

        used_margin = sum(
            (position["margin"] for position in active),
            D("0")
        )

        used_risk = sum(
            (position["risk"] for position in active),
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
            > equity * margin_limit
        ):
            reason = "MARGIN_LIMIT"

        elif (
            used_risk + trade["risk"]
            > equity * risk_limit
        ):
            reason = "RISK_LIMIT"

        accepted = reason is None

        decisions.append({
            "symbol": trade["symbol"],
            "source_row": trade["source_row"],
            "strategy": trade["strategy"],
            "direction": trade["direction"],
            "entry_ts": trade["start"],
            "exit_ts": trade["end"],
            "decision": (
                "ACCEPT" if accepted else "REJECT"
            ),
            "reason": reason or "OK",
            "margin_usdt": str(trade["margin"]),
            "risk_usdt": str(trade["risk"]),
            "pnl_usdt": str(trade["pnl"]),
        })

        if accepted:
            active.append(trade)

    close_positions(10**16)

    report = {
        "version": VERSION,
        "status": "RESEARCH_ONLY_NOT_VALIDATED",

        "initial_capital_usdt": str(capital),
        "final_equity_usdt": str(equity),
        "net_pnl_usdt": str(equity - capital),

        "max_drawdown_fraction": str(max_drawdown),

        "accepted": sum(
            row["decision"] == "ACCEPT"
            for row in decisions
        ),

        "rejected": sum(
            row["decision"] == "REJECT"
            for row in decisions
        ),

        "max_positions": max_positions,
        "max_margin_fraction": str(margin_limit),
        "max_risk_fraction": str(risk_limit),

        "limitations": [
            "Uses precomputed trade PnL and margin",
            "No intratrade mark-to-market",
            "No liquidation simulation",
            "No dynamic position resizing",
            "Exits processed before entries at equal timestamps",
            "Correlated exposure not independently modeled",
        ],
    }

    return decisions, ledger, report


def write_csv(path, rows):
    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        if rows:
            writer = csv.DictWriter(
                file,
                fieldnames=list(rows[0].keys())
            )

            writer.writeheader()
            writer.writerows(rows)
        else:
            file.write("EMPTY\n")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        default="output/v135c"
    )

    parser.add_argument(
        "--output",
        default="output/v135d"
    )

    parser.add_argument(
        "--capital",
        default="350"
    )

    parser.add_argument(
        "--max-margin-fraction",
        default="0.8"
    )

    parser.add_argument(
        "--max-risk-fraction",
        default="0.02"
    )

    parser.add_argument(
        "--max-positions",
        type=int,
        default=3
    )

    args = parser.parse_args()

    trades = load_trades(args.input)

    decisions, ledger, report = simulate(
        trades,
        capital=args.capital,
        max_margin_fraction=args.max_margin_fraction,
        max_risk_fraction=args.max_risk_fraction,
        max_positions=args.max_positions,
    )

    output = Path(args.output)

    write_csv(
        output / "decisions.csv",
        decisions
    )

    write_csv(
        output / "equity.csv",
        ledger
    )

    (output / "report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
