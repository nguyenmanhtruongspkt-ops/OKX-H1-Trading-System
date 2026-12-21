# OKX H1 Multi-Strategy Signal System V1 prototype

**Research / paper signals only. No order execution.** Three independent strategy streams: S1 PA+volume (pullback, breakout), S2 sweep/CHoCH/retest, S3 value rejection/acceptance.

## Run
1. Create a GitHub repository, upload this folder's contents.
2. Actions > OKX H1 manual scan > Run workflow; leave `send_telegram=false`.
3. Download `signals-<run_id>` artifact and review `signals.json`, `errors.json`.
4. Local: `pip install -r requirements.txt && pytest -q && python main.py`.

## Important limitations / next development gates
- **Telegram intentionally fail-closed**. Never enable until persistent cross-run dedup (e.g. external DB or GitHub issue-based idempotency), retry semantics, and signal lifecycle are tested. Secrets `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` must never be committed.
- Strategy rules are **unvalidated research hypotheses**, not backtested or profitable. S2 CHoCH and order block are explicit proxies. S3 profile is approximate and 5m data may not cover previous UTC day; if so S3 returns no signal. Expand paginated historical data before using S3.
- H1 history limited to one API page; EMA200 warm-up is approximate. Backtest must use more history, walk-forward, funding, fees, slippage, and conservative same-bar execution.
- Signals assume reference entry at last closed candle, not executable fill. Add tick size and contract sizing from instruments before live use.
- H1 timestamps represent candle OPEN, not close. UTC previous day profile must not leak future bars.
- No guarantee of 5 symbols being listed; unavailable swaps are skipped and logged.
- Workflow is manual only, not a scheduler. No actual Telegram message is sent in this version.
