# OKX H1 V1.3.4: Backtest Audit (read-only)

This is a **non-destructive audit overlay** for V1.3.3. It does not modify `backtest.py`, `strategies.py`, `download_history.py`, or Telegram.

## Install
Copy `audit_v134.py` to repository root. Keep existing V1.3.3 workflow. After backtest artifacts have been generated, add a step (before upload-artifact):

```yaml
- name: Audit V1.3.4 artifacts
  if: always()
  run: python audit_v134.py --input output/backtest --output output/audit_v134.json
```

**Important:** Verify the actual output directory from the existing workflow; change `--input` if necessary. Upload `output/audit_v134.json` with your other artifacts. The audit exits nonzero for data blockers, not for known model limitations.

For local review: `python audit_v134.py --input PATH_TO_EXTRACTED_REPORTS --output audit_v134.json`.

## Coverage
- Checks timestamp order, trade direction and bracket prices, numeric validity, possible overlapping positions per strategy, report assumptions, and missing inputs.
- Clearly flags missing funding, contract rounding, liquidation, and unresolved source-code checks.
- **Does not certify** look-ahead avoidance, volume profile implementation, split leakage, exchange execution realism or profitable strategy behavior. These require the actual source code and deterministic candle fixtures.

## Acceptance gate
1. No BLOCKER findings on all five instruments.
2. Review every POSITION_OVERLAP finding against intended position policy.
3. Obtain source code for `strategies.py` and `backtest.py`, add time-shift invariance and same-bar SL/TP fixture tests.
4. Keep status RESEARCH_ONLY until source audit and futures execution realism pass.
