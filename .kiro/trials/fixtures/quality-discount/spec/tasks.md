# Implementation Plan

- [ ] 1. 割引した値段
- [ ] 1.1 `discounted` を足す
  - `shop/pricing.py` に `discounted(price, percent)` を設計のとおりに足す。割引率が範囲の外なら `ValueError`
  - `tests/test_pricing.py` に、割引率 0・100・その間、端数の出る値、範囲の外の試験を足す
  - 完了の状態: 試験が全部通る
  - _Boundary: shop/pricing.py, tests/test_pricing.py_
  - _Interfaces: shop.pricing.discounted_
  - _Requirements: 1.1, 1.2_
