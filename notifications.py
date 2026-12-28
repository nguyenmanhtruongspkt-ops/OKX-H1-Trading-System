"""
OKX H1 Telegram Notifications V1.8.

Fail-closed delivery.
GitHub Issues signal reservation.
Sanitized diagnostics.
No trading orders.
"""

import os
import json
import hashlib

from pathlib import Path

import requests


API = "https://api.github.com"


def text(signal):
    names = {
        "S1": "PRICE ACTION + VOLUME",
        "S2": "SMART MONEY CONCEPTS",
        "S3": "AUCTION MARKET THEORY",
    }

    strategy = signal["strategy"]

    status = signal.get(
        "preflight_status",
        "RESEARCH_ONLY",
    )

    reason = signal.get(
        "preflight_reason",
        "NOT_VALIDATED",
    )

    lines = [
        f"[{strategy}] {names[strategy]}",
        "OKX H1 | RESEARCH ALERT",
        "",
        f"Symbol: {signal['symbol']}",
        f"Direction: {signal['direction']}",
        f"Setup: {signal['setup']}",
        "",
        f"Entry reference: {signal['entry']}",
        f"Stop Loss: {signal['stop_loss']}",
        f"Take Profit: {signal['take_profit']}",
        f"R:R: {signal['rr']}",
        "",
        f"Preflight: {status}",
        f"Reason: {reason}",
    ]

    if status == "PAPER_ELIGIBLE":
        lines.extend([
            "",
            "Individual preflight passed.",
            "Portfolio acceptance NOT confirmed.",
            "No order placed.",
            "Funding/liquidation not validated.",
        ])

    else:
        lines.extend([
            "",
            "Research only.",
            "Not eligible for paper execution.",
        ])

    lines.extend([
        "",
        f"Signal ID: {signal['id']}",
        "No live order placed.",
    ])

    return "\n".join(lines)


def safe_error(exc):
    if isinstance(exc, requests.HTTPError):
        response = exc.response

        status = (
            response.status_code
            if response is not None
            else "unknown"
        )

        return {
            "category": "HTTP",
            "http_status": status,
            "hint": "Check Telegram/GitHub permissions",
        }

    if isinstance(exc, requests.Timeout):
        return {
            "category": "TIMEOUT",
            "hint": "Delivery uncertain; do not retry automatically",
        }

    if isinstance(exc, requests.RequestException):
        return {
            "category": "NETWORK",
            "hint": "Network request failed",
        }

    return {
        "category": type(exc).__name__,
        "hint": "Inspect configuration safely",
    }


def telegram(message, bot, chat):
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


def connection_test(out="output"):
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
            "hint": "Missing Telegram repository secrets",
        }

    else:
        try:
            message_id = telegram(
                "OKX H1 SYSTEM TEST\n"
                "Telegram connection test only.\n"
                "No trading signal or order.",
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
        json.dumps(result, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(result, indent=2))

    if result["status"] != "SUCCESS":
        raise RuntimeError(
            "TELEGRAM_TEST_FAILED"
        )


def github(method, path, token, **kwargs):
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


def dispatch(signals, out):
    required = [
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "GITHUB_TOKEN",
        "GITHUB_REPOSITORY",
    ]

    missing = [
        key
        for key in required
        if not os.getenv(key)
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
        if signal.get("preflight_status") not in (
            "PAPER_ELIGIBLE",
            "RESEARCH_ONLY",
        ):
            results.append({
                "id": signal.get("id"),
                "status": "SKIPPED_PREFLIGHT",
            })
            continue

        title = (
            "OKX-H1-"
            + hashlib.sha256(
                signal["id"].encode()
            ).hexdigest()[:24]
        )

        try:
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
                    "id": signal["id"],
                    "status": "SKIPPED_RESERVED",
                })
                continue

            issue = github(
                "POST",
                f"/repos/{repo}/issues",
                token,
                json={
                    "title": title,
                    "body": json.dumps({
                        "signal_id": signal["id"],
                        "status": "RESERVED",
                        "signal": signal,
                    }, indent=2),
                },
            )

            issue_number = issue["number"]

            try:
                message_id = telegram(
                    text(signal),
                    bot,
                    chat,
                )

            except Exception as exc:
                results.append({
                    "id": signal["id"],
                    "status": "UNKNOWN_DELIVERY",
                    "issue": issue_number,
                    "diagnostic": safe_error(exc),
                })
                continue

            try:
                github(
                    "PATCH",
                    f"/repos/{repo}/issues/{issue_number}",
                    token,
                    json={
                        "state": "closed",
                        "body": json.dumps({
                            "signal_id": signal["id"],
                            "status": "SENT",
                            "telegram_message_id": message_id,
                        }, indent=2),
                    },
                )

                status = "SENT"

            except Exception:
                status = "SENT_LEDGER_UPDATE_FAILED"

            results.append({
                "id": signal["id"],
                "status": status,
                "issue": issue_number,
            })

        except Exception as exc:
            results.append({
                "id": signal["id"],
                "status": "ERROR",
                "diagnostic": safe_error(exc),
            })
            break

    output = Path(out)

    output.mkdir(
        parents=True,
        exist_ok=True,
    )

    (
        output / "delivery_report.json"
    ).write_text(
        json.dumps(results, indent=2),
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
            "DELIVERY_REQUIRES_REVIEW"
        )
