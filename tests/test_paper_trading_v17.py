"""
V1.7 Forward Paper Trading Tests.
"""

import pytest

from paper_trading_v17 import (
    create_portfolio,
    validate_signal,
    evaluate_signal,
    process_signal,
)


def make_signal(
    signal_id="TEST-001",
    strategy="S1",
    direction="LONG"
):
    return {
        "signal_id": signal_id,
        "symbol": "BTC-USDT-SWAP",
        "strategy": strategy,
        "direction": direction,
        "entry": "100",
        "sl": "95" if direction == "LONG" else "105",
        "tp": "110" if direction == "LONG" else "90",
        "timestamp": "1700000000000",
    }


def test_valid_long():
    assert validate_signal(
        make_signal()
    ) is True


def test_valid_short():
    assert validate_signal(
        make_signal(direction="SHORT")
    ) is True


def test_invalid_bracket():
    signal = make_signal()
    signal["sl"] = "105"

    with pytest.raises(ValueError):
        validate_signal(signal)


def test_s1_accepted():
    result = evaluate_signal(
        make_signal(),
        create_portfolio()
    )

    assert result["status"] == "ACCEPT"


def test_s2_research_only():
    result = evaluate_signal(
        make_signal(strategy="S2"),
        create_portfolio()
    )

    assert result["reason"] == "RESEARCH_ONLY_STRATEGY"


def test_duplicate_signal():
    portfolio = create_portfolio()

    signal = make_signal()

    process_signal(signal, portfolio)

    result = evaluate_signal(
        signal,
        portfolio
    )

    assert result["reason"] == "DUPLICATE_SIGNAL"


def test_duplicate_symbol():
    portfolio = create_portfolio()

    process_signal(
        make_signal(),
        portfolio
    )

    result = evaluate_signal(
        make_signal(signal_id="TEST-002"),
        portfolio
    )

    assert result["reason"] == "DUPLICATE_SYMBOL"


def test_paper_only():
    portfolio = create_portfolio()

    assert portfolio["mode"] == "PAPER_ONLY"
