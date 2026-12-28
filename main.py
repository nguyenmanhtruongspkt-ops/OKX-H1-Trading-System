"""
OKX H1 Manual Scanner
V1.8 Scanner Integration

S1/S2/S3 strategy logic remains unchanged.
"""

import json
import os
import time
import csv

from pathlib import Path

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
    output.mkdir(exist_ok=True)

    signals = []
    classified = []
    errors = []
    report = []

    now_ms = int(time.time() * 1000)

    try:
        live = instruments()
    except Exception as exc:
        live = set()
        errors.append(
            "Instrument discovery failed: "
            + type(exc).__name__
        )

    # Read-only contract metadata.
    # This lookup is deliberately separate
    # from the original scanner strategy logic.
    from urllib.request import Request, urlopen
    from urllib.parse import urlencode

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
                "User-Agent": "OKX-H1-Scanner-V18"
            },
        )

        with urlopen(request, timeout=20) as response:
            payload = json.load(response)

        if str(payload.get("code")) != "0":
            raise ValueError("CONTRACT_API_ERROR")

        matches = [
            item
            for item in payload.get("data", [])
            if item.get("instId") == symbol
        ]

        if len(matches) != 1:
            raise ValueError("CONTRACT_NOT_FOUND")

        return matches[0]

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
            h1 = candles(symbol, "1H", 260)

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
                    - int(current_day.timestamp() * 1000)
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

            a, notes = s1(h1)
            results.append(("S1", a, notes, None))

            a, notes = s2(h1)
            results.append(("S2", a, notes, None))

            a, notes, profile = s3(h1, m5)
            results.append(
                ("S3", a, notes, profile)
            )

            try:
                specification = contract_spec(symbol)
            except Exception:
                specification = None

            for name, found, notes, profile in results:
                row["strategies"][name] = {
                    "status": (
                        "SIGNAL" if found else "NO_SETUP"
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
                        - (signal["candle_ts"] + 3600000)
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

                    result = evaluate(
                        signal,
                        specification,
                        policy,
                        now_ms,
                    )

                    classified.append(result)

        except Exception as exc:
            row["status"] = "ERROR"
            row["reason"] = type(exc).__name__

            errors.append({
                "symbol": symbol,
                "error": type(exc).__name__,
            })

        report.append(row)

    # Preserve original scanner output.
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

    (output / "scanner_v18_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2))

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
