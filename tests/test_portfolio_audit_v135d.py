"""
V1.3.5D Validation Fix Regression Tests.
"""

from decimal import Decimal

from portfolio_audit_v135d import (
    audit,
    compare_ledger,
    replay_portfolio,
)


def make_report():
    return {
        "initial_capital_usdt": "350",
        "final_equity_usdt": "350",
        "net_pnl_usdt": "0",
        "max_drawdown_fraction": "0",
        "accepted": 0,
        "rejected": 0,
        "max_positions": 3,
        "max_margin_fraction": "0.8",
        "max_risk_fraction": "0.02",
    }


def make_trade(
    symbol,
    start,
    end,
    decision="ACCEPT",
    reason="OK",
    margin="50",
    risk="1",
    pnl="0",
    source_row="0",
):
    return {
        "symbol": symbol,
        "source_row": source_row,
        "entry_ts": str(start),
        "exit_ts": str(end),
        "decision": decision,
        "reason": reason,
        "margin_usdt": margin,
        "risk_usdt": risk,
        "pnl_usdt": pnl,
    }


def test_empty_portfolio():
    result = audit(
        [],
        [],
        make_report()
    )

    assert result["status"] == "AUDIT_PASS"


def test_valid_single_trade():
    report = make_report()

    report["accepted"] = 1
    report["final_equity_usdt"] = "355"
    report["net_pnl_usdt"] = "5"

    decisions = [
        make_trade(
            "BTC-USDT-SWAP",
            100,
            200,
            pnl="5"
        )
    ]

    ledger = [{
        "ts": 200,
        "symbol": "BTC-USDT-SWAP",
        "pnl_usdt": "5",
        "equity_usdt": "355",
    }]

    result = audit(
        decisions,
        ledger,
        report
    )

    assert result["status"] == "AUDIT_PASS"


def test_margin_limit_detected():
    report = make_report()

    decisions = [
        make_trade(
            "BTC-USDT-SWAP",
            100,
            200,
            margin="200"
        ),
        make_trade(
            "ETH-USDT-SWAP",
            110,
            210,
            margin="100",
            source_row="1"
        ),
    ]

    replay = replay_portfolio(
        decisions,
        report
    )

    assert (
        "ACCEPTED_TRADE_LIMIT_BREACH"
        in replay["errors"]
    )


def test_margin_released_after_exit():
    report = make_report()

    decisions = [
        make_trade(
            "BTC-USDT-SWAP",
            100,
            200,
            margin="200"
        ),
        make_trade(
            "ETH-USDT-SWAP",
            200,
            300,
            margin="200",
            source_row="1"
        ),
    ]

    replay = replay_portfolio(
        decisions,
        report
    )

    assert (
        "ACCEPTED_TRADE_LIMIT_BREACH"
        not in replay["errors"]
    )


def test_duplicate_symbol_detected():
    report = make_report()

    decisions = [
        make_trade(
            "BTC-USDT-SWAP",
            100,
            300
        ),
        make_trade(
            "BTC-USDT-SWAP",
            200,
            400,
            source_row="1"
        ),
    ]

    replay = replay_portfolio(
        decisions,
        report
    )

    assert (
        "ACCEPTED_TRADE_LIMIT_BREACH"
        in replay["errors"]
    )


def test_zero_duration_preserved():
    report = make_report()

    decisions = [
        make_trade(
            "BTC-USDT-SWAP",
            100,
            100
        )
    ]

    replay = replay_portfolio(
        decisions,
        report
    )

    assert len(
        replay["zero_duration"]
    ) == 1

    assert (
        "ZERO_DURATION_TRADES_REQUIRE_REVIEW"
        in replay["warnings"]
    )


def test_ledger_order_matters():
    expected = [
        {
            "ts": 200,
            "symbol": "BTC-USDT-SWAP",
            "pnl_usdt": "5",
            "equity_usdt": "355",
        },
        {
            "ts": 200,
            "symbol": "ETH-USDT-SWAP",
            "pnl_usdt": "-2",
            "equity_usdt": "353",
        },
    ]

    assert compare_ledger(
        expected,
        list(expected)
    ) == []

    assert (
        "EQUITY_LEDGER_MISMATCH"
        in compare_ledger(
            expected,
            list(reversed(expected))
        )
    )


def test_pnl_mismatch():
    report = make_report()

    report["accepted"] = 1
    report["net_pnl_usdt"] = "10"
    report["final_equity_usdt"] = "360"

    decisions = [
        make_trade(
            "BTC-USDT-SWAP",
            100,
            200,
            pnl="5"
        )
    ]

    result = audit(
        decisions,
        [],
        report
    )

    assert "PNL_MISMATCH" in result["errors"]


def test_negative_duration():
    report = make_report()

    decisions = [
        make_trade(
            "BTC-USDT-SWAP",
            200,
            100
        )
    ]

    replay = replay_portfolio(
        decisions,
        report
    )

    assert (
        "NEGATIVE_HOLDING_DURATION"
        in replay["errors"]
    )
