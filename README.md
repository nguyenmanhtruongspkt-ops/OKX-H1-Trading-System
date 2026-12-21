# OKX H1 V1.2 | Independent Telegram paper signals

Three independent streams: S1 PA+volume, S2 SMC, S3 AMT. GitHub Actions is **manual**, no trading orders.

## Upgrade from V1.1
Upload ZIP contents to the root of the existing repository (including hidden `.github/workflows/scan.yml`). **Delete old `tests/test_strategies.py`**, which imports the obsolete `signal()` function. Retain only the V1.2 test files.

## First run (safe)
Actions > OKX H1 manual scan > Run workflow > `send_telegram=false`. Inspect artifact `scan_report.json`, `scan_summary.csv`, `signals.json`, `errors.json`. This mode needs no secrets.

## Enable Telegram
1. In Telegram, create bot using BotFather, add bot to destination chat and find chat ID securely. Never share bot token in chat or commit it.
2. GitHub repository > Settings > Secrets and variables > Actions > New repository secret: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
3. Ensure repository Issues is enabled. Workflow permissions include `issues: write`. In organization-managed repositories, policy may prevent writing Issues.
4. Run workflow with `send_telegram=true`. Only valid, recent signals are sent; no signal means no message.

## Delivery and duplicate protection
For each signal, the bot reserves a unique GitHub Issue **before** sending Telegram. All open/closed issues are checked; the workflow uses a concurrency lock. Repeated runs skip reserved IDs. If Telegram times out, delivery is uncertain: reservation is retained and no automatic retry occurs. Check Telegram and the issue manually. This favors no duplicates over guaranteed delivery. A bot may successfully send but fail to record success; inspect `delivery_report.json` and GitHub Issues.

## Research limitations
- No backtest or verified profitability. `entry` is reference candle close, not guaranteed executable.
- Volume Profile uses a 5m OHLCV approximation, not exchange-level traded volume at price.
- S2 market-structure/OB implementation is a quantitative proxy. S2 diagnostics remain coarse and require a further refinement.
- Current signal filter is 90 minutes from H1 candle close. Signal history in Issues grows over time and this prototype caps issue pagination at 2,000; beyond that it fails closed.
- No fee/funding/slippage model, no exchange tick/lot rounding, no automatic trade execution. Keep in paper mode.
