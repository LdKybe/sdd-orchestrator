# Requirements Document

## Introduction
値段に割引を当てる関数を足す。

## Requirements

### Requirement 1: 割引した値段
**Objective:** 店の担当として、値段と割引率から割引後の値段を求めたい。

#### Acceptance Criteria
1. When 値段と割引率(0〜100 の整数。百分率)が渡されたとき, the shop shall 値段から割引の分を引いた値(端数は切り捨て)を返す。
2. If 割引率が 0 より小さい、または 100 より大きいとき, the shop shall `ValueError` を送出する。
