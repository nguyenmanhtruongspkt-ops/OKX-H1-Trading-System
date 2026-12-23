"""
ODA V1.0 - Futures Integration Adapter
Target: OKX Trading System V1.3.5B

Research only.
No live trading.
"""

from decimal import Decimal

from oda.candidates.tick_size_v135b import (
    normalize_trade,
    calculate_contracts,
)


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("Non-finite value")

    return result


def prepare_futures_trade(
    trade,
    metadata,
    capital="350",
    risk_fraction="0.005",
    leverage="3"
):
    """
    Normalize prices and calculate executable
    contract quantity using V1.3.5B.

    Does not simulate trade exits.
    """

    side = trade["direction"]

    if side not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    tick = D(metadata["tickSz"])

    if tick <= 0:
        raise ValueError("Invalid tick size")

    # Step 1: Use the actual V1.3.5B module
    normalized = normalize_trade(
        side=side,
        entry=D(trade["entry"]),
        stop=D(trade["sl"]),
        target=D(trade["tp"]),
        tick_size=tick
    )

    entry = normalized["entry"]
    stop = normalized["stop"]
    target = normalized["target"]

    # Step 2: Verify exchange price increments
    for price in (entry, stop, target):
        if price <= 0 or price % tick != 0:
            raise ValueError("Invalid tick alignment")

    # Step 3: Recalculate contracts after rounding
    sizing = calculate_contracts(
        entry=entry,
        stop=stop,
        capital=D(capital),
        risk_fraction=D(risk_fraction),
        contract_size=D(metadata["ctVal"]),
        lot_size=D(metadata["lotSz"]),
        min_size=D(metadata["minSz"]),
        leverage=D(leverage)
    )

    contracts = sizing["contracts"]

    lot = D(metadata["lotSz"])
    minimum = D(metadata["minSz"])

    if contracts < minimum:
        raise ValueError("Below minimum order size")

    if contracts % lot != 0:
        raise ValueError("Invalid lot size")

    # Step 4: Independent risk verification
    quantity_base = contracts * D(metadata["ctVal"])

    calculated_risk = abs(entry - stop) * quantity_base

    risk_budget = D(capital) * D(risk_fraction)

    initial_margin = (
        entry * quantity_base / D(leverage)
    )

    if calculated_risk > risk_budget:
        raise ValueError("Risk budget exceeded")

    if initial_margin > D(capital):
        raise ValueError("Initial margin exceeded")

    if side == "LONG":
        valid_bracket = stop < entry < target
    else:
        valid_bracket = target < entry < stop

    if not valid_bracket:
        raise ValueError("Invalid price bracket")

    return {
        "strategy": trade["strategy"],
        "setup": trade["setup"],
        "direction": side,

        "entry_original": str(trade["entry"]),
        "stop_original": str(trade["sl"]),
        "target_original": str(trade["tp"]),

        "entry": entry,
        "stop": stop,
        "target": target,

        "contracts": contracts,
        "quantity_base": quantity_base,

        "risk_usdt": calculated_risk,
        "risk_budget": risk_budget,
        "initial_margin": initial_margin,

        "tick_size": tick,
        "integration_module": "tick_size_v135b"
    }
