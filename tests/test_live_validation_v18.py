"""
OKX V1.8 Market Data Live Validation Tests.

Synthetic test data only.
No network calls.
"""

import pytest

from live_validation_v18 import (
    validate_candles,
    validate_funding,
    validate_instrument,
)


NOW = 1800000180000


def row(timestamp, confirm="1"):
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


def test_candles_pass():
    latest = (
        NOW // 60000 - 1
    ) * 60000

    report, candles = validate_candles(
        [
            row(latest),
            row(latest - 60000),
        ],
        NOW,
        2,
    )

    assert report["status"] == "PASS"
    assert len(candles) == 2


def test_missing_candle_detected():
    latest = (
        NOW // 60000 - 1
    ) * 60000

    report, _ = validate_candles(
        [row(latest)],
        NOW,
        2,
    )

    assert report["status"] == "FAIL"
    assert len(report["missing_ts"]) == 1


def test_unconfirmed_candle_detected():
    latest = (
        NOW // 60000 - 1
    ) * 60000

    report, _ = validate_candles(
        [
            row(latest, "0"),
            row(latest - 60000),
        ],
        NOW,
        2,
    )

    assert report["status"] == "FAIL"


def test_invalid_ohlc():
    latest = (
        NOW // 60000 - 1
    ) * 60000

    invalid = row(latest)
    invalid[2] = "90"

    with pytest.raises(ValueError):
        validate_candles(
            [
                invalid,
                row(latest - 60000),
            ],
            NOW,
            2,
        )


def test_funding_validation():
    report, events = validate_funding(
        [
            {
                "fundingTime": "1000",
                "realizedRate": "-0.0001",
            }
        ]
    )

    assert report["status"] == "PASS"
    assert len(events) == 1


def test_duplicate_funding_rejected():
    records = [
        {
            "fundingTime": "1000",
            "realizedRate": "0.01",
        },
        {
            "fundingTime": "1000",
            "realizedRate": "0.01",
        },
    ]

    with pytest.raises(ValueError):
        validate_funding(records)


def test_instrument_validation():
    instrument = {
        "instId": "BTC-USDT-SWAP",
        "ctType": "linear",
        "settleCcy": "USDT",
        "state": "live",
        "tickSz": "0.1",
        "lotSz": "1",
        "minSz": "1",
        "ctVal": "0.01",
    }

    report = validate_instrument(
        [instrument],
        "BTC-USDT-SWAP",
    )

    assert report["status"] == "PASS"
