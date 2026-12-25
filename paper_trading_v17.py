"""
OKX H1 V1.7 Forward Paper Trading

Paper trading only.
No real orders.
No exchange credentials.
"""

import argparse
import csv
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.7"

SYMBOLS = {
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "BNB-USDT-SWAP",
    "OKB-USDT-SWAP",
}


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid numeric value")

    if not result.is_finite():
        raise ValueError("Non-finite value")

    return result


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def validate_signal(signal):
    required = (
        "signal_id",
        "symbol",
        "strategy",
        "direction",
        "entry",
        "sl",
        "tp",
        "timestamp",
    )

    for field in required:
        if field not in signal:
            raise ValueError(f"Missing field: {field}")

    if signal["symbol"] not in SYMBOLS:
        raise ValueError("Unsupported instrument")

    if signal["strategy"] not in ("S1", "S2", "S3"):
        raise ValueError("Invalid strategy")

    if signal["direction"] not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    entry = D(signal["entry"])
    stop = D(signal["sl"])
    target = D(signal["tp"])

    if min(entry, stop, target) <= 0:
        raise ValueError("Invalid prices")

    if signal["direction"] == "LONG":
        valid = stop < entry < target
    else:
        valid = target < entry < stop

    if not valid:
        raise ValueError("Invalid trade bracket")

    timestamp = int(signal["timestamp"])

    if timestamp < 10**12:
        raise ValueError("Timestamp must be milliseconds")

    return True


def create_portfolio():
    return {
        "version": VERSION,
        "mode": "PAPER_ONLY",
        "initial_capital": "350",
        "equity": "350",
        "positions": [],
        "history": [],
        "processed_signals": [],
        "updated_at": utc_now(),
    }


def evaluate_signal(
    signal,
    portfolio,
    risk_fraction="0.005",
    max_portfolio_risk="0.02",
    max_margin_fraction="0.8",
    leverage="3",
    max_positions=3,
):
    validate_signal(signal)

    if signal["signal_id"] in portfolio["processed_signals"]:
        return {
            "status": "REJECT",
            "reason": "DUPLICATE_SIGNAL",
        }

    # V1.7 initially prioritizes S1.
    if signal["strategy"] != "S1":
        return {
            "status": "REJECT",
            "reason": "RESEARCH_ONLY_STRATEGY",
        }

    positions = portfolio["positions"]

    if len(positions) >= max_positions:
        return {
            "status": "REJECT",
            "reason": "MAX_POSITIONS",
        }

    if any(
        position["symbol"] == signal["symbol"]
        for position in positions
    ):
        return {
            "status": "REJECT",
            "reason": "DUPLICATE_SYMBOL",
        }

    equity = D(portfolio["equity"])
    risk_fraction = D(risk_fraction)
    max_portfolio_risk = D(max_portfolio_risk)
    max_margin_fraction = D(max_margin_fraction)
    leverage = D(leverage)

    if (
        equity <= 0
        or not 0 < risk_fraction <= 1
        or not 0 < max_portfolio_risk <= 1
        or not 0 < max_margin_fraction <= 1
        or leverage <= 0
    ):
        raise ValueError("Invalid portfolio parameters")

    entry = D(signal["entry"])
    stop = D(signal["sl"])

    risk_budget = equity * risk_fraction

    distance = abs(entry - stop)

    quantity = risk_budget / distance

    risk = distance * quantity

    margin = entry * quantity / leverage

    used_margin = sum(
        (D(p["margin"]) for p in positions),
        D("0")
    )

    used_risk = sum(
        (D(p["risk"]) for p in positions),
        D("0")
    )

    if used_risk + risk > equity * max_portfolio_risk:
        return {
            "status": "REJECT",
            "reason": "PORTFOLIO_RISK_LIMIT",
        }

    if used_margin + margin > equity * max_margin_fraction:
        return {
            "status": "REJECT",
            "reason": "PORTFOLIO_MARGIN_LIMIT",
        }

    return {
        "status": "ACCEPT",
        "quantity_base": str(quantity),
        "risk_usdt": str(risk),
        "margin_usdt": str(margin),
    }


def process_signal(signal, portfolio):
    result = evaluate_signal(signal, portfolio)

    portfolio["processed_signals"].append(
        signal["signal_id"]
    )

    if result["status"] == "ACCEPT":
        position = {
            "signal_id": signal["signal_id"],
            "symbol": signal["symbol"],
            "strategy": signal["strategy"],
            "direction": signal["direction"],
            "entry": signal["entry"],
            "sl": signal["sl"],
            "tp": signal["tp"],
            "quantity_base": result["quantity_base"],
            "risk": result["risk_usdt"],
            "margin": result["margin_usdt"],
            "opened_at": signal["timestamp"],
            "status": "PAPER_OPEN",
        }

        portfolio["positions"].append(position)

    portfolio["history"].append({
        "signal_id": signal["signal_id"],
        "symbol": signal["symbol"],
        "strategy": signal["strategy"],
        "decision": result["status"],
        "reason": result.get("reason", "OK"),
        "processed_at": utc_now(),
    })

    portfolio["updated_at"] = utc_now()

    return result


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--signals",
        required=True
    )

    parser.add_argument(
        "--state",
        default="output/v17/portfolio.json"
    )

    parser.add_argument(
        "--report",
        default="output/v17/report.json"
    )

    args = parser.parse_args()

    state_path = Path(args.state)

    if state_path.exists():
        portfolio = json.loads(
            state_path.read_text(encoding="utf-8")
        )
    else:
        portfolio = create_portfolio()

    signals = json.loads(
        Path(args.signals).read_text(
            encoding="utf-8"
        )
    )

    if not isinstance(signals, list):
        raise ValueError("Signals must be a list")

    results = []

    for signal in signals:
        results.append(
            process_signal(signal, portfolio)
        )

    state_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    state_path.write_text(
        json.dumps(portfolio, indent=2),
        encoding="utf-8"
    )

    report = {
        "version": VERSION,
        "mode": "PAPER_ONLY",
        "processed": len(results),
        "accepted": sum(
            r["status"] == "ACCEPT"
            for r in results
        ),
        "rejected": sum(
            r["status"] == "REJECT"
            for r in results
        ),
        "open_positions": len(
            portfolio["positions"]
        ),
        "equity_usdt": portfolio["equity"],
        "research_only": True,
    }

    report_path = Path(args.report)

    report_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
