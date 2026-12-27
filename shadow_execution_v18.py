"""
OKX H1 V1.8 Forward Shadow Execution.

Read-only OKX public API.
No exchange credentials.
No real orders.
No Telegram messages.
"""

import argparse
import json
import time

from decimal import Decimal, ROUND_DOWN
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from shadow_state_v18 import load, save


HOST = "https://www.okx.com"
MINUTE = 60000


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("NON_FINITE_NUMBER")

    return result


def api(path, params):
    url = HOST + path + "?" + urlencode(params)

    request = Request(
        url,
        headers={
            "User-Agent": "OKX-Shadow-V18/1.0"
        },
    )

    with urlopen(request, timeout=20) as response:
        payload = json.load(response)

    if (
        str(payload.get("code")) != "0"
        or not payload.get("data")
    ):
        raise RuntimeError("OKX_API_UNAVAILABLE")

    return payload["data"]


def market(symbol, now):
    instrument = api(
        "/api/v5/public/instruments",
        {
            "instType": "SWAP",
            "instId": symbol,
        },
    )[0]

    ticker = api(
        "/api/v5/market/ticker",
        {"instId": symbol},
    )[0]

    if (
        instrument.get("instId") != symbol
        or instrument.get("ctType") != "linear"
        or instrument.get("settleCcy") != "USDT"
        or instrument.get("state") != "live"
    ):
        raise ValueError("BAD_CONTRACT")

    if ticker.get("instId") != symbol:
        raise ValueError("TICKER_MISMATCH")

    if abs(now - int(ticker["ts"])) > 120000:
        raise ValueError("STALE_TICKER")

    specifications = {
        key: D(instrument[key])
        for key in (
            "ctVal",
            "lotSz",
            "minSz",
            "tickSz",
        )
    }

    if any(
        value <= 0
        for value in specifications.values()
    ):
        raise ValueError("BAD_CONTRACT_SPECS")

    price = D(ticker["last"])

    if price <= 0:
        raise ValueError("BAD_MARKET_PRICE")

    return {
        "price": price,
        **specifications,
    }


def m1(symbol, start, end, max_minutes):
    if start >= end:
        return []

    if (end - start) // MINUTE > max_minutes:
        raise ValueError("M1_WINDOW_TOO_LARGE")

    raw = api(
        "/api/v5/market/candles",
        {
            "instId": symbol,
            "bar": "1m",
            "limit": "300",
        },
    )

    candles = {}

    for row in raw:
        timestamp = int(row[0])

        if not start <= timestamp < end:
            continue

        if len(row) < 9 or str(row[8]) != "1":
            raise ValueError("UNCLOSED_M1")

        opening, high, low, close = (
            D(value)
            for value in row[1:5]
        )

        if timestamp % MINUTE:
            raise ValueError("MISALIGNED_M1")

        if not (
            0 < low
            <= min(opening, close)
            <= max(opening, close)
            <= high
        ):
            raise ValueError("BAD_OHLC")

        candle = {
            "ts": timestamp,
            "open": opening,
            "high": high,
            "low": low,
            "close": close,
        }

        if (
            timestamp in candles
            and candles[timestamp] != candle
        ):
            raise ValueError("CONFLICTING_M1")

        candles[timestamp] = candle

    expected = list(
        range(start, end, MINUTE)
    )

    if sorted(candles) != expected:
        raise ValueError("MISSING_M1")

    return [
        candles[timestamp]
        for timestamp in expected
    ]


def close_position(position, candles, config):
    direction = position["direction"]

    stop = D(position["sl"])
    target = D(position["tp"])
    entry = D(position["entry_fill"])
    quantity = D(position["quantity_base"])

    slippage = (
        D(config["slippage_bps"]) / D("10000")
    )

    fee = (
        D(config["fee_bps_per_side"]) / D("10000")
    )

    for candle in candles:
        opening = candle["open"]
        high = candle["high"]
        low = candle["low"]

        exit_price = None
        reason = None

        if direction == "LONG":
            if opening <= stop:
                exit_price = opening
                reason = "SL_GAP"

            elif opening >= target:
                exit_price = opening
                reason = "TP_GAP"

            elif low <= stop:
                exit_price = stop
                reason = "SL"

            elif high >= target:
                exit_price = target
                reason = "TP"

        else:
            if opening >= stop:
                exit_price = opening
                reason = "SL_GAP"

            elif opening <= target:
                exit_price = opening
                reason = "TP_GAP"

            elif high >= stop:
                exit_price = stop
                reason = "SL"

            elif low <= target:
                exit_price = target
                reason = "TP"

        if exit_price is None:
            continue

        if direction == "LONG":
            exit_fill = (
                exit_price * (D("1") - slippage)
            )
            sign = D("1")
        else:
            exit_fill = (
                exit_price * (D("1") + slippage)
            )
            sign = D("-1")

        gross_pnl = (
            (exit_fill - entry)
            * quantity
            * sign
        )

        exit_fee = exit_fill * quantity * fee

        net_pnl = gross_pnl - exit_fee

        return {
            "type": "CLOSE",
            "id": position["id"],
            "reason": reason,
            "ts": candle["ts"],
            "exit_fill": str(exit_fill),
            "net_pnl": str(net_pnl),
        }

    return None


