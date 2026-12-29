"""
OKX Shadow V1.8.1
Phase B.2 - S1 Execution and Risk Validation

Deterministic synthetic validation.

No exchange connection.
No live orders.
No portfolio state mutation.
"""

import copy
import json
import sys

from decimal import Decimal
from pathlib import Path

from shadow_execution_v181 import simulate
from shadow_state_v181 import atomic_json


VERSION = "1.8.1"

OUTPUT_FILE = (
    "output/shadow_b2_validation_v181.json"
)


# ==========================================================
# 1. SYNTHETIC CONTRACT FIXTURES
# ==========================================================

CONTRACTS = {
    "BTC-USDT-SWAP": {
        "tickSz": "0.1",
        "lotSz": "0.01",
        "minSz": "0.01",
        "ctVal": "0.01",
    },
    "ETH-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "0.01",
        "minSz": "0.01",
        "ctVal": "0.1",
    },
    "SOL-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "0.01",
        "minSz": "0.01",
        "ctVal": "1",
    },
    "BNB-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "1",
        "minSz": "1",
        "ctVal": "0.01",
    },
    "OKB-USDT-SWAP": {
        "tickSz": "0.01",
        "lotSz": "1",
        "minSz": "1",
        "ctVal": "0.01",
    },
}


# ==========================================================
# 2. RISK POLICY
# ==========================================================

def policy():
    return {
        "risk_per_trade": "0.005",
        "max_portfolio_risk": "0.02",
        "max_margin_fraction": "0.8",
        "max_positions": 3,
        "leverage": "3",
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
    }


# ==========================================================
# 3. SYNTHETIC PORTFOLIO
# ==========================================================

def portfolio():
    return {
        "equity_usdt": "350",
        "cash_usdt": "350",
        "used_margin_usdt": "0",
        "open_risk_usdt": "0",
        "positions": [],
    }


# ==========================================================
# 4. CONTRACT SPECIFICATION
# ==========================================================

def instrument(symbol):
    if symbol not in CONTRACTS:
        raise ValueError(
            "UNKNOWN_TEST_SYMBOL"
        )

    return {
        "instId": symbol,
        "ctType": "linear",
        "settleCcy": "USDT",
        "state": "live",
        **CONTRACTS[symbol],
    }


# ==========================================================
# 5. SYNTHETIC S1 SIGNAL
# ==========================================================

def signal(symbol, direction):

    if direction == "LONG":
        stop = "95"
        target = "110"

    elif direction == "SHORT":
        stop = "105"
        target = "90"

    else:
        raise ValueError(
            "INVALID_TEST_DIRECTION"
        )

    return {
        "id": f"B2:{symbol}:{direction}",
        "symbol": symbol,
        "strategy": "S1",
        "direction": direction,
        "entry": "100",
        "stop_loss": stop,
        "take_profit": target,
        "rr": "2",
        "timeframe": "1H",
        "preflight_status": "PAPER_ELIGIBLE",
        "portfolio_confirmed": False,
    }


# ==========================================================
# 6. VALIDATE ONE SCENARIO
# ==========================================================

