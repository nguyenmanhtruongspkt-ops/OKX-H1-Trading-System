"""
V1.8.1 Contract Metadata Tests.
"""

import copy

from datetime import (
    datetime,
    timedelta,
    timezone,
)

import pytest

from contract_metadata_v181 import (
    ContractMetadataError,
    create_snapshot,
    validate_snapshot,
)


def contract(symbol="BTC-USDT-SWAP"):
    return {
        "instId": symbol,
        "ctType": "linear",
        "settleCcy": "USDT",
        "state": "live",
        "tickSz": "0.01",
        "lotSz": "1",
        "minSz": "1",
        "ctVal": "0.01",
    }


def test_valid_snapshot():
    snapshot = create_snapshot(
        [contract()],
        ["BTC-USDT-SWAP"],
    )

    assert validate_snapshot(snapshot)


def test_missing_contract():
    with pytest.raises(ContractMetadataError):
        create_snapshot(
            [],
            ["BTC-USDT-SWAP"],
        )


def test_duplicate_contract():
    with pytest.raises(ContractMetadataError):
        create_snapshot(
            [
                contract(),
                contract(),
            ],
            ["BTC-USDT-SWAP"],
        )


def test_invalid_tick():
    item = contract()
    item["tickSz"] = "0"

    with pytest.raises(ContractMetadataError):
        create_snapshot(
            [item],
            ["BTC-USDT-SWAP"],
        )


def test_non_linear_contract():
    item = contract()
    item["ctType"] = "inverse"

    with pytest.raises(ContractMetadataError):
        create_snapshot(
            [item],
            ["BTC-USDT-SWAP"],
        )


def test_tampered_snapshot():
    snapshot = create_snapshot(
        [contract()],
        ["BTC-USDT-SWAP"],
    )

    tampered = copy.deepcopy(snapshot)

    tampered["contracts"][0]["tickSz"] = "99"

    with pytest.raises(ContractMetadataError):
        validate_snapshot(tampered)


def test_stale_snapshot():
    old = (
        datetime.now(timezone.utc)
        - timedelta(hours=2)
    ).isoformat()

    snapshot = create_snapshot(
        [contract()],
        ["BTC-USDT-SWAP"],
        captured_at=old,
    )

    with pytest.raises(ContractMetadataError):
        validate_snapshot(snapshot)


def test_future_snapshot():
    future = (
        datetime.now(timezone.utc)
        + timedelta(hours=1)
    ).isoformat()

    snapshot = create_snapshot(
        [contract()],
        ["BTC-USDT-SWAP"],
        captured_at=future,
    )

    with pytest.raises(ContractMetadataError):
        validate_snapshot(snapshot)


def test_symbol_mismatch():
    snapshot = create_snapshot(
        [contract()],
        ["BTC-USDT-SWAP"],
    )

    with pytest.raises(ContractMetadataError):
        validate_snapshot(
            snapshot,
            expected_symbols=["ETH-USDT-SWAP"],
        )


def test_multiple_contracts():
    symbols = [
        "BTC-USDT-SWAP",
        "ETH-USDT-SWAP",
    ]

    snapshot = create_snapshot(
        [
            contract(symbol)
            for symbol in symbols
        ],
        symbols,
    )

    assert validate_snapshot(
        snapshot,
        expected_symbols=symbols,
    )
