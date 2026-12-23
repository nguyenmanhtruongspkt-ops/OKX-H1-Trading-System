"""
OKX H1 Futures V1.3.5C
Historical Funding Integration

Research only.
No live orders.
"""

import argparse
import csv
import json
import time
import urllib.parse
import urllib.request

from decimal import Decimal
from pathlib import Path


VERSION = "1.3.5C"

API = (
    "https://www.okx.com"
    "/api/v5/public/funding-rate-history"
)

SYMBOLS = (
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "BNB-USDT-SWAP",
    "OKB-USDT-SWAP",
)


def D(value):
    result = Decimal(str(value))

    if not result.is_finite():
        raise ValueError("Non-finite numeric value")

    return result


def validate_timestamp(value):
    timestamp = int(value)

    if timestamp <= 0:
        raise ValueError("Invalid timestamp")

    # All internal timestamps use milliseconds.
    if timestamp < 10**12:
        raise ValueError(
            "Timestamp must be Unix milliseconds"
        )

    return timestamp


def validate_symbol(symbol):
    if symbol not in SYMBOLS:
        raise ValueError(
            f"Unsupported instrument: {symbol}"
        )


def read_csv(path):
    with open(
        path,
        newline="",
        encoding="utf-8-sig"
    ) as file:
        return list(csv.DictReader(file))


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if not rows:
        raise ValueError("No rows to write")

    with path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()
        writer.writerows(rows)


def fetch_funding_page(symbol, before=None):
    validate_symbol(symbol)

    params = {
        "instId": symbol,
        "limit": "100",
    }

    if before is not None:
        params["before"] = str(before)

    url = API + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "OKX-H1-Research/1.3.5C"
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:
        payload = json.load(response)

    if payload.get("code") != "0":
        raise RuntimeError(
            f"OKX funding API error: {payload}"
        )

    return payload.get("data", [])


def normalize_funding_event(event):
    timestamp = validate_timestamp(
        event["fundingTime"]
    )

    raw_rate = event.get("realizedRate")

    if raw_rate in (None, ""):
        raise ValueError(
            "Missing realized funding rate"
        )

    return {
        "ts": timestamp,
        "rate": D(raw_rate),
    }


def fetch_funding_history(
    symbol,
    start_ts,
    end_ts,
    max_pages=50
):
    """
    Download historical funding events.

    Pagination uses OKX's before cursor.
    The returned dataset must be checked for
    completeness before being used for PnL.
    """

    validate_symbol(symbol)

    start_ts = validate_timestamp(start_ts)
    end_ts = validate_timestamp(end_ts)

    if end_ts <= start_ts:
        raise ValueError("Invalid time range")

    events = {}
    cursor = None
    exhausted = False

    for _ in range(max_pages):
        page = fetch_funding_page(
            symbol,
            before=cursor
        )

        if not page:
            exhausted = True
            break

        timestamps = []

        for raw in page:
            event = normalize_funding_event(raw)

            ts = event["ts"]
            timestamps.append(ts)

            if start_ts < ts <= end_ts:
                events[ts] = event

        oldest = min(timestamps)

        if oldest <= start_ts:
            exhausted = True
            break

        next_cursor = oldest

        if cursor is not None and next_cursor >= cursor:
            raise RuntimeError(
                "Funding pagination did not advance"
            )

        cursor = next_cursor

        time.sleep(0.15)

    return {
        "symbol": symbol,
        "events": sorted(
            events.values(),
            key=lambda item: item["ts"]
        ),
        "history_reached_start": exhausted,
    }


def calculate_funding(
    direction,
    entry_ts,
    exit_ts,
    quantity_base,
    reference_price,
    events
):
    """
    Funding cashflow.

    Positive funding:
      LONG pays
      SHORT receives

    Uses entry price as notional proxy.
    This is an estimate, not exact settlement PnL.
    """

    if direction not in ("LONG", "SHORT"):
        raise ValueError("Invalid direction")

    entry_ts = validate_timestamp(entry_ts)
    exit_ts = validate_timestamp(exit_ts)

    if exit_ts <= entry_ts:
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
        ts = validate_timestamp(event["ts"])

        if ts in seen:
            raise ValueError(
                "Duplicate funding timestamp"
            )

        seen.add(ts)

        if entry_ts < ts <= exit_ts:
            rate = D(event["rate"])

            total -= (
                sign
                * quantity
                * price
                * rate
            )

            count += 1

    return {
        "funding_usdt": total,
        "funding_events": count,
    }


