"""
V1.3.5C Funding Fix Regression Tests.
No external API calls.
"""

from decimal import Decimal

import pytest

import funding_v135c as funding


START = 1700000000000
MIDDLE = 1700005000000
END = 1700010000000


def make_event(timestamp, rate="0.001"):
    return {
        "fundingTime": str(timestamp),
        "realizedRate": rate,
    }


def test_decimal():
    assert funding.D("1.25") == Decimal("1.25")


def test_invalid_decimal():
    with pytest.raises(ValueError):
        funding.D("NaN")


def test_timestamp():
    assert funding.validate_timestamp(START) == START


def test_seconds_rejected():
    with pytest.raises(ValueError):
        funding.validate_timestamp(1700000000)


def test_normalize_event():
    result = funding.normalize_funding_event(
        make_event(MIDDLE)
    )

    assert result["rate"] == Decimal("0.001")


def test_missing_realized_rate():
    with pytest.raises(ValueError):
        funding.normalize_funding_event({
            "fundingTime": str(MIDDLE)
        })


def test_long_pays():
    result = funding.calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [{"ts": MIDDLE, "rate": "0.001"}]
    )

    assert result["funding_usdt"] == Decimal("-0.1")


def test_short_receives():
    result = funding.calculate_funding(
        "SHORT",
        START,
        END,
        "1",
        "100",
        [{"ts": MIDDLE, "rate": "0.001"}]
    )

    assert result["funding_usdt"] == Decimal("0.1")


def test_outside_position():
    result = funding.calculate_funding(
        "LONG",
        START,
        END,
        "1",
        "100",
        [{"ts": START - 1000, "rate": "0.001"}]
    )

    assert result["funding_events"] == 0


def test_duplicate_event():
    events = [
        {"ts": MIDDLE, "rate": "0.001"},
        {"ts": MIDDLE, "rate": "0.001"},
    ]

    with pytest.raises(ValueError):
        funding.calculate_funding(
            "LONG",
            START,
            END,
            "1",
            "100",
            events
        )


def test_pagination_multiple_pages(monkeypatch):
    calls = []

    def fake_page(symbol, after=None):
        calls.append(after)

        if after is None:
            return [
                make_event(1700030000000),
                make_event(1700020000000),
            ]

        if after == 1700020000000:
            return [
                make_event(1700010000000),
                make_event(1700000000000),
            ]

        return []

    monkeypatch.setattr(
        funding,
        "fetch_funding_page",
        fake_page
    )

    monkeypatch.setattr(
        funding.time,
        "sleep",
        lambda _: None
    )

    events = funding.fetch_funding_history(
        "BTC-USDT-SWAP",
        START,
        1700035000000
    )

    assert calls == [
        None,
        1700020000000,
    ]

    assert len(events) == 3


def test_pagination_stalled(monkeypatch):
    def fake_page(symbol, after=None):
        return [
            make_event(1700030000000),
            make_event(1700020000000),
        ]

    monkeypatch.setattr(
        funding,
        "fetch_funding_page",
        fake_page
    )

    monkeypatch.setattr(
        funding.time,
        "sleep",
        lambda _: None
    )

    with pytest.raises(
        RuntimeError,
        match="PAGINATION_STALLED"
    ):
        funding.fetch_funding_history(
            "BTC-USDT-SWAP",
            START,
            1700035000000
        )


def test_incomplete_history(monkeypatch):
    def fake_page(symbol, after=None):
        if after is None:
            return [
                make_event(1700030000000)
            ]

        return []

    monkeypatch.setattr(
        funding,
        "fetch_funding_page",
        fake_page
    )

    monkeypatch.setattr(
        funding.time,
        "sleep",
        lambda _: None
    )

    with pytest.raises(
        RuntimeError,
        match="DATA_INCOMPLETE"
    ):
        funding.fetch_funding_history(
            "BTC-USDT-SWAP",
            START,
            1700035000000
        )


def test_conflicting_rates(monkeypatch):
    def fake_page(symbol, after=None):
        if after is None:
            return [
                make_event(1700030000000, "0.001"),
                make_event(1700020000000, "0.001"),
            ]

        return [
            make_event(1700020000000, "0.002"),
            make_event(1700000000000, "0.001"),
        ]

    monkeypatch.setattr(
        funding,
        "fetch_funding_page",
        fake_page
    )

    monkeypatch.setattr(
        funding.time,
        "sleep",
        lambda _: None
    )

    with pytest.raises(
        ValueError,
        match="Conflicting"
    ):
        funding.fetch_funding_history(
            "BTC-USDT-SWAP",
            START,
            1700035000000
        )


def test_invalid_direction():
    with pytest.raises(ValueError):
        funding.calculate_funding(
            "INVALID",
            START,
            END,
            "1",
            "100",
            []
        )


def test_trade_count_mismatch():
    with pytest.raises(
        ValueError,
        match="INCOMPLETE"
    ):
        funding.match_trades(
            [{}],
            [],
            "0.01"
        )
