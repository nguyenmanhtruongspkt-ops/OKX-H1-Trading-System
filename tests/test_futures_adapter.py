from decimal import Decimal

import pytest

from oda.futures_adapter import prepare_futures_trade


D = Decimal


METADATA = {
    "tickSz": "0.01",
    "ctVal": "0.01",
    "lotSz": "1",
    "minSz": "1"
}


def make_trade(direction="LONG"):
    if direction == "LONG":
        stop = "95.127"
        target = "110.128"
    else:
        stop = "105.127"
        target = "90.128"

    return {
        "strategy": "S3",
        "setup": "VALUE_REJECTION",
        "direction": direction,
        "entry": "100.123",
        "sl": stop,
        "tp": target
    }


def test_long_integration():

    result = prepare_futures_trade(
        make_trade("LONG"),
        METADATA
    )

    assert (
        result["stop"]
        < result["entry"]
        < result["target"]
    )

    assert result["risk_usdt"] <= D("1.75")
    assert result["initial_margin"] <= D("350")

    assert result["integration_module"] == (
        "tick_size_v135b"
    )


def test_short_integration():

    result = prepare_futures_trade(
        make_trade("SHORT"),
        METADATA
    )

    assert (
        result["target"]
        < result["entry"]
        < result["stop"]
    )

    assert result["risk_usdt"] <= D("1.75")


def test_tick_alignment():

    result = prepare_futures_trade(
        make_trade(),
        METADATA
    )

    tick = D("0.01")

    for field in ("entry", "stop", "target"):
        assert result[field] % tick == 0


def test_invalid_direction():

    with pytest.raises(ValueError):

        prepare_futures_trade(
            make_trade("INVALID"),
            METADATA
        )


def test_invalid_tick():

    metadata = dict(METADATA)
    metadata["tickSz"] = "0"

    with pytest.raises(ValueError):

        prepare_futures_trade(
            make_trade(),
            metadata
        )


def test_risk_budget():

    result = prepare_futures_trade(
        make_trade(),
        METADATA,
        capital="350",
        risk_fraction="0.005",
        leverage="3"
    )

    assert result["risk_usdt"] <= D("1.75")


def test_lot_size():

    result = prepare_futures_trade(
        make_trade(),
        METADATA
    )

    assert result["contracts"] % D("1") == 0