def merge_trades(
    simulated_trades,
    original_trades,
    events
):
    """
    Original and simulated trades must preserve
    identical row ordering.

    Reject mismatched inputs rather than
    silently assigning incorrect timestamps.
    """

    if len(simulated_trades) != len(original_trades):
        raise ValueError(
            "Trade counts differ. "
            "A stable trade ID mapping is required."
        )

    results = []

    for simulated, original in zip(
        simulated_trades,
        original_trades
    ):
        for key in (
            "strategy",
            "setup",
            "direction"
        ):
            if simulated.get(key) != original.get(key):
                raise ValueError(
                    f"Trade alignment mismatch: {key}"
                )

        entry_ts = validate_timestamp(
            original["entry_ts"]
        )

        exit_ts = validate_timestamp(
            original["exit_ts"]
        )

        funding = calculate_funding(
            direction=simulated["direction"],
            entry_ts=entry_ts,
            exit_ts=exit_ts,
            quantity_base=simulated["quantity_base"],
            reference_price=simulated["entry"],
            events=events,
        )

        net_before = D(
            simulated["net_usdt_ex_funding"]
        )

        net_after = (
            net_before + funding["funding_usdt"]
        )

        result = dict(simulated)

        result.update({
            "entry_ts": entry_ts,
            "exit_ts": exit_ts,
            "funding_usdt": str(
                funding["funding_usdt"]
            ),
            "funding_events": funding["funding_events"],
            "net_usdt_incl_funding": str(net_after),
            "funding_method": "ENTRY_NOTIONAL_PROXY",
        })

        results.append(result)

    return results


def build_report(symbol, rows, funding_download):
    before = sum(
        (
            D(row["net_usdt_ex_funding"])
            for row in rows
        ),
        D("0")
    )

    funding_total = sum(
        (
            D(row["funding_usdt"])
            for row in rows
        ),
        D("0")
    )

    after = before + funding_total

    history_complete = funding_download[
        "history_reached_start"
    ]

    return {
        "version": VERSION,
        "symbol": symbol,
        "status": (
            "FUNDING_ESTIMATE_READY"
            if history_complete
            else "FUNDING_DATA_INCOMPLETE"
        ),
        "trades": len(rows),
        "net_before_funding_usdt": str(before),
        "funding_total_usdt": str(funding_total),
        "net_after_funding_usdt": str(after),
        "funding_events_downloaded": len(
            funding_download["events"]
        ),
        "funding_method": "ENTRY_NOTIONAL_PROXY",
        "funding_history_reached_start": history_complete,
        "funding_settlement_exact": False,
        "liquidation": "NOT_MODELED",
        "portfolio_margin": "NOT_MODELED",
        "research_only": True,
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--symbol",
        required=True
    )

    parser.add_argument(
        "--simulated",
        required=True
    )

    parser.add_argument(
        "--original",
        required=True
    )

    parser.add_argument(
        "--output",
        required=True
    )

    args = parser.parse_args()

    validate_symbol(args.symbol)

    simulated = read_csv(args.simulated)
    original = read_csv(args.original)

    if not simulated or not original:
        raise ValueError("Empty trade input")

    timestamps = []

    for trade in original:
        timestamps.extend([
            validate_timestamp(trade["entry_ts"]),
            validate_timestamp(trade["exit_ts"]),
        ])

    start_ts = min(timestamps)
    end_ts = max(timestamps)

    funding_download = fetch_funding_history(
        args.symbol,
        start_ts,
        end_ts
    )

    if not funding_download["history_reached_start"]:
        raise RuntimeError(
            "FUNDING_DATA_INCOMPLETE: "
            "Historical coverage not established"
        )

    results = merge_trades(
        simulated,
        original,
        funding_download["events"]
    )

    write_csv(args.output, results)

    report = build_report(
        args.symbol,
        results,
        funding_download
    )

    report_path = Path(args.output).with_suffix(
        ".json"
    )

    report_path.write_text(
        json.dumps(
            report,
            indent=2
        ),
        encoding="utf-8"
    )

    print(json.dumps(report, indent=2))


if __name__ == "__mainn__":
    main()
