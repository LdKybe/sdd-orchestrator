# Design Document

## Overview
`shop/pricing.py` に `discounted(price, percent)` を足す。

## Boundary Commitments
### This Spec Owns
- `shop/pricing.py` の `discounted`、その試験 `tests/test_pricing.py`

### Out of Boundary
- `total` の動き

## File Structure Plan
- `shop/pricing.py`(変更) — `discounted` を足す(1.1, 1.2)
- `tests/test_pricing.py`(変更) — `discounted` の試験を足す

## Design Decisions
### 端数は切り捨て
- **Decision**: `price * (100 - percent) // 100` で求める。
- **Why**: 値段は整数で持つ。

## Testing Strategy

### Test Interfaces

| Interface | Kind | Status | Covers |
|-----------|------|--------|--------|
| `shop.pricing.discounted(price, percent)` | function | New | 1.1, 1.2 |

- 割引率 0・100・その間、端数の出る値、範囲の外(-1、101)を確かめる。
