# V1.3.4 regression tests

Copy `tests/test_v134_invariants.py` into the existing repository. Do not overwrite `backtest.py` or `strategies.py`.

Run `python -m pytest -q tests/test_v134_invariants.py` or the existing workflow's `python -m pytest -q` step.

The tests verify prefix invariance of S1/S2, M5 cutoff passed into S3 by the backtest detector, UTC-day profile isolation, same-bar SL/TP priority, stop-gap execution, and fee effects.

Limitations: these tests do NOT prove S2 event-order correctness for all inputs, portfolio-level position limits, split leakage avoidance, tick/lot rounding, funding, liquidation, or complete absence of look-ahead. Those remain open until broader fixtures and an audit of the full repository are completed.

If a test fails, preserve the traceback. Do not delete the failing test to make the workflow green.
