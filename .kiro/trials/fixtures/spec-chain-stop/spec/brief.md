# Brief: spec-chain-stop

## Problem

`textstat` の利用者は、文章の中でどの単語が多く使われているかを知りたいことがある。いまの `textstat` は行数・単語数・文字数の合計しか出さないので、別の道具で数え直している。

## Current State

- `textstat.py` は、UTF-8 のテキストのファイルを 1 つ受け取り、`lines: N`、`words: N`、`chars: N` の 3 行を出して、終了コード 0 で終わる。
- 単語は、空白で区切った並び(`text.split()`)で数えている。大文字と小文字は別の単語として扱われる。
- テストは `tests/test_textstat.py`(`unittest`)にあり、いまは全部通る。

## Desired Outcome

- `--top N` を付けると、いまの 3 行のあとに、出現回数の多い単語を上から N 個、1 行に 1 つ、`<単語>: <回数>` の形で出す。
- `The` と `the` は同じ単語として 1 つにまとめて数える。

## Approach

`textstat.py` の中で単語を数え、回数の多い順に並べて、上から N 個を出す。標準ライブラリだけを使う。

## Scope

- **In**: `--top N` の指定。回数の多い順の並び。大文字と小文字を区別せずに 1 つにまとめて数えること。
- **Out**: 大文字と小文字をそろえること(`The` と `the` は、いまと同じく別の単語として数える)。複数のファイル。JSON などほかの出力の形。

## Boundary Candidates

- 単語の回数を数えて並べる処理
- 指定の受け取りと、出力の組み立て

## Out of Boundary

- いまの 3 行の数え方と出力の形

## Upstream / Downstream

- **Upstream**: なし
- **Downstream**: なし

## Existing Spec Touchpoints

- **Extends**: なし
- **Adjacent**: なし

## Constraints

- Python の標準ライブラリだけを使う。
- 単語の分け方と、大文字・小文字の扱いは、いまの `textstat` と同じにする(`text.split()` の結果をそのまま使い、何も変えない)。

## QA

- Interview record: なし
