# OKX H1 Trading System V1.4

Unified Strategy Research Release

Research only. No live orders.

## 1. Objective

Evaluate S1, S2 and S3 using completed
V1.3.5D portfolio simulation results.

The research workflow combines:

A. Strategy Performance Audit
B. In-Sample Strategy Selection
C. Out-of-Sample Evaluation

## 2. Strategies

S1: Price Action and Volume Price Analysis

S2: Smart Money Concepts

S3: Auction Market Theory

## 3. Data Source

V1.3.5D Portfolio Integration artifact.

Required input:

decisions.csv

The file must contain:

- symbol
- strategy
- decision
- reason
- entry_ts
- exit_ts
- pnl_usdt

## 4. Research Configuration

Initial in-sample fraction: 70%

Initial out-of-sample fraction: 30%

Minimum accepted in-sample trades: 15

Candidate sets:

- S1
- S2
- S3
- S1 + S2
- S1 + S3
- S2 + S3
- S1 + S2 + S3

## 5. Execution

GitHub Actions:

OKX V1.4 Unified Research

Enter the successful V1.3.5D
Portfolio Integration run ID.

Do not use the V1.3.5C run ID.

## 6. Output

output/v14/report.json

The report contains:

- Overall strategy audit
- Performance by strategy
- Performance by instrument
- In-sample results
- Selected strategy combination
- Out-of-sample results
- Research limitations

## 7. Validation Rules

The workflow must:

- Reject invalid trade records
- Reject duplicate trade identifiers
- Preserve zero-duration trades
- Separate IS and OOS chronologically
- Exclude trades crossing the split boundary
  from the IS selection sample
- Select candidates using IS only
- Never use OOS results for parameter selection

## 8. Important Limitations

This release evaluates strategy inclusion
filters on previously executed trades.

It does not optimize S1, S2 or S3
signal-generation parameters.

Changing the selected strategies can change
portfolio capital allocation and rejected
trade decisions.

Therefore, filtered historical PnL is not
equivalent to a newly executed portfolio
backtest.

Actual parameter optimization requires
rerunning the signal engine and portfolio
simulation on separate IS and OOS candles.

No live profitability is implied.

## 9. Acceptance

V1.4 passes its initial research stage when:

- Unit tests pass
- Artifact loads successfully
- Strategy audit is generated
- IS/OOS separation is valid
- Research limitations are reported

This is not approval for live trading.
