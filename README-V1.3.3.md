# OKX H1 Multi-Strategy Backtest V1.3.3 PATCH

**Overlay on your existing V1.3.2 repository. Not standalone.** Keep `backtest.py`, `strategies.py`, `download_history.py`, `main.py`, `notifications.py` and the Telegram workflow unchanged. Add `diagnostics_v133.py`, `instrument_snapshot.py`, `tests/test_diagnostics_v133.py`, replace `.github/workflows/backtest.yml`.

## Run
GitHub Actions > **OKX H1 backtest V1.3.3** > Run workflow. Start with `h1_days=90`, `m5_days=60`. Downloads actual OKX H1 and 5m candles, computes aligned backtests, then writes `output/diagnostics/diagnostics.json`. GitHub artifact also includes the existing per-symbol `backtest_report.json`, `trades.csv`, `download_report.json`, and public `instrument_metadata.json`.

## Improvements
1. 60 days M5 default (versus 14) to increase comparable S1/S2/S3 evaluation window. Five symbols and 60 days M5 require many API calls; 120 minute job timeout, request retries, and pagination are used. If rate-limited, lower `m5_days` to 30 and retry. No synthetic candles.
2. S2 diagnostic counts confirmed pivots, sweeps, CHoCH/displacement, candidate order blocks, retests, and confirmed reaction patterns. These are *event counts*, not unique trade counts, and are diagnostic proxies. Actual S2 strategy code is unchanged.
3. Per-setup performance (win rate, profit factor, expectancy in R before funding, fees) from `trades.csv`.
4. Snapshot OKX contract metadata (`ctVal`, `lotSz`, `minSz`, `tickSz`) and approximate count of trades smaller than minimum contract size. **No contract rounding is applied to PnL.**

## Critical limitations
- **Funding rates are not yet applied**. This patch only identifies funding as a remaining dependency. Funding API history, mark price at settlement, and accurate position contract size must be integrated before calling the result net of funding.
- Strategy functions remain research hypotheses. No live trading, no Telegram send in backtest workflow. No liquidation, portfolio margin, tick-size rounding or realistic order-book fills.
- S2 diagnostic stage counts may differ from S2's final signal function due to the latter's latest-bar retest implementation. Use them to identify bottlenecks, not to claim validated signal quality.
- 60-day M5 aligned window still leaves a limited out-of-sample period. Do not optimize parameters on the same test set.
