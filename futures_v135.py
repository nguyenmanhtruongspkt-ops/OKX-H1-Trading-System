"""
OKX H1 Futures Simulation Engine
Version: 1.3.5B

Modes:
    baseline
    candidate

Research only.
No exchange orders.
No Telegram messages.
"""

import argparse
import csv
import json
import hashlib

from pathlib import Path
from decimal import (
    Decimal,
    ROUND_DOWN,
    ROUND_HALF_UP
)


VERSION = "1.3.5B"


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("Non-finite numeric value")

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


def round_tick(value, tick):

    value = D(value)
    tick = D(tick)

    if tick <= 0:
        raise ValueError("Invalid tick size")

    return (
        (value / tick).to_integral_value(
            rounding=ROUND_HALF_UP
        ) * tick
    )


def validate_bracket(side, entry, stop, target):

    if side == "LONG":
        return stop < entry < target

    if side == "SHORT":
        return target < entry < stop

    raise ValueError("Invalid direction")


def normalize_prices(
    side,
    entry,
    stop,
    target,
    tick
):

    entry = round_tick(entry, tick)
    stop = round_tick(stop, tick)
    target = round_tick(target, tick)

    if side == "LONG":

        if stop >= entry:
            stop = entry - tick

        if target <= entry:
            target = entry + tick

    elif side == "SHORT":

        if stop <= entry:
            stop = entry + tick

        if target >= entry:
            target = entry - tick

    else:
        raise ValueError("Invalid direction")

    if min(entry, stop, target) <= 0:
        raise ValueError("Invalid normalized price")

    if not validate_bracket(
        side, entry, stop, target
    ):
        raise ValueError("Invalid price bracket")

    return entry, stop, target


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

    values = [
        entry,
        stop,
        capital,
        risk_fraction,
        leverage,
        ct_val,
        lot_size,
        min_size
    ]

    if any(D(value) <= 0 for value in values):
        raise ValueError("Invalid position parameter")

    risk_budget = capital * risk_fraction

    stop_distance = abs(entry - stop)

    if stop_distance <= 0:
        raise ValueError("Zero stop distance")

    risk_per_contract = (
        stop_distance * ct_val
    )

    margin_per_contract = (
        entry * ct_val / leverage
    )

    max_by_risk = (
        risk_budget / risk_per_contract
    )

    max_by_margin = (
        capital / margin_per_contract
    )

    raw_contracts = min(
        max_by_risk,
        max_by_margin
    )

    contracts = floor_step(
        raw_contracts,
        lot_size
    )

    if contracts < min_size:
        raise ValueError(
            "BELOW_MINIMUM_ORDER"
        )

    quantity_base = contracts * ct_val

    risk_usdt = (
        stop_distance * quantity_base
    )

    notional = (
        entry * quantity_base
    )

    initial_margin = (
        notional / leverage
    )

    if risk_usdt > risk_budget:
        raise ValueError(
            "RISK_BUDGET_EXCEEDED"
        )

    if initial_margin > capital:
        raise ValueError(
            "INSUFFICIENT_MARGIN"
        )

    return {
        "contracts": contracts,
        "quantity_base": quantity_base,
        "risk_usdt": risk_usdt,
        "risk_budget": risk_budget,
        "notional": notional,
        "initial_margin": initial_margin
    }


