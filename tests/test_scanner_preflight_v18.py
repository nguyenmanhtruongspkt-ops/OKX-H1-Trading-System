"""
V1.8 Scanner Integration Tests.
"""

from scanner_preflight_v18 import evaluate


NOW = 1700003700000


def policy():
    return {
        "symbols": ["BTC-USDT-SWAP"],
        "max_signal_age_minutes": 90,
        "min_rr": "1.5",
        "reference_equity_usdt": "350",
        "risk_per_trade": "0.005",
        "max_margin_fraction": "0.8",
        "leverage": "3",
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
    }


def instrument():
    return {
        "instId": "BTC-USDT-SWAP",
        "ctType": "linear",
        "settleCcy": "USDT",
        "state": "live",
        "tickSz": "0.01",
        "lotSz": "1",
        "minSz": "1",
        "ctVal": "0.01",
    }


def signal(strategy="S1"):
    return {
        "id": "TEST-001",
        "symbol": "BTC-USDT-SWAP",
        "strategy": strategy,
        "direction": "LONG",
        "entry": "100",
        "stop_loss": "95",
        "take_profit": "110",
        "rr": "2",
        "candle_ts": 1700000000000,
        "timeframe": "1H",
    }


def test_s1_eligible():
    result = evaluate(
        signal(),
        instrument(),
        policy(),
        NOW,
    )

    assert result["preflight_status"] == "PAPER_ELIGIBLE"
    assert result["portfolio_confirmed"] is False


def test_s2_research_only():
    result = evaluate(
        signal("S2"),
        instrument(),
        policy(),
        NOW,
    )

    assert result["preflight_status"] == "RESEARCH_ONLY"


def test_s3_research_only():
    result = evaluate(
        signal("S3"),
        instrument(),
        policy(),
        NOW,
    )

    assert result["preflight_status"] == "RESEARCH_ONLY"


def test_invalid_bracket():
    s = signal()
    s["stop_loss"] = "105"

    result = evaluate(
        s,
        instrument(),
        policy(),
        NOW,
    )

    assert result["preflight_status"] == "REJECT"


def test_missing_contract():
    result = evaluate(
        signal(),
        None,
        policy(),
        NOW,
    )

    assert result["preflight_status"] == "RESEARCH_ONLY"


def test_invalid_tick():
    s = signal()
    s["entry"] = "100.005"

    result = evaluate(
        s,
        instrument(),
        policy(),
        NOW,
    )

    assert result["preflight_status"] == "REJECT"


def test_unclosed_candle():
    result = evaluate(
        signal(),
        instrument(),
        policy(),
        1700000000000,
    )

    assert result["preflight_status"] == "REJECT"


def test_no_portfolio_approval():
    result = evaluate(
        signal(),
        instrument(),
        policy(),
        NOW,
    )

    assert result["portfolio_confirmed"] is False
