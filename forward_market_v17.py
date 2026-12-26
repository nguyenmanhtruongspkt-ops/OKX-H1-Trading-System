"""
V1.7 OKX Public Market Adapter.

Public endpoints only.
No API credentials.
No order execution.
"""

import json

from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HOST = "https://www.okx.com"


def query(path, params):
    url = HOST + path + "?" + urlencode(params)

    request = Request(
        url,
        headers={
            "User-Agent": "OKX-H1-Paper-Monitor/1.7"
        },
    )

    with urlopen(request, timeout=20) as response:
        payload = json.load(response)

    if str(payload.get("code")) != "0":
        raise RuntimeError("OKX_PUBLIC_API_FAILURE")

    data = payload.get("data")

    if not isinstance(data, list) or not data:
        raise RuntimeError("OKX_EMPTY_RESPONSE")

    return data[0]


def snapshot(symbol, now_ms):
    instrument = query(
        "/api/v5/public/instruments",
        {
            "instType": "SWAP",
            "instId": symbol,
        },
    )

    ticker = query(
        "/api/v5/market/ticker",
        {
            "instId": symbol,
        },
    )

    if instrument.get("instId") != symbol:
        raise ValueError("INSTRUMENT_MISMATCH")

    if ticker.get("instId") != symbol:
        raise ValueError("TICKER_MISMATCH")

    if instrument.get("ctType") != "linear":
        raise ValueError("NON_LINEAR_CONTRACT")

    if instrument.get("settleCcy") != "USDT":
        raise ValueError("INVALID_SETTLEMENT_CURRENCY")

    if instrument.get("state") != "live":
        raise ValueError("INSTRUMENT_NOT_LIVE")

    price = Decimal(str(ticker["last"]))
    timestamp = int(ticker["ts"])

    if not price.is_finite() or price <= 0:
        raise ValueError("INVALID_MARKET_PRICE")

    if timestamp > now_ms + 60000:
        raise ValueError("FUTURE_MARKET_TIMESTAMP")

    if now_ms - timestamp > 120000:
        raise ValueError("STALE_MARKET_PRICE")

    fields = {}

    for name in ("tickSz", "lotSz", "minSz", "ctVal"):
        value = Decimal(str(instrument[name]))

        if not value.is_finite() or value <= 0:
            raise ValueError("INVALID_CONTRACT_SPECIFICATION")

        fields[name] = value

    return {
        "price": price,
        "ts": timestamp,
        **fields,
    }
