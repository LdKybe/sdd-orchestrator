# Brief: spec-chain

## Problem

`textstat` の利用者は、文章の中でどの単語が多く使われているかを知りたいことがある。いまの `textstat` は行数・単語数・文字数の合計しか出さないので、別の道具で数え直している。

## Current State

- `textstat.py` は、UTF-8 のテキストのファイルを 1 つ受け取り、`lines: N`、`words: N`、`chars: N` の 3 行を出して、終了コード 0 で終わる。
- 単語は、空白で区切った並び(`text.split()`)で数えている。
- テストは `tests/test_textstat.py`(`unittest`)にあり、いまは全部通る。
- 標準ライブラリだけを使っている。

## Desired Outcome

- `--top N` を付けると、いまの 3 行のあとに、出現回数の多い単語を上から N 個、1 行に 1 つ、`<単語>: <回数>` の形で出す。
- `--top` を付けないときの出力は、いまと 1 字も変わらない。

## Approach

`textstat.py` の中で、`text.split()` で得た単語を数え、回数の多い順(同じ回数なら単語の辞書順)に並べて、上から N 個を出す。標準ライブラリ(`collections.Counter`)だけを使う。数える処理は、出力の組み立てとは別の関数にして、テストから直接呼べるようにする。

## Scope

- **In**: `--top N` の指定。回数の多い順、同じ回数なら単語の辞書順という並び。単語の種類が N 個に満たないときは、ある分だけを出すこと。N が 1 未満や整数でないときに、`argparse` の使い方の誤り(終了コード 2)として断ること。これらのテスト。
- **Out**: 大文字と小文字をそろえること、句読点を取り除くこと(単語は `text.split()` の結果をそのまま使う)。複数のファイル。JSON などほかの出力の形。標準入力からの読み込み。新しい依存の追加。

## Boundary Candidates

- 単語の回数を数えて並べる処理
- 指定の受け取りと、出力の組み立て

## Out of Boundary

- いまの 3 行の数え方と出力の形
- ファイルの読み方(UTF-8、改行を変換しない)

## Upstream / Downstream

- **Upstream**: なし
- **Downstream**: なし

## Existing Spec Touchpoints

- **Extends**: なし
- **Adjacent**: なし

## Constraints

- Python の標準ライブラリだけを使う。
- テストは `unittest` で、プロジェクトの最上位から `uv run --no-project python -m unittest` で走る。
- `--top` を付けないときの出力と終了コードを変えない。

## QA

- Interview record: なし(質問は出なかった)
