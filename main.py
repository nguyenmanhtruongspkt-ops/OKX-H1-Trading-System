"""
OKX H1 Manual Scanner
V1.8 + V1.8.1 Contract Metadata Integration

S1/S2/S3 unchanged.
Telegram delivery unchanged.
No trading orders.
"""

import csv
import json
import os
import time

from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

from okx import instruments, candles

from strategies import (
    s1,
    s2,
    s3,
    indicators,
)

from notifications import dispatch

from scanner_preflight_v18 import evaluate

from contract_metadata_v181 import (
    create_snapshot,
    save_snapshot,
)


def contract_spec(symbol):
    url = (
        "https://www.okx.com/api/v5/public/instruments?"
        + urlencode({
            "instType": "SWAP",
            "instId": symbol,
        })
    )

    request = Request(
        url,
        headers={
            "User-Agent": "OKX-H1-Scanner-V181",
            "Accept": "application/json",
        },
    )

    with urlopen(request, timeout=20) as response:
        payload = json.load(response)

    if str(payload.get("code")) != "0":
        raise ValueError(
            "CONTRACT_API_ERROR"
        )

    matches = [
        item
        for item in payload.get("data", [])
        if item.get("instId") == symbol
    ]

    if len(matches) != 1:
        raise ValueError(
            "CONTRACT_NOT_FOUND"
        )

    item = matches[0]

    fields = (
        "instId",
        "ctType",
        "settleCcy",
        "state",
        "tickSz",
        "lotSz",
        "minSz",
        "ctVal",
    )

    return {
        field: item[field]
        for field in fields
    }


def main():
    config = json.loads(
        Path("config.json").read_text(
            encoding="utf-8"
        )
    )

    policy = json.loads(
        Path("scanner_policy_v18.json").read_text(
            encoding="utf-8"
        )
    )

    output = Path("output")
    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    signals = []
    classified = []
    errors = []
    report = []

    contract_data = []

    now_ms = int(time.time() * 1000)

    live = instruments()

    for symbol in config["symbols"]:
        row = {
            "symbol": symbol,
            "strategies": {},
            "status": "UNKNOWN",
        }

        if symbol not in live:
            row["status"] = "UNAVAILABLE"
            row["reason"] = "Contract unavailable"
            report.append(row)
            continue

        try:
            # Contract metadata is mandatory.
            # Do not silently substitute defaults.
            specification = contract_spec(symbol)

            contract_data.append(specification)

            h1 = candles(
                symbol,
                "1H",
                260,
            )

            if len(h1) < 220:
                raise ValueError(
                    "INSUFFICIENT_H1_HISTORY"
                )

            latest = h1.iloc[-1]

            row["status"] = "SCANNED"
            row["h1_bars"] = len(h1)

            row["last_candle_open_utc"] = (
                pd.to_datetime(
                    int(latest.ts),
                    unit="ms",
                    utc=True,
                ).isoformat()
            )

            row["last_candle_close_utc"] = (
                pd.to_datetime(
                    int(latest.ts) + 3600000,
                    unit="ms",
                    utc=True,
                ).isoformat()
            )

            ind = indicators(h1).iloc[-1]

            row["indicators"] = {
                key: round(float(ind[key]), 8)
                for key in (
                    "close",
                    "ema50",
                    "ema200",
                    "atr",
                    "volavg",
                    "volume",
                )
            }

            current_day = pd.to_datetime(
                int(latest.ts),
                unit="ms",
                utc=True,
            ).floor("D")

            bars_since_day = int(
                (
                    int(latest.ts)
                    - int(
                        current_day.timestamp() * 1000
                    )
                ) / 300000
            )

            m5 = candles(
                symbol,
                "5m",
                max(
                    650,
                    bars_since_day + 288 + 20,
                ),
            )

            row["m5_bars"] = len(m5)

            results = []

            found, notes = s1(h1)
            results.append(
                ("S1", found, notes, None)
            )

            found, notes = s2(h1)
            results.append(
                ("S2", found, notes, None)
            )

            found, notes, profile = s3(
                h1,
                m5,
            )

            results.append(
                ("S3", found, notes, profile)
            )

            for name, found, notes, profile in results:
                row["strategies"][name] = {
                    "status": (
                        "SIGNAL"
                        if found
                        else "NO_SETUP"
                    ),
                    "signals": len(found),
                    "reasons": notes,
                    "profile": profile,
                }

                for signal in found:
                    signal["symbol"] = symbol
                    signal["timeframe"] = "1H"

                    signal["id"] = (
                        f"{symbol}:"
                        f"{signal['strategy']}:"
                        f"{signal['setup']}:"
                        f"{signal['direction']}:"
                        f"{signal['candle_ts']}"
                    )

                    age = (
                        now_ms
                        - (
                            signal["candle_ts"]
                            + 3600000
                        )
                    ) / 60000

                    if not (
                        0 <= age
                        <= config["max_signal_age_minutes"]
                    ):
                        row["strategies"][name][
                            "reasons"
                        ].append(
                            "Signal stale, not exported"
                        )
                        continue

                    signals.append(signal)

                    classified.append(
                        evaluate(
                            signal,
                            specification,
                            policy,
                            now_ms,
                        )
                    )

        except Exception as exc:
            row["status"] = "ERROR"
            row["reason"] = type(exc).__name__

            errors.append({
                "symbol": symbol,
                "error": type(exc).__name__,
            })

        report.append(row)

    # Save existing scanner outputs.
    files = {
        "signals.json": signals,
        "classified_signals_v18.json": classified,
        "errors.json": errors,
        "scan_report.json": report,
    }

    for filename, content in files.items():
        (output / filename).write_text(
            json.dumps(
                content,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    with (
        output / "scan_summary.csv"
    ).open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:
        writer = csv.writer(file)

        writer.writerow([
            "symbol",
            "strategy",
            "status",
            "signals",
            "reason",
        ])

        for row in report:
            for name in ("S1", "S2", "S3"):
                strategy = row["strategies"].get(
                    name, {}
                )

                writer.writerow([
                    row["symbol"],
                    name,
                    strategy.get(
                        "status",
                        row["status"],
                    ),
                    strategy.get("signals", 0),
                    "; ".join(
                        strategy.get(
                            "reasons",
                            [row.get("reason", "")],
                        )
                    ),
                ])

    summary = {
        "version": "1.8-scanner",
        "scanned": sum(
            item["status"] == "SCANNED"
            for item in report
        ),
        "signals": len(signals),
        "paper_eligible": sum(
            item["preflight_status"]
            == "PAPER_ELIGIBLE"
            for item in classified
        ),
        "research_only": sum(
            item["preflight_status"]
            == "RESEARCH_ONLY"
            for item in classified
        ),
        "rejected": sum(
            item["preflight_status"]
            == "REJECT"
            for item in classified
        ),
        "errors": errors,
    }

    (
        output / "scanner_v18_summary.json"
    ).write_text(
        json.dumps(
            summary,
            indent=2,
        ),
        encoding="utf-8",
    )

    # New V1.8.1 metadata artifact.
    # Full coverage is required.
    snapshot = create_snapshot(
        contract_data,
        config["symbols"],
    )

    save_snapshot(
        output / "contract_metadata_v181.json",
        snapshot,
    )

    print(
        json.dumps(
            summary,
            indent=2,
        )
    )

    if os.getenv(
        "SEND_TELEGRAM",
        "false",
    ).lower() == "true":
        dispatch(
            [
                item
                for item in classified
                if item["preflight_status"]
                != "REJECT"
            ],
            output,
        )


if __name__ == "__main__":
    main()
