"""
OKX V1.8 Forward Market Integration.

Public market data only.
No API keys.
No real orders.

Fail-closed data validation.
"""

import argparse
import json
import time

from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HOST = "https://www.okx.com"
MINUTE = 60000

SYMBOLS = {
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "BNB-USDT-SWAP",
    "OKB-USDT-SWAP",
}


def num(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("NON_FINITE_VALUE")

    return result


def api(path, params):
    url = HOST + path + "?" + urlencode(params)

    request = Request(
        url,
        headers={
            "User-Agent": "OKX-V18-Paper/1.0"
        },
    )

    with urlopen(request, timeout=20) as response:
        payload = json.load(response)

    if (
        str(payload.get("code")) != "0"
        or not isinstance(payload.get("data"), list)
    ):
        raise RuntimeError("OKX_API_ERROR")

    return payload["data"]


def parse_candles(raw, start, end):
    rows = {}

    for row in raw:
        if len(row) < 9:
            continue

        if str(row[8]) != "1":
            continue

        timestamp = int(row[0])

        if timestamp < start or timestamp >= end:
            continue

        if timestamp % MINUTE:
            raise ValueError("MISALIGNED_M1")

        opening, high, low, close = (
            num(value)
            for value in row[1:5]
        )

        if not (
            0 < low
            <= min(opening, close)
            <= max(opening, close)
            <= high
        ):
            raise ValueError("BAD_OHLC")

        candle = {
            "ts": timestamp,
            "open": str(opening),
            "high": str(high),
            "low": str(low),
            "close": str(close),
        }

        if (
            timestamp in rows
            and rows[timestamp] != candle
        ):
            raise ValueError("CONFLICTING_CANDLE")

        rows[timestamp] = candle

    expected = list(
        range(start, end, MINUTE)
    )

    if sorted(rows) != expected:
        raise ValueError("MISSING_M1_CANDLES")

    return [
        rows[timestamp]
        for timestamp in expected
    ]


def parse_funding(
    raw,
    symbol,
    start,
    end,
    positions,
):
    records = []

    for row in raw:
        timestamp = int(
            row["fundingTime"]
        )

        if not start < timestamp < end:
            continue

        rate_raw = (
            row.get("realizedRate")
            or row.get("fundingRate")
        )

        if rate_raw in (None, ""):
            raise ValueError("MISSING_FUNDING_RATE")

        rate = num(rate_raw)

        for position in positions:
            if (
                position["symbol"] == symbol
                and int(position["opened_ms"])
                < timestamp
            ):
                records.append({
                    "id": position["id"],
                    "ts": timestamp,
                    "rate": str(rate),
                    "symbol": symbol,
                })

    return records


def collect(state, asof_ms, max_minutes=180):
    if state.get("mode") != "PAPER_ONLY":
        raise ValueError("PAPER_ONLY_REQUIRED")

    positions = state.get("positions", [])

    if not positions:
        return {}, [], {
            "status": "NO_OPEN_POSITIONS",
            "asof_ms": asof_ms,
        }

    end = (
        asof_ms // MINUTE
    ) * MINUTE

    symbols = sorted({
        position["symbol"]
        for position in positions
    })

    if any(
        symbol not in SYMBOLS
        for symbol in symbols
    ):
        raise ValueError("UNSUPPORTED_SYMBOL")

    candles = {}
    funding = []

    for symbol in symbols:
        watermark = state.get(
            "last_candle_ts", {}
        ).get(symbol)

        if watermark is not None:
            start = int(watermark) + MINUTE

        else:
            start = min(
                int(position["opened_ms"])
                for position in positions
                if position["symbol"] == symbol
            )

            start = (
                start // MINUTE
            ) * MINUTE

        if start >= end:
            candles[symbol] = []
            continue

        count = (
            end - start
        ) // MINUTE

        if count <= 0 or count > max_minutes:
            raise ValueError(
                "DATA_WINDOW_TOO_LARGE_OR_INVALID"
            )

        raw_candles = api(
            "/api/v5/market/candles",
            {
                "instId": symbol,
                "bar": "1m",
                "limit": "300",
            },
        )

        candles[symbol] = parse_candles(
            raw_candles,
            start,
            end,
        )

        raw_funding = api(
            "/api/v5/public/funding-rate-history",
            {
                "instId": symbol,
                "limit": "100",
            },
        )

        funding.extend(
            parse_funding(
                raw_funding,
                symbol,
                start,
                end,
                positions,
            )
        )

    metadata = {
        "status": "DATA_READY",
        "asof_ms": end,
        "symbols": symbols,
        "funding_requires_mark_price": bool(funding),
    }

    return candles, funding, metadata


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--state",
        required=True,
    )

    parser.add_argument(
        "--output",
        default="output/v18_market",
    )

    parser.add_argument(
        "--asof-ms",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    state = json.loads(
        Path(args.state).read_text(
            encoding="utf-8"
        )
    )

    now = int(time.time() * 1000)
    asof = args.asof_ms or now

    if asof > now + MINUTE:
        raise ValueError("FUTURE_ASOF")

    candles, funding, metadata = collect(
        state,
        asof,
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    (output / "candles.json").write_text(
        json.dumps(candles, indent=2),
        encoding="utf-8",
    )

    (output / "funding_unpriced.json").write_text(
        json.dumps(funding, indent=2),
        encoding="utf-8",
    )

    (output / "quality.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )

    # Funding cannot be valued accurately without
    # a verified mark price at the funding timestamp.
    if funding:
        raise RuntimeError(
            "FUNDING_MARK_PRICE_REQUIRED: "
            "data saved for audit; replay blocked"
        )

    (output / "funding.json").write_text(
        "[]",
        encoding="utf-8",
    )

    runtime_config = {
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
        "asof_ms": metadata["asof_ms"],
    }

    (output / "config_runtime.json").write_text(
        json.dumps(runtime_config, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
