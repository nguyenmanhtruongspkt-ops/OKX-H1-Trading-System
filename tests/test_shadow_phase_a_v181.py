"""
V1.8.1 Phase A Unit Tests.
"""

import copy
import json

import pytest

from shadow_state_v181 import (
    StateError,
    initial_state,
    load_state,
    register_signal,
    save_state,
    validate,
)

from shadow_phase_a_v181 import (
    bootstrap,
    ingest,
)


def signal(
    signal_id="BTC:S1:001",
    strategy="S1",
    status="PAPER_ELIGIBLE",
):
    result = {
        "id": signal_id,
        "symbol": "BTC-USDT-SWAP",
        "strategy": strategy,
        "direction": "LONG",
        "entry": "100",
        "stop_loss": "95",
        "take_profit": "110",
        "rr": "2",
        "candle_ts": 1700000000000,
        "timeframe": "1H",
        "preflight_status": status,
    }

    if status == "PAPER_ELIGIBLE":
        result["portfolio_confirmed"] = False

    return result


def write_signals(path, signals):
    path.write_text(
        json.dumps(signals),
        encoding="utf-8",
    )


def test_bootstrap(tmp_path):
    output = tmp_path / "bootstrap"

    summary = bootstrap(output)

    state = load_state(
        output / "shadow_state_v181.json"
    )

    assert summary["generation"] == 0
    assert state["portfolio"]["equity_usdt"] == "350"
    assert state["portfolio"]["positions"] == []


def test_bootstrap_twice_rejected(tmp_path):
    output = tmp_path / "bootstrap"

    bootstrap(output)

    with pytest.raises(StateError):
        bootstrap(output)


def test_missing_state_rejected(tmp_path):
    with pytest.raises(StateError):
        load_state(
            tmp_path / "missing.json"
        )


def test_duplicate_signal():
    state = initial_state()
    item = signal()

    assert register_signal(state, item) is True
    assert register_signal(state, item) is False

    assert state["generation"] == 1
    assert len(state["ledger"]) == 1
    assert len(state["processed_signal_ids"]) == 1


def test_multiple_signals():
    state = initial_state()

    register_signal(state, signal("A"))
    register_signal(state, signal("B"))

    assert state["generation"] == 2
    assert len(state["ledger"]) == 2


def test_state_tampering_rejected():
    state = initial_state()

    state["portfolio"]["equity_usdt"] = "999"

    with pytest.raises(StateError):
        validate(state)


def test_corrupted_state_rejected(tmp_path):
    path = tmp_path / "state.json"

    path.write_text(
        "{invalid-json",
        encoding="utf-8",
    )

    with pytest.raises(StateError):
        load_state(path)


def test_save_and_reload(tmp_path):
    path = tmp_path / "state.json"

    state = initial_state()

    register_signal(state, signal())

    save_state(path, state)

    loaded = load_state(path)

    assert loaded == state


def test_ingest_and_resume(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    third = tmp_path / "third"

    bootstrap(first)

    input_file = tmp_path / "signals.json"

    write_signals(
        input_file,
        [signal()],
    )

    first_result = ingest(
        first,
        input_file,
        second,
    )

    assert first_result["registered"] == 1

    second_result = ingest(
        second,
        input_file,
        third,
    )

    assert second_result["registered"] == 0
    assert second_result["duplicates"] == 1

    state = load_state(
        third / "shadow_state_v181.json"
    )

    assert state["generation"] == 1


def test_s3_research_registered(tmp_path):
    previous = tmp_path / "previous"
    output = tmp_path / "output"

    bootstrap(previous)

    input_file = tmp_path / "signals.json"

    write_signals(
        input_file,
        [
            signal(
                "BTC:S3:001",
                "S3",
                "RESEARCH_ONLY",
            )
        ],
    )

    result = ingest(
        previous,
        input_file,
        output,
    )

    assert result["registered"] == 1

    state = load_state(
        output / "shadow_state_v181.json"
    )

    assert state["portfolio"]["positions"] == []


def test_rejected_signal_not_registered(tmp_path):
    previous = tmp_path / "previous"
    output = tmp_path / "output"

    bootstrap(previous)

    input_file = tmp_path / "signals.json"

    write_signals(
        input_file,
        [
            signal(
                "BTC:S1:REJECT",
                "S1",
                "REJECT",
            )
        ],
    )

    result = ingest(
        previous,
        input_file,
        output,
    )

    assert result["ignored"] == 1

    state = load_state(
        output / "shadow_state_v181.json"
    )

    assert state["generation"] == 0


def test_invalid_strategy_rejected(tmp_path):
    previous = tmp_path / "previous"
    output = tmp_path / "output"

    bootstrap(previous)

    bad = signal()
    bad["strategy"] = "S9"

    input_file = tmp_path / "signals.json"

    write_signals(input_file, [bad])

    with pytest.raises(StateError):
        ingest(
            previous,
            input_file,
            output,
        )


def test_research_strategy_cannot_be_paper(tmp_path):
    previous = tmp_path / "previous"
    output = tmp_path / "output"

    bootstrap(previous)

    input_file = tmp_path / "signals.json"

    write_signals(
        input_file,
        [
            signal(
                "BTC:S3:INVALID",
                "S3",
                "PAPER_ELIGIBLE",
            )
        ],
    )

    with pytest.raises(StateError):
        ingest(
            previous,
            input_file,
            output,
        )


def test_no_portfolio_execution():
    state = initial_state()

    before = copy.deepcopy(state["portfolio"])

    register_signal(
        state,
        signal(),
    )

    assert state["portfolio"] == before
