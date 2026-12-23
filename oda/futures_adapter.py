from decimal import Decimal

from oda.candidates.tick_size_v135b import (
    normalize_trade,
    calculate_contracts
)


def prepare_futures_trade(
    trade,
    metadata,
    capital="350",
    risk_fraction="0.005",
    leverage="3"
):
    D = Decimal

    side = trade["direction"]
    tick = D(str(metadata["tickSz"]))

    normalized = normalize_trade(
        side=side,
        entry=D(str(trade["entry"])),
        stop=D(str(trade["sl"])),
        target=D(str(trade["tp"])),
        tick_size=tick
    )

    sizing = calculate_contracts(
        entry=normalized["entry"],
        stop=normalized["stop"],
        capital=D(str(capital)),
        risk_fraction=D(str(risk_fraction)),
        contract_size=D(str(metadata["ctVal"])),
        lot_size=D(str(metadata["lotSz"])),
        min_size=D(str(metadata["minSz"])),
        leverage=D(str(leverage))
    )

    contracts = sizing["contracts"]

    quantity = (
        contracts * D(str(metadata["ctVal"]))
    )

    return {
        "strategy": trade["strategy"],
        "setup": trade["setup"],
        "direction": side,

        "entry_original": str(trade["entry"]),
        "stop_original": str(trade["sl"]),
        "target_original": str(trade["tp"]),

        "entry": normalized["entry"],
        "stop": normalized["stop"],
        "target": normalized["target"],

        "contracts": contracts,
        "quantity_base": quantity,

        "risk_usdt": sizing["risk_usdt"],
        "risk_budget": (
            D(str(capital)) * D(str(risk_fraction))
        ),
        "initial_margin": sizing["initial_margin"],

        "tick_size": tick,
        "integration_module": "tick_size_v135b"
    }
