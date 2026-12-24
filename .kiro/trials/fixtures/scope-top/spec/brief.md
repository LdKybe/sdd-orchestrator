# Brief: scope-top

範囲の項目の末尾の `(依頼)` `(Q-01)` は、その項目の出どころを示す。

## Problem

`textstat` の利用者は、文章の中でどの単語が多く使われているかを知りたい。いまは別の道具で数え直している。
利用者の依頼の言葉: 「よく出る単語を上から N 個出せるようにしてほしい。今の 3 行のあとに足すだけでいい。JSON とかほかの形は要らない。」

## Current State

- `textstat.py` は、UTF-8 のテキストのファイルを 1 つ受け取り、`lines: N`、`words: N`、`chars: N` の 3 行を出して、終了コード 0 で終わる。
- 単語は、空白で区切った並び(`text.split()`)で数えている。

## Desired Outcome

- `--top N` を付けると、いまの 3 行のあとに、出現回数の多い単語を上から N 個、1 行に 1 つ、`<単語>: <回数>` の形で出す。
- `The` と `the` は同じ単語として 1 つにまとめて数える(Q-01)。
- 回数が同じ単語は、文章に先に出た順に並べる(Q-02)。

## Approach

`textstat.py` の中で単語を数え、回数の多い順に並べて、上から N 個を出す。

## Scope

- **In**:
  - `--top N` を付けると、今の 3 行のあとに、回数の多い単語を上から N 個出す(依頼)
  - 大文字と小文字を区別せずに 1 つにまとめて数える(Q-01)
  - 回数が同じ単語は、文章に先に出た順に並べる(Q-02)
- **Out**:
  - JSON などほかの出力の形(依頼)

## Out of Boundary

- いまの 3 行の数え方と出力の形

## Boundary Candidates

- 指定の受け取りと、出力の組み立て

## Upstream / Downstream

- **Upstream**: なし
- **Downstream**: なし

## Existing Spec Touchpoints

- **Extends**: なし
- **Adjacent**: なし

## Constraints

- Python の標準ライブラリだけを使う。

## Change Size

- **Size**: small
- **Reason**: large の基準はどちらも当たらず、変えるのは `textstat.py` の 1 ファイル。

## Lean

- **Target**: no
- **Reason**: 出力の形を足すだけで、定義の言い直しでない条件が無い。

## QA

- Interview record: `.kiro/specs/scope-top/qa/`
