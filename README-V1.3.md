# OKX H1 V1.3 Backtest PATCH

Overlay these files on the **existing V1.2.1 repository**. This patch adds a separate manual `OKX H1 backtest V1.3` workflow. It does **not** modify Telegram, `main.py`, or existing strategy rules.

## Prepare data
Provide genuine historical confirmed OKX H1 candles as `data/BTC-USDT-SWAP_H1.csv` and optionally M5 candles as `data/BTC-USDT-SWAP_5m.csv`. Columns `ts,open,high,low,close,volume`, UTC opening timestamp in milliseconds. Minimum 252 H1 candles; prefer 1000+ for meaningful evaluation. Use OKX official market history API or an independently audited dataset. Do not include synthetic OHLCV unless explicitly testing the software. S3 requires complete prior UTC day of 5m candles and is omitted without M5.

## Run
Actions > OKX H1 backtest V1.3 > Run workflow. Download `backtest-...` artifact containing `trades.csv` and `backtest_report.json` for each symbol. This is an **offline backtest**, no exchange requests, no Telegram messages, no order execution.

## Model and limitations
- Each signal evaluated using only historical bars available at that close. Next H1 open entry with adverse assumed slippage (default 2 bps per side). Default taker fee assumption 5 bps per side; **verify actual OKX fee tier**. Funding is **NOT INCLUDED** (explicitly null in trades), so results are incomplete for perpetuals.
- Conservative same-candle TP/SL ambiguity: stop wins. Stop gap execution and liquidation are not modeled. No partial fills, leverage, exchange contract sizing, tick sizes or market impact.
- Signals of each strategy are independent; one open simulated position per strategy, fixed 0.5% of 350 USDT initial capital at risk before fees. Reports separate 70% earlier in-sample and 30% later out-of-sample. No optimization or walk-forward yet.
- S3 profile approximates traded volume by allocating each 5m candle volume to a typical-price bin. S2 CHoCH and order-block are algorithmic proxies. The original V1.2 strategy thresholds are hypotheses, not validated advantages.
- **Important research limitation**: each strategy function is re-run on expanding H1 history; S3 also uses only completed M5 bars, but a previous UTC-day profile must exist. A signal generated at a close may be missed by a scan run later. Historical exchange data quality must be audited.
- `profit_factor=null` when no losses; `win_rate=null` for zero trades. Never interpret missing values as positive results.
