"""
OKX H1 V1.3.5D
Portfolio Validation Fix

Independent replay of portfolio decisions.

Research only.
No live orders.
"""

import argparse
import csv
import json

from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.3.5D-VALIDATION-FIX"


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


def trade_key(row):
    return (
        row["symbol"],
        int(row["source_row"]),
        int(row["entry_ts"]),
        int(row["exit_ts"]),
    )


def validate_report(report):
    capital = D(report["initial_capital_usdt"])
    margin_fraction = D(
        report["max_margin_fraction"]
    )
    risk_fraction = D(
        report["max_risk_fraction"]
    )
    max_positions = int(report["max_positions"])

    if capital <= 0:
        raise ValueError("Invalid initial capital")

    if not 0 < margin_fraction <= 1:
        raise ValueError("Invalid margin limit")

    if not 0 < risk_fraction <= 1:
        raise ValueError("Invalid risk limit")

    if max_positions < 1:
        raise ValueError("Invalid position limit")

    return (
        capital,
        margin_fraction,
        risk_fraction,
        max_positions,
    )


def replay_portfolio(decisions, report):
    """
    Reproduce Portfolio Engine event ordering.

    At every new entry:
      1. Close positions with exit_ts <= entry_ts.
      2. Realize their PnL.
      3. Recalculate equity.
      4. Check portfolio limits.
      5. Open the accepted position.

    This matches the V1.3.5D execution model.
    """

    (
        capital,
        margin_fraction,
        risk_fraction,
        max_positions,
    ) = validate_report(report)

    equity = capital
    peak = capital
    max_drawdown = D("0")

    active = []
    ledger = []
    errors = []
    warnings = []

    max_margin = D("0")
    max_risk = D("0")
    max_concurrent = 0

    zero_duration = []
    reconstructed_decisions = []

    def close_positions(timestamp):
        nonlocal equity
        nonlocal peak
        nonlocal max_drawdown

        closing = sorted(
            [
                position
                for position in active
                if position["end"] <= timestamp
            ],
            key=lambda position: (
                position["end"],
                position["symbol"],
                position["source_row"],
            )
        )

        for position in closing:
            equity += position["pnl"]

            peak = max(peak, equity)

            drawdown = (
                (peak - equity) / peak
            )

            max_drawdown = max(
                max_drawdown,
                drawdown
            )

            ledger.append({
                "ts": position["end"],
                "symbol": position["symbol"],
                "pnl_usdt": str(position["pnl"]),
                "equity_usdt": str(equity),
                "drawdown_fraction": str(drawdown),
            })

            active.remove(position)

    previous_start = None

    for row in decisions:
        start = int(row["entry_ts"])
        end = int(row["exit_ts"])

        if previous_start is not None:
            if start < previous_start:
                errors.append(
                    "DECISIONS_NOT_CHRONOLOGICAL"
                )

        previous_start = start

        if end < start:
            errors.append(
                "NEGATIVE_HOLDING_DURATION"
            )
            continue

        if end == start:
            zero_duration.append({
                "symbol": row["symbol"],
                "source_row": row["source_row"],
                "decision": row["decision"],
                "entry_ts": start,
            })

        close_positions(start)

        margin = D(row["margin_usdt"])
        risk = D(row["risk_usdt"])
        pnl = D(row["pnl_usdt"])

        if margin <= 0 or risk <= 0:
            errors.append(
                "INVALID_TRADE_MARGIN_OR_RISK"
            )
            continue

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

        reason = None

        if equity <= 0:
            reason = "EQUITY_DEPLETED"

        elif any(
            position["symbol"] == row["symbol"]
            for position in active
        ):
            reason = "DUPLICATE_SYMBOL"

        elif len(active) >= max_positions:
            reason = "MAX_POSITIONS"

        elif (
            used_margin + margin
            > equity * margin_fraction
        ):
            reason = "MARGIN_LIMIT"

        elif (
            used_risk + risk
            > equity * risk_fraction
        ):
            reason = "RISK_LIMIT"

        expected_decision = (
            "REJECT"
            if reason
            else "ACCEPT"
        )

        expected_reason = reason or "OK"

        if row["decision"] != expected_decision:
            errors.append(
                "DECISION_REPLAY_MISMATCH"
            )

        if row["reason"] != expected_reason:
            errors.append(
                "REJECTION_REASON_MISMATCH"
            )

        reconstructed_decisions.append({
            "symbol": row["symbol"],
            "source_row": row["source_row"],
            "expected_decision": expected_decision,
            "actual_decision": row["decision"],
            "expected_reason": expected_reason,
            "actual_reason": row["reason"],
        })

        # Replay the original decision, not the expected
        # decision, so actual portfolio exposure is audited.
        if row["decision"] == "ACCEPT":
            if reason is not None:
                errors.append(
                    "ACCEPTED_TRADE_LIMIT_BREACH"
                )

            position = {
                "symbol": row["symbol"],
                "source_row": int(
                    row["source_row"]
                ),
                "start": start,
                "end": end,
                "margin": margin,
                "risk": risk,
                "pnl": pnl,
            }

            active.append(position)

            max_margin = max(
                max_margin,
                used_margin + margin
            )

            max_risk = max(
                max_risk,
                used_risk + risk
            )

            max_concurrent = max(
                max_concurrent,
                len(active)
            )

    # Finalize all remaining accepted positions.
    close_positions(10**16)

    if active:
        errors.append(
            "UNCLOSED_POSITIONS"
        )

    if zero_duration:
        warnings.append(
            "ZERO_DURATION_TRADES_REQUIRE_REVIEW"
        )

    return {
        "equity": equity,
        "max_drawdown": max_drawdown,
        "ledger": ledger,
        "errors": errors,
        "warnings": warnings,
        "max_margin": max_margin,
        "max_risk": max_risk,
        "max_concurrent": max_concurrent,
        "zero_duration": zero_duration,
        "reconstructed_decisions": (
            reconstructed_decisions
        ),
    }


