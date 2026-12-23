import json
import sys

from decimal import Decimal

from oda.candidates.tick_size_v135b import (
    normalize_trade,
    calculate_contracts,
)


D = Decimal


def validate_integration():

    capital = D("350")
    risk_fraction = D("0.005")

    tick_size = D("0.01")

    trade = normalize_trade(
        side="LONG",
        entry=D("100.123"),
        stop=D("95.127"),
        target=D("110.128"),
        tick_size=tick_size
    )

    for field in ("entry", "stop", "target"):

        if trade[field] % tick_size != 0:
            raise ValueError(
                f"Invalid tick alignment: {field}"
            )

    if not (
        trade["stop"]
        < trade["entry"]
        < trade["target"]
    ):
        raise ValueError(
            "Invalid LONG price structure"
        )

    sizing = calculate_contracts(
        entry=trade["entry"],
        stop=trade["stop"],
        capital=capital,
        risk_fraction=risk_fraction,
        contract_size=D("0.01"),
        lot_size=D("1"),
        min_size=D("1"),
        leverage=D("3")
    )

    max_risk = capital * risk_fraction

    if sizing["risk_usdt"] > max_risk:
        raise ValueError(
            "Risk budget exceeded"
        )

    if sizing["initial_margin"] > capital:
        raise ValueError(
            "Initial margin exceeded"
        )

    report = {
        "gate": "INTEGRATION",
        "status": "COMPONENT_CHECK_PASSED",
        "capital": str(capital),
        "risk_budget": str(max_risk),
        "normalized_trade": {
            key: str(value)
            for key, value in trade.items()
        },
        "sizing": {
            key: str(value)
            for key, value in sizing.items()
        },
        "futures_engine_integration": "NOT_VERIFIED"
    }

    with open(
        "integration_gate_report.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=2
        )

    print(json.dumps(report, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(validate_integration())
