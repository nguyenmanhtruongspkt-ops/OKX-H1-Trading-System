"""
OKX H1 V1.3.5C
Historical Funding Regression Tests
"""

from decimal import Decimal

import pytest

from funding_v135c import (
    D,
    validate_timestamp,
    normalize_funding_event,
    calculate_funding,
    match_trades,
    merge_trades,
)


START = 1700000000000
MIDDLE = 1700005000000
END = 1700010000000


def make_event(rate="0.001", timestamp=MIDDLE):
    return {
        "ts": timestamp,
        "rate": rate,
    }


def make_simulated():
    return {
        "strategy": "S1",
        "setup": "PULLBACK",
        "direction": "LONG",
        "entry": "100.01",
        "sl": "95.01",
        "tp": "110.01",
        "exit": "105",
        "quantity_base": "1",
        "net_usdt_ex_funding": "4.90",
    }


def make_original():
    return {
        "strategy": "S1",
        "setup": "PULLBACK",
        "direction": "LONG",
        "entry": "100.008",
        "sl": "95.008",
        "tp": "110.008",
        "exit": "105",
        "entry_ts": str(START),
        "exit_ts": str(END),
    }


def test_decimal_conversion():
    assert D("1.25") == Decimal("1.25")


def test_nonfinite_decimal():
    with pytest.raises(ValueError):
        D("NaN")


def test_timestamp_seconds_rejected():
    with pytest.raises(ValueError):
        validate_timestamp(1700000000)


def test_funding_event_normalization():
    event = normalize_funding_event({
        "fundingTime": str(MIDDLE),
        "realizedRate": "0.001",
    })

    assert event["ts"] == MIDDLE
    assert event["rate"] == Decimal("0.001")


def test_missing_realized_rate():
    with pytest.raises(ValueError):
        normalize_funding_event({
            "fundingTime": str(MIDDLE),
            "fundingRate": "0.001",
        })


def test_long_pays_positive_funding():
    result = calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [make_event()]
    )

    assert result["funding_usdt"] == Decimal("-0.1")


def test_short_receives_positive_funding():
    result = calculate_funding(
        "SHORT",
        START,
        END,
        "1",
        "100",
        [make_event()]
    )

    assert result["funding_usdt"] == Decimal("0.1")


def test_long_receives_negative_funding():
    result = calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [make_event("-0.001")]
    )

    assert result["funding_usdt"] == Decimal("0.1")


def test_short_pays_negative_funding():
    result = calculate_funding(
        "SHORT",
        START,
        END,
        "1",
        "100",
        [make_event("-0.001")]
    )

    assert result["funding_usdt"] == Decimal("-0.1")


def test_funding_before_entry():
    result = calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [make_event(timestamp=START - 1000)]
    )

    assert result["funding_usdt"] == 0
    assert result["funding_events"] == 0


def test_funding_after_exit():
    result = calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [make_event(timestamp=END + 1000)]
    )

    assert result["funding_usdt"] == 0


def test_funding_at_entry_excluded():
    result = calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [make_event(timestamp=START)]
    )

    assert result["funding_events"] == 0


def test_funding_at_exit_excluded():
    result = calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [make_event(timestamp=END)]
    )

    assert result["funding_events"] == 0


def test_duplicate_funding_rejected():
    with pytest.raises(
        ValueError,
        match="Duplicate"
    ):
        calculate_funding(
            "LONG",
            START,
            END,
            "1",
            "100",
            [
                make_event(),
                make_event(),
            ]
        )


def test_invalid_direction():
    with pytest.raises(ValueError):
        calculate_funding(
            "INVALID",
            START,
            END,
            "1",
            "100",
            []
        )


def test_invalid_quantity():
    with pytest.raises(ValueError):
        calculate_funding(
            "LONG",
            START,
            END,
            "0",
            "100",
            []
        )


def test_unique_trade_matching():
    simulated = make_simulated()
    original = make_original()

    matches = match_trades(
        [simulated],
        [original],
        "0.01"
    )

    assert len(matches) == 1
    assert matches[0][1] is original


def test_trade_count_mismatch():
    with pytest.raises(
        ValueError,
        match="INCOMPLETE"
    ):
        match_trades(
            [make_simulated()],
            [],
            "0.01"
        )


def test_trade_identity_mismatch():
    original = make_original()
    original["strategy"] = "S2"

    with pytest.raises(
        ValueError,
        match="AMBIGUOUS"
    ):
        match_trades(
            [make_simulated()],
            [original],
            "0.01"
        )


def test_ambiguous_matching():
    simulated = make_simulated()
    original = make_original()

    with pytest.raises(
        ValueError,
        match="AMBIGUOUS"
    ):
        match_trades(
            [simulated, dict(simulated)],
            [original, dict(original)],
            "0.01"
        )


def test_funding_merge():
    results = merge_trades(
        simulated_trades=[make_simulated()],
        original_trades=[make_original()],
        events=[make_event()],
        tick_size="0.01"
    )

    assert len(results) == 1

    result = results[0]

    assert result["funding_events"] == 1

    assert Decimal(
        result["funding_usdt"]
    ) == Decimal("-0.10001")

    assert Decimal(
        result["net_usdt_incl_funding"]
    ) == Decimal("4.79999")
