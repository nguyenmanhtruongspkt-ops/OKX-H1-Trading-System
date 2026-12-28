"""
OKX Shadow V1.8.1
Phase B - Conservative Execution Simulator

Paper-only.
No exchange orders.
No portfolio state mutation.
"""

from decimal import (
    Decimal,
    InvalidOperation,
    ROUND_DOWN,
)


class ExecutionError(ValueError):
    pass


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ExecutionError("INVALID_NUMBER")

    if not result.is_finite():
        raise ExecutionError("NON_FINITE_NUMBER")

    return result


def floor_step(value, step):
    if step <= 0:
        raise ExecutionError("INVALID_STEP")

    return (
        value / step
    ).to_integral_value(
        rounding=ROUND_DOWN
    ) * step


def reject(signal, reason):
    return {
        "signal_id": signal.get("id"),
        "strategy": signal.get("strategy"),
        "status": "REJECT",
        "reason": reason,
        "paper_order_placed": False,
        "live_order_placed": False,
    }


def research(signal):
    return {
        "signal_id": signal.get("id"),
        "strategy": signal.get("strategy"),
        "status": "RESEARCH_ONLY",
        "reason": "STRATEGY_NOT_ENABLED",
        "paper_order_placed": False,
        "live_order_placed": False,
    }


