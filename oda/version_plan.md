# OKX Trading System V1.3.5B

Status: Development

## Objectives

1. Implement tick-size correction.
2. Recalculate Entry, Stop Loss and Take Profit.
3. Recalculate contract sizing after price rounding.
4. Validate risk budget and margin.
5. Compare results before and after correction.

## Acceptance Criteria

- All unit tests pass.
- No invalid tick-size prices.
- No trade exceeds configured risk limits.
- Existing strategies remain unchanged.
- No live trading.