def parse_signal(signal, now, config):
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

    for field in required:
        if field not in signal:
            raise ValueError("MISSING_SIGNAL_FIELD")

    if not str(signal["id"]).strip():
        raise ValueError("EMPTY_SIGNAL_ID")

    if signal["strategy"] not in ("S1", "S2", "S3"):
        raise ValueError("BAD_STRATEGY")

    if signal["direction"] not in ("LONG", "SHORT"):
        raise ValueError("BAD_DIRECTION")

    if signal["timeframe"] != "1H":
        raise ValueError("BAD_TIMEFRAME")

    timestamp = int(signal["candle_ts"])
    candle_close = timestamp + 3600000

    if timestamp < 10**12:
        raise ValueError("INVALID_TIMESTAMP")

    if now < candle_close:
        raise ValueError("UNCLOSED_H1")

    if (
        now - candle_close
        > int(config["max_signal_age_minutes"]) * 60000
    ):
        raise ValueError("STALE_SIGNAL")

    entry = D(signal["entry"])
    stop = D(signal["stop_loss"])
    target = D(signal["take_profit"])

    if signal["direction"] == "LONG":
        valid = stop < entry < target
    else:
        valid = target < entry < stop

    if not valid:
        raise ValueError("BAD_BRACKET")

    return {
        "id": str(signal["id"]),
        "symbol": signal["symbol"],
        "strategy": signal["strategy"],
        "direction": signal["direction"],
        "entry": entry,
        "sl": stop,
        "tp": target,
    }


