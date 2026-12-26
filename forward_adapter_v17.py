"""
V1.7 Scanner Adapter.
Converts existing scanner signals into paper monitor format.
"""

from decimal import Decimal, InvalidOperation


def decimal_value(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("INVALID_NUMBER")

    if not result.is_finite():
        raise ValueError("NON_FINITE_NUMBER")

    return result


def adapt(signal, now_ms, max_age_minutes):
    required = (
        "id",
        "symbol",
        "strategy",
        "direction",
        "entry",
        "stop_loss",
        "take_profit",
        "candle_ts",
        "timeframe",
    )

    if not isinstance(signal, dict):
        raise ValueError("INVALID_SIGNAL")

    if any(field not in signal for field in required):
        raise ValueError("SCANNER_SCHEMA_MISMATCH")

    signal_id = str(signal["id"]).strip()

    if not signal_id:
        raise ValueError("EMPTY_SIGNAL_ID")

    if signal["strategy"] not in ("S1", "S2", "S3"):
        raise ValueError("INVALID_STRATEGY")

    if signal["direction"] not in ("LONG", "SHORT"):
        raise ValueError("INVALID_DIRECTION")

    if signal["timeframe"] != "1H":
        raise ValueError("INVALID_TIMEFRAME")

    timestamp = int(signal["candle_ts"])

    if timestamp < 10**12:
        raise ValueError("INVALID_TIMESTAMP")

    candle_close = timestamp + 3600000

    if now_ms < candle_close:
        raise ValueError("UNCLOSED_H1_CANDLE")

    if now_ms - candle_close > max_age_minutes * 60000:
        raise ValueError("STALE_SIGNAL")

    entry = decimal_value(signal["entry"])
    stop = decimal_value(signal["stop_loss"])
    target = decimal_value(signal["take_profit"])

    if min(entry, stop, target) <= 0:
        raise ValueError("INVALID_PRICE")

    if signal["direction"] == "LONG":
        valid = stop < entry < target
    else:
        valid = target < entry < stop

    if not valid:
        raise ValueError("INVALID_BRACKET")

    return {
        "id": signal_id,
        "symbol": signal["symbol"],
        "strategy": signal["strategy"],
        "direction": signal["direction"],
        "entry": entry,
        "sl": stop,
        "tp": target,
        "candle_ts": timestamp,
    }
