"""
OKX Shadow V1.8.1
Phase B - Execution Dry Run

Read-only portfolio evaluation.
"""

import argparse
import json
import sys

from pathlib import Path

from shadow_state_v181 import (
    StateError,
    atomic_json,
    load_state,
)

from shadow_execution_v181 import simulate


def load_json(path):
    path = Path(path)

    if not path.is_file():
        raise StateError(
            "INPUT_FILE_NOT_FOUND"
        )

    try:
        return json.loads(
            path.read_text(
                encoding="utf-8"
            )
        )
    except (OSError, ValueError) as exc:
        raise StateError(
            "INVALID_JSON_INPUT"
        ) from exc


def run(
    state_path,
    signals_path,
    instruments_path,
    policy_path,
    output,
):
    state = load_state(state_path)

    signals = load_json(signals_path)
    instruments = load_json(instruments_path)
    policy = load_json(policy_path)

    if not isinstance(signals, list):
        raise StateError(
            "INVALID_SIGNALS_FORMAT"
        )

    if not isinstance(instruments, list):
        raise StateError(
            "INVALID_INSTRUMENTS_FORMAT"
        )

    if not isinstance(policy, dict):
        raise StateError(
            "INVALID_POLICY_FORMAT"
        )

    instrument_map = {
        item["instId"]: item
        for item in instruments
    }

    portfolio = state["portfolio"].copy()

    # Phase A does not yet maintain active positions.
    # This dry run must not invent portfolio exposure.
    portfolio["open_risk_usdt"] = "0"

    results = []

    for signal in signals:
        if not isinstance(signal, dict):
            raise StateError(
                "INVALID_SIGNAL_OBJECT"
            )

        instrument = instrument_map.get(
            signal.get("symbol")
        )

        result = simulate(
            signal,
            instrument,
            portfolio,
            policy,
        )

        results.append(result)

    summary = {
        "version": "1.8.1",
        "phase": "B",
        "mode": "DRY_RUN",
        "signals": len(signals),
        "simulation_eligible": sum(
            item["status"]
            == "SIMULATION_ELIGIBLE"
            for item in results
        ),
        "research_only": sum(
            item["status"]
            == "RESEARCH_ONLY"
            for item in results
        ),
        "rejected": sum(
            item["status"] == "REJECT"
            for item in results
        ),
        "portfolio_mutated": False,
        "paper_orders_placed": 0,
        "live_orders_placed": 0,
        "source_state_hash": state["state_hash"],
    }

    output = Path(output)
    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    atomic_json(
        output / "shadow_execution_v181.json",
        results,
    )

    atomic_json(
        output / "shadow_phase_b_summary.json",
        summary,
    )

    return summary


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--state",
        required=True,
    )

    parser.add_argument(
        "--signals",
        required=True,
    )

    parser.add_argument(
        "--instruments",
        required=True,
    )

    parser.add_argument(
        "--policy",
        default="scanner_policy_v18.json",
    )

    parser.add_argument(
        "--output",
        default="output",
    )

    args = parser.parse_args()

    try:
        summary = run(
            args.state,
            args.signals,
            args.instruments,
            args.policy,
            args.output,
        )

        print(
            json.dumps(
                summary,
                indent=2,
            )
        )

    except Exception as exc:
        print(
            json.dumps({
                "status": "FAILED",
                "error": type(exc).__name__,
            }),
            file=sys.stderr,
        )

        sys.exit(1)


if __name__ == "__main__":
    main()
