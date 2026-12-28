"""
V1.8.1 Shadow State Store
Phase A: Persistence and Idempotency

No exchange orders.
No portfolio execution.
No automatic state reset.
"""

import hashlib
import json
import os
import tempfile

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.8.1"
INITIAL_EQUITY = "350"


class StateError(RuntimeError):
    pass


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def digest(value):
    return hashlib.sha256(
        canonical(value).encode("utf-8")
    ).hexdigest()


def decimal(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise StateError("INVALID_DECIMAL")

    if not result.is_finite():
        raise StateError("NON_FINITE_DECIMAL")

    return result


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, temporary = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=".shadow-",
        suffix=".tmp",
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(
                json.dumps(
                    value,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                )
            )
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        os.replace(temporary, path)

    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def initial_state():
    state = {
        "version": VERSION,
        "generation": 0,
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "portfolio": {
            "initial_equity_usdt": INITIAL_EQUITY,
            "cash_usdt": INITIAL_EQUITY,
            "equity_usdt": INITIAL_EQUITY,
            "used_margin_usdt": "0",
            "realized_pnl_usdt": "0",
            "positions": [],
        },
        "processed_signal_ids": [],
        "ledger": [],
    }

    return seal(state)


def seal(state):
    body = {
        key: value
        for key, value in state.items()
        if key != "state_hash"
    }

    state["state_hash"] = digest(body)
    return state


def validate(state):
    if not isinstance(state, dict):
        raise StateError("INVALID_STATE_OBJECT")

    required = {
        "version",
        "generation",
        "created_at",
        "updated_at",
        "portfolio",
        "processed_signal_ids",
        "ledger",
        "state_hash",
    }

    if set(state) != required:
        raise StateError("INVALID_STATE_SCHEMA")

    if state["version"] != VERSION:
        raise StateError("STATE_VERSION_MISMATCH")

    if (
        type(state["generation"]) is not int
        or state["generation"] < 0
    ):
        raise StateError("INVALID_GENERATION")

    expected = digest({
        key: value
        for key, value in state.items()
        if key != "state_hash"
    })

    if state["state_hash"] != expected:
        raise StateError("STATE_HASH_MISMATCH")

    portfolio = state["portfolio"]

    if not isinstance(portfolio, dict):
        raise StateError("INVALID_PORTFOLIO")

    if set(portfolio) != {
        "initial_equity_usdt",
        "cash_usdt",
        "equity_usdt",
        "used_margin_usdt",
        "realized_pnl_usdt",
        "positions",
    }:
        raise StateError("INVALID_PORTFOLIO_SCHEMA")

    if portfolio["positions"] != []:
        raise StateError("PHASE_A_POSITIONS_NOT_ALLOWED")

    if decimal(portfolio["initial_equity_usdt"]) != 350:
        raise StateError("INVALID_INITIAL_EQUITY")

    if decimal(portfolio["cash_usdt"]) != 350:
        raise StateError("PHASE_A_CASH_CHANGED")

    if decimal(portfolio["equity_usdt"]) != 350:
        raise StateError("PHASE_A_EQUITY_CHANGED")

    if decimal(portfolio["used_margin_usdt"]) != 0:
        raise StateError("PHASE_A_MARGIN_CHANGED")

    if decimal(portfolio["realized_pnl_usdt"]) != 0:
        raise StateError("PHASE_A_PNL_CHANGED")

    ids = state["processed_signal_ids"]
    ledger = state["ledger"]

    if not isinstance(ids, list) or not isinstance(ledger, list):
        raise StateError("INVALID_LEDGER")

    if any(
        not isinstance(item, str) or not item
        for item in ids
    ):
        raise StateError("INVALID_SIGNAL_ID")

    if len(ids) != len(set(ids)):
        raise StateError("DUPLICATE_SIGNAL_ID")

    if len(ledger) != len(ids):
        raise StateError("LEDGER_LENGTH_MISMATCH")

    ledger_ids = []

    for index, event in enumerate(ledger):
        if not isinstance(event, dict):
            raise StateError("INVALID_LEDGER_EVENT")

        if set(event) != {
            "sequence",
            "event_id",
            "signal_id",
            "strategy",
            "status",
            "timestamp",
            "signal_hash",
        }:
            raise StateError("INVALID_EVENT_SCHEMA")

        if event["sequence"] != index + 1:
            raise StateError("INVALID_EVENT_SEQUENCE")

        if event["event_id"] != digest({
            "signal_id": event["signal_id"],
            "event_type": "SIGNAL_REGISTERED",
        }):
            raise StateError("INVALID_EVENT_ID")

        if event["status"] != "REGISTERED":
            raise StateError("INVALID_EVENT_STATUS")

        if event["strategy"] not in ("S1", "S2", "S3"):
            raise StateError("INVALID_EVENT_STRATEGY")

        if not isinstance(event["signal_hash"], str):
            raise StateError("INVALID_SIGNAL_HASH")

        if len(event["signal_hash"]) != 64:
            raise StateError("INVALID_SIGNAL_HASH")

        ledger_ids.append(event["signal_id"])

    if ledger_ids != ids:
        raise StateError("LEDGER_ID_MISMATCH")

    if state["generation"] != len(ledger):
        raise StateError("GENERATION_LEDGER_MISMATCH")

    return True


def load_state(path):
    path = Path(path)

    if not path.is_file():
        raise StateError("STATE_NOT_FOUND")

    try:
        state = json.loads(
            path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise StateError("STATE_UNREADABLE") from exc

    validate(state)
    return state


def save_state(path, state):
    seal(state)
    validate(state)
    atomic_json(path, state)


def register_signal(state, signal):
    validate(state)

    if not isinstance(signal, dict):
        raise StateError("INVALID_SIGNAL")

    signal_id = signal.get("id")
    strategy = signal.get("strategy")

    if not isinstance(signal_id, str) or not signal_id:
        raise StateError("INVALID_SIGNAL_ID")

    if strategy not in ("S1", "S2", "S3"):
        raise StateError("INVALID_STRATEGY")

    if signal_id in state["processed_signal_ids"]:
        return False

    event = {
        "sequence": len(state["ledger"]) + 1,
        "event_id": digest({
            "signal_id": signal_id,
            "event_type": "SIGNAL_REGISTERED",
        }),
        "signal_id": signal_id,
        "strategy": strategy,
        "status": "REGISTERED",
        "timestamp": utc_now(),
        "signal_hash": digest(signal),
    }

    state["processed_signal_ids"].append(signal_id)
    state["ledger"].append(event)

    state["generation"] += 1
    state["updated_at"] = utc_now()

    seal(state)
    validate(state)

    return True
