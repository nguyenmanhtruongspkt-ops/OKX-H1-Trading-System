# OKX H1 Multi-Strategy Scanner V1.1

**Manual GitHub Actions workflow. Paper research only. No Telegram messages or orders.**

## Install
Upload the contents of this ZIP to the **root** of your existing GitHub repository, replacing `main.py`, `okx.py`, `strategies.py`, `.github/workflows/scan.yml` and adding the remaining files. In GitHub Actions > OKX H1 manual scan > Run workflow, download `scan-report-<run_id>`.

## Outputs
- `scan_report.json`: per symbol, H1 data count, last closed bar, EMA50/200, ATR, relative volume baseline, and independent S1/S2/S3 status/reasons. S3 includes yesterday UTC profile when available.
- `scan_summary.csv`: quick overview.
- `signals.json`: valid recent signals, if any.
- `errors.json`: technical errors, if any. Empty signals are **not** proof of strategy correctness.

## Caveats
- OKX `history-candles` is paginated in blocks of 100, oldest-cursor `after`; UTC yesterday profile requires 288 continuous completed 5m candles. 5m volume is assigned to typical-price bins: approximation, not exchange volume-at-price.
- S2 CHoCH/order-block definitions are quantitative proxies and not independently validated. S1 thresholds are research assumptions. No historical backtest or live exchange test has been performed here.
- Signal `entry` is a reference close, not guaranteed executable. Contract lot/tick validation, slippage, fees, funding, trade outcome simulation and persistent dedup remain future gates.
- `OKB-USDT-SWAP` is attempted but may not be available. All timestamps UTC.
- If instrument lookup fails, `errors.json` reports the failure, and all symbols are marked unavailable.
- Do not turn on Telegram until persistent idempotency and safe retry are implemented.
