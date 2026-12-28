"""
OKX H1 Trading System
Telegram Notifications V1.8

Backward-compatible with V1.0-V1.7.

Features:
- S1/S2/S3 Telegram formatting
- V1.8 preflight classification
- GitHub Issues duplicate protection
- Fail-closed delivery
- Sanitized error diagnostics
- Telegram connection test

Research and paper trading only.
No real orders.
"""

import os
import json
import hashlib

from pathlib import Path

import requests


API = "https://api.github.com"


STRATEGY_NAMES = {
    "S1": "PRICE ACTION + VOLUME",
    "S2": "SMART MONEY CONCEPTS",
    "S3": "AUCTION MARKET THEORY",
}


# ==========================================================
# 1. TELEGRAM MESSAGE FORMAT
# ==========================================================

def text(signal):
    """
    Format S1/S2/S3 signals.

    Backward-compatible fields:
    - Strategy name
    - Entry
    - SL
    - TP
    - RR
    - Signal ID
    - No order placed.

    V1.8 fields:
    - Preflight status
    - Preflight reason
    - Portfolio confirmation
    """

    strategy = signal["strategy"]

    if strategy not in STRATEGY_NAMES:
        raise ValueError("UNKNOWN_STRATEGY")

    strategy_name = STRATEGY_NAMES[strategy]

    status = signal.get(
        "preflight_status",
        "RESEARCH_ONLY",
    )

    reason = signal.get(
        "preflight_reason",
        "NOT_VALIDATED",
    )

    if status not in (
        "PAPER_ELIGIBLE",
        "RESEARCH_ONLY",
        "REJECT",
    ):
        status = "RESEARCH_ONLY"
        reason = "UNKNOWN_PREFLIGHT_STATUS"

    # Preserve legacy message format.
    lines = [
        (
            f"[{strategy}] {strategy_name}"
            " | PAPER SIGNAL"
        ),
        (
            f"{signal['symbol']} H1"
            f" | {signal['direction']}"
            f" | {signal['setup']}"
        ),
        f"Entry reference: {signal['entry']}",
        f"SL: {signal['stop_loss']}",
        (
            f"TP: {signal['take_profit']}"
            f" | R:R {signal['rr']}"
        ),
        (
            "Candle open (UTC ms): "
            f"{signal['candle_ts']}"
        ),
        f"ID: {signal['id']}",
    ]

    # V1.8 preflight information.
    lines.extend([
        "",
        "V1.8 SCANNER PREFLIGHT",
        f"Status: {status}",
        f"Reason: {reason}",
    ])

    if status == "PAPER_ELIGIBLE":
        lines.extend([
            "",
            "Individual signal preflight: PASS",
            "Portfolio acceptance: NOT CONFIRMED",
            "Funding and liquidation: NOT VALIDATED",
        ])

        for field, label in (
            ("estimated_contracts", "Estimated contracts"),
            ("estimated_risk_usdt", "Estimated risk (USDT)"),
            ("estimated_margin_usdt", "Estimated margin (USDT)"),
        ):
            if field in signal:
                lines.append(
                    f"{label}: {signal[field]}"
                )

    elif status == "RESEARCH_ONLY":
        lines.extend([
            "",
            "Research-only signal.",
            "Not approved for paper execution.",
        ])

    else:
        lines.extend([
            "",
            "Signal rejected by preflight.",
            "Not eligible for paper execution.",
        ])

    # Preserve legacy safety wording.
    lines.extend([
        "",
        "Research alert only. No order placed.",
    ])

    return "\n".join(lines)


# ==========================================================
# 2. SANITIZED ERROR HANDLING
# ==========================================================

def safe_error(exc):
    """
    Never expose:
    - Telegram bot token
    - Request URL
    - Request headers
    - Raw response body
    """

    if isinstance(exc, requests.HTTPError):
        response = exc.response

        status = (
            response.status_code
            if response is not None
            else "unknown"
        )

        reasons = {
            400: "Bad request or invalid chat ID",
            401: "Invalid bot token",
            403: "Bot blocked or insufficient permissions",
            404: "Bot endpoint not found",
            429: "Telegram rate limited",
        }

        return {
            "category": "HTTP",
            "http_status": status,
            "hint": reasons.get(
                status,
                "HTTP request failed",
            ),
        }

    if isinstance(exc, requests.Timeout):
        return {
            "category": "TIMEOUT",
            "hint": (
                "Delivery uncertain; "
                "do not retry automatically"
            ),
        }

    if isinstance(exc, requests.RequestException):
        return {
            "category": "NETWORK",
            "hint": (
                "Network request failed; "
                "delivery may be uncertain"
            ),
        }

    return {
        "category": type(exc).__name__,
        "hint": (
            "Inspect configuration and permissions "
            "without exposing secrets"
        ),
    }


# ==========================================================
# 3. TELEGRAM DELIVERY
# ==========================================================

def telegram(message, bot, chat):
    """
    Send one Telegram message.

    Returns Telegram message_id.
    """

    response = requests.post(
        f"https://api.telegram.org/bot{bot}/sendMessage",
        json={
            "chat_id": chat,
            "text": message,
        },
        timeout=20,
    )

    response.raise_for_status()

    data = response.json()

    if not data.get("ok"):
        raise ValueError("TELEGRAM_NOT_OK")

    return data.get(
        "result", {}
    ).get("message_id")


# ==========================================================
# 4. TELEGRAM CONNECTION TEST
# ==========================================================

