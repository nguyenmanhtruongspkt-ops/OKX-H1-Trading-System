# ODA V0.2.3 Gemini Model Discovery

This is a diagnostic-only workflow. It does not create code, branches, PRs, orders or enable billing.

1. Add `.github/workflows/oda-v023.yml`, `oda/gemini_discovery.py`, `tests/test_gemini_discovery.py` at the same paths in your repo.
2. Ensure `GEMINI_API_KEY` exists in GitHub Actions secrets. Commit to `main`.
3. Run Actions > ODA V0.2.3 - Gemini Model Discovery on `main`. **Leave model empty on first run.**
4. Download `oda-v023-<run-id>` artifact and share `gemini_discovery.json` (contains model names only, no API key).
5. Choose a model from the report, independently verify its Free Tier pricing and quotas in Google AI Studio, then rerun with that model ID to probe inference.

A model being listed does not guarantee free pricing or available quota. HTTP 404 can mean an unavailable model; HTTP 403/429 may indicate access or quota restrictions. No paid fallback is enabled.
