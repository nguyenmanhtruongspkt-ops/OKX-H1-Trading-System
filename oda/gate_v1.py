"""
ODA V1.0 Consolidated Integration & Backtest Gate

Research-only simulation.
No exchange orders.
No Telegram messages.
"""

import argparse
import csv
import hashlib
import json

from pathlib import Path
from decimal import Decimal

import pandas as pd

from oda.candidates.tick_size_v135b import (
    normalize_trade,
    calculate_contracts,
)


HOUR = 3_600_000


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("Non-finite value")

    return result


def load_csv(path):
    with open(
        path,
        newline="",
        encoding="utf-8-sig"
    ) as file:
        return list(csv.DictReader(file))


def load_h1(path):
    data = pd.read_csv(path)

    required = {
        "ts", "open", "high",
        "low", "close", "volume"
    }

    if not required.issubset(data.columns):
        raise ValueError("Missing OHLCV columns")

    data = data.sort_values("ts")

    if data.empty:
        raise ValueError("Empty H1 data")

    if data["ts"].duplicated().any():
        raise ValueError("Duplicate H1 timestamps")

    if data.isna().any().any():
        raise ValueError("Missing H1 values")

    if not (
        data["ts"].diff().dropna() == HOUR
    ).all():
        raise ValueError("Non-contiguous H1 candles")

    return data.reset_index(drop=True)


def load_metadata(path, symbol):
    with open(path, encoding="utf-8") as file:
        data = json.load(file)

    return data[symbol][
        "contract_feasibility"
    ]["fields"]