def connection_test(out="output"):
    """
    Test Telegram connectivity only.

    Does not scan the market.
    Does not send a trading signal.
    """

    output = Path(out)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    bot = os.getenv("TELEGRAM_BOT_TOKEN")
    chat = os.getenv("TELEGRAM_CHAT_ID")

    result = {
        "mode": "TEST_TELEGRAM",
        "status": "FAILED",
    }

    if not bot or not chat:
        result["diagnostic"] = {
            "category": "CONFIG",
            "hint": (
                "Set TELEGRAM_BOT_TOKEN and "
                "TELEGRAM_CHAT_ID repository secrets"
            ),
        }

    else:
        try:
            message_id = telegram(
                (
                    "OKX H1 SYSTEM TEST\n"
                    "Telegram connection test only.\n"
                    "No trading signal or order."
                ),
                bot,
                chat,
            )

            result = {
                "mode": "TEST_TELEGRAM",
                "status": "SUCCESS",
                "telegram_message_id": message_id,
            }

        except Exception as exc:
            result["diagnostic"] = safe_error(exc)

    (
        output / "telegram_test_report.json"
    ).write_text(
        json.dumps(
            result,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            result,
            indent=2,
        )
    )

    if result["status"] != "SUCCESS":
        raise RuntimeError(
            "Telegram test failed; "
            "inspect telegram_test_report.json"
        )


# ==========================================================
# 5. GITHUB API
# ==========================================================

def github(method, path, token, **kwargs):
    """
    GitHub REST API helper.
    """

    response = requests.request(
        method,
        API + path,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=20,
        **kwargs,
    )

    response.raise_for_status()

    if response.content:
        return response.json()

    return {}


# ==========================================================
# 6. SIGNAL DISPATCH WITH DUPLICATE PROTECTION
# ==========================================================

def dispatch(signals, out):
    """
    Dispatch validated signals to Telegram.

    Uses GitHub Issues as a reservation ledger.

    REJECT signals are never sent.

    Existing signal IDs are not resent.
    """

    required = [
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "GITHUB_TOKEN",
        "GITHUB_REPOSITORY",
    ]

    missing = [
        name
        for name in required
        if not os.getenv(name)
    ]

    if missing:
        raise RuntimeError(
            "Missing environment names: "
            + ",".join(missing)
        )

    bot = os.environ["TELEGRAM_BOT_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]

    token = os.environ["GITHUB_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]

    results = []

    for signal in signals:

        status = signal.get(
            "preflight_status",
            "RESEARCH_ONLY",
        )

        if status not in (
            "PAPER_ELIGIBLE",
            "RESEARCH_ONLY",
        ):
            results.append({
                "id": signal.get("id"),
                "status": "SKIPPED_PREFLIGHT",
            })
            continue

        signal_id = signal["id"]

        title = (
            "OKX-H1-"
            + hashlib.sha256(
                signal_id.encode()
            ).hexdigest()[:24]
        )

        try:
            # --------------------------------------
            # Check existing reservation
            # --------------------------------------

            page = 1
            existing = False

            while True:
                batch = github(
                    "GET",
                    f"/repos/{repo}/issues",
                    token,
                    params={
                        "state": "all",
                        "per_page": 100,
                        "page": page,
                    },
                )

                if any(
                    item.get("title") == title
                    for item in batch
                    if "pull_request" not in item
                ):
                    existing = True
                    break

                if len(batch) < 100:
                    break

                page += 1

                if page > 20:
                    raise RuntimeError(
                        "LEDGER_LIMIT_REACHED"
                    )

            if existing:
                results.append({
                    "id": signal_id,
                    "status": "SKIPPED_RESERVED",
                    "hint": (
                        "Existing GitHub Issue found; "
                        "signal not resent"
                    ),
                })
                continue

            # --------------------------------------
            # Reserve signal before delivery
            # --------------------------------------

            issue = github(
                "POST",
                f"/repos/{repo}/issues",
                token,
                json={
                    "title": title,
                    "body": json.dumps(
                        {
                            "signal_id": signal_id,
                            "status": "RESERVED",
                            "signal": signal,
                        },
                        indent=2,
                    ),
                },
            )

            issue_number = issue["number"]

            # --------------------------------------
            # Send Telegram
            # --------------------------------------

            try:
                message_id = telegram(
                    text(signal),
                    bot,
                    chat,
                )

            except Exception as exc:
                results.append({
                    "id": signal_id,
                    "status": "UNKNOWN_DELIVERY",
                    "issue": issue_number,
                    "diagnostic": safe_error(exc),
                })
                continue

            # --------------------------------------
            # Update GitHub reservation
            # --------------------------------------

            try:
                github(
                    "PATCH",
                    f"/repos/{repo}/issues/{issue_number}",
                    token,
                    json={
                        "state": "closed",
                        "body": json.dumps(
                            {
                                "signal_id": signal_id,
                                "status": "SENT",
                                "telegram_message_id": message_id,
                                "signal": signal,
                            },
                            indent=2,
                        ),
                    },
                )

                delivery_status = "SENT"

            except Exception:
                delivery_status = (
                    "SENT_LEDGER_UPDATE_FAILED"
                )

            results.append({
                "id": signal_id,
                "status": delivery_status,
                "issue": issue_number,
            })

        except Exception as exc:
            results.append({
                "id": signal_id,
                "status": "ERROR",
                "diagnostic": safe_error(exc),
            })

            break

    # ==================================================
    # 7. SAVE DELIVERY REPORT
    # ==================================================

    output = Path(out)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    (
        output / "delivery_report.json"
    ).write_text(
        json.dumps(
            results,
            indent=2,
        ),
        encoding="utf-8",
    )

    if any(
        item["status"] in (
            "ERROR",
            "UNKNOWN_DELIVERY",
            "SENT_LEDGER_UPDATE_FAILED",
        )
        for item in results
    ):
        raise RuntimeError(
            "Delivery requires review; "
            "inspect delivery_report.json "
            "and GitHub Issues"
        )
