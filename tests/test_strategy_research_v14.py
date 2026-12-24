"""
OKX V1.4 Unified Research Tests.
"""

import pytest

from strategy_research_v14 import (
    D,
    calculate_metrics,
    chronological_split,
    run_research,
)


def make_trade(
    timestamp,
    strategy="S1",
    pnl="1",
    decision="ACCEPT",
    exit_ts=None,
):
    return {
        "_entry": timestamp,
        "_exit": (
            timestamp + 1
            if exit_ts is None
            else exit_ts
        ),
        "_pnl": D(pnl),
        "strategy": strategy,
        "symbol": "BTC-USDT-SWAP",
        "decision": decision,
    }


def test_metrics():
    rows = [
        make_trade(1, pnl="3"),
        make_trade(2, pnl="-1"),
        make_trade(3, decision="REJECT"),
    ]

    result = calculate_metrics(rows)

    assert result["net_pnl_usdt"] == "2"
    assert result["accepted"] == 2
    assert result["rejected"] == 1
    assert result["profit_factor"] == "3"


def test_chronological_split():
    rows = [
        make_trade(1, exit_ts=10),
        make_trade(2, exit_ts=2),
        make_trade(3),
        make_trade(4),
    ]

    in_sample, out_of_sample, boundary = (
        chronological_split(
            rows,
            D("0.5")
        )
    )

    assert boundary == 3
    assert len(in_sample) == 1
    assert len(out_of_sample) == 2


def test_oos_not_used_for_selection():
    rows = [
        make_trade(
            index,
            strategy="S1",
            pnl="2"
        )
        for index in range(1, 9)
    ]

    rows += [
        make_trade(
            index,
            strategy="S2",
            pnl="-2"
        )
        for index in range(1, 9)
    ]

    config = {
        "in_sample_fraction": "0.5",
        "minimum_is_accepted": 2,
        "candidate_strategy_sets": [
            ["S1"],
            ["S2"],
        ],
    }

    result = run_research(
        rows,
        config
    )

    assert result["selected_strategies"] == ["S1"]


def test_invalid_fraction():
    with pytest.raises(ValueError):
        chronological_split(
            [make_trade(1)],
            D("1")
        )


def test_nonfinite_decimal():
    with pytest.raises(ValueError):
        D("NaN")
