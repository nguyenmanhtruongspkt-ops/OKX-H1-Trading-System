# OKX H1 V1.2.1 PATCH (apply over V1.2)

This is an **overlay patch**, not a standalone repository. Upload these files into your existing V1.2 GitHub repository, preserving `.github/workflows/scan.yml`. Replace `notifications.py` and workflow. Add `test_telegram.py` and new tests. Delete old `tests/test_strategies.py` if it remains from V1.0.

## Step 1: Diagnose without trading or creating Issues
Set repository secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Telegram private chat: open bot and send `/start`; for a group, add bot and check send permissions. Go to Actions > OKX H1 manual scan > Run workflow > **TEST_TELEGRAM**. Download artifact `diagnostic-.../telegram_test_report.json`.

If success, expect one message `OKX H1 SYSTEM TEST` in Telegram. If failure, report contains only HTTP status and safe hint; no token, chat ID, URL or raw response. 400 often means invalid chat ID; 401 invalid token; 403 blocked bot or missing permissions; 429 rate limit. Timeout is uncertain.

## Step 2: Scan
Select **SCAN_ONLY** to verify data and strategies; select **SCAN_AND_SEND** only after Telegram test succeeds. The scan sends only fresh signals. GitHub Issues ledger prevents repeated signal IDs; `RESERVED` remains blocked until manually reconciled. Do not delete Issue #1 or force-resend old SOL signal.

## Security and limitations
- No automatic trading, no market order, no backtest, no promise of profitability.
- Telegram test message is deliberately sent only when you explicitly choose TEST_TELEGRAM.
- Issue reservation is at-most-once attempt, not guaranteed delivery. An ambiguous network failure requires manual review. Avoid exposing secrets in logs.
- This patch retains V1.2 strategy logic unchanged; S2 diagnostics and execution realism remain future work.
