# OKX H1 Trading System V1.6

Risk & Execution Robustness

Research only. No live orders.

## Objective

Evaluate sensitivity to execution costs
and adverse market conditions.

## Data

Source: V1.3.5C Futures Simulation.

Five instruments:

- BTC-USDT-SWAP
- ETH-USDT-SWAP
- SOL-USDT-SWAP
- BNB-USDT-SWAP
- OKB-USDT-SWAP

## Scenarios

Baseline:
No additional costs.

Moderate:
+2 bps fees
+5 bps slippage

Severe:
+5 bps fees
+15 bps slippage
+20 bps hypothetical exit gap

All costs are incremental to V1.3.5C.

## Execution

GitHub Actions:

OKX V1.6 Risk Robustness

Input:

v135c_run_id

Use the successful V1.3.5C backtest run ID.

## Output

output/v16/report.json

Includes:

- Baseline PnL
- Moderate-stress PnL
- Severe-stress PnL
- Losing trade count
- Results by strategy
- Zero-duration trade count

## Limitations

This is a trade-level sensitivity overlay.

It does not rerun portfolio allocation.

It does not reconstruct historical
intrabar price movements.

Stop-gap penalties are hypothetical
and applied to every trade.

No actual liquidation or execution
fill is modeled.

No live profitability is implied.
