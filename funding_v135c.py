"""
OKX H1 V1.3.5C - Funding Fix
Research only. No live orders.
"""

import argparse
import csv
import json
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


VERSION = "1.3.5C"

API = "https://www.okx.com/api/v5/public/funding-rate-history"

SYMBOLS = (
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "BNB-USDT-SWAP",
    "OKB-USDT-SWAP",
)


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid decimal value")

    if not result.is_finite():
        raise ValueError("Non-finite decimal value")

    return result


def validate_timestamp(value):
    timestamp = int(value)

    if not 10**12 <= timestamp < 10**14:
        raise ValueError("Expected Unix milliseconds")

    return timestamp


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def write_csv(path, rows):
    if not rows:
        raise ValueError("No rows to write")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(rows)


def normalize_funding_event(event):
    rate = event.get("realizedRate")

    if rate in (None, ""):
        raise ValueError("Missing realizedRate")

    return {
        "ts": validate_timestamp(event["fundingTime"]),
        "rate": D(rate),
    }


def fetch_funding_page(symbol, after=None):
    if symbol not in SYMBOLS:
        raise ValueError("Unsupported instrument")

    params = {
        "instId": symbol,
        "limit": "100",
    }

    # OKX pagination:
    # after requests records older than the cursor.
    if after is not None:
        params["after"] = str(after)

    url = API + "?" + urlencode(params)

    request = Request(
        url,
        headers={
            "User-Agent": "OKX-H1-Research/1.3.5C"
        }
    )

    with urlopen(request, timeout=30) as response:
        payload = json.load(response)

    if str(payload.get("code")) != "0":
        raise RuntimeError(
            f"OKX API error: {payload.get('msg')}"
        )

    data = payload.get("data")

    if not isinstance(data, list):
        raise RuntimeError("Invalid OKX response")

    return data


def fetch_funding_history(
    symbol,
    start_ts,
    end_ts,
    max_pages=100
):
    start_ts = validate_timestamp(start_ts)
    end_ts = validate_timestamp(end_ts)

    if end_ts <= start_ts:
        raise ValueError("Invalid time range")

    events = {}
    cursor = None
    reached_start = False

    for page_number in range(max_pages):
        page = fetch_funding_page(
            symbol,
            after=cursor
        )

        if not page:
            break

        timestamps = []

        for raw in page:
            event = normalize_funding_event(raw)

            timestamp = event["ts"]
            timestamps.append(timestamp)

            if start_ts < timestamp <= end_ts:
                previous = events.get(timestamp)

                if (
                    previous is not None
                    and previous != event["rate"]
                ):
                    raise ValueError(
                        "Conflicting funding rates"
                    )

                events[timestamp] = event["rate"]

        oldest = min(timestamps)

        if oldest <= start_ts:
            reached_start = True
            break

        if cursor is not None and oldest >= cursor:
            raise RuntimeError(
                "FUNDING_PAGINATION_STALLED: "
                f"page={page_number + 1}, "
                f"cursor={cursor}, oldest={oldest}"
            )

        cursor = oldest
        time.sleep(0.15)

    if not reached_start:
        raise RuntimeError(
            "FUNDING_DATA_INCOMPLETE: "
            "Historical data did not reach start"
        )

    return [
        {
            "ts": timestamp,
            "rate": rate,
        }
        for timestamp, rate in sorted(events.items())
    ]


def calculate_funding(
    direction,
    entry_ts,
    exit_ts,
    quantity_base,
    reference_price,
    events
):
    if direction not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    entry_ts = validate_timestamp(entry_ts)
    exit_ts = validate_timestamp(exit_ts)

    if exit_ts < entry_ts:
        raise ValueError("Invalid holding period")

    quantity = D(quantity_base)
    price = D(reference_price)

    if quantity <= 0 or price <= 0:
        raise ValueError("Invalid position")

    sign = D("1") if direction == "LONG" else D("-1")

    total = D("0")
    count = 0
    seen = set()

    for event in events:
        timestamp = validate_timestamp(event["ts"])

        if timestamp in seen:
            raise ValueError("Duplicate funding timestamp")

        seen.add(timestamp)

        # Exact entry/exit boundaries excluded.
        if entry_ts < timestamp < exit_ts:
            total -= (
                sign
                * quantity
                * price
                * D(event["rate"])
            )
            count += 1

    return {
        "funding_usdt": total,
        "funding_events": count,
    }


