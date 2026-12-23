"""
OKX H1 V1.3.5B
Tick-size and Contract Risk Engine.

Research only. No live orders.
"""

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP


def D(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Non-finite value")
    return result


def round_price(price, tick_size):
    price, tick = D(price), D(tick_size)

    if price <= 0 or tick <= 0:
        raise ValueError("Invalid price or tick size")

    return (
        (price / tick).to_integral_value(
            rounding=ROUND_HALF_UP
        ) * tick
    )


def validate_trade(side, entry, stop, target):
    if side not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    entry, stop, target = map(D, (entry, stop, target))

    if min(entry, stop, target) <= 0:
        raise ValueError("Invalid prices")

    valid = (
        stop < entry < target
        if side == "LONG"
        else target < entry < stop
    )

    if not valid:
        raise ValueError("Invalid trade bracket")

    return True


def calculate_risk(entry, stop, quantity):
    entry, stop, quantity = map(D, (entry, stop, quantity))

    if min(entry, stop, quantity) < 0:
        raise ValueError("Negative values")

    return abs(entry - stop) * quantity


def normalize_trade(side, entry, stop, target, tick_size):
    validate_trade(side, entry, stop, target)

    tick = D(tick_size)

    entry = round_price(entry, tick)
    stop = round_price(stop, tick)
    target = round_price(target, tick)

    if side == "LONG":
        if stop >= entry:
            stop = entry - tick
        if target <= entry:
            target = entry + tick
    else:
        if stop <= entry:
            stop = entry + tick
        if target >= entry:
            target = entry - tick

    validate_trade(side, entry, stop, target)

    return {
        "entry": entry,
        "stop": stop,
        "target": target
    }


def calculate_contracts(
    entry,
    stop,
    capital,
    risk_fraction,
    contract_size,
    lot_size,
    min_size,
    leverage
):
    entry = D(entry)
    stop = D(stop)
    capital = D(capital)
    risk_fraction = D(risk_fraction)
    contract_size = D(contract_size)
    lot_size = D(lot_size)
    min_size = D(min_size)
    leverage = D(leverage)

    if (
        min(entry, stop, capital, contract_size,
            lot_size, min_size, leverage) <= 0
        or not 0 < risk_fraction <= 1
    ):
        raise ValueError("Invalid contract parameters")

    distance = abs(entry - stop)

    if distance == 0:
        raise ValueError("Zero stop distance")

    budget = capital * risk_fraction

    max_risk = budget / (distance * contract_size)
    max_margin = (
        capital * leverage / (entry * contract_size)
    )

    raw = min(max_risk, max_margin)

    contracts = (
        (raw / lot_size).to_integral_value(
            rounding=ROUND_DOWN
        ) * lot_size
    )

    if contracts < min_size:
        raise ValueError("Insufficient order size or margin")

    quantity = contracts * contract_size
    risk = distance * quantity
    margin = entry * quantity / leverage

    if risk > budget or margin > capital:
        raise ValueError("Risk or margin exceeded")

    return {
        "contracts": contracts,
        "risk_usdt": risk,
        "initial_margin": margin
    }
