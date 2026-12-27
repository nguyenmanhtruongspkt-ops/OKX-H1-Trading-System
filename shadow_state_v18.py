"""
V1.8 Shadow Portfolio State.

Independent from V1.7.
Paper trading only.
"""

import json
from decimal import Decimal
from pathlib import Path


def initial():
    return {
        "version": "1.8-shadow",
        "mode": "PAPER_ONLY",
        "equity": "350",
        "positions": [],
        "seen": [],
        "history": [],
        "run_count": 0,
    }


def validate(state):
    if not isinstance(state, dict):
        raise ValueError("INVALID_STATE")

    if state.get("version") != "1.8-shadow":
        raise ValueError("INVALID_VERSION")

    if state.get("mode") != "PAPER_ONLY":
        raise ValueError("INVALID_MODE")

    for field in ("positions", "seen", "history"):
        if not isinstance(state.get(field), list):
            raise ValueError("INVALID_STATE_LIST")

    equity = Decimal(str(state["equity"]))

    if not equity.is_finite() or equity <= 0:
        raise ValueError("INVALID_EQUITY")

    return state


def load(path, initialize=False):
    path = Path(path)

    if path.exists():
        if initialize:
            raise ValueError(
                "CANNOT_REINITIALIZE_EXISTING_STATE"
            )

        state = json.loads(
            path.read_text(encoding="utf-8")
        )

        return validate(state)

    if not initialize:
        raise FileNotFoundError(
            "SHADOW_STATE_MISSING"
        )

    return initial()


def save(path, state):
    validate(state)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(state, indent=2),
        encoding="utf-8",
    )

    temporary.replace(path)
