"""
OKX Shadow V1.8.1
Phase B.2 Validation Runner

Deterministic synthetic validation.

No exchange orders.
No state mutation.
"""

import json
import sys

from decimal import Decimal
from pathlib import Path

from shadow_execution_v181 import simulate

from shadow_state_v181 import atomic_json


CONTRACTS = {
    "BTC-USDT-SWAP": ("0.1", "0.01", "0.01", "0.01"),
    "ETH-USDT-SWAP": ("0.01", "0.01", "0.01", "0.1"),
    "SOL-USDT-SWAP": ("0.01", "0.01", "0.01", "1"),
    "BNB-USDT-SWAP": ("0.01", "1", "1", "0.01"),
    "OKB-USDT-SWAP": ("0.01", "1", "1", "0.01"),
}

def policy():
    return {
        "risk_per_trade": "0.005",
        "max_portfolio_risk": "0.02",
        "max_margin_fraction": "0.8",
        "max_positions": 3,
        "leverage": "3",
        "fee_bps_per_side": "5",
        "slippage_bps": "5",
    }