def compare_ledger(expected, actual):
    """
    Compare ledger in original execution order.

    Do not independently sort rows because multiple
    positions can close at the same timestamp.
    """

    if len(expected) != len(actual):
        return [
            "EQUITY_EVENT_COUNT_MISMATCH"
        ]

    errors = []

    for index, (left, right) in enumerate(
        zip(expected, actual)
    ):
        if (
            int(left["ts"]) != int(right["ts"])
            or left["symbol"] != right["symbol"]
            or D(left["pnl_usdt"])
            != D(right["pnl_usdt"])
            or D(left["equity_usdt"])
            != D(right["equity_usdt"])
        ):
            errors.append(
                "EQUITY_LEDGER_MISMATCH"
            )
            break

    return errors


def audit(decisions, equity_rows, report):
    replay = replay_portfolio(
        decisions,
        report
    )

    errors = list(replay["errors"])
    warnings = list(replay["warnings"])

    accepted = [
        row
        for row in decisions
        if row["decision"] == "ACCEPT"
    ]

    rejected = [
        row
        for row in decisions
        if row["decision"] == "REJECT"
    ]

    if len(accepted) != report["accepted"]:
        errors.append(
            "ACCEPT_COUNT_MISMATCH"
        )

    if len(rejected) != report["rejected"]:
        errors.append(
            "REJECT_COUNT_MISMATCH"
        )

    if len(accepted) + len(rejected) != len(decisions):
        errors.append(
            "INVALID_DECISION_STATUS"
        )

    calculated_pnl = sum(
        (
            D(row["pnl_usdt"])
            for row in accepted
        ),
        D("0")
    )

    reported_pnl = D(
        report["net_pnl_usdt"]
    )

    initial = D(
        report["initial_capital_usdt"]
    )

    final = D(
        report["final_equity_usdt"]
    )

    if calculated_pnl != reported_pnl:
        errors.append(
            "PNL_MISMATCH"
        )

    if initial + calculated_pnl != final:
        errors.append(
            "FINAL_EQUITY_MISMATCH"
        )

    if replay["equity"] != final:
        errors.append(
            "REPLAY_EQUITY_MISMATCH"
        )

    reported_drawdown = D(
        report["max_drawdown_fraction"]
    )

    if abs(
        replay["max_drawdown"]
        - reported_drawdown
    ) > D("0.00000001"):
        errors.append(
            "DRAWDOWN_MISMATCH"
        )

    errors.extend(
        compare_ledger(
            replay["ledger"],
            equity_rows
        )
    )

    rejection_reasons = Counter(
        row["reason"]
        for row in rejected
    )

    unique_errors = sorted(set(errors))

    if unique_errors:
        status = "AUDIT_FAIL"
    elif warnings:
        status = "AUDIT_PASS_WITH_WARNINGS"
    else:
        status = "AUDIT_PASS"

    return {
        "version": VERSION,
        "status": status,

        "initial_capital_usdt": str(initial),
        "final_equity_usdt": str(final),
        "calculated_pnl_usdt": str(
            calculated_pnl
        ),

        "accepted": len(accepted),
        "rejected": len(rejected),

        "zero_duration_trades": len(
            replay["zero_duration"]
        ),

        "max_concurrent_positions": (
            replay["max_concurrent"]
        ),

        "max_margin_used_usdt": str(
            replay["max_margin"]
        ),

        "max_risk_used_usdt": str(
            replay["max_risk"]
        ),

        "max_drawdown_fraction": str(
            replay["max_drawdown"]
        ),

        "rejection_reasons": dict(
            rejection_reasons
        ),

        "errors": unique_errors,
        "warnings": warnings,

        "zero_duration_examples": (
            replay["zero_duration"][:20]
        ),

        "research_only": True,
    }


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
