# OKX H1 V1.3.5 enhanced futures feasibility overlay

This is an **add-on**, not a replacement for `backtest.py`, `strategies.py`, or the Telegram workflow. No live orders.

## Install
Copy `futures_v135.py` into the repo root and `tests/test_futures_v135.py` into `tests/`.

## Run
After V1.3.4 has produced `output/backtest/<SYMBOL>/trades.csv` and `output/diagnostics.json` (adjust diagnostics path to your actual V1.3.3 output):

```
python futures_v135.py --trades output/backtest/BTC-USDT-SWAP/trades.csv --diagnostics output/diagnostics.json --symbol BTC-USDT-SWAP --output output/v135/BTC-USDT-SWAP.csv
```

Optional: `--funding data/BTC-USDT-SWAP_funding.csv` with columns `ts,rate`, timestamps in UTC milliseconds, decimal signed funding rate. **Never fabricate funding**. Funding estimate uses entry price, not actual historical funding mark price.

Default simulation assumptions: 350 USDT, 0.5% risk per trade, 3x leverage. Contract counts rounded down to lot size, below-minimum orders and excessive initial margin flagged. Tick mismatch flagged, not automatically corrected. This is a single-trade feasibility filter, NOT a complete portfolio or liquidation simulator.

Output: enriched CSV and adjacent JSON limitations report. No after-funding performance claim when historical funding is absent.

## Gate before V1.4
Add authentic historical funding mark prices, margin maintenance and liquidation schedule, portfolio netting, equity evolution, and a verified tick-aligned execution engine. Continue paper research only.
