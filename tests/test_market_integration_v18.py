"""
V1.8 Market Integration Tests.

All test market data is synthetic.
No OKX network calls.
"""

import pytest

from market_integration_v18 import (
    parse_candles,
    parse_funding,
    collect,
)


def bar(timestamp, confirm="1"):
    return [
        str(timestamp),
        "100",
        "105",
        "95",
        "101",
        "1",
        "1",
        "1",
        confirm,
    ]


def test_complete_candles():
    result = parse_candles(
        [
            bar(60000),
            bar(0),
        ],
        0,
        120000,
    )

    assert len(result) == 2


def test_missing_candle_rejected():
    with pytest.raises(
        ValueError,
        match="MISSING_M1",
    ):
        parse_candles(
            [bar(0)],
            0,
            120000,
        )


def test_unconfirmed_rejected():
    with pytest.raises(ValueError):
        parse_candles(
            [bar(0, "0")],
            0,
            60000,
        )


def test_bad_ohlc():
    row = bar(0)
    row[2] = "90"

    with pytest.raises(ValueError):
        parse_candles(
            [row],
            0,
            60000,
        )


def test_funding_unpriced():
    result = parse_funding(
        [
            {
                "fundingTime": "120000",
                "realizedRate": "0.001",
            }
        ],
        "BTC-USDT-SWAP",
        0,
        180000,
        [
            {
                "id": "TEST-001",
                "symbol": "BTC-USDT-SWAP",
                "opened_ms": 0,
            }
        ],
    )

    assert result[0]["rate"] == "0.001"
    assert "mark_price" not in result[0]


def test_empty_portfolio_no_api():
    candles, funding, metadata = collect(
        {
            "mode": "PAPER_ONLY",
            "positions": [],
        },
        180000,
    )

    assert candles == {}
    assert funding == []

    assert (
        metadata["status"]
        == "NO_OPEN_POSITIONS"
    )
