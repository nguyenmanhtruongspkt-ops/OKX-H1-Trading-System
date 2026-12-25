# OKX H1 Trading System V1.5

Unified Walk-Forward Validation

Research only. No live orders.

## Objective

Evaluate the temporal robustness of S1, S2
and S3 using rolling train/test windows.

## Data

Source: V1.3.5C Futures simulation.

Required:

- BTC-USDT-SWAP.csv
- ETH-USDT-SWAP.csv
- SOL-USDT-SWAP.csv
- BNB-USDT-SWAP.csv
- OKB-USDT-SWAP.csv

## Walk-Forward Configuration

Training window: 30 days

Testing window: 10 days

Minimum training trades: 5

Portfolio capital: 350 USDT

Maximum margin: 80% equity

Maximum risk: 2% equity

Maximum simultaneous positions: 3

## Method

1. Build historical training window.
2. Replay S1, S2 and S3 separately.
3. Select the strategy with the highest
   training expectancy.
4. Freeze the selected strategy.
5. Replay it on the next OOS window.
6. Move forward by 10 days.
7. Repeat until the available data ends.

## Execution

GitHub Actions:

OKX V1.5 Unified Walk-Forward

Input:

v135c_run_id

Use the successful V1.3.5C backtest run ID.

## Output

output/v15/report.json

The report includes:

- Selected strategy per window
- Accepted/rejected trades
- OOS PnL
- Maximum drawdown
- Zero-duration trade count
- Data sufficiency status

## Limitations

This is an exploratory candidate-trade
walk-forward replay.

It does not regenerate signals from candles.

It does not optimize PA/VPA, SMC or AMT
signal-generation parameters.

Position sizes are inherited from V1.3.5C.

Equity resets between test windows.

The sum of window PnL is not a compounded
portfolio equity curve.

A full signal-level walk-forward requires
rerunning the backtest and portfolio engine
on separate historical windows.

No live profitability is implied.
