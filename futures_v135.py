"""
OKX Futures Simulation V1.3.5B
Research only. No live orders.
"""

import argparse
import csv
import json

from pathlib import Path
from decimal import Decimal, ROUND_DOWN

from oda.futures_adapter import prepare_futures_trade
from oda.candidates.tick_size_v135b import (
    normalize_trade,
    calculate_contracts
)


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("Non-finite value")

    return result


def floor_step(value, step):
    value = D(value)
    step = D(step)

    if step <= 0:
        raise ValueError("Invalid step")

    return (
        (value / step).to_integral_value(
            rounding=ROUND_DOWN
        ) * step
    )


def normalize_prices(side, entry, stop, target, tick):
    result = normalize_trade(
        side, entry, stop, target, tick
    )

    return (
        result["entry"],
        result["stop"],
        result["target"]
    )


def calculate_position(
    entry,
    stop,
    capital,
    risk_fraction,
    leverage,
    ct_val,
    lot_size,
    min_size
):
    result = calculate_contracts(
        entry=entry,
        stop=stop,
        capital=capital,
        risk_fraction=risk_fraction,
        contract_size=ct_val,
        lot_size=lot_size,
        min_size=min_size,
        leverage=leverage
    )

    contracts = result["contracts"]

    quantity = contracts * D(ct_val)

    return {
        "contracts": contracts,
        "quantity_base": quantity,
        "risk_usdt": result["risk_usdt"],
        "initial_margin": result["initial_margin"],
        "notional": quantity * D(entry)
    }


def simulate_trade(
    trade,
    metadata,
    mode,
    capital,
    risk_fraction,
    leverage,
    fee_bps,
    funding_events
):
    if mode not in ("baseline", "candidate"):
        raise ValueError("Invalid mode")

    side = trade["direction"]

    if side not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    entry = D(trade["entry"])
    stop = D(trade["sl"])
    target = D(trade["tp"])
    exit_price = D(trade["exit"])

    if mode == "candidate":
        prepared = prepare_futures_trade(
            trade,
            metadata,
            capital,
            risk_fraction,
            leverage
        )

        entry = prepared["entry"]
        stop = prepared["stop"]
        target = prepared["target"]

        contracts = prepared["contracts"]
        quantity = prepared["quantity_base"]

        risk = prepared["risk_usdt"]
        margin = prepared["initial_margin"]

    else:
        position = calculate_position(
            entry=entry,
            stop=stop,
            capital=capital,
            risk_fraction=risk_fraction,
            leverage=leverage,
            ct_val=metadata["ctVal"],
            lot_size=metadata["lotSz"],
            min_size=metadata["minSz"]
        )

        contracts = position["contracts"]
        quantity = position["quantity_base"]
        risk = position["risk_usdt"]
        margin = position["initial_margin"]

    sign = D("1") if side == "LONG" else D("-1")

    gross = (exit_price - entry) * sign * quantity

    fees = (
        (entry + exit_price)
        * quantity
        * D(fee_bps)
        / D("10000")
    )

    funding = None

    if funding_events is not None:
        funding = D("0")

        start = int(trade["entry_ts"])
        end = int(trade["exit_ts"])

        for event in funding_events:
            if isinstance(event, dict):
                ts = int(event["ts"])
                rate = D(event["rate"])
            else:
                ts = int(event[0])
                rate = D(event[1])

            if start < ts <= end:
                funding -= sign * quantity * entry * rate

    net = gross - fees

    tick = D(metadata["tickSz"])

    return {
        "strategy": trade["strategy"],
        "setup": trade["setup"],
        "direction": side,

        "entry": str(entry),
        "sl": str(stop),
        "tp": str(target),
        "exit": str(exit_price),

        "contracts": str(contracts),
        "quantity_base": str(quantity),

        "risk_usdt": str(risk),
        "initial_margin_usdt": str(margin),

        "gross_usdt": str(gross),
        "fees_usdt": str(fees),

        "funding_usdt": (
            None if funding is None else str(funding)
        ),

        "net_usdt_ex_funding": str(net),

        "net_usdt_incl_funding": (
            None if funding is None else str(net + funding)
        ),

        "invalid_tick": any(
            price % tick != 0
            for price in (entry, stop, target)
        ),

        "risk_violation": (
            risk > D(capital) * D(risk_fraction)
        ),

        "margin_violation": (
            margin > D(capital)
        )
    }


def process(
    trades,
    meta,
    capital=350,
    risk=0.005,
    leverage=3,
    funding=None
):
    results = []

    for trade in trades:
        result = simulate_trade(
            trade=trade,
            metadata=meta,
            mode="candidate",
            capital=D(capital),
            risk_fraction=D(risk),
            leverage=D(leverage),
            fee_bps=D("5"),
            funding_events=funding
        )

        result["feasible"] = (
            not result["risk_violation"]
            and not result["margin_violation"]
        )

        results.append(result)

    return results


def load_metadata(path, symbol):
    with open(path, encoding="utf-8") as file:
        data = json.load(file)

    return data[symbol][
        "contract_feasibility"
    ]["fields"]


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=["baseline", "candidate"],
        default="candidate"
    )

    parser.add_argument("--trades", required=True)
    parser.add_argument("--diagnostics", required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--output", required=True)

    parser.add_argument("--capital", default="350")
    parser.add_argument("--risk", default="0.005")
    parser.add_argument("--leverage", default="3")
    parser.add_argument("--fee-bps", default="5")
    parser.add_argument("--funding")

    args = parser.parse_args()

    metadata = load_metadata(
        args.diagnostics,
        args.symbol
    )

    with open(
        args.trades,
        newline="",
        encoding="utf-8-sig"
    ) as file:
        trades = list(csv.DictReader(file))

    funding = None

    if args.funding:
        with open(
            args.funding,
            newline="",
            encoding="utf-8-sig"
        ) as file:
            funding = list(csv.DictReader(file))

    accepted = []
    rejected = []

    for index, trade in enumerate(trades):
        try:
            accepted.append(
                simulate_trade(
                    trade,
                    metadata,
                    args.mode,
                    D(args.capital),
                    D(args.risk),
                    D(args.leverage),
                    D(args.fee_bps),
                    funding
                )
            )
        except (ValueError, KeyError) as error:
            rejected.append({
                "index": index,
                "reason": str(error)
            })

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    if accepted:
        with output.open(
            "w",
            newline="",
            encoding="utf-8"
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(accepted[0])
            )
            writer.writeheader()
            writer.writerows(accepted)
    else:
        output.write_text(
            "NO_ACCEPTED_TRADES\n",
            encoding="utf-8"
        )

    report = {
        "version": "1.3.5B",
        "mode": args.mode,
        "symbol": args.symbol,
        "status": "RESEARCH_ONLY_NOT_VALIDATED",

        "input_trades": len(trades),
        "accepted_trades": len(accepted),
        "rejected_trades": len(rejected),

        "feasible_count": sum(
            not row["risk_violation"]
            and not row["margin_violation"]
            for row in accepted
        ),

        "funding": (
            "NOT_INCLUDED"
            if funding is None
            else "ESTIMATED"
        ),

        "liquidation": "NOT_MODELED",
        "portfolio_margin": "NOT_MODELED",

        "rejections": rejected
    }

    output.with_suffix(".json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(report))


if __name__ == "__main__":
    main()
