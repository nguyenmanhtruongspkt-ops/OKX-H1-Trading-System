"""
OKX H1 V1.3.5D
Portfolio Validation Audit

Research only. No live orders.
"""

import argparse
import csv
import json

from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.3.5D-VALIDATION"


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid decimal")

    if not result.is_finite():
        raise ValueError("Non-finite decimal")

    return result


def read_csv(path):
    with open(
        path,
        newline="",
        encoding="utf-8-sig"
    ) as file:
        return list(csv.DictReader(file))


def audit(
    decisions,
    equity_rows,
    report
):
    errors = []
    warnings = []

    capital = D(report["initial_capital_usdt"])
    final_equity = D(report["final_equity_usdt"])
    reported_pnl = D(report["net_pnl_usdt"])

    margin_fraction = D(
        report["max_margin_fraction"]
    )

    risk_fraction = D(
        report["max_risk_fraction"]
    )

    max_positions = int(report["max_positions"])

    if capital <= 0:
        errors.append("INVALID_INITIAL_CAPITAL")

    if not 0 < margin_fraction <= 1:
        errors.append("INVALID_MARGIN_LIMIT")

    if not 0 < risk_fraction <= 1:
        errors.append("INVALID_RISK_LIMIT")

    if max_positions < 1:
        errors.append("INVALID_POSITION_LIMIT")

    accepted = [
        row for row in decisions
        if row["decision"] == "ACCEPT"
    ]

    rejected = [
        row for row in decisions
        if row["decision"] == "REJECT"
    ]

    if len(accepted) != report["accepted"]:
        errors.append("ACCEPT_COUNT_MISMATCH")

    if len(rejected) != report["rejected"]:
        errors.append("REJECT_COUNT_MISMATCH")

    if len(accepted) + len(rejected) != len(decisions):
        errors.append("INVALID_DECISION_STATUS")

    if len(equity_rows) != len(accepted):
        errors.append("EQUITY_EVENT_COUNT_MISMATCH")

    calculated_pnl = sum(
        (D(row["pnl_usdt"]) for row in accepted),
        D("0")
    )

    if calculated_pnl != reported_pnl:
        errors.append("PNL_MISMATCH")

    if capital + calculated_pnl != final_equity:
        errors.append("FINAL_EQUITY_MISMATCH")

    zero_duration = []

    for row in decisions:
        start = int(row["entry_ts"])
        end = int(row["exit_ts"])

        if end < start:
            errors.append("NEGATIVE_HOLDING_DURATION")

        if end == start:
            zero_duration.append({
                "symbol": row["symbol"],
                "source_row": row["source_row"],
                "decision": row["decision"],
                "entry_ts": start,
            })

    if zero_duration:
        warnings.append(
            "ZERO_DURATION_TRADES_REQUIRE_REVIEW"
        )

    # Reconstruct the chronological portfolio.
    # Exits are processed before entries at equal timestamps.

    active = []
    reconstructed_equity = capital
    peak = capital
    max_drawdown = D("0")

    events = []

    for index, row in enumerate(accepted):
        start = int(row["entry_ts"])
        end = int(row["exit_ts"])

        events.append((
            start,
            1,
            index,
            "ENTRY",
            row
        ))

        events.append((
            end,
            0 if end > start else 2,
            index,
            "EXIT",
            row
        ))

    events.sort(
        key=lambda event: (
            event[0],
            event[1],
            event[2]
        )
    )

    max_margin_used = D("0")
    max_risk_used = D("0")
    max_concurrent = 0

    reconstructed_ledger = []

    for timestamp, _, index, event_type, row in events:
        margin = D(row["margin_usdt"])
        risk = D(row["risk_usdt"])

        if event_type == "ENTRY":
            used_margin = sum(
                (position["margin"] for position in active),
                D("0")
            )

            used_risk = sum(
                (position["risk"] for position in active),
                D("0")
            )

            if len(active) >= max_positions:
                errors.append("POSITION_LIMIT_BREACH")

            if (
                used_margin + margin
                > reconstructed_equity * margin_fraction
            ):
                errors.append("MARGIN_LIMIT_BREACH")

            if (
                used_risk + risk
                > reconstructed_equity * risk_fraction
            ):
                errors.append("RISK_LIMIT_BREACH")

            if any(
                position["symbol"] == row["symbol"]
                for position in active
            ):
                errors.append("DUPLICATE_SYMBOL_BREACH")

            active.append({
                "index": index,
                "symbol": row["symbol"],
                "margin": margin,
                "risk": risk,
            })

            max_margin_used = max(
                max_margin_used,
                used_margin + margin
            )

            max_risk_used = max(
                max_risk_used,
                used_risk + risk
            )

            max_concurrent = max(
                max_concurrent,
                len(active)
            )

        else:
            matching = [
                position
                for position in active
                if position["index"] == index
            ]

            if len(matching) != 1:
                errors.append("POSITION_CLOSE_MISMATCH")
                continue

            active.remove(matching[0])

            reconstructed_equity += D(
                row["pnl_usdt"]
            )

            peak = max(
                peak,
                reconstructed_equity
            )

            drawdown = (
                (peak - reconstructed_equity) / peak
            )

            max_drawdown = max(
                max_drawdown,
                drawdown
            )

            reconstructed_ledger.append({
                "ts": timestamp,
                "symbol": row["symbol"],
                "equity": reconstructed_equity,
                "drawdown": drawdown,
            })

    if active:
        errors.append("UNCLOSED_POSITIONS")

    if reconstructed_equity != final_equity:
        errors.append("RECONSTRUCTED_EQUITY_MISMATCH")

    reported_dd = D(
        report["max_drawdown_fraction"]
    )

    if abs(max_drawdown - reported_dd) > D("0.00000001"):
        errors.append("DRAWDOWN_MISMATCH")

    # Compare the original equity ledger.
    # Matching uses timestamp and symbol, with ordering
    # preserved for duplicate events.

    expected_ledger = sorted(
        reconstructed_ledger,
        key=lambda row: (
            row["ts"],
            row["symbol"]
        )
    )

    actual_ledger = sorted(
        equity_rows,
        key=lambda row: (
            int(row["ts"]),
            row["symbol"]
        )
    )

    if len(expected_ledger) == len(actual_ledger):
        for expected, actual in zip(
            expected_ledger,
            actual_ledger
        ):
            if (
                expected["ts"] != int(actual["ts"])
                or expected["symbol"] != actual["symbol"]
                or expected["equity"] != D(actual["equity_usdt"])
            ):
                errors.append("EQUITY_LEDGER_MISMATCH")
                break

    reasons = Counter(
        row["reason"] for row in rejected
    )

    result = {
        "version": VERSION,
        "status": (
            "AUDIT_PASS_WITH_WARNINGS"
            if not errors and warnings
            else "AUDIT_PASS"
            if not errors
            else "AUDIT_FAIL"
        ),
        "initial_capital_usdt": str(capital),
        "final_equity_usdt": str(final_equity),
        "calculated_pnl_usdt": str(calculated_pnl),
        "accepted": len(accepted),
        "rejected": len(rejected),
        "zero_duration_trades": len(zero_duration),
        "max_concurrent_positions": max_concurrent,
        "max_margin_used_usdt": str(max_margin_used),
        "max_risk_used_usdt": str(max_risk_used),
        "max_drawdown_fraction": str(max_drawdown),
        "rejection_reasons": dict(reasons),
        "errors": sorted(set(errors)),
        "warnings": warnings,
        "zero_duration_examples": zero_duration[:20],
        "research_only": True,
    }

    return result


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        default="output/v135d"
    )

    parser.add_argument(
        "--output",
        default="output/v135d_validation"
    )

    args = parser.parse_args()

    source = Path(args.input)
    destination = Path(args.output)

    decisions = read_csv(
        source / "decisions.csv"
    )

    equity_rows = read_csv(
        source / "equity.csv"
    )

    report = json.loads(
        (source / "report.json").read_text(
            encoding="utf-8"
        )
    )

    result = audit(
        decisions,
        equity_rows,
        report
    )

    destination.mkdir(
        parents=True,
        exist_ok=True
    )

    (destination / "audit_report.json").write_text(
        json.dumps(result, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(result, indent=2))

    if result["status"] == "AUDIT_FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
