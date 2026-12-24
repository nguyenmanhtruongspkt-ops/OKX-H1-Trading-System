"""
OKX H1 V1.3.5E
Liquidation Risk Simulation

Research only.
No live orders.

Simplified isolated-margin stress model.
Not an exchange liquidation-price calculator.
"""

import argparse
import csv
import json

from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.3.5E"

SYMBOLS = (
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "BNB-USDT-SWAP",
    "OKB-USDT-SWAP",
)

STRESS_LEVELS = (
    Decimal("0.05"),
    Decimal("0.10"),
    Decimal("0.20"),
)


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


def liquidation_price(
    direction,
    entry,
    quantity,
    initial_margin,
    maintenance_rate
):
    """
    Simplified isolated-margin model.

    LONG:
      margin + (price-entry)*quantity
      = price*quantity*maintenance_rate

    SHORT:
      margin + (entry-price)*quantity
      = price*quantity*maintenance_rate

    Does not model liquidation fees,
    tier transitions or cross margin.
    """

    entry = D(entry)
    quantity = D(quantity)
    margin = D(initial_margin)
    mmr = D(maintenance_rate)

    if direction not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    if entry <= 0 or quantity <= 0 or margin <= 0:
        raise ValueError("Invalid position")

    if not 0 <= mmr < 1:
        raise ValueError("Invalid maintenance rate")

    if direction == "LONG":
        price = (
            entry - margin / quantity
        ) / (D("1") - mmr)

        # Sufficient collateral can theoretically
        # cover a decline to zero in this model.
        if price <= 0:
            return None

        if price >= entry:
            raise ValueError("Invalid LONG liquidation")

    else:
        price = (
            entry + margin / quantity
        ) / (D("1") + mmr)

        if price <= entry:
            raise ValueError("Invalid SHORT liquidation")

    return price


def stress_position(
    direction,
    entry,
    quantity,
    initial_margin,
    maintenance_rate,
    shock
):
    entry = D(entry)
    quantity = D(quantity)
    margin = D(initial_margin)
    mmr = D(maintenance_rate)
    shock = D(shock)

    if not 0 <= shock < 1:
        raise ValueError("Invalid shock")

    if direction == "LONG":
        stressed_price = entry * (D("1") - shock)
        sign = D("1")

    elif direction == "SHORT":
        stressed_price = entry * (D("1") + shock)
        sign = D("-1")

    else:
        raise ValueError("Invalid direction")

    unrealized_pnl = (
        stressed_price - entry
    ) * quantity * sign

    remaining_equity = margin + unrealized_pnl

    maintenance_margin = (
        stressed_price * quantity * mmr
    )

    breach = remaining_equity <= maintenance_margin

    return {
        "shock": str(shock),
        "stressed_price": str(stressed_price),
        "unrealized_pnl": str(unrealized_pnl),
        "remaining_equity": str(remaining_equity),
        "maintenance_margin": str(maintenance_margin),
        "maintenance_breach": breach,
    }


def analyze_trade(
    decision,
    source,
    maintenance_rate
):
    direction = source["direction"]

    entry = D(source["entry"])
    stop = D(source["sl"])
    quantity = D(source["quantity_base"])

    margin = D(decision["margin_usdt"])
    risk = D(decision["risk_usdt"])

    if decision["decision"] != "ACCEPT":
        raise ValueError("Expected accepted trade")

    if decision["symbol"] not in SYMBOLS:
        raise ValueError("Unsupported instrument")

    if direction != decision["direction"]:
        raise ValueError("Direction mismatch")

    if entry <= 0 or stop <= 0 or quantity <= 0:
        raise ValueError("Invalid prices or quantity")

    if margin <= 0 or risk <= 0:
        raise ValueError("Invalid margin or risk")

    if direction == "LONG" and stop >= entry:
        raise ValueError("Invalid LONG stop")

    if direction == "SHORT" and stop <= entry:
        raise ValueError("Invalid SHORT stop")

    liq = liquidation_price(
        direction,
        entry,
        quantity,
        margin,
        maintenance_rate
    )

    if liq is None:
        stop_before_liquidation = True
        distance_pct = None

    elif direction == "LONG":
        stop_before_liquidation = stop > liq
        distance_pct = (entry - liq) / entry

    else:
        stop_before_liquidation = stop < liq
        distance_pct = (liq - entry) / entry

    stress_results = [
        stress_position(
            direction,
            entry,
            quantity,
            margin,
            maintenance_rate,
            shock
        )
        for shock in STRESS_LEVELS
    ]

    start = int(decision["entry_ts"])
    end = int(decision["exit_ts"])

    if end < start:
        raise ValueError("Negative holding duration")

    return {
        "symbol": decision["symbol"],
        "source_row": decision["source_row"],
        "strategy": decision["strategy"],
        "direction": direction,
        "entry_ts": start,
        "exit_ts": end,
        "zero_duration": start == end,
        "entry": str(entry),
        "stop": str(stop),
        "quantity_base": str(quantity),
        "initial_margin_usdt": str(margin),
        "risk_usdt": str(risk),
        "maintenance_rate_assumed": str(
            maintenance_rate
        ),
        "liquidation_price_estimated": (
            None if liq is None else str(liq)
        ),
        "liquidation_distance_fraction": (
            None if distance_pct is None
            else str(distance_pct)
        ),
        "stop_before_liquidation": (
            stop_before_liquidation
        ),
        "stress_5pct_breach": (
            stress_results[0]["maintenance_breach"]
        ),
        "stress_10pct_breach": (
            stress_results[1]["maintenance_breach"]
        ),
        "stress_20pct_breach": (
            stress_results[2]["maintenance_breach"]
        ),
        "stress_details": stress_results,
    }


