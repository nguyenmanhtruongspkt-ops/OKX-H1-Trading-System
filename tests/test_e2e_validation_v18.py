"""
OKX V1.8 End-to-End Validation Tests.

Synthetic data only.
No real trading.
"""

import pytest

from e2e_validation_v18 import (
    run_case,
    run_all,
    make_scenario,
)


@pytest.mark.parametrize(
    "name",
    [
        "sl_tp_same_m1",
        "take_profit",
        "opening_gap",
        "short_stop_loss",
        "funding",
        "no_exit",
    ],
)
def test_scenario(name):
    result = run_case(name)

    assert result["status"] == "PASS"


def test_all_scenarios():
    report = run_all()

    assert report["status"] == "PASS"

    assert report["scenario_count"] == 6

    assert len(report["results"]) == 6


def test_unknown_scenario_rejected():
    with pytest.raises(ValueError):
        make_scenario("unknown")


def test_paper_only():
    state, _, _ = make_scenario(
        "sl_tp_same_m1"
    )

    assert state["mode"] == "PAPER_ONLY"


def test_initial_capital():
    state, _, _ = make_scenario(
        "sl_tp_same_m1"
    )

    assert state["equity"] == "350"


def test_s1_strategy():
    state, _, _ = make_scenario(
        "sl_tp_same_m1"
    )

    assert (
        state["positions"][0]["strategy"]
        == "S1"
    )
