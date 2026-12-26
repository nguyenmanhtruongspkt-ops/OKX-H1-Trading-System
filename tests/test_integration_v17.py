import json
from decimal import Decimal
from pathlib import Path

from forward_state_v17 import initial, save, load
from forward_monitor_v17 import update


NOW = 1700003700000


def signal(sid="A", strategy="S1", side="LONG"):
    return {
        "id": sid,
        "symbol": "BTC-USDT-SWAP",
        "strategy": strategy,
        "direction": side,
        "entry": "100",
        "stop_loss": "95" if side == "LONG" else "105",
        "take_profit": "110" if side == "LONG" else "90",
        "candle_ts": 1700000000000,
        "timeframe": "1H",
    }


def market(price="100", ts=NOW):
    return {
        "BTC-USDT-SWAP": {
            "price": Decimal(price),
            "ts": ts,
            "ctVal": Decimal("0.01"),
            "lotSz": Decimal("1"),
            "minSz": Decimal("1"),
            "tickSz": Decimal("0.01"),
        }
    }


def config():
    return json.loads(
        Path("forward_config_v17.json").read_text(
            encoding="utf-8"
        )
    )


def test_T1_restore(tmp_path):
    path = tmp_path / "state.json"

    state = initial()
    state["seen"] = ["saved"]

    save(path, state)

    assert load(path)["seen"] == ["saved"]


def test_T2_open():
    state = initial()

    events = update(
        state, [signal()], market(), config(), NOW
    )

    assert events[0]["type"] == "PAPER_OPEN"
    assert len(state["positions"]) == 1


def test_T3_dedup():
    state = initial()

    update(state, [signal()], market(), config(), NOW)

    events = update(
        state, [signal()], market(), config(), NOW
    )

    assert events == []
    assert len(state["positions"]) == 1


def test_T4_stop():
    state = initial()

    update(state, [signal()], market(), config(), NOW)

    events = update(
        state,
        [],
        market("94", NOW + 60000),
        config(),
        NOW + 60000,
    )

    assert events[0]["type"] == "PAPER_CLOSE"
    assert events[0]["reason"] == "SL"
    assert len(state["positions"]) == 0


def test_T5_target():
    state = initial()

    update(state, [signal()], market(), config(), NOW)

    events = update(
        state,
        [],
        market("111", NOW + 60000),
        config(),
        NOW + 60000,
    )

    assert events[0]["type"] == "PAPER_CLOSE"
    assert events[0]["reason"] == "TP"
    assert len(state["positions"]) == 0


def test_T6_equity():
    state = initial()

    update(state, [signal()], market(), config(), NOW)

    equity_after_open = Decimal(state["equity"])

    assert equity_after_open < Decimal("350")

    events = update(
        state,
        [],
        market("111", NOW + 60000),
        config(),
        NOW + 60000,
    )

    expected = (
        equity_after_open
        + Decimal(events[0]["net_pnl"])
    )

    assert Decimal(state["equity"]) == expected


def test_T7_risk_limit():
    state = initial()
    cfg = config()

    cfg["max_margin_fraction"] = "0.00001"

    events = update(
        state, [signal()], market(), cfg, NOW
    )

    assert events[0]["reason"] == "PORTFOLIO_LIMIT"
    assert len(state["positions"]) == 0


def test_T8_monitor_only():
    state = initial()

    events = update(
        state,
        [signal(strategy="S2")],
        market(),
        config(),
        NOW,
    )

    assert events[0]["type"] == "MONITOR_ONLY"
    assert len(state["positions"]) == 0


def test_T9_missing_state_fails(tmp_path):
    missing = tmp_path / "absent.json"

    try:
        load(missing)
    except FileNotFoundError:
        pass
    else:
        assert False, "Missing state must fail"
