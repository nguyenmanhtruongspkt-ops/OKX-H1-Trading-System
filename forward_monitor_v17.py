"""
OKX H1 V1.7 Forward Paper Monitor.

PAPER ONLY.
No real orders.
No exchange credentials.

Important:
Ticker snapshots cannot reconstruct intrabar fills.
"""

import argparse
import json
import time

from decimal import Decimal, ROUND_DOWN
from pathlib import Path

from forward_adapter_v17 import adapt
from forward_market_v17 import snapshot
from forward_state_v17 import load, save


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("INVALID_DECIMAL")

    return result


def floor_step(value, step):
    return (
        value / step
    ).to_integral_value(
        rounding=ROUND_DOWN
    ) * step


def update(state, signals, markets, cfg, now_ms):
    events = []

    equity = D(state["equity"])

    fee = D(cfg["fee_bps_per_side"]) / D("10000")
    slip = D(cfg["slippage_bps"]) / D("10000")

    if not D("0") <= fee < D("1"):
        raise ValueError("INVALID_FEE")

    if not D("0") <= slip < D("1"):
        raise ValueError("INVALID_SLIPPAGE")

    # --------------------------------------------------
    # 1. Monitor existing paper positions
    # --------------------------------------------------

    for position in list(state["positions"]):
        symbol = position["symbol"]
        market = markets[symbol]

        previous_ts = int(
            state["last_market_ts"].get(symbol, 0)
        )

        if market["ts"] < previous_ts:
            raise ValueError("MARKET_TIME_REGRESSION")

        price = market["price"]
        direction = position["direction"]

        stop = D(position["sl"])
        target = D(position["tp"])

        if direction == "LONG":
            hit_sl = price <= stop
            hit_tp = price >= target
        else:
            hit_sl = price >= stop
            hit_tp = price <= target

        if not hit_sl and not hit_tp:
            continue

        if direction == "LONG":
            exit_fill = price * (D("1") - slip)
            sign = D("1")
        else:
            exit_fill = price * (D("1") + slip)
            sign = D("-1")

        quantity = D(position["quantity_base"])
        entry_fill = D(position["entry_fill"])

        exit_fee = exit_fill * quantity * fee

        gross_pnl = (
            exit_fill - entry_fill
        ) * quantity * sign

        net_pnl = gross_pnl - exit_fee

        equity += net_pnl

        state["positions"].remove(position)

        events.append({
            "id": position["id"],
            "type": "PAPER_CLOSE",
            "reason": "SL" if hit_sl else "TP",
            "exit_fill": str(exit_fill),
            "gross_pnl": str(gross_pnl),
            "exit_fee": str(exit_fee),
            "net_pnl": str(net_pnl),
            "timestamp": now_ms,
        })

    # --------------------------------------------------
    # 2. Process new scanner signals
    # --------------------------------------------------

    for raw in signals:
        try:
            signal = adapt(
                raw,
                now_ms,
                int(cfg["max_signal_age_minutes"]),
            )
        except (ValueError, TypeError, KeyError) as exc:
            events.append({
                "type": "SKIP_SIGNAL",
                "reason": str(exc),
            })
            continue

        signal_id = signal["id"]

        if signal_id in state["seen"]:
            continue

        state["seen"].append(signal_id)

        if signal["strategy"] != "S1":
            events.append({
                "id": signal_id,
                "type": "MONITOR_ONLY",
                "strategy": signal["strategy"],
            })
            continue

        symbol = signal["symbol"]

        if symbol not in cfg["symbols"]:
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "UNSUPPORTED_SYMBOL",
            })
            continue

        if symbol not in markets:
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "MARKET_DATA_MISSING",
            })
            continue

        if len(state["positions"]) >= int(
            cfg["max_positions"]
        ):
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "MAX_POSITIONS",
            })
            continue

        if any(
            p["symbol"] == symbol
            for p in state["positions"]
        ):
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "DUPLICATE_SYMBOL",
            })
            continue

        market = markets[symbol]

        price = market["price"]
        reference_entry = signal["entry"]

        deviation = (
            abs(price - reference_entry)
            / reference_entry
        )

        if deviation > D(
            cfg["max_entry_deviation_fraction"]
        ):
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "ENTRY_PRICE_DEVIATION",
            })
            continue

        direction = signal["direction"]

        if direction == "LONG":
            entry_fill = price * (D("1") + slip)
        else:
            entry_fill = price * (D("1") - slip)

        stop = signal["sl"]
        target = signal["tp"]

        if direction == "LONG":
            valid = stop < entry_fill < target
        else:
            valid = target < entry_fill < stop

        if not valid:
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "INVALID_EXECUTION_BRACKET",
            })
            continue

        distance = abs(entry_fill - stop)

        risk_budget = (
            equity * D(cfg["risk_per_trade"])
        )

        quantity_target = risk_budget / distance

        contract_value = market["ctVal"]

        contracts = floor_step(
            quantity_target / contract_value,
            market["lotSz"],
        )

        if contracts < market["minSz"]:
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "BELOW_MIN_CONTRACT_SIZE",
            })
            continue

        quantity = contracts * contract_value

        risk = distance * quantity

        margin = (
            entry_fill * quantity
            / D(cfg["leverage"])
        )

        entry_fee = entry_fill * quantity * fee

        used_risk = sum(
            (
                D(p["risk"])
                for p in state["positions"]
            ),
            D("0"),
        )

        used_margin = sum(
            (
                D(p["margin"])
                for p in state["positions"]
            ),
            D("0"),
        )

        portfolio_risk_limit = (
            equity * D(cfg["max_portfolio_risk"])
        )

        margin_limit = (
            equity * D(cfg["max_margin_fraction"])
        )

        if (
            used_risk + risk > portfolio_risk_limit
            or used_margin + margin > margin_limit
            or entry_fee >= equity
        ):
            events.append({
                "id": signal_id,
                "type": "REJECT",
                "reason": "PORTFOLIO_LIMIT",
            })
            continue

        equity -= entry_fee

        state["positions"].append({
            "id": signal_id,
            "symbol": symbol,
            "strategy": "S1",
            "direction": direction,
            "entry_fill": str(entry_fill),
            "sl": str(stop),
            "tp": str(target),
            "contracts": str(contracts),
            "quantity_base": str(quantity),
            "risk": str(risk),
            "margin": str(margin),
            "entry_fee": str(entry_fee),
            "opened_ms": now_ms,
            "status": "PAPER_OPEN",
        })

        events.append({
            "id": signal_id,
            "type": "PAPER_OPEN",
            "symbol": symbol,
            "direction": direction,
            "contracts": str(contracts),
            "entry_fill": str(entry_fill),
            "risk_usdt": str(risk),
            "margin_usdt": str(margin),
            "entry_fee": str(entry_fee),
            "timestamp": now_ms,
        })

    # --------------------------------------------------
    # 3. Persist accounting and market timestamps
    # --------------------------------------------------

    for symbol, market in markets.items():
        state["last_market_ts"][symbol] = market["ts"]

    state["equity"] = str(equity)

    state["history"].extend(events)

    return events


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--signals",
        required=True,
    )

    parser.add_argument(
        "--state",
        required=True,
    )

    parser.add_argument(
        "--config",
        default="forward_config_v17.json",
    )

    parser.add_argument(
        "--initialize",
        action="store_true",
    )

    parser.add_argument(
        "--output",
        default="output/forward17",
    )

    args = parser.parse_args()

    config = json.loads(
        Path(args.config).read_text(
            encoding="utf-8"
        )
    )

    if config.get("mode") != "PAPER_ONLY":
        raise ValueError("LIVE_TRADING_NOT_ALLOWED")

    state = load(
        args.state,
        args.initialize,
    )

    signals = json.loads(
        Path(args.signals).read_text(
            encoding="utf-8"
        )
    )

    if not isinstance(signals, list):
        raise ValueError("SIGNALS_NOT_LIST")

    now_ms = int(time.time() * 1000)

    symbols = {
        p["symbol"]
        for p in state["positions"]
    }

    symbols.update(
        signal["symbol"]
        for signal in signals
        if (
            isinstance(signal, dict)
            and signal.get("symbol") in config["symbols"]
        )
    )

    markets = {
        symbol: snapshot(symbol, now_ms)
        for symbol in sorted(symbols)
    }

    events = update(
        state,
        signals,
        markets,
        config,
        now_ms,
    )

    output = Path(args.output)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    save(args.state, state)

    report = {
        "version": "1.7",
        "mode": "PAPER_ONLY",
        "timestamp": now_ms,
        "equity_usdt": state["equity"],
        "open_positions": len(state["positions"]),
        "events": events,
        "limitations": [
            "Ticker snapshot monitoring only",
            "No intrabar execution reconstruction",
            "Funding not modeled",
            "Liquidation not modeled",
            "No real orders",
        ],
    }

    (output / "report.json").write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
