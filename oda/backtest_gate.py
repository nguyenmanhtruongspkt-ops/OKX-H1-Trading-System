import json
import sys

from pathlib import Path


def load_report(path):

    with open(
        path,
        encoding="utf-8"
    ) as file:

        return json.load(file)


def validate_backtest():

    baseline_path = Path(
        "output/baseline_metrics.json"
    )

    candidate_path = Path(
        "output/candidate_metrics.json"
    )

    if not baseline_path.exists():
        raise FileNotFoundError(
            "Baseline report missing"
        )

    if not candidate_path.exists():
        raise FileNotFoundError(
            "Candidate report missing"
        )

    baseline = load_report(
        baseline_path
    )

    candidate = load_report(
        candidate_path
    )

    required_fields = [
        "data_hash",
        "config_hash",
        "signal_count",
        "invalid_tick_count",
        "risk_violations",
        "margin_violations"
    ]

    for field in required_fields:

        if field not in baseline:
            raise ValueError(
                f"Baseline missing: {field}"
            )

        if field not in candidate:
            raise ValueError(
                f"Candidate missing: {field}"
            )

    checks = {
        "same_data": (
            baseline["data_hash"]
            == candidate["data_hash"]
        ),

        "same_configuration": (
            baseline["config_hash"]
            == candidate["config_hash"]
        ),

        "signals_unchanged": (
            baseline["signal_count"]
            == candidate["signal_count"]
        ),

        "tick_alignment": (
            candidate["invalid_tick_count"] == 0
        ),

        "risk_compliance": (
            candidate["risk_violations"] == 0
        ),

        "margin_compliance": (
            candidate["margin_violations"] == 0
        )
    }

    passed = all(checks.values())

    report = {
        "gate": "BACKTEST",
        "status": (
            "PASS" if passed else "FAIL"
        ),
        "checks": checks,
        "baseline": baseline,
        "candidate": candidate
    }

    with open(
        "backtest_gate_report.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=2
        )

    print(json.dumps(report, indent=2))

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(validate_backtest())