def simulate(
    signal,
    instrument,
    portfolio,
    policy,
):
    """
    Evaluate a hypothetical paper entry.

    This function does not:
    - open positions
    - modify portfolio state
    - submit exchange orders
    - assume actual fills
    """

    if not isinstance(signal, dict):
        raise ExecutionError("INVALID_SIGNAL")

    if signal.get("strategy") not in ("S1", "S2", "S3"):
        return reject(signal, "UNKNOWN_STRATEGY")

    if signal["strategy"] != "S1":
        return research(signal)

    if signal.get("preflight_status") != "PAPER_ELIGIBLE":
        return reject(
            signal,
            "PREFLIGHT_NOT_ELIGIBLE",
        )

    if signal.get("portfolio_confirmed") is not False:
        return reject(
            signal,
            "INVALID_PREFLIGHT_FLAG",
        )

    if not instrument:
        return reject(
            signal,
            "CONTRACT_DATA_MISSING",
        )

    if instrument.get("instId") != signal.get("symbol"):
        return reject(
            signal,
            "CONTRACT_MISMATCH",
        )

    if (
        instrument.get("ctType") != "linear"
        or instrument.get("settleCcy") != "USDT"
        or instrument.get("state") != "live"
    ):
        return reject(
            signal,
            "UNSUPPORTED_CONTRACT",
        )

    try:
        entry = D(signal["entry"])
        stop = D(signal["stop_loss"])
        target = D(signal["take_profit"])

        tick = D(instrument["tickSz"])
        lot = D(instrument["lotSz"])
        minimum = D(instrument["minSz"])
        contract_value = D(instrument["ctVal"])

        equity = D(portfolio["equity_usdt"])
        cash = D(portfolio["cash_usdt"])
        used_margin = D(portfolio["used_margin_usdt"])

        risk_fraction = D(policy["risk_per_trade"])
        portfolio_limit = D(policy["max_portfolio_risk"])
        margin_fraction = D(policy["max_margin_fraction"])

        leverage = D(policy["leverage"])

        fee_rate = (
            D(policy["fee_bps_per_side"])
            / D("10000")
        )

        slippage = (
            D(policy["slippage_bps"])
            / D("10000")
        )

        existing_risk = D(
            portfolio.get(
                "open_risk_usdt",
                "0",
            )
        )

        positions = portfolio.get(
            "positions",
            [],
        )

        max_positions = int(
            policy["max_positions"]
        )

    except (
        KeyError,
        ValueError,
        TypeError,
        ExecutionError,
    ):
        return reject(
            signal,
            "INVALID_INPUT",
        )

    if not isinstance(positions, list):
        return reject(signal, "INVALID_POSITIONS")

    if (
        min(
            entry,
            stop,
            target,
            tick,
            lot,
            minimum,
            contract_value,
            equity,
            leverage,
        ) <= 0
        or cash < 0
        or used_margin < 0
        or existing_risk < 0
        or not 0 < risk_fraction <= 1
        or not 0 < portfolio_limit <= 1
        or not 0 < margin_fraction <= 1
        or not 0 <= fee_rate < 1
        or not 0 <= slippage < 1
        or max_positions <= 0
    ):
        return reject(
            signal,
            "INVALID_RISK_PARAMETERS",
        )

    direction = signal.get("direction")

    if direction == "LONG":
        valid_bracket = stop < entry < target
        fill = entry * (1 + slippage)

    elif direction == "SHORT":
        valid_bracket = target < entry < stop
        fill = entry * (1 - slippage)

    else:
        return reject(
            signal,
            "INVALID_DIRECTION",
        )

    if not valid_bracket:
        return reject(
            signal,
            "INVALID_BRACKET",
        )

    if direction == "LONG" and not stop < fill < target:
        return reject(signal, "INVALID_STRESSED_FILL")

    if direction == "SHORT" and not target < fill < stop:
        return reject(signal, "INVALID_STRESSED_FILL")

    for price in (entry, stop, target):
        if price % tick != 0:
            return reject(
                signal,
                "PRICE_NOT_TICK_ALIGNED",
            )

    if len(positions) >= max_positions:
        return reject(
            signal,
            "MAX_POSITIONS_REACHED",
        )

    distance = abs(fill - stop)

    if distance <= 0:
        return reject(
            signal,
            "INVALID_STOP_DISTANCE",
        )

    risk_budget = equity * risk_fraction

    fee_per_base = (
        fill + stop
    ) * fee_rate

    risk_per_base = (
        distance + fee_per_base
    )

    if risk_per_base <= 0:
        return reject(
            signal,
            "INVALID_RISK_DISTANCE",
        )

    base_quantity = (
        risk_budget / risk_per_base
    )

    contracts = floor_step(
        base_quantity / contract_value,
        lot,
    )

    if contracts < minimum:
        return reject(
            signal,
            "BELOW_MINIMUM_SIZE",
        )

    quantity = contracts * contract_value

    estimated_risk = (
        quantity * risk_per_base
    )

    estimated_margin = (
        fill * quantity / leverage
    )

    entry_fee = (
        fill * quantity * fee_rate
    )

    portfolio_risk_after = (
        existing_risk + estimated_risk
    )

    if estimated_risk > risk_budget:
        return reject(
            signal,
            "TRADE_RISK_LIMIT",
        )

    if portfolio_risk_after > (
        equity * portfolio_limit
    ):
        return reject(
            signal,
            "PORTFOLIO_RISK_LIMIT",
        )

    if (
        used_margin + estimated_margin
        > equity * margin_fraction
    ):
        return reject(
            signal,
            "PORTFOLIO_MARGIN_LIMIT",
        )

    if estimated_margin + entry_fee > cash:
        return reject(
            signal,
            "INSUFFICIENT_CASH",
        )

    stressed_rr = (
        abs(target - fill) / distance
    )

    return {
        "signal_id": signal["id"],
        "symbol": signal["symbol"],
        "strategy": "S1",
        "direction": direction,
        "status": "SIMULATION_ELIGIBLE",
        "reason": "RISK_CHECKS_PASS",
        "reference_entry": str(entry),
        "stressed_entry": str(fill),
        "stop_loss": str(stop),
        "take_profit": str(target),
        "contracts": str(contracts),
        "quantity_base": str(quantity),
        "estimated_risk_usdt": str(estimated_risk),
        "estimated_margin_usdt": str(estimated_margin),
        "estimated_entry_fee_usdt": str(entry_fee),
        "portfolio_risk_after_usdt": str(
            portfolio_risk_after
        ),
        "stressed_rr": str(stressed_rr),
        "paper_order_placed": False,
        "live_order_placed": False,
    }
