# ODA V0.2.2 Gemini free-tier pilot

This patch adds a separate workflow. It does not overwrite ODA V0.1, V0.2, backtest, or Telegram workflows.

## Install
1. In your GitHub repo add `.github/workflows/oda-v022.yml`, `oda/gemini_orchestrator.py`, `tests/test_gemini_orchestrator.py` with identical paths.
2. Ensure repository secret `GEMINI_API_KEY` exists under Settings > Secrets and variables > Actions. Do not paste the key in chat or commit it.
3. Commit to `main` after review. Ensure Settings > Actions > General allows workflow PR creation.
4. Actions > ODA V0.2.2 - Gemini candidate > Run workflow, branch `main`. Select a model listed as **free tier** in your own AI Studio project. Default `gemini-2.5-flash` is only a starting suggestion and may not be available or free for your account.
5. Inspect generated PR, tests and artifact. Do NOT merge before source review, regression backtest and risk verification.

## Limits
- Uses Gemini `generateContent` REST endpoint with secret in request header; no paid-tier fallback.
- The workflow generates exactly two new allowlisted files. This is a V1.3.5B pilot, not an autonomous V2.0 loop.
- Quota errors (429) stop the run. No automatic retry or billing upgrade.
- Free-tier data may be used by the provider to improve services. Never send workplace-confidential code or credentials.
- Prompt filters and simple string checks are not a secure sandbox. AI code still executes in pytest; review the trust boundary before unattended operation.
