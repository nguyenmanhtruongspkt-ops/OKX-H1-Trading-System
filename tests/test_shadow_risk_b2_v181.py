"""
OKX Shadow V1.8.1
Phase B.2 - S1 Execution and Risk Validation

Synthetic deterministic tests.

No exchange connection.
No real orders.
No portfolio state mutation.
"""

import copy

from decimal import Decimal

import pytest

from shadow_execution_v181 import simulate


SYMBOLS = {
    "BTC-USDT-SWAP": {
        "tickSz": "0.1",
        "lotSz": "0.01",
        "minSz": "0.01",
        "ctVal": "0.01",
    },
    "ETH-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "0.01",
        "minSz": "0.01",
        "ctVal": "0.1",
    },
    "SOL-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "0.01",
        "minSz": "0.01",
        "ctVal": "1",
    },
    "BNB-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "1",
        "minSz": "1",
        "ctVal": "0.01",
    },
    "OKB-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "1",
        "minSz": "1",
        "ctVal": "0.01",
    },
}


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


def instrument(symbol="BTC-USDT-SWAP"):
    return {
        "instId": symbol,
        "ctType": "linear",
        "settleCcy": "USDT",
        "state": "live",
        **SYMBOLS[symbol],
    }


def signal(
    symbol="BTC-USDT-SWAP",
    direction="LONG",
    strategy="S1",
):
    if direction == "LONG":
        stop = "95"
        target = "110"
    else:
        stop = "105"
        target = "90"

    return {
        "id": f"TEST:{symbol}:{strategy}:{direction}",
        "symbol": symbol,
        "strategy": strategy,
        "direction": direction,
        "entry": "100",
        "stop_loss": stop,
        "take_profit": target,
        "rr": "2",
        "timeframe": "1H",
        "preflight_status": (
            "PAPER_ELIGIBLE"
            if strategy == "S1"
            else "RESEARCH_ONLY"
        ),
        "portfolio_confirmed": False,
    }


def evaluate(
    symbol="BTC-USDT-SWAP",
    direction="LONG",
    strategy="S1",
    account=None,
    rules=None,
):
    return simulate(
        signal(symbol, direction, strategy),
        instrument(symbol),
        account if account is not None else portfolio(),
        rules if rules is not None else policy(),
    )


# =========================================================
# B2-01: LONG AND SHORT
# =========================================================

@pytest.mark.parametrize(
    "direction",
    ["LONG", "SHORT"],
)
def test_s1_direction(direction):
    result = evaluate(direction=direction)

    assert result["status"] == "SIMULATION_ELIGIBLE"
    assert result["direction"] == direction
    assert result["paper_order_placed"] is False
    assert result["live_order_placed"] is False


# =========================================================
# B2-02: FIVE CONTRACT SPECIFICATIONS
# =========================================================

@pytest.mark.parametrize(
    "symbol",
    list(SYMBOLS),
)
def test_five_contracts(symbol):
    result = evaluate(symbol=symbol)

    assert result["status"] == "SIMULATION_ELIGIBLE"

    contracts = Decimal(result["contracts"])
    quantity = Decimal(result["quantity_base"])

    specification = SYMBOLS[symbol]

    lot = Decimal(specification["lotSz"])
    minimum = Decimal(specification["minSz"])
    contract_value = Decimal(specification["ctVal"])

    assert contracts >= minimum
    assert contracts % lot == 0
    assert quantity == contracts * contract_value


# =========================================================
# B2-03: TRADE RISK
# =========================================================

def test_trade_risk_limit():
    result = evaluate()

    assert result["status"] == "SIMULATION_ELIGIBLE"

    estimated_risk = Decimal(
        result["estimated_risk_usdt"]
    )

    maximum = Decimal("350") * Decimal("0.005")

    assert estimated_risk > 0
    assert estimated_risk <= maximum


# =========================================================
# B2-04: PORTFOLIO RISK
# =========================================================

def test_portfolio_risk_limit():
    account = portfolio()
    account["open_risk_usdt"] = "7"

    result = evaluate(account=account)

    assert result["status"] == "REJECT"
    assert result["reason"] == "PORTFOLIO_RISK_LIMIT"


def test_portfolio_risk_within_limit():
    account = portfolio()
    account["open_risk_usdt"] = "1"

    result = evaluate(account=account)

    assert result["status"] == "SIMULATION_ELIGIBLE"

    risk_after = Decimal(
        result["portfolio_risk_after_usdt"]
    )

    assert risk_after <= Decimal("7")


# =========================================================
# B2-05: MARGIN
# =========================================================

def test_margin_limit():
    account = portfolio()
    account["used_margin_usdt"] = "280"

    result = evaluate(account=account)

    assert result["status"] == "REJECT"
    assert result["reason"] == "PORTFOLIO_MARGIN_LIMIT"