def sha256(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        while True:
            chunk = file.read(65536)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def replay_exit(
    candles,
    entry_index,
    side,
    stop,
    target,
    max_hold=24
):
    """
    Conservative H1 exit simulation.

    Stop takes priority if both SL and TP
    are touched within the same candle.
    """

    end = min(
        len(candles),
        entry_index + max_hold
    )

    if end <= entry_index:
        raise ValueError("No future candles")

    for index in range(entry_index, end):

        bar = candles.iloc[index]

        opened = D(bar["open"])
        high = D(bar["high"])
        low = D(bar["low"])

        if side == "LONG":

            if opened <= stop:
                return opened, index, "SL_GAP"

            if opened >= target:
                return target, index, "TP_GAP"

            if low <= stop:
                return stop, index, "SL"

            if high >= target:
                return target, index, "TP"

        elif side == "SHORT":

            if opened >= stop:
                return opened, index, "SL_GAP"

            if opened <= target:
                return target, index, "TP_GAP"

            if high >= stop:
                return stop, index, "SL"

            if low <= target:
                return target, index, "TP"

        else:
            raise ValueError("Invalid direction")

    last_index = end - 1

    if end < entry_index + max_hold:
        raise ValueError(
            "Incomplete holding horizon"
        )

    return (
        D(candles.iloc[last_index]["close"]),
        last_index,
        "TIME"
    )


def simulate_candidate(
    trade,
    candles,
    metadata,
    capital,
    risk_fraction,
    leverage,
    fee_bps,
    slippage_bps
):
    side = trade["direction"]

    tick = D(metadata["tickSz"])

    if tick <= 0:
        raise ValueError("Invalid tick size")

    # Use the actual AI-generated module.
    normalized = normalize_trade(
        side=side,
        entry=D(trade["entry"]),
        stop=D(trade["sl"]),
        target=D(trade["tp"]),
        tick_size=tick
    )

    entry = normalized["entry"]
    stop = normalized["stop"]
    target = normalized["target"]

    for price in (entry, stop, target):
        if price <= 0 or price % tick != 0:
            raise ValueError(
                "Invalid tick alignment"
            )

    if side == "LONG":
        valid = stop < entry < target
        sign = D("1")
    elif side == "SHORT":
        valid = target < entry < stop
        sign = D("-1")
    else:
        raise ValueError("Invalid direction")

    if not valid:
        raise ValueError("Invalid trade bracket")

    sizing = calculate_contracts(
        entry=entry,
        stop=stop,
        capital=capital,
        risk_fraction=risk_fraction,
        contract_size=D(metadata["ctVal"]),
        lot_size=D(metadata["lotSz"]),
        min_size=D(metadata["minSz"]),
        leverage=leverage
    )

    contracts = D(sizing["contracts"])

    quantity = (
        contracts * D(metadata["ctVal"])
    )

    risk = abs(entry - stop) * quantity

    risk_budget = capital * risk_fraction

    margin = entry * quantity / leverage

    if risk > risk_budget:
        raise ValueError("RISK_EXCEEDED")

    if margin > capital:
        raise ValueError("MARGIN_EXCEEDED")

    timestamps = {
        int(ts): index
        for index, ts in enumerate(candles["ts"])
    }

    entry_ts = int(trade["entry_ts"])

    if entry_ts not in timestamps:
        raise ValueError(
            "Entry timestamp not in H1 data"
        )

    entry_index = timestamps[entry_ts]

    # Validate the actual next-bar opening price.
    opening = D(
        candles.iloc[entry_index]["open"]
    )

    expected_entry = opening * (
        D("1") + sign * slippage_bps / D("10000")
    )

    if abs(
        D(trade["entry"]) - expected_entry
    ) > max(
        tick,
        expected_entry * D("0.000001")
    ):
        raise ValueError(
            "Entry inconsistent with H1 opening"
        )

    # Reject a position whose normalized entry
    # is already beyond its protective stop.
    if side == "LONG" and opening <= stop:
        raise ValueError("INVALID_ENTRY_GAP")

    if side == "SHORT" and opening >= stop:
        raise ValueError("INVALID_ENTRY_GAP")

    exit_price, exit_index, reason = replay_exit(
        candles,
        entry_index,
        side,
        stop,
        target
    )

    # Apply adverse exit slippage.
    exit_fill = exit_price * (
        D("1") - sign * slippage_bps / D("10000")
    )

    gross = (
        (exit_fill - entry)
        * sign
        * quantity
    )

    fees = (
        (entry + exit_fill)
        * quantity
        * fee_bps
        / D("10000")
    )

    net = gross - fees

    return {
        "strategy": trade["strategy"],
        "setup": trade["setup"],
        "direction": side,

        "signal_ts": trade["signal_ts"],
        "entry_ts": entry_ts,
        "exit_ts": int(
            candles.iloc[exit_index]["ts"]
        ),

        "entry": str(entry),
        "stop": str(stop),
        "target": str(target),
        "exit": str(exit_fill),

        "contracts": str(contracts),
        "quantity_base": str(quantity),

        "risk_usdt": str(risk),
        "risk_budget": str(risk_budget),
        "initial_margin": str(margin),

        "gross_usdt": str(gross),
        "fees_usdt": str(fees),
        "net_usdt_ex_funding": str(net),

        "exit_reason": reason,
        "tick_valid": True,
        "risk_valid": True,
        "margin_valid": True
    }


def calculate_metrics(results):
    if not results:
        return {
            "trades": 0,
            "net_usdt": "0",
            "win_rate": None
        }

    values = [
        D(row["net_usdt_ex_funding"])
        for row in results
    ]

    wins = sum(value > 0 for value in values)

    return {
        "trades": len(values),
        "net_usdt": str(sum(values)),
        "win_rate": str(
            D(wins) / D(len(values))
        )
    }


def run(args):
    trades = load_csv(args.trades)

    candles = load_h1(args.h1)

    metadata = load_metadata(
        args.diagnostics,
        args.symbol
    )

    capital = D(args.capital)
    risk_fraction = D(args.risk)
    leverage = D(args.leverage)
    fee_bps = D(args.fee_bps)
    slippage_bps = D(args.slippage_bps)

    if (
        capital <= 0
        or not D("0") < risk_fraction <= D("1")
        or leverage <= 0
        or fee_bps < 0
        or slippage_bps < 0
    ):
        raise ValueError(
            "Invalid simulation configuration"
        )

    accepted = []
    rejected = []

    for index, trade in enumerate(trades):
        try:
            result = simulate_candidate(
                trade,
                candles,
                metadata,
                capital,
                risk_fraction,
                leverage,
                fee_bps,
                slippage_bps
            )

            accepted.append(result)

        except (ValueError, KeyError) as error:
            rejected.append({
                "index": index,
                "reason": str(error)
            })

    output = Path(args.output)

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if accepted:
        with output.open(
            "w",
            newline="",
            encoding="utf-8"
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(accepted[0])
            )

            writer.writeheader()
            writer.writerows(accepted)
    else:
        output.write_text(
            "NO_ACCEPTED_TRADES\n",
            encoding="utf-8"
        )

    report = {
        "version": "1.3.5B",
        "symbol": args.symbol,
        "status": "RESEARCH_ONLY",

        "input_trades": len(trades),
        "accepted_trades": len(accepted),
        "rejected_trades": len(rejected),

        "data_hash": sha256(args.h1),
        "trades_hash": sha256(args.trades),

        "metrics": calculate_metrics(accepted),

        "integration": {
            "tick_engine": "DIRECT_IMPORT",
            "tick_engine_used": True,
            "futures_engine_path": "ODA_REPLAY"
        },

        "checks": {
            "tick_alignment": all(
                row["tick_valid"]
                for row in accepted
            ),
            "risk_compliance": all(
                row["risk_valid"]
                for row in accepted
            ),
            "margin_compliance": all(
                row["margin_valid"]
                for row in accepted
            )
        },

        "funding": "NOT_INCLUDED",

        "limitations": [
            "Single-trade margin evaluation",
            "No liquidation",
            "No portfolio equity evolution",
            "No historical funding",
            "Candidate replay uses H1 OHLCV",
            "Baseline and candidate require separate comparison"
        ],

        "rejections": rejected
    }

    report_path = output.with_suffix(".json")

    report_path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print(
        json.dumps({
            "symbol": args.symbol,
            "accepted": len(accepted),
            "rejected": len(rejected),
            "report": str(report_path)
        })
    )

    if not trades:
        raise SystemExit(
            "No input trades to validate"
        )

    if not accepted:
        raise SystemExit(
            "No accepted candidate trades"
        )

    if not all(report["checks"].values()):
        raise SystemExit(
            "Candidate checks failed"
        )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--trades", required=True)
    parser.add_argument("--h1", required=True)
    parser.add_argument("--diagnostics", required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--output", required=True)

    parser.add_argument("--capital", default="350")
    parser.add_argument("--risk", default="0.005")
    parser.add_argument("--leverage", default="3")
    parser.add_argument("--fee-bps", default="5")
    parser.add_argument("--slippage-bps", default="2")

    args = parser.parse_args()

    run(args)


if __name__ == "__main__":
    main()