def load_source_trades(folder):
    result = {}

    for symbol in SYMBOLS:
        path = Path(folder) / f"{symbol}.csv"

        if not path.is_file():
            raise ValueError(f"Missing source file: {path}")

        rows = read_csv(path)

        if not rows:
            raise ValueError(f"Empty source file: {path}")

        result[symbol] = rows

    return result


def run_analysis(
    decisions,
    source_trades,
    maintenance_rate
):
    results = []

    for decision in decisions:
        if decision["decision"] == "REJECT":
            continue

        if decision["decision"] != "ACCEPT":
            raise ValueError("Invalid decision status")

        symbol = decision["symbol"]
        index = int(decision["source_row"])

        if symbol not in source_trades:
            raise ValueError("Missing source symbol")

        rows = source_trades[symbol]

        if index < 0 or index >= len(rows):
            raise ValueError(
                "Source row outside available data"
            )

        source = rows[index]

        results.append(
            analyze_trade(
                decision,
                source,
                maintenance_rate
            )
        )

    if not results:
        raise ValueError("No accepted trades")

    return results


def build_report(results, maintenance_rate):
    return {
        "version": VERSION,
        "status": "RESEARCH_ONLY_NOT_VALIDATED",

        "accepted_trades_analyzed": len(results),

        "maintenance_rate_assumed": str(
            maintenance_rate
        ),

        "stop_not_before_liquidation": sum(
            not row["stop_before_liquidation"]
            for row in results
        ),

        "stress_5pct_breaches": sum(
            row["stress_5pct_breach"]
            for row in results
        ),

        "stress_10pct_breaches": sum(
            row["stress_10pct_breach"]
            for row in results
        ),

        "stress_20pct_breaches": sum(
            row["stress_20pct_breach"]
            for row in results
        ),

        "zero_duration_accepted": sum(
            row["zero_duration"]
            for row in results
        ),

        "model": "SIMPLIFIED_ISOLATED_MARGIN",

        "limitations": [
            "Maintenance rate is an assumption",
            "No exchange-specific maintenance tiers",
            "No liquidation fee or close-out fee",
            "No cross-margin liquidation modeling",
            "No historical mark-price path",
            "Stress tests are hypothetical shocks",
            "No intratrade liquidation detection",
            "No realized liquidation PnL",
        ],

        "research_only": True,
    }


def write_csv(path, rows):
    if not rows:
        raise ValueError("No output rows")

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    flat_rows = []

    for row in rows:
        item = dict(row)

        item["stress_details"] = json.dumps(
            item["stress_details"]
        )

        flat_rows.append(item)

    with path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(flat_rows[0].keys())
        )

        writer.writeheader()
        writer.writerows(flat_rows)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--decisions",
        required=True
    )

    parser.add_argument(
        "--source",
        required=True
    )

    parser.add_argument(
        "--output",
        default="output/v135e"
    )

    parser.add_argument(
        "--maintenance-rate",
        default="0.005"
    )

    args = parser.parse_args()

    maintenance_rate = D(
        args.maintenance_rate
    )

    if not 0 <= maintenance_rate < 1:
        raise ValueError("Invalid maintenance rate")

    decisions = read_csv(args.decisions)

    source_trades = load_source_trades(
        args.source
    )

    results = run_analysis(
        decisions,
        source_trades,
        maintenance_rate
    )

    report = build_report(
        results,
        maintenance_rate
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True
    )

    write_csv(
        output / "liquidation_analysis.csv",
        results
    )

    (output / "report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