def load_funding(path):

    if not path:
        return None

    events = []

    with open(
        path,
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:

            events.append({
                "ts": int(row["ts"]),
                "rate": D(row["rate"])
            })

    return sorted(
        events,
        key=lambda item: item["ts"]
    )


def calculate_funding(
    trade,
    quantity_base,
    entry,
    funding_events
):

    if funding_events is None:
        return None

    direction = trade["direction"]

    sign = (
        D("1")
        if direction == "LONG"
        else D("-1")
    )

    start = int(trade["entry_ts"])
    end = int(trade["exit_ts"])

    funding_cash = D("0")

    for event in funding_events:

        if start < event["ts"] <= end:

            funding_cash -= (
                sign
                * quantity_base
                * entry
                * event["rate"]
            )

    return funding_cash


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
        raise ValueError("Invalid simulation mode")

    side = trade["direction"]

    entry_original = D(trade["entry"])
    stop_original = D(trade["sl"])
    target_original = D(trade["tp"])

    exit_price = D(trade["exit"])

    tick = D(metadata["tickSz"])
    ct_val = D(metadata["ctVal"])
    lot_size = D(metadata["lotSz"])
    min_size = D(metadata["minSz"])

    if not validate_bracket(
        side,
        entry_original,
        stop_original,
        target_original
    ):
        raise ValueError("Invalid original trade")

    entry = entry_original
    stop = stop_original
    target = target_original

    if mode == "candidate":

        entry, stop, target = normalize_prices(
            side,
            entry,
            stop,
            target,
            tick
        )

    position = calculate_position(
        entry=entry,
        stop=stop,
        capital=capital,
        risk_fraction=risk_fraction,
        leverage=leverage,
        ct_val=ct_val,
        lot_size=lot_size,
        min_size=min_size
    )

    quantity = position["quantity_base"]

    sign = (
        D("1")
        if side == "LONG"
        else D("-1")
    )

    gross = (
        (exit_price - entry)
        * sign
        * quantity
    )

    fees = (
        (entry + exit_price)
        * quantity
        * fee_bps
        / D("10000")
    )

    net_ex_funding = gross - fees

    funding = calculate_funding(
        trade,
        quantity,
        entry,
        funding_events
    )

    net_incl_funding = (
        None
        if funding is None
        else net_ex_funding + funding
    )

    invalid_tick = any(
        price % tick != 0
        for price in (
            entry,
            stop,
            target
        )
    )

    return {
        "strategy": trade["strategy"],
        "setup": trade["setup"],
        "direction": side,

        "signal_ts": trade["signal_ts"],
        "entry_ts": trade["entry_ts"],
        "exit_ts": trade["exit_ts"],

        "entry_original": str(entry_original),
        "stop_original": str(stop_original),
        "target_original": str(target_original),

        "entry": str(entry),
        "stop": str(stop),
        "target": str(target),
        "exit": str(exit_price),

        "contracts": str(
            position["contracts"]
        ),

        "quantity_base": str(
            quantity
        ),

        "risk_usdt": str(
            position["risk_usdt"]
        ),

        "risk_budget": str(
            position["risk_budget"]
        ),

        "initial_margin": str(
            position["initial_margin"]
        ),

        "gross_usdt": str(gross),
        "fees_usdt": str(fees),

        "funding_usdt": (
            None
            if funding is None
            else str(funding)
        ),

        "net_usdt_ex_funding": str(
            net_ex_funding
        ),

        "net_usdt_incl_funding": (
            None
            if net_incl_funding is None
            else str(net_incl_funding)
        ),

        "invalid_tick": invalid_tick,
        "risk_violation": (
            position["risk_usdt"]
            > position["risk_budget"]
        ),

        "margin_violation": (
            position["initial_margin"]
            > capital
        )
    }


def load_metadata(path, symbol):

    with open(
        path,
        encoding="utf-8"
    ) as file:

        data = json.load(file)

    return data[symbol][
        "contract_feasibility"
    ]["fields"]


def load_trades(path):

    with open(
        path,
        newline="",
        encoding="utf-8-sig"
    ) as file:

        return list(csv.DictReader(file))


def file_hash(path):

    digest = hashlib.sha256()

    with open(path, "rb") as file:

        while True:

            chunk = file.read(65536)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def run(args):

    capital = D(args.capital)
    risk_fraction = D(args.risk)
    leverage = D(args.leverage)
    fee_bps = D(args.fee_bps)

    if (
        capital <= 0
        or not D("0") < risk_fraction <= D("1")
        or leverage <= 0
        or fee_bps < 0
    ):
        raise ValueError(
            "Invalid simulation configuration"
        )

    metadata = load_metadata(
        args.diagnostics,
        args.symbol
    )

    trades = load_trades(
        args.trades
    )

    funding_events = load_funding(
        args.funding
    )

    results = []

    rejected = []

    for index, trade in enumerate(trades):

        try:

            result = simulate_trade(
                trade=trade,
                metadata=metadata,
                mode=args.mode,
                capital=capital,
                risk_fraction=risk_fraction,
                leverage=leverage,
                fee_bps=fee_bps,
                funding_events=funding_events
            )

            results.append(result)

        except (ValueError, KeyError) as error:

            rejected.append({
                "index": index,
                "reason": str(error)
            })

    output = Path(args.output)

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if results:

        with output.open(
            "w",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=list(results[0])
            )

            writer.writeheader()
            writer.writerows(results)

    else:

        output.write_text(
            "NO_ACCEPTED_TRADES\n",
            encoding="utf-8"
        )

    report = {
        "version": VERSION,
        "mode": args.mode,
        "symbol": args.symbol,

        "status": "RESEARCH_ONLY",

        "input_trades": len(trades),
        "accepted_trades": len(results),
        "rejected_trades": len(rejected),

        "invalid_tick_count": sum(
            row["invalid_tick"]
            for row in results
        ),

        "risk_violations": sum(
            row["risk_violation"]
            for row in results
        ),

        "margin_violations": sum(
            row["margin_violation"]
            for row in results
        ),

        "data_hash": file_hash(
            args.trades
        ),

        "configuration": {
            "capital": str(capital),
            "risk_fraction": str(risk_fraction),
            "leverage": str(leverage),
            "fee_bps": str(fee_bps)
        },

        "funding": (
            "NOT_INCLUDED"
            if funding_events is None
            else "ESTIMATED_FROM_HISTORICAL_RATES"
        ),

        "limitations": [
            "Single-trade margin evaluation",
            "No maintenance margin",
            "No liquidation simulation",
            "No portfolio equity evolution",
            "Funding uses entry price proxy",
            "Exit prices are not recalculated from OHLCV"
        ],

        "rejections": rejected
    }

    report_path = output.with_suffix(
        ".json"
    )

    report_path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "mode": args.mode,
                "symbol": args.symbol,
                "accepted": len(results),
                "rejected": len(rejected),
                "report": str(report_path)
            }
        )
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=["baseline", "candidate"],
        required=True
    )

    parser.add_argument(
        "--trades",
        required=True
    )

    parser.add_argument(
        "--diagnostics",
        required=True
    )

    parser.add_argument(
        "--symbol",
        required=True
    )

    parser.add_argument(
        "--output",
        required=True
    )

    parser.add_argument(
        "--funding"
    )

    parser.add_argument(
        "--capital",
        default="350"
    )

    parser.add_argument(
        "--risk",
        default="0.005"
    )

    parser.add_argument(
        "--leverage",
        default="3"
    )

    parser.add_argument(
        "--fee-bps",
        default="5"
    )

    args = parser.parse_args()

    run(args)


if __name__ == "__main__":
    main()
