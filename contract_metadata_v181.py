"""
OKX V1.8.1 Contract Metadata Artifact

Responsibilities:
- Build contract metadata snapshot
- Validate contract specifications
- Verify snapshot integrity
- Prevent stale or incomplete metadata

No trading orders.
No exchange credentials.
"""

import hashlib
import json

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


VERSION = "1.8.1"
MAX_CAPTURE_AGE_SECONDS = 900


class ContractMetadataError(ValueError):
    pass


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


def D(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ContractMetadataError(
            "INVALID_CONTRACT_NUMBER"
        )

    if not result.is_finite():
        raise ContractMetadataError(
            "NON_FINITE_CONTRACT_NUMBER"
        )

    return result


def validate_contract(contract):
    if not isinstance(contract, dict):
        raise ContractMetadataError(
            "INVALID_CONTRACT_OBJECT"
        )

    required = (
        "instId",
        "ctType",
        "settleCcy",
        "state",
        "tickSz",
        "lotSz",
        "minSz",
        "ctVal",
    )

    for field in required:
        if field not in contract:
            raise ContractMetadataError(
                "MISSING_CONTRACT_FIELD_" + field
            )

    symbol = contract["instId"]

    if (
        not isinstance(symbol, str)
        or not symbol.endswith("-USDT-SWAP")
    ):
        raise ContractMetadataError(
            "INVALID_CONTRACT_SYMBOL"
        )

    if contract["ctType"] != "linear":
        raise ContractMetadataError(
            "NON_LINEAR_CONTRACT"
        )

    if contract["settleCcy"] != "USDT":
        raise ContractMetadataError(
            "INVALID_SETTLEMENT_CURRENCY"
        )

    if contract["state"] != "live":
        raise ContractMetadataError(
            "CONTRACT_NOT_LIVE"
        )

    for field in (
        "tickSz",
        "lotSz",
        "minSz",
        "ctVal",
    ):
        if D(contract[field]) <= 0:
            raise ContractMetadataError(
                "INVALID_CONTRACT_FIELD_" + field
            )

    return True


def create_snapshot(
    contracts,
    symbols,
    captured_at=None,
):
    if not isinstance(contracts, list):
        raise ContractMetadataError(
            "INVALID_CONTRACT_LIST"
        )

    if not isinstance(symbols, list):
        raise ContractMetadataError(
            "INVALID_SYMBOL_LIST"
        )

    if len(symbols) != len(set(symbols)):
        raise ContractMetadataError(
            "DUPLICATE_REQUESTED_SYMBOL"
        )

    contract_map = {}

    for contract in contracts:
        validate_contract(contract)

        symbol = contract["instId"]

        if symbol in contract_map:
            raise ContractMetadataError(
                "DUPLICATE_CONTRACT"
            )

        contract_map[symbol] = contract

    if set(contract_map) != set(symbols):
        raise ContractMetadataError(
            "CONTRACT_COVERAGE_MISMATCH"
        )

    if captured_at is None:
        captured_at = datetime.now(
            timezone.utc
        ).isoformat()

    snapshot = {
        "version": VERSION,
        "source": "OKX_PUBLIC_INSTRUMENTS",
        "captured_at": captured_at,
        "symbols": sorted(symbols),
        "contracts": [
            contract_map[symbol]
            for symbol in sorted(symbols)
        ],
    }

    snapshot["snapshot_hash"] = digest(snapshot)

    return snapshot


def validate_snapshot(
    snapshot,
    expected_symbols=None,
    max_age_seconds=MAX_CAPTURE_AGE_SECONDS,
    now=None,
):
    if not isinstance(snapshot, dict):
        raise ContractMetadataError(
            "INVALID_SNAPSHOT"
        )

    required = {
        "version",
        "source",
        "captured_at",
        "symbols",
        "contracts",
        "snapshot_hash",
    }

    if set(snapshot) != required:
        raise ContractMetadataError(
            "INVALID_SNAPSHOT_SCHEMA"
        )

    if snapshot["version"] != VERSION:
        raise ContractMetadataError(
            "SNAPSHOT_VERSION_MISMATCH"
        )

    if snapshot["source"] != "OKX_PUBLIC_INSTRUMENTS":
        raise ContractMetadataError(
            "UNTRUSTED_METADATA_SOURCE"
        )

    body = {
        key: value
        for key, value in snapshot.items()
        if key != "snapshot_hash"
    }

    if digest(body) != snapshot["snapshot_hash"]:
        raise ContractMetadataError(
            "SNAPSHOT_HASH_MISMATCH"
        )

    symbols = snapshot["symbols"]
    contracts = snapshot["contracts"]

    if not isinstance(symbols, list):
        raise ContractMetadataError(
            "INVALID_SYMBOLS"
        )

    if len(symbols) != len(set(symbols)):
        raise ContractMetadataError(
            "DUPLICATE_SYMBOLS"
        )

    if not isinstance(contracts, list):
        raise ContractMetadataError(
            "INVALID_CONTRACTS"
        )

    found = set()

    for contract in contracts:
        validate_contract(contract)

        symbol = contract["instId"]

        if symbol in found:
            raise ContractMetadataError(
                "DUPLICATE_CONTRACT"
            )

        found.add(symbol)

    if found != set(symbols):
        raise ContractMetadataError(
            "CONTRACT_COVERAGE_MISMATCH"
        )

    if expected_symbols is not None:
        if set(symbols) != set(expected_symbols):
            raise ContractMetadataError(
                "EXPECTED_SYMBOLS_MISMATCH"
            )

    try:
        captured = datetime.fromisoformat(
            snapshot["captured_at"]
        )
    except (TypeError, ValueError):
        raise ContractMetadataError(
            "INVALID_CAPTURE_TIMESTAMP"
        )

    if captured.tzinfo is None:
        raise ContractMetadataError(
            "NAIVE_CAPTURE_TIMESTAMP"
        )

    if now is None:
        now = datetime.now(timezone.utc)

    age = (now - captured).total_seconds()

    if age < -60:
        raise ContractMetadataError(
            "CAPTURE_TIMESTAMP_IN_FUTURE"
        )

    if age > max_age_seconds:
        raise ContractMetadataError(
            "STALE_CONTRACT_METADATA"
        )

    return True


def save_snapshot(path, snapshot):
    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_text(
        json.dumps(
            snapshot,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )


def load_snapshot(
    path,
    expected_symbols=None,
    max_age_seconds=MAX_CAPTURE_AGE_SECONDS,
):
    path = Path(path)

    if not path.is_file():
        raise ContractMetadataError(
            "CONTRACT_METADATA_NOT_FOUND"
        )

    try:
        snapshot = json.loads(
            path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise ContractMetadataError(
            "CONTRACT_METADATA_UNREADABLE"
        ) from exc

    validate_snapshot(
        snapshot,
        expected_symbols=expected_symbols,
        max_age_seconds=max_age_seconds,
    )

    return snapshot
