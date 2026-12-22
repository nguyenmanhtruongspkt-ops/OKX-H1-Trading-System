# OKX H1 V1.3.2: Backtest Validation Patch

Overlay this patch onto the existing **V1.3.1 repository**. Replace `backtest.py` and `.github/workflows/backtest.yml`; add `tests/test_backtest_v132.py`. Keep existing `download_history.py`, `strategies.py`, Telegram and signal workflow unchanged. Remove old `tests/test_backtest_v13.py` only if it conflicts with new assumptions.

Run GitHub Actions > **OKX H1 backtest V1.3.2** > Run workflow, defaults H1=90 days and M5=14 days. It downloads actual OKX candles, then uses only H1 closes for which a full previous UTC M5 day is present. **All three strategies use the same eligible evaluation window**. Note: 14 days M5 is a small sample; most of the 90 H1 days serve as indicator warmup.

Outputs: `backtest_report.json` and `trades.csv` per symbol; `download_report.json` overall. No Telegram or live orders. In-sample/out-of-sample split is chronological within eligible window. Reports explicitly mark funding, tick/lot rounding, liquidation as NOT INCLUDED.

## Conservative simulation changes
- Entry at next H1 open with adverse slippage.
- If an existing position is stopped/targeted in same bar, stop wins.
- If bar opens beyond a stop, execute at worse opening price (applies to an already open trade); if next entry opens beyond proposed stop, skip invalid entry.
- Gap through target does not assume favorable improvement.
- End-of-dataset trades without complete holding horizon are excluded instead of artificially closed.
- One open simulated position per strategy, not a combined margin-account portfolio.

## Remaining limitations
- **No actual funding-rate series**, so net PnL is before funding. Do not compare with realized perpetual futures performance.
- **No instrument tick/lot-size or contract value rounding**, so quantities are base-asset proxies only; no liquidation/margin model. Obtain OKX instrument metadata and funding history before using results for execution decisions.
- S2 CHoCH/order-block are quantitative proxies. S3 volume profile approximates volume-at-price from M5 typical prices. No proof of strategy edge.
- In-sample/out-of-sample sample sizes may be too small to estimate performance reliably. Expand aligned M5 history in later runs, preferably with caching.
