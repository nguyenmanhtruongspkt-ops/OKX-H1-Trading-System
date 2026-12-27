# OKX H1 Trading System V1.8

## Forward Execution Accuracy

Status: Research / Paper Trading Only

No live orders.

## 1. Objective

Improve the execution accuracy of the
existing V1.7 Paper Trading system.

V1.7 remains unchanged.

V1.8 introduces an independent
execution replay engine.

## 2. Features

- M1 candle execution replay
- Stop Loss and Take Profit monitoring
- Conservative SL-first execution
- Opening gap handling
- Hypothetical execution slippage
- Trading fee accounting
- Funding ledger accounting
- Equity tracking
- Drawdown tracking
- Duplicate candle protection
- Duplicate funding protection

## 3. Input Files

### Portfolio

A V1.7 paper portfolio JSON.

Required fields:

- equity
- positions
- history
- mode

Each position requires:

- id
- symbol
- direction
- quantity_base
- entry_fill
- sl
- tp
- opened_ms

### M1 Candles

JSON dictionary keyed by symbol.

Each candle requires:

- ts
- open
- high
- low
- close

Timestamp must be UTC milliseconds.

The timestamp represents the opening
time of the M1 candle.

### Funding

JSON array containing:

- id
- ts
- rate
- mark_price

Funding data must be externally supplied.

No funding values are invented.

## 4. Execution Assumptions

When both SL and TP are touched
within the same M1 candle:

Stop Loss takes priority.

If the candle opens beyond SL or TP:

The opening price is used.

Execution fees and slippage are
hypothetical research assumptions.

## 5. Running Unit Tests

Execute:

python -m pytest -q test_execution_v18.py

Or run GitHub Actions:

OKX V1.8 Execution Validation

## 6. Replay Execution

Example:

python execution_v18.py \
  --state portfolio.json \
  --candles candles.json \
  --funding funding.json \
  --config config_v18.json \
  --output output/v18

## 7. Outputs

output/v18/portfolio_v18.json

output/v18/report_v18.json

These files are separate from V1.7.

Do not overwrite V1.7 portfolio state.

## 8. Limitations

- No live trading
- No real exchange order execution
- No automatic OKX M1 ingestion
- No automatic funding ingestion
- No liquidation simulation
- No order book reconstruction
- No real fill verification
- No continuous market monitoring

Drawdown is calculated from recorded
equity changes, not a complete
mark-to-market equity curve.

## 9. Validation

Unit tests use synthetic market data.

Passing tests confirms selected
software behaviors only.

It does not establish strategy
profitability or live execution accuracy.

## 10. Version Policy

V1.7 remains the validated baseline.

V1.8 is an independent research module.

Do not modify V1.7 to run V1.8.
