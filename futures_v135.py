"""
OKX Futures Simulation Engine V1.3.5B

Backward compatible with V1.3.5A process().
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
    calculate_contracts,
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


def normalize_prices(side, entry, stop, target, tick):
    result = normalize_trade(
        side, entry, stop, target, tick
    )

    return (
        result["entry"],
        result["stop"],
        result["target"],
    )


def calculate_position(
    entry,
    stop,
    capital,
    risk_fraction,
    leverage,
    ct_val,
    lot_size,
    min_size,
):
    result = calculate_contracts(
        entry=entry,
        stop=stop,
        capital=capital,
        risk_fraction=risk_fraction,
        contract_size=ct_val,
        lot_size=lot_size,
        min_size=min_size,
        leverage=leverage,
    )

    contracts = result["contracts"]
    quantity = contracts * D(ct_val)

    return {
        "contracts": contracts,
        "quantity_base": quantity,
        "risk_usdt": result["risk_usdt"],
        "initial_margin": result["initial_margin"],
        "notional": quantity * D(entry),
    }


def calculate_funding(
    trade,
    quantity,
    entry,
    funding_events,
):
    if funding_events is None:
        return None

    side = trade["direction"]

    if side not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    sign = D("1") if side == "LONG" else D("-1")

    start = int(trade["entry_ts"])
    end = int(trade["exit_ts"])

    total = D("0")

    for event in funding_events:

        if isinstance(event, dict):
            timestamp = int(event["ts"])
            rate = D(event["rate"])
        else:
            timestamp = int(event[0])
            rate = D(event[1])

        if start < timestamp <= end:
            total -= sign * quantity * entry * rate

    return total


def process(
    trades,
    meta,
    capital=350,
    risk=0.005,
    leverage=3,
    funding=None,
):
    """
    Legacy V1.3.5A feasibility interface.

    Does not require Take Profit.
    Preserves original risk-based contract sizing.
    Flags insufficient margin instead of silently
    reducing the simulated position.
    """

    capital = D(capital)
    risk = D(risk)
    leverage = D(leverage)

    ct_val = D(meta["ctVal"])
    lot = D(meta["lotSz"])
    minimum = D(meta["minSz"])

    if (
        capital <= 0
        or not D("0") < risk <= D("1")
        or leverage <= 0
        or ct_val <= 0
        or lot <= 0
        or minimum <= 0
    ):
        raise ValueError("Invalid simulation parameters")

    results = []

    for trade in trades:

        side = trade["direction"]

        if side not in ("LONG", "SHORT"):
            raise ValueError("Invalid direction")

        entry = D(trade["entry"])
        stop = D(trade["sl"])
        exit_price = D(trade["exit"])

        if min(entry, stop, exit_price) <= 0:
            raise ValueError("Invalid prices")

        distance = abs(entry - stop)

        if distance <= 0:
            raise ValueError("Zero stop distance")

        risk_budget = capital * risk

        raw_contracts = (
            risk_budget / (distance * ct_val)
        )

        contracts = floor_step(
            raw_contracts,
            lot,
        )

        quantity = contracts * ct_val

        notional = quantity * entry
        margin = notional / leverage

        below_minimum = contracts < minimum
        insufficient_margin = margin > capital

        feasible = (
            not below_minimum
            and not insufficient_margin
        )

        sign = D("1") if side == "LONG" else D("-1")

        gross = (
            (exit_price - entry)
            * sign
            * quantity
        )

        original_quantity = D(
            trade.get("quantity_base_proxy", "0")
        )

        original_fees = D(
            trade.get("fees_usdt", "0")
        )

        fees = (
            original_fees * quantity / original_quantity
            if original_quantity > 0
            else D("0")
        )

        net = gross - fees

        funding_cash = calculate_funding(
            trade,
            quantity,
            entry,
            funding,
        )

        flags = []

        if below_minimum:
            flags.append("BELOW_MIN_ORDER")

        if insufficient_margin:
            flags.append("INSUFFICIENT_INITIAL_MARGIN")

        if funding is None:
            flags.append("FUNDING_UNAVAILABLE")

        result = dict(trade)

        result.update({
            "contracts": str(contracts),
            "quantity_base": str(quantity),
            "notional_usdt": str(notional),
            "initial_margin_usdt": str(margin),
            "risk_usdt": str(distance * quantity),
            "risk_budget_usdt": str(risk_budget),
            "gross_usdt_recomputed": str(gross),
            "fees_usdt_scaled": str(fees),
            "net_usdt_ex_funding": str(net),
            "funding_usdt": (
                None
                if funding_cash is None
                else str(funding_cash)
            ),
            "net_usdt_incl_funding": (
                None
                if funding_cash is None
                else str(net + funding_cash)
            ),
            "feasible": feasible,
            "flags": "|".join(flags),
        })

        results.append(result)

    return results


def simulate_trade(
    trade,
    metadata,
    mode,
    capital,
    risk_fraction,
    leverage,
    fee_bps,
    funding_events,
):
    """
    V1.3.5B simulation interface.

    Candidate mode uses the actual Tick-size Engine.
    Requires Entry, SL, TP and Exit.
    """

    if mode not in ("baseline", "candidate"):
        raise ValueError("Invalid mode")

    side = trade["direction"]

    if side not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    entry = D(trade["entry"])
    stop = D(trade["sl"])
    target = D(trade["tp"])
    exit_price = D(trade["exit"])

    capital = D(capital)
    risk_fraction = D(risk_fraction)
    leverage = D(leverage)
    fee_bps = D(fee_bps)

    if mode == "candidate":

        prepared = prepare_futures_trade(
            trade,
            metadata,
            capital,
            risk_fraction,
            leverage,
        )

        entry = prepared["entry"]
        stop = prepared["stop"]
        target = prepared["target"]

        contracts = prepared["contracts"]
        quantity = prepared["quantity_base"]

        risk_usdt = prepared["risk_usdt"]
        margin = prepared["initial_margin"]

    else:

        if side == "LONG":
            valid = stop < entry < target
        else:
            valid = target < entry < stop

        if not valid:
            raise ValueError("Invalid trade bracket")

        position = calculate_position(
            entry=entry,
            stop=stop,
            capital=capital,
            risk_fraction=risk_fraction,
            leverage=leverage,
            ct_val=metadata["ctVal"],
            lot_size=metadata["lotSz"],
            min_size=metadata["minSz"],
        )

        contracts = position["contracts"]
        quantity = position["quantity_base"]

        risk_usdt = position["risk_usdt"]
        margin = position["initial_margin"]

    sign = D("1") if side == "LONG" else D("-1")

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

    net = gross - fees

    funding_cash = calculate_funding(
        trade,
        quantity,
        entry,
        funding_events,
    )

    tick = D(metadata["tickSz"])

    if tick <= 0:
        raise ValueError("Invalid tick size")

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

        "risk_usdt": str(risk_usdt),
        "initial_margin_usdt": str(margin),

        "gross_usdt": str(gross),
        "fees_usdt": str(fees),

        "funding_usdt": (
            None
            if funding_cash is None
            else str(funding_cash)
        ),

        "net_usdt_ex_funding": str(net),

        "net_usdt_incl_funding": (
            None
            if funding_cash is None
            else str(net + funding_cash)
        ),

        "invalid_tick": any(
            price % tick != 0
            for price in (entry, stop, target)
        ),

        "risk_violation": (
            risk_usdt > capital * risk_fraction
        ),

        "margin_violation": margin > capital,
    }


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
        default="candidate",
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
        args.symbol,
    )

    with open(
        args.trades,
        newline="",
        encoding="utf-8-sig",
    ) as file:
        trades = list(csv.DictReader(file))

    funding_events = None

    if args.funding:
        with open(
            args.funding,
            newline="",
            encoding="utf-8-sig",
        ) as file:
            funding_events = list(csv.DictReader(file))

    accepted = []
    rejected = []

    for index, trade in enumerate(trades):

        try:
            result = simulate_trade(
                trade=trade,
                metadata=metadata,
                mode=args.mode,
                capital=args.capital,
                risk_fraction=args.risk,
                leverage=args.leverage,
                fee_bps=args.fee_bps,
                funding_events=funding_events,
            )

            accepted.append(result)

        except (ValueError, KeyError) as error:
            rejected.append({
                "index": index,
                "reason": str(error),
            })

    output = Path(args.output)

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    if accepted:
        with output.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=list(accepted[0]),
            )

            writer.writeheader()
            writer.writerows(accepted)

    else:
        output.write_text(
            "NO_ACCEPTED_TRADES\n",
            encoding="utf-8",
        )

    report = {
        "version": VERSION,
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
            if funding_events is None
            else "ESTIMATED"
        ),

        "liquidation": "NOT_MODELED",
        "portfolio_margin": "NOT_MODELED",

        "rejections": rejected,
    }

    output.with_suffix(".json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(report))


if __name__ == "__main__":
    main()
