"""
V1.3.5C Historical Funding Tests.
"""

from decimal import Decimal

import pytest

from funding_v135c import (
    D,
    calculate_funding,
    merge_trades,
    normalize_funding_event,
    validate_timestamp,
)


def test_decimal():
    assert D("0.001") == Decimal("0.001")


def test_invalid_decimal():
    with pytest.raises(ValueError):
        D("NaN")


def test_timestamp_seconds_rejected():
    with pytest.raises(ValueError):
        validate_timestamp(1700000000)


def test_normalize_funding():
    event = normalize_funding_event({
        "fundingTime": "1700000000000",
        "realizedRate": "0.0001",
    })

    assert event["rate"] == Decimal("0.0001")


def test_missing_realized_rate():
    with pytest.raises(ValueError):
        normalize_funding_event({
            "fundingTime": "1700000000000",
            "fundingRate": "0.0001",
        })


def test_long_pays_positive_funding():
    result = calculate_funding(
        direction="LONG",
        entry_ts=1700000000000,
        exit_ts=1700010000000,
        quantity_base="1",
        reference_price="100",
        events=[
            {
                "ts": 1700005000000,
                "rate": "0.001",
            }
        ],
    )

    assert result["funding_usdt"] == Decimal("-0.1")


def test_short_receives_positive_funding():
    result = calculate_funding(
        direction="SHORT",
        entry_ts=1700000000000,
        exit_ts=1700010000000,
        quantity_base="1",
        reference_price="100",
        events=[
            {
                "ts": 1700005000000,
                "rate": "0.001",
            }
        ],
    )

    assert result["funding_usdt"] == Decimal("0.1")


def test_negative_funding_long_receives():
    result = calculate_funding(
        direction="LONG",
        entry_ts=1700000000000,
        exit_ts=1700010000000,
        quantity_base="1",
        reference_price="100",
        events=[
            {
                "ts": 1700005000000,
                "rate": "-0.001",
            }
        ],
    )

    assert result["funding_usdt"] == Decimal("0.1")


def test_funding_outside_position():
    result = calculate_funding(
        direction="LONG",
        entry_ts=1700000000000,
        exit_ts=1700010000000,
        quantity_base="1",
        reference_price="100",
        events=[
            {
                "ts": 1699990000000,
                "rate": "0.001",
            }
        ],
    )

    assert result["funding_usdt"] == Decimal("0")
    assert result["funding_events"] == 0


def test_funding_at_entry_excluded():
    result = calculate_funding(
        "LONG",
        1700000000000,
        1700010000000,
        "1",
        "100",
        [{
            "ts": 1700000000000,
            "rate": "0.001",
        }],
    )

    assert result["funding_events"] == 0


def test_funding_at_exit_included():
    result = calculate_funding(
        "LONG",
        1700000000000,
        1700010000000,
        "1",
        "100",
        [{
            "ts": 1700010000000,
            "rate": "0.001",
        }],
    )

    assert result["funding_events"] == 1


def test_duplicate_funding_rejected():
    with pytest.raises(ValueError):
        calculate_funding(
            "LONG",
            1700000000000,
            1700010000000,
            "1",
            "100",
            [
                {
                    "ts": 1700005000000,
                    "rate": "0.001",
                },
                {
                    "ts": 1700005000000,
                    "rate": "0.001",
                },
            ],
        )


def test_invalid_direction():
    with pytest.raises(ValueError):
        calculate_funding(
            "INVALID",
            1700000000000,
            1700010000000,
            "1",
            "100",
            [],
        )


def test_trade_count_mismatch():
    with pytest.raises(ValueError):
        merge_trades(
            simulated_trades=[{
                "strategy": "S1",
                "setup": "PULLBACK",
                "direction": "LONG",
            }],
            original_trades=[],
            events=[],
        )


def test_trade_identity_mismatch():
    simulated = [{
        "strategy": "S1",
        "setup": "PULLBACK",
        "direction": "LONG",
    }]

    original = [{
        "strategy": "S2",
        "setup": "PULLBACK",
        "direction": "LONG",
    }]

    with pytest.raises(ValueError):
        merge_trades(
            simulated,
            original,
            [],
        )