def update(state, signals, markets, bars, config, now):
    """
    Offline-testable paper state transition.

    No API calls.
    No real orders.
    """

    if config.get("mode") != "PAPER_ONLY":
        raise ValueError("PAPER_ONLY_REQUIRED")

    equity = D(state["equity"])
    events = []

    fee = (
        D(config["fee_bps_per_side"]) / D("10000")
    )

    slippage = (
        D(config["slippage_bps"]) / D("10000")
    )

    if not (
        0 <= fee < 1
        and 0 <= slippage < 1
    ):
        raise ValueError("INVALID_COST")

    # ----------------------------------------------
    # 1. Monitor existing positions
    # ----------------------------------------------

    for position in list(state["positions"]):
        symbol = position["symbol"]

        candles = bars.get(symbol, [])

        result = close_position(
            position,
            candles,
            config,
        )

        if result:
            equity += D(result["net_pnl"])

            state["positions"].remove(position)

            events.append(result)

        elif candles:
            position["next_m1_ts"] = (
                candles[-1]["ts"] + MINUTE
            )

    # ----------------------------------------------
    # 2. Process scanner signals
    # ----------------------------------------------

    for raw in signals:
        try:
            signal = parse_signal(
                raw,
                now,
                config,
            )

        except (ValueError, KeyError, TypeError) as exc:
            events.append({
                "type": "INVALID_SIGNAL",
                "reason": str(exc),
            })
            continue

        signal_id = signal["id"]

        if signal_id in state["seen"]:
            continue

        state["seen"].append(signal_id)

        if signal["strategy"] != "S1":
            events.append({
                "type": "MONITOR_ONLY",
                "id": signal_id,
            })
            continue

        symbol = signal["symbol"]

        if (
            symbol not in config["symbols"]
            or symbol not in markets
        ):
            events.append({
                "type": "REJECT",
                "id": signal_id,
                "reason": "NO_MARKET",
            })
            continue

        if (
            len(state["positions"])
            >= int(config["max_positions"])
            or any(
                position["symbol"] == symbol
                for position in state["positions"]
            )
        ):
            events.append({
                "type": "REJECT",
                "id": signal_id,
                "reason": "POSITION_LIMIT",
            })
            continue

        market_data = markets[symbol]

        price = market_data["price"]
        reference_entry = signal["entry"]

        deviation = (
            abs(price - reference_entry)
            / reference_entry
        )

        if deviation > D(
            config["max_entry_deviation"]
        ):
            events.append({
                "type": "REJECT",
                "id": signal_id,
                "reason": "ENTRY_DEVIATION",
            })
            continue

        direction = signal["direction"]

        if direction == "LONG":
            entry_fill = (
                price * (D("1") + slippage)
            )
        else:
            entry_fill = (
                price * (D("1") - slippage)
            )

        if direction == "LONG":
            valid = (
                signal["sl"]
                < entry_fill
                < signal["tp"]
            )
        else:
            valid = (
                signal["tp"]
                < entry_fill
                < signal["sl"]
            )

        if not valid:
            events.append({
                "type": "REJECT",
                "id": signal_id,
                "reason": "BAD_FILL_BRACKET",
            })
            continue

        distance = abs(
            entry_fill - signal["sl"]
        )

        risk_budget = (
            equity * D(config["risk_per_trade"])
        )

        contract_value = market_data["ctVal"]
        lot_size = market_data["lotSz"]

        contracts = (
            risk_budget
            / distance
            / contract_value
            / lot_size
        ).to_integral_value(
            rounding=ROUND_DOWN
        ) * lot_size

        if contracts < market_data["minSz"]:
            events.append({
                "type": "REJECT",
                "id": signal_id,
                "reason": "MIN_SIZE",
            })
            continue

        quantity = contracts * contract_value

        risk = quantity * distance

        margin = (
            quantity
            * entry_fill
            / D(config["leverage"])
        )

        entry_fee = (
            quantity
            * entry_fill
            * fee
        )

        used_risk = sum(
            (
                D(position["risk"])
                for position in state["positions"]
            ),
            D("0"),
        )

        used_margin = sum(
            (
                D(position["margin"])
                for position in state["positions"]
            ),
            D("0"),
        )

        risk_limit = (
            equity * D(config["max_portfolio_risk"])
        )

        margin_limit = (
            equity * D(config["max_margin_fraction"])
        )

        if (
            used_risk + risk > risk_limit
            or used_margin + margin > margin_limit
            or entry_fee >= equity
        ):
            events.append({
                "type": "REJECT",
                "id": signal_id,
                "reason": "RISK_MARGIN",
            })
            continue

        equity -= entry_fee

        state["positions"].append({
            "id": signal_id,
            "symbol": symbol,
            "direction": direction,
            "entry_fill": str(entry_fill),
            "sl": str(signal["sl"]),
            "tp": str(signal["tp"]),
            "quantity_base": str(quantity),
            "contracts": str(contracts),
            "risk": str(risk),
            "margin": str(margin),
            "opened_ms": now,
            "next_m1_ts": (
                now // MINUTE + 1
            ) * MINUTE,
        })

        events.append({
            "type": "OPEN",
            "id": signal_id,
            "entry_fee": str(entry_fee),
            "contracts": str(contracts),
        })

    state["equity"] = str(equity)

    state["history"].extend(events)

    state["run_count"] += 1

    return events


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--signals",
        required=True,
    )

    parser.add_argument(
        "--state",
        required=True,
    )

    parser.add_argument(
        "--config",
        default="shadow_config_v18.json",
    )

    parser.add_argument(
        "--initialize",
        action="store_true",
    )

    parser.add_argument(
        "--output",
        default="output/v18_shadow",
    )

    args = parser.parse_args()

    config = json.loads(
        Path(args.config).read_text(
            encoding="utf-8"
        )
    )

    state = load(
        args.state,
        args.initialize,
    )

    signals = json.loads(
        Path(args.signals).read_text(
            encoding="utf-8"
        )
    )

    if not isinstance(signals, list):
        raise ValueError("SIGNALS_NOT_LIST")

    now = int(time.time() * 1000)

    end = (
        now // MINUTE
    ) * MINUTE

    parsed = []

    for signal in signals:
        try:
            parsed.append(
                parse_signal(
                    signal,
                    now,
                    config,
                )
            )
        except (ValueError, KeyError, TypeError):
            pass

    symbols = {
        position["symbol"]
        for position in state["positions"]
    }

    symbols.update(
        signal["symbol"]
        for signal in parsed
        if (
            signal["strategy"] == "S1"
            and signal["symbol"] in config["symbols"]
        )
    )

    markets = {
        symbol: market(symbol, now)
        for symbol in symbols
    }

    bars = {}

    for position in state["positions"]:
        symbol = position["symbol"]

        start = int(
            position["next_m1_ts"]
        )

        bars[symbol] = m1(
            symbol,
            start,
            end,
            int(config["max_m1_gap_minutes"]),
        )

    events = update(
        state,
        signals,
        markets,
        bars,
        config,
        now,
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    save(args.state, state)

    report = {
        "version": "1.8-shadow",
        "mode": "PAPER_ONLY",
        "equity_usdt": state["equity"],
        "open_positions": len(
            state["positions"]
        ),
        "events": events,
        "funding_status": "NOT_MODELED",
    }

    (output / "report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