def match_trades(
    simulated_trades,
    original_trades,
    tick_size
):
    if len(simulated_trades) != len(original_trades):
        raise ValueError(
            "TRADE_ALIGNMENT_INCOMPLETE: count mismatch"
        )

    tick = D(tick_size)

    if tick <= 0:
        raise ValueError("Invalid tick size")

    unused = set(range(len(original_trades)))
    matches = []

    for simulated in simulated_trades:
        candidates = []

        for index in unused:
            original = original_trades[index]

            if any(
                simulated.get(key) != original.get(key)
                for key in ("strategy", "setup", "direction")
            ):
                continue

            if D(simulated["exit"]) != D(original["exit"]):
                continue

            if any(
                abs(
                    D(simulated[key])
                    - D(original[key])
                ) > tick / D("2")
                for key in ("entry", "sl", "tp")
            ):
                continue

            candidates.append(index)

        if len(candidates) != 1:
            raise ValueError(
                "TRADE_ALIGNMENT_AMBIGUOUS: "
                f"{len(candidates)} matches"
            )

        index = candidates[0]
        unused.remove(index)

        matches.append(
            (simulated, original_trades[index])
        )

    return matches


def merge_trades(
    simulated_trades,
    original_trades,
    events,
    tick_size
):
    matches = match_trades(
        simulated_trades,
        original_trades,
        tick_size
    )

    results = []

    for simulated, original in matches:
        funding = calculate_funding(
            direction=simulated["direction"],
            entry_ts=original["entry_ts"],
            exit_ts=original["exit_ts"],
            quantity_base=simulated["quantity_base"],
            reference_price=simulated["entry"],
            events=events,
        )

        net_before = D(
            simulated["net_usdt_ex_funding"]
        )

        net_after = net_before + funding["funding_usdt"]

        result = dict(simulated)

        result.update({
            "entry_ts": original["entry_ts"],
            "exit_ts": original["exit_ts"],
            "funding_usdt": str(
                funding["funding_usdt"]
            ),
            "funding_events": funding["funding_events"],
            "net_usdt_incl_funding": str(net_after),
            "funding_method": "ENTRY_NOTIONAL_PROXY",
        })

        results.append(result)

    return results


def build_report(symbol, rows, events):
    before = sum(
        (D(row["net_usdt_ex_funding"]) for row in rows),
        D("0")
    )

    funding = sum(
        (D(row["funding_usdt"]) for row in rows),
        D("0")
    )

    return {
        "version": VERSION,
        "symbol": symbol,
        "status": "FUNDING_ESTIMATE_NOT_CERTIFIED",
        "trades": len(rows),
        "funding_events_downloaded": len(events),
        "net_before_funding_usdt": str(before),
        "funding_total_usdt": str(funding),
        "net_after_funding_usdt": str(before + funding),
        "funding_method": "ENTRY_NOTIONAL_PROXY",
        "funding_settlement_exact": False,
        "funding_continuity_verified": False,
        "liquidation": "NOT_MODELED",
        "portfolio_margin": "NOT_MODELED",
        "research_only": True,
    }


def run_preflight(days=7):
    now = int(time.time() * 1000)
    start = now - days * 86400000

    results = {}

    for symbol in SYMBOLS:
        print(f"Checking funding: {symbol}", flush=True)

        events = fetch_funding_history(
            symbol,
            start,
            now
        )

        if not events:
            raise RuntimeError(
                f"No funding events: {symbol}"
            )

        results[symbol] = len(events)

        print(
            f"PASS: {symbol}, events={len(events)}",
            flush=True
        )

    print(json.dumps({
        "status": "PREFLIGHT_PASS",
        "days": days,
        "symbols": results,
    }, indent=2))


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--days", type=int, default=7)

    parser.add_argument("--symbol")
    parser.add_argument("--simulated")
    parser.add_argument("--original")
    parser.add_argument("--diagnostics")
    parser.add_argument("--output")

    args = parser.parse_args()

    if args.preflight:
        if not 1 <= args.days <= 30:
            raise ValueError("Preflight days must be 1-30")

        run_preflight(args.days)
        return

    required = (
        "symbol",
        "simulated",
        "original",
        "diagnostics",
        "output",
    )

    for name in required:
        if not getattr(args, name):
            parser.error(f"--{name} is required")

    if args.symbol not in SYMBOLS:
        raise ValueError("Unsupported instrument")

    simulated = read_csv(args.simulated)
    original = read_csv(args.original)

    if not simulated or not original:
        raise ValueError("Empty trade input")

    with open(args.diagnostics, encoding="utf-8") as file:
        diagnostics = json.load(file)

    tick = D(
        diagnostics[args.symbol]
        ["contract_feasibility"]["fields"]["tickSz"]
    )

    matches = match_trades(
        simulated,
        original,
        tick
    )

    start_ts = min(
        validate_timestamp(row["entry_ts"])
        for _, row in matches
    )

    end_ts = max(
        validate_timestamp(row["exit_ts"])
        for _, row in matches
    )

    events = fetch_funding_history(
        args.symbol,
        start_ts,
        end_ts
    )

    results = merge_trades(
        simulated,
        original,
        events,
        tick
    )

    write_csv(args.output, results)

    report = build_report(
        args.symbol,
        results,
        events
    )

    Path(args.output).with_suffix(".json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
