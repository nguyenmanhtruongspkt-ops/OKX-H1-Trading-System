# OKX H1 V1.8 Market Integration

## Status

Research and paper trading only.

No real orders.
No trading API credentials.

## Objective

Integrate public OKX market data
with the V1.8 execution replay engine.

Preserve V1.7 and V1.8 baseline files.

## Components

1. market_integration_v18.py
2. tests/test_market_integration_v18.py
3. .github/workflows/market_integration_v18.yml

## Market Data

Source: OKX Public API.

M1 candles:

GET /api/v5/market/candles

Funding history:

GET /api/v5/public/funding-rate-history

## Data Quality

The system checks:

- Confirmed M1 candles
- Valid OHLC
- Correct timestamp alignment
- Missing candles
- Conflicting duplicate candles
- Maximum data window
- Supported instruments
- Paper-only portfolio

## Portfolio Input

The workflow downloads a V1.7 artifact.

Required file:

portfolio.json

The portfolio is used as a copy.

V1.7 state is not overwritten.

## Execution

GitHub Actions:

OKX V1.8 Market Integration

Input:

v17_run_id

Use a successful V1.7 monitor Run ID.

## Outputs

output/v18_market/candles.json

output/v18_market/funding_unpriced.json

output/v18_market/quality.json

When replay is permitted:

output/v18_market/funding.json

output/v18_market/config_runtime.json

output/v18_replay/portfolio_v18.json

output/v18_replay/report_v18.json

## Funding Safety

Funding history may not provide
a verified mark price for each
funding timestamp.

When an unpriced funding event exists,
the system stops replay.

It does not invent mark prices.

## Limitations

- No live trading
- No continuous monitoring
- No automatic historical pagination
- Maximum requested window: 180 minutes
- No liquidation simulation
- No order book reconstruction
- No actual execution fills
- No complete mark-to-market drawdown

The system is not evidence
of strategy profitability.

## Validation

Unit tests use synthetic data.

A successful unit test does not
prove that live OKX integration
is fully validated.

## Version Policy

V1.7 remains unchanged.

V1.8 Execution Accuracy remains unchanged.

Market Integration is an
independent extension.
