# OKX H1 V1.3.1: Automated Historical Downloader PATCH

Overlay this patch onto the existing **V1.3 repository**, preserving `backtest.py`, `strategies.py`, `main.py`, `notifications.py`, and your Telegram workflow. Replace `.github/workflows/backtest.yml`; add `download_history.py`, `tests/test_download_history.py` and this README. Remove obsolete `tests/test_strategies.py` if still present.

## Run
GitHub > Actions > OKX H1 backtest V1.3.1 > Run workflow. Defaults: 90 days H1 and 14 days M5. Downloads public OKX confirmed candles with `history-candles`, paginates using `after`, checks continuous timestamps, and saves temporary CSV. Backtest runs offline against these files and exports artifacts.

## Important scope
- H1 covers 90 days; M5 covers 14 days **only**, so S3 can be assessed only where prior-day 5m history exists. Do not compare S3's trade count with S1/S2 without aligning observation periods.
- Requesting 180 days of M5 for five symbols requires many pages and may exceed workflow runtime/rate limits. Begin with defaults, then expand with caching and incremental downloads.
- The downloader does not fabricate data, and skips unavailable USDT-settled swaps. Any incomplete series is rejected for that timeframe and logged in `download_report.json`.
- Backtest still excludes funding and actual exchange contract sizing, and uses assumed fees/slippage. It is research only, not a verified performance claim.
- GitHub Actions workflow is manual, separate from Telegram and cannot place orders.