def test_margin_within_limit():
    result = evaluate()

    assert result["status"] == "SIMULATION_ELIGIBLE"

    margin = Decimal(
        result["estimated_margin_usdt"]
    )

    assert margin > 0
    assert margin <= Decimal("280")


# =========================================================
# B2-06: MAXIMUM POSITIONS
# =========================================================

def test_max_positions():
    account = portfolio()
    account["positions"] = [{}, {}, {}]

    result = evaluate(account=account)

    assert result["status"] == "REJECT"
    assert result["reason"] == "MAX_POSITIONS_REACHED"


# =========================================================
# B2-07: SLIPPAGE
# =========================================================

@pytest.mark.parametrize(
    "direction",
    ["LONG", "SHORT"],
)
def test_adverse_slippage(direction):
    result = evaluate(direction=direction)

    assert result["status"] == "SIMULATION_ELIGIBLE"

    reference = Decimal(result["reference_entry"])
    stressed = Decimal(result["stressed_entry"])

    if direction == "LONG":
        assert stressed > reference
    else:
        assert stressed < reference


# =========================================================
# B2-08: FEES
# =========================================================

def test_entry_fee_positive():
    result = evaluate()

    assert result["status"] == "SIMULATION_ELIGIBLE"

    fee = Decimal(
        result["estimated_entry_fee_usdt"]
    )

    assert fee > 0


def test_higher_fees_reduce_position_size():
    normal = evaluate()

    expensive = policy()
    expensive["fee_bps_per_side"] = "20"

    stressed = evaluate(rules=expensive)

    assert normal["status"] == "SIMULATION_ELIGIBLE"
    assert stressed["status"] == "SIMULATION_ELIGIBLE"

    assert Decimal(
        stressed["contracts"]
    ) <= Decimal(
        normal["contracts"]
    )


# =========================================================
# B2-09: INVALID CONTRACT DATA
# =========================================================

def test_missing_contract():
    result = simulate(
        signal(),
        None,
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"
    assert result["reason"] == "CONTRACT_DATA_MISSING"


def test_invalid_tick():
    item = signal()
    item["entry"] = "100.005"

    result = simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"
    assert result["reason"] == "PRICE_NOT_TICK_ALIGNED"


def test_invalid_contract_value():
    item = instrument()
    item["ctVal"] = "0"

    result = simulate(
        signal(),
        item,
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"


# =========================================================
# B2-10: INVALID SIGNALS
# =========================================================

def test_invalid_bracket():
    item = signal()
    item["stop_loss"] = "105"

    result = simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"
    assert result["reason"] == "INVALID_BRACKET"


def test_invalid_direction():
    item = signal()
    item["direction"] = "SIDEWAYS"

    result = simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"


def test_non_finite_price():
    item = signal()
    item["entry"] = "NaN"

    result = simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"


# =========================================================
# B2-11: STRATEGY RESTRICTIONS
# =========================================================

@pytest.mark.parametrize(
    "strategy",
    ["S2", "S3"],
)
def test_research_only_strategies(strategy):
    result = evaluate(strategy=strategy)

    assert result["status"] == "RESEARCH_ONLY"
    assert result["paper_order_placed"] is False
    assert result["live_order_placed"] is False


def test_s1_requires_preflight():
    item = signal()
    item["preflight_status"] = "REJECT"

    result = simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert result["status"] == "REJECT"


# =========================================================
# B2-12: STATE IMMUTABILITY
# =========================================================

def test_portfolio_unchanged():
    account = portfolio()
    original = copy.deepcopy(account)

    result = evaluate(account=account)

    assert result["status"] == "SIMULATION_ELIGIBLE"
    assert account == original


def test_signal_unchanged():
    item = signal()
    original = copy.deepcopy(item)

    simulate(
        item,
        instrument(),
        portfolio(),
        policy(),
    )

    assert item == original


# =========================================================
# B2-13: NO ORDER EXECUTION
# =========================================================

def test_no_orders():
    result = evaluate()

    assert result["paper_order_placed"] is False
    assert result["live_order_placed"] is False


# =========================================================
# B2-14: MULTIPLE SIGNALS
# =========================================================

def test_multiple_signals_do_not_mutate_portfolio():
    account = portfolio()
    original = copy.deepcopy(account)

    results = [
        evaluate(
            symbol=symbol,
            account=account,
        )
        for symbol in SYMBOLS
    ]

    assert len(results) == 5
    assert account == original

    for result in results:
        assert result["paper_order_placed"] is False
        assert result["live_order_placed"] is False


# =========================================================
# B2-15: RISK PARAMETER VALIDATION
# =========================================================

def test_zero_leverage_rejected():
    rules = policy()
    rules["leverage"] = "0"

    result = evaluate(rules=rules)

    assert result["status"] == "REJECT"


def test_negative_equity_rejected():
    account = portfolio()
    account["equity_usdt"] = "-100"

    result = evaluate(account=account)

    assert result["status"] == "REJECT"
