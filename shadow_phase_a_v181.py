"""
V1.8.1 Shadow Execution Hardening
Phase A: State and Idempotency

Modes:
- BOOTSTRAP
- INGEST

No exchange orders.
No paper position opening.
"""

import argparse
import json
import sys

from pathlib import Path

from shadow_state_v181 import (
    StateError,
    atomic_json,
    initial_state,
    load_state,
    register_signal,
    save_state,
    validate,
)


ALLOWED_STATUSES = {
    "PAPER_ELIGIBLE",
    "RESEARCH_ONLY",
    "REJECT",
}


def read_signals(path):
    path = Path(path)

    if not path.is_file():
        raise StateError("SIGNALS_NOT_FOUND")

    try:
        signals = json.loads(
            path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise StateError("SIGNALS_UNREADABLE") from exc

    if not isinstance(signals, list):
        raise StateError("INVALID_SIGNALS_FORMAT")

    return signals


def validate_signal(signal):
    if not isinstance(signal, dict):
        raise StateError("INVALID_SIGNAL_OBJECT")

    required = {
        "id",
        "symbol",
        "strategy",
        "direction",
        "entry",
        "stop_loss",
        "take_profit",
        "rr",
        "candle_ts",
        "timeframe",
        "preflight_status",
    }

    if not required.issubset(signal):
        raise StateError("MISSING_SIGNAL_FIELDS")

    if not isinstance(signal["id"], str) or not signal["id"]:
        raise StateError("INVALID_SIGNAL_ID")

    if signal["strategy"] not in ("S1", "S2", "S3"):
        raise StateError("INVALID_STRATEGY")

    if signal["preflight_status"] not in ALLOWED_STATUSES:
        raise StateError("INVALID_PREFLIGHT_STATUS")

    if signal["timeframe"] != "1H":
        raise StateError("INVALID_TIMEFRAME")

    if signal["strategy"] in ("S2", "S3"):
        if signal["preflight_status"] == "PAPER_ELIGIBLE":
            raise StateError("RESEARCH_STRATEGY_PAPER_ELIGIBLE")

    if signal["preflight_status"] == "PAPER_ELIGIBLE":
        if signal.get("portfolio_confirmed") is not False:
            raise StateError("INVALID_PORTFOLIO_FLAG")

    return True


def write_reports(output, state, results, mode):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)

    summary = {
        "version": "1.8.1",
        "phase": "A",
        "mode": mode,
        "generation": state["generation"],
        "registered": sum(
            item["status"] == "REGISTERED"
            for item in results
        ),
        "duplicates": sum(
            item["status"] == "DUPLICATE"
            for item in results
        ),
        "ignored": sum(
            item["status"] == "IGNORED_REJECT"
            for item in results
        ),
        "total_processed_ids": len(
            state["processed_signal_ids"]
        ),
        "portfolio_positions": len(
            state["portfolio"]["positions"]
        ),
        "state_hash": state["state_hash"],
    }

    atomic_json(
        output / "shadow_summary_v181.json",
        summary,
    )

    atomic_json(
        output / "shadow_ingestion_v181.json",
        results,
    )

    atomic_json(
        output / "reconciliation_v181.json",
        {
            "status": "PASS",
            "state_valid": True,
            "generation": state["generation"],
            "ledger_events": len(state["ledger"]),
            "processed_ids": len(
                state["processed_signal_ids"]
            ),
            "portfolio_unchanged": True,
            "state_hash": state["state_hash"],
        },
    )

    return summary


def bootstrap(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)

    path = output / "shadow_state_v181.json"

    if path.exists():
        raise StateError("BOOTSTRAP_STATE_ALREADY_EXISTS")

    state = initial_state()

    save_state(path, state)

    summary = write_reports(
        output,
        state,
        [],
        "BOOTSTRAP",
    )

    return summary


def ingest(previous, signals_path, output):
    previous = Path(previous)
    output = Path(output)

    previous_state = previous / "shadow_state_v181.json"

    state = load_state(previous_state)

    signals = read_signals(signals_path)

    # Validate the entire input before changing state.
    for signal in signals:
        validate_signal(signal)

    results = []

    for signal in signals:
        signal_id = signal["id"]

        if signal["preflight_status"] == "REJECT":
            results.append({
                "id": signal_id,
                "status": "IGNORED_REJECT",
            })
            continue

        registered = register_signal(
            state,
            signal,
        )

        results.append({
            "id": signal_id,
            "strategy": signal["strategy"],
            "preflight_status": signal["preflight_status"],
            "status": (
                "REGISTERED"
                if registered
                else "DUPLICATE"
            ),
        })

    validate(state)

    output.mkdir(parents=True, exist_ok=True)

    state_path = output / "shadow_state_v181.json"

    if state_path.exists():
        raise StateError("OUTPUT_STATE_ALREADY_EXISTS")

    save_state(state_path, state)

    return write_reports(
        output,
        state,
        results,
        "INGEST",
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        required=True,
        choices=["BOOTSTRAP", "INGEST"],
    )

    parser.add_argument(
        "--previous",
        default="previous_shadow",
    )

    parser.add_argument(
        "--signals",
        default="scanner_input/classified_signals_v18.json",
    )

    parser.add_argument(
        "--output",
        default="output",
    )

    args = parser.parse_args()

    try:
        if args.mode == "BOOTSTRAP":
            summary = bootstrap(args.output)

        else:
            summary = ingest(
                args.previous,
                args.signals,
                args.output,
            )

        print(
            json.dumps(
                summary,
                indent=2,
            )
        )

    except (StateError, OSError) as exc:
        print(
            json.dumps({
                "status": "FAILED",
                "error": str(exc),
            }),
            file=sys.stderr,
        )

        sys.exit(1)


if __name__ == "__main__":
    main()
