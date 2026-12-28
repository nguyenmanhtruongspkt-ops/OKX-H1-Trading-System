"""
OKX H1 V1.8 Scanner Preflight.

Read-only validation.
No trading orders.
No exchange credentials.

This module validates individual signals.

It does not reserve portfolio capital
or guarantee paper execution.
"""

from decimal import Decimal, InvalidOperation, ROUND_DOWN


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("INVALID_NUMBER") from exc

    if not result.is_finite():
        raise ValueError("NON_FINITE_NUMBER")

    return result


def floor_step(value, step):
    return (
        value / step
    ).to_integral_value(
        rounding=ROUND_DOWN
    ) * step


def reject(signal, reason):
    return {
        **signal,
        "preflight_status": "REJECT",
        "preflight_reason": reason,
        "preflight_version": "1.8",
    }


def research(signal, reason):
    return {
        **signal,
        "preflight_status": "RESEARCH_ONLY",
        "preflight_reason": reason,
        "preflight_version": "1.8",
    }


def evaluate(
    signal,
    instrument,
    policy,
    now_ms,
):
    """
    Evaluate one scanner signal.

    instrument must contain:
      instId, ctType, settleCcy, state,
      tickSz, lotSz, minSz, ctVal

    This is an individual-trade preflight,
    not a portfolio allocation engine.
    """

    required = (
        "id",
        "symbol",
        "strategy",
        "direction",
        "entry",
        "stop_loss",
        "take_profit",
        "rr",
        "candle_ts",
        "timeframe",
    )

    if not isinstance(signal, dict):
        raise ValueError("INVALID_SIGNAL_OBJECT")

    if any(key not in signal for key in required):
        return reject(signal, "MISSING_SIGNAL_FIELD")

    if not str(signal["id"]).strip():
        return reject(signal, "EMPTY_SIGNAL_ID")

    if signal["symbol"] not in policy["symbols"]:
        return reject(signal, "UNSUPPORTED_SYMBOL")

    if signal["strategy"] not in ("S1", "S2", "S3"):
        return reject(signal, "UNKNOWN_STRATEGY")

    if signal["direction"] not in ("LONG", "SHORT"):
        return reject(signal, "INVALID_DIRECTION")

    if signal["timeframe"] != "1H":
        return reject(signal, "INVALID_TIMEFRAME")

    try:
        timestamp = int(signal["candle_ts"])
        entry = D(signal["entry"])
        stop = D(signal["stop_loss"])
        target = D(signal["take_profit"])
        rr_reported = D(signal["rr"])
    except (ValueError, TypeError):
        return reject(signal, "INVALID_SIGNAL_VALUES")

    candle_close = timestamp + 3600000

    if timestamp < 10**12:
        return reject(signal, "INVALID_TIMESTAMP")

    if now_ms < candle_close:
        return reject(signal, "UNCLOSED_H1_CANDLE")

    age_minutes = (
        now_ms - candle_close
    ) / 60000

    if age_minutes > policy["max_signal_age_minutes"]:
        return reject(signal, "STALE_SIGNAL")

    if min(entry, stop, target) <= 0:
        return reject(signal, "INVALID_PRICE")

    direction = signal["direction"]

    if direction == "LONG":
        valid = stop < entry < target
    else:
        valid = target < entry < stop

    if not valid:
        return reject(signal, "INVALID_BRACKET")

    distance = abs(entry - stop)

    rr = abs(target - entry) / distance

    if rr < D(policy["min_rr"]):
        return reject(signal, "RR_BELOW_MINIMUM")

    if abs(rr - rr_reported) > D("0.02"):
        return reject(signal, "RR_MISMATCH")

    # S2/S3 remain research-only.
    if signal["strategy"] != "S1":
        return research(
            signal,
            "STRATEGY_NOT_ENABLED_FOR_PAPER",
        )

    if not instrument:
        return research(
            signal,
            "CONTRACT_DATA_UNAVAILABLE",
        )

    if instrument.get("instId") != signal["symbol"]:
        return reject(signal, "CONTRACT_MISMATCH")

    if (
        instrument.get("ctType") != "linear"
        or instrument.get("settleCcy") != "USDT"
        or instrument.get("state") != "live"
    ):
        return reject(signal, "UNSUPPORTED_CONTRACT")

    try:
        tick = D(instrument["tickSz"])
        lot = D(instrument["lotSz"])
        minimum = D(instrument["minSz"])
        contract_value = D(instrument["ctVal"])
    except (KeyError, ValueError, TypeError):
        return research(
            signal,
            "INVALID_CONTRACT_SPECIFICATION",
        )

    if min(tick, lot, minimum, contract_value) <= 0:
        return reject(signal, "INVALID_CONTRACT_SIZE")

    # Check signal price alignment.
    for price in (entry, stop, target):
        if price % tick != 0:
            return reject(signal, "PRICE_NOT_TICK_ALIGNED")

    equity = D(policy["reference_equity_usdt"])
    risk_fraction = D(policy["risk_per_trade"])
    leverage = D(policy["leverage"])

    fee_rate = (
        D(policy["fee_bps_per_side"])
        / D("10000")
    )

    slippage = (
        D(policy["slippage_bps"])
        / D("10000")
    )

    if (
        equity <= 0
        or not 0 < risk_fraction <= 1
        or leverage <= 0
        or not 0 <= fee_rate < 1
        or not 0 <= slippage < 1
    ):
        raise ValueError("INVALID_POLICY")

    # Conservative hypothetical entry.
    if direction == "LONG":
        fill = entry * (1 + slippage)
    else:
        fill = entry * (1 - slippage)

    if direction == "LONG":
        fill_valid = stop < fill < target
    else:
        fill_valid = target < fill < stop

    if not fill_valid:
        return reject(signal, "INVALID_STRESSED_ENTRY")

    stressed_distance = abs(fill - stop)

    risk_budget = equity * risk_fraction

    # Include an estimated round-trip fee
    # in the per-trade risk sizing denominator.
    fee_per_base = (
        (fill + stop) * fee_rate
    )

    cost_per_base = (
        stressed_distance + fee_per_base
    )

    if cost_per_base <= 0:
        return reject(signal, "INVALID_RISK_DISTANCE")

    target_quantity = risk_budget / cost_per_base

    contracts = floor_step(
        target_quantity / contract_value,
        lot,
    )

    if contracts < minimum:
        return reject(signal, "BELOW_MINIMUM_SIZE")

    quantity = contracts * contract_value

    estimated_risk = quantity * cost_per_base

    margin = fill * quantity / leverage

    max_margin = (
        equity
        * D(policy["max_margin_fraction"])
    )

    if margin > max_margin:
        return reject(signal, "MARGIN_LIMIT")

    if estimated_risk > risk_budget:
        return reject(signal, "RISK_LIMIT")

    return {
        **signal,
        "preflight_status": "PAPER_ELIGIBLE",
        "preflight_reason": "INDIVIDUAL_PREFLIGHT_PASS",
        "preflight_version": "1.8",
        "reference_equity_usdt": str(equity),
        "estimated_contracts": str(contracts),
        "estimated_quantity_base": str(quantity),
        "estimated_risk_usdt": str(estimated_risk),
        "estimated_margin_usdt": str(margin),
        "estimated_entry_fill": str(fill),
        "validated_rr": str(rr),
        "portfolio_confirmed": False,
    }
