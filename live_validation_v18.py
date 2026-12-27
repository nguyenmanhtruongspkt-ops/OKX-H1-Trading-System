"""
OKX H1 V1.8 Market Data Live Validation.

Read-only public market data validation.

No API keys.
No trading orders.
No portfolio modifications.
"""

import argparse
import json
import time

from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HOST = "https://www.okx.com"

MINUTE = 60000

SYMBOLS = (
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "BNB-USDT-SWAP",
    "OKB-USDT-SWAP",
)


def dec(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("INVALID_NUMBER") from exc

    if not result.is_finite():
        raise ValueError("NONFINITE_NUMBER")

    return result


def get(path, params):
    url = HOST + path + "?" + urlencode(params)

    request = Request(
        url,
        headers={
            "User-Agent": "OKX-H1-Data-Validation/1.8"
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


def validate_candles(raw, now_ms, count):
    if not 2 <= count <= 100:
        raise ValueError("INVALID_COUNT")

    latest = (
        now_ms // MINUTE - 1
    ) * MINUTE

    expected = list(
        range(
            latest - (count - 1) * MINUTE,
            latest + MINUTE,
            MINUTE,
        )
    )

    seen = {}
    unconfirmed = 0

    for row in raw:
        if len(row) < 9:
            raise ValueError("INVALID_CANDLE_SCHEMA")

        timestamp = int(row[0])

        if timestamp not in expected:
            continue

        confirmed = str(row[8]) == "1"

        if not confirmed:
            unconfirmed += 1
            continue

        opening, high, low, close = [
            dec(value)
            for value in row[1:5]
        ]

        if timestamp % MINUTE:
            raise ValueError("MISALIGNED_M1")

        if not (
            0 < low
            <= min(opening, close)
            <= max(opening, close)
            <= high
        ):
            raise ValueError("INVALID_OHLC")

        normalized = {
            "ts": timestamp,
            "open": str(opening),
            "high": str(high),
            "low": str(low),
            "close": str(close),
        }

        if (
            timestamp in seen
            and seen[timestamp] != normalized
        ):
            raise ValueError("CONFLICTING_DUPLICATE")

        seen[timestamp] = normalized

    missing = sorted(
        set(expected) - set(seen)
    )

    report = {
        "status": "PASS" if not missing else "FAIL",
        "expected": count,
        "confirmed": len(seen),
        "missing_ts": missing,
        "unconfirmed_in_window": unconfirmed,
        "first_ts": expected[0],
        "last_ts": expected[-1],
    }

    candles = [
        seen[timestamp]
        for timestamp in sorted(seen)
    ]

    return report, candles


def validate_funding(raw):
    seen = set()
    events = []

    for row in raw:
        timestamp = int(row["fundingTime"])

        rate_value = row.get("realizedRate")

        if rate_value in (None, ""):
            rate_value = row.get("fundingRate")

        if rate_value in (None, ""):
            raise ValueError("MISSING_FUNDING_RATE")

        rate = dec(rate_value)

        if timestamp in seen:
            raise ValueError("DUPLICATE_FUNDING_TIME")

        seen.add(timestamp)

        events.append({
            "ts": timestamp,
            "rate": str(rate),
        })

    report = {
        "status": "PASS" if events else "NO_DATA",
        "events": len(events),
        "latest_ts": max(seen) if seen else None,
    }

    return report, sorted(
        events,
        key=lambda event: event["ts"],
    )


def validate_instrument(raw, symbol):
    matches = [
        row
        for row in raw
        if row.get("instId") == symbol
    ]

    if len(matches) != 1:
        raise ValueError("INSTRUMENT_NOT_FOUND")

    instrument = matches[0]

    if instrument.get("ctType") != "linear":
        raise ValueError("NON_LINEAR_CONTRACT")

    if instrument.get("settleCcy") != "USDT":
        raise ValueError("INVALID_SETTLEMENT")

    if instrument.get("state") != "live":
        raise ValueError("INSTRUMENT_NOT_LIVE")

    for field in (
        "tickSz",
        "lotSz",
        "minSz",
        "ctVal",
    ):
        if dec(instrument[field]) <= 0:
            raise ValueError("INVALID_CONTRACT_SPEC")

    return {
        "status": "PASS",
        "ctVal": instrument["ctVal"],
        "tickSz": instrument["tickSz"],
        "lotSz": instrument["lotSz"],
        "minSz": instrument["minSz"],
    }


def run(now_ms, count):
    report = {
        "version": "1.8",
        "mode": "READ_ONLY",
        "asof_ms": now_ms,
        "symbols": {},
        "overall": "PASS",
    }

    market_data = {}

    for symbol in SYMBOLS:
        result = {}
        market_data[symbol] = {}

        try:
            # --------------------------------------
            # Instrument specifications
            # --------------------------------------

            instrument_data = get(
                "/api/v5/public/instruments",
                {
                    "instType": "SWAP",
                    "instId": symbol,
                },
            )

            result["instrument"] = validate_instrument(
                instrument_data,
                symbol,
            )

            # --------------------------------------
            # Confirmed M1 candles
            # --------------------------------------

            raw_candles = get(
                "/api/v5/market/candles",
                {
                    "instId": symbol,
                    "bar": "1m",
                    "limit": str(count + 5),
                },
            )

            candle_report, candles = validate_candles(
                raw_candles,
                now_ms,
                count,
            )

            result["m1"] = candle_report

            market_data[symbol]["candles"] = candles

            # --------------------------------------
            # Funding history
            # --------------------------------------

            raw_funding = get(
                "/api/v5/public/funding-rate-history",
                {
                    "instId": symbol,
                    "limit": "20",
                },
            )

            funding_report, funding = validate_funding(
                raw_funding
            )

            result["funding"] = funding_report

            market_data[symbol]["funding"] = funding

            # --------------------------------------
            # Quality gate
            # --------------------------------------

            if (
                candle_report["status"] != "PASS"
                or funding_report["status"] != "PASS"
            ):
                report["overall"] = "FAIL"

        except Exception as exc:
            result["error"] = (
                f"{type(exc).__name__}: {exc}"
            )

            report["overall"] = "FAIL"

        report["symbols"][symbol] = result

    return report, market_data


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--count",
        type=int,
        default=30,
    )

    parser.add_argument(
        "--output",
        default="output/v18_live",
    )

    args = parser.parse_args()

    if not 2 <= args.count <= 100:
        parser.error(
            "count must be between 2 and 100"
        )

    now_ms = int(time.time() * 1000)

    report, market_data = run(
        now_ms,
        args.count,
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    (output / "quality_report.json").write_text(
        json.dumps(
            report,
            indent=2,
        ),
        encoding="utf-8",
    )

    (output / "market_snapshot.json").write_text(
        json.dumps(
            market_data,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "overall": report["overall"],
                "symbols": list(
                    report["symbols"]
                ),
            },
            indent=2,
        )
    )

    if report["overall"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
