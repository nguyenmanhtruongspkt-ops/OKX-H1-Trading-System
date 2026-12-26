"""
V1.7 Persistent Paper Portfolio State.
"""

import json

from pathlib import Path


VERSION = "1.7"


def initial():
    return {
        "version": VERSION,
        "mode": "PAPER_ONLY",
        "initial_capital": "350",
        "equity": "350",
        "positions": [],
        "history": [],
        "seen": [],
        "last_market_ts": {},
    }


def validate_state(state):
    if not isinstance(state, dict):
        raise ValueError("INVALID_STATE")

    if state.get("version") != VERSION:
        raise ValueError("INVALID_STATE_VERSION")

    if state.get("mode") != "PAPER_ONLY":
        raise ValueError("INVALID_STATE_MODE")

    for field in (
        "equity",
        "positions",
        "history",
        "seen",
        "last_market_ts",
    ):
        if field not in state:
            raise ValueError(
                f"MISSING_STATE_FIELD:{field}"
            )

    if not isinstance(state["positions"], list):
        raise ValueError("INVALID_POSITIONS")

    if not isinstance(state["history"], list):
        raise ValueError("INVALID_HISTORY")

    if not isinstance(state["seen"], list):
        raise ValueError("INVALID_SEEN_SIGNALS")

    if not isinstance(state["last_market_ts"], dict):
        raise ValueError("INVALID_MARKET_TIMESTAMPS")

    return state


def load(path, initialize=False):
    path = Path(path)

    if path.exists():
        state = json.loads(
            path.read_text(encoding="utf-8")
        )

        return validate_state(state)

    if not initialize:
        raise FileNotFoundError(
            "STATE_MISSING_NO_AUTOMATIC_RESET"
        )

    return initial()


def save(path, state):
    validate_state(state)

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            state,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    temporary.replace(path)