def validate_scenario(symbol, direction):

    account = portfolio()
    original_account = copy.deepcopy(account)

    item = signal(symbol, direction)
    original_signal = copy.deepcopy(item)

    specification = instrument(symbol)

    result = simulate(
        item,
        specification,
        account,
        policy(),
    )

    reasons = []

    if result.get("status") != "SIMULATION_ELIGIBLE":
        reasons.append(
            "SIMULATION_NOT_ELIGIBLE"
        )

    if result.get("paper_order_placed") is not False:
        reasons.append(
            "PAPER_ORDER_FLAG_INVALID"
        )

    if result.get("live_order_placed") is not False:
        reasons.append(
            "LIVE_ORDER_FLAG_INVALID"
        )

    if account != original_account:
        reasons.append(
            "PORTFOLIO_MUTATED"
        )

    if item != original_signal:
        reasons.append(
            "SIGNAL_MUTATED"
        )

    contracts = None
    estimated_risk = None
    estimated_margin = None

    if result.get("status") == "SIMULATION_ELIGIBLE":

        contracts = Decimal(
            result["contracts"]
        )

        estimated_risk = Decimal(
            result["estimated_risk_usdt"]
        )

        estimated_margin = Decimal(
            result["estimated_margin_usdt"]
        )

        entry_fee = Decimal(
            result["estimated_entry_fee_usdt"]
        )

        quantity = Decimal(
            result["quantity_base"]
        )

        lot = Decimal(
            specification["lotSz"]
        )

        minimum = Decimal(
            specification["minSz"]
        )

        contract_value = Decimal(
            specification["ctVal"]
        )

        reference_entry = Decimal(
            result["reference_entry"]
        )

        stressed_entry = Decimal(
            result["stressed_entry"]
        )

        if contracts < minimum:
            reasons.append(
                "BELOW_MINIMUM_CONTRACTS"
            )

        if contracts % lot != 0:
            reasons.append(
                "LOT_SIZE_VIOLATION"
            )

        if quantity != contracts * contract_value:
            reasons.append(
                "CONTRACT_VALUE_MISMATCH"
            )

        if not (
            Decimal("0")
            < estimated_risk
            <= Decimal("1.75")
        ):
            reasons.append(
                "TRADE_RISK_LIMIT"
            )

        if not (
            Decimal("0")
            < estimated_margin
            <= Decimal("280")
        ):
            reasons.append(
                "MARGIN_LIMIT"
            )

        if entry_fee <= 0:
            reasons.append(
                "INVALID_ENTRY_FEE"
            )

        if direction == "LONG":
            if stressed_entry <= reference_entry:
                reasons.append(
                    "INVALID_LONG_SLIPPAGE"
                )

        if direction == "SHORT":
            if stressed_entry >= reference_entry:
                reasons.append(
                    "INVALID_SHORT_SLIPPAGE"
                )

    return {
        "symbol": symbol,
        "direction": direction,
        "status": result.get("status"),
        "reason": result.get("reason"),
        "passed": len(reasons) == 0,
        "validation_errors": reasons,
        "contracts": (
            str(contracts)
            if contracts is not None
            else None
        ),
        "estimated_risk_usdt": (
            str(estimated_risk)
            if estimated_risk is not None
            else None
        ),
        "estimated_margin_usdt": (
            str(estimated_margin)
            if estimated_margin is not None
            else None
        ),
    }


# ==========================================================
# 7. RUN ALL SCENARIOS
# ==========================================================

def run_validation():

    results = []

    for symbol in CONTRACTS:

        for direction in ("LONG", "SHORT"):

            try:
                result = validate_scenario(
                    symbol,
                    direction,
                )

            except Exception as exc:

                result = {
                    "symbol": symbol,
                    "direction": direction,
                    "status": "ERROR",
                    "reason": type(exc).__name__,
                    "passed": False,
                    "validation_errors": [
                        "SCENARIO_EXCEPTION"
                    ],
                }

            results.append(result)

    passed = sum(
        item["passed"]
        for item in results
    )

    failed = sum(
        not item["passed"]
        for item in results
    )

    return {
        "version": VERSION,
        "phase": "B.2",
        "mode": "SYNTHETIC_VALIDATION",
        "scenarios": len(results),
        "passed": passed,
        "failed": failed,
        "portfolio_mutated": any(
            "PORTFOLIO_MUTATED"
            in item["validation_errors"]
            for item in results
        ),
        "live_orders_placed": 0,
        "results": results,
    }


# ==========================================================
# 8. SAVE REPORT AND EXIT
# ==========================================================

def main():

    report = run_validation()

    output = Path(OUTPUT_FILE)

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    atomic_json(
        output,
        report,
    )

    print(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        )
    )

    if not output.is_file():
        raise RuntimeError(
            "VALIDATION_REPORT_NOT_CREATED"
        )

    if report["scenarios"] != 10:
        raise RuntimeError(
            "INVALID_SCENARIO_COUNT"
        )

    if report["failed"] > 0:
        print(
            "PHASE_B2_VALIDATION_FAILED",
            file=sys.stderr,
        )
        sys.exit(1)

    print(
        "PHASE_B2_VALIDATION_PASS"
    )


if __name__ == "__main__":
    main()
