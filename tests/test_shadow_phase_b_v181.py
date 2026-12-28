"""
V1.8.1 Phase B Tests.
"""

from shadow_execution_v181 import simulate


def policy():
    return {
        "risk_per_trade": "0.005",
        "max_portfolio_risk": "0.02",
        "max_margin_fraction": "0.8",
        "max_positions": 3,
        "leverage": "3",
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
    }


def portfolio():
    return {
        "equity_usdt": "350",
        "cash_usdt": "350",
        "used_margin_usdt": "0",
        "open_risk_usdt": "0",
        "positions": [],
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
        "id": "BTC:S1:001",
        "symbol": "BTC-USDT-SWAP",
        "strategy": strategy,
        "direction": "LONG",
        "entry": "100",
        "stop_loss": "95",
        "take_profit": "110",
        "preflight_status": (
            "PAPER_ELIGIBLE"
            if strategy == "S1"
            else "RESEARCH_ONLY"
        ),
        "portfolio_confirmed": False,
    }


def test_s1_simulation_eligible():
    result = simulate(
        signal(),
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "SIMULATION_ELIGIBLE"
    assert result["paper_order_placed"] is False
    assert result["live_order_placed"] is False


def test_s2_research_only():
    result = simulate(
        signal("S2"),
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "RESEARCH_ONLY"


def test_s3_research_only():
    result = simulate(
        signal("S3"),
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "RESEARCH_ONLY"


def test_reject_without_preflight():
    item = signal()
    item["preflight_status"] = "REJECT"

    result = simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"


def test_reject_invalid_tick():
    item = signal()
    item["entry"] = "100.005"

    result = simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"


def test_reject_max_positions():
    account = portfolio()
    account["positions"] = [{}, {}, {}]

    result = simulate(
        signal(),
        instrument(),
        account,
        policy(),
    )

    assert result["reason"] == "MAX_POSITIONS_REACHED"


def test_reject_portfolio_risk():
    account = portfolio()
    account["open_risk_usdt"] = "7"

    result = simulate(
        signal(),
        instrument(),
        account,
        policy(),
    )

    assert result["reason"] == "PORTFOLIO_RISK_LIMIT"


def test_reject_margin_limit():
    account = portfolio()
    account["used_margin_usdt"] = "280"

    result = simulate(
        signal(),
        instrument(),
        account,
        policy(),
    )

    assert result["reason"] == "PORTFOLIO_MARGIN_LIMIT"


def test_no_portfolio_mutation():
    account = portfolio()
    before = account.copy()

    simulate(
        signal(),
        instrument(),
        account,
        policy(),
    )

    assert account == before


def test_missing_contract():
    result = simulate(
        signal(),
        None,
        portfolio(),
        policy(),
    )

    assert result["reason"] == "CONTRACT_DATA_MISSING"
