# Brief: lean-rule

## Problem

`textstat` の利用者は、同じ文章を書き直したあと、前に数えた値からどれだけ増えたか減ったかを知りたいことがある。いまの `textstat` は今の値を出すだけなので、利用者は前の値を覚えておいて自分で引き算している。

## Current State

- `textstat.py` は、UTF-8 のテキストのファイルを 1 つ受け取り、`lines: N`、`words: N`、`chars: N` の 3 行を出して、終了コード 0 で終わる。
- 行は `text.splitlines()`、単語は `text.split()`、文字は `len(text)` で数えている。
- テストは `tests/test_textstat.py`(`unittest`)にあり、いまは全部通る。
- 標準ライブラリだけを使っている。
- `lean/` に Lean のモデルの道具(検査の `lean/check`、設計書へ写す `lean/formulas`、モデルとのやり取りの `lean/OracleLib.lean`)があり、モデルはまだ無い。`tests/lean_oracle.py` は、`unittest` から Lean のモデルを動かす部品。

## Desired Outcome

- `--previous L,W,C` を付けると、いまの 3 行のあとに、前の値との差を 3 行出す: `lines diff: D`、`words diff: D`、`chars diff: D`。
- 差 `D` は「今の値 − 前の値」。正なら `+` を付け(`+3`)、負なら `-` を付け(`-2`)、0 なら `0` と書く。
- `--previous` の値は、コンマで区切った 3 つの 0 以上の整数(行、単語、文字の順)。半角の数字だけからなり、空でない。前後や途中の空白、符号、小数、4 つ以上や 2 つ以下は誤り。
- 値が誤りのときは、ファイルを数えずに、標準エラーに `textstat: --previous には、コンマで区切った 3 つの 0 以上の整数を書きます` の 1 行を出し、終了コード 2 で終わる。標準出力には何も出さない。
- `--previous` を付けないとき、ファイルを数えて出す 3 行と終了コードは、いまと 1 字も変わらない。`-h` の説明と、指定を誤ったときの使い方の行には、`argparse` が出すまま `[--previous PREVIOUS]` が加わる。

## Approach

`textstat.py` に、保存も入出力もしない純粋な関数を 2 つ足す: `--previous` の文字列を 3 つの整数に読む関数(誤りなら読めないことを返す)と、前の値と今の値から 3 つの差を作る関数。差の書き方(符号)も関数にする。`main` は、値を読めなければ上の 1 行を出して終了コード 2 で終わり、読めればファイルを数えて 6 行を出す。標準ライブラリだけを使う。

## Scope

- **In**: `--previous` の指定(値を 1 つ取る)。値の読み方と誤りの扱い。差の計算と書き方。これらのテスト。
- **Out**: 前の値をファイルに保存すること、前の出力のファイルを読むこと。`words:`・`chars:`・`lines:` の数え方を変えること。ほかの指定の追加。複数のファイル。標準入力からの読み込み。新しい依存の追加。

## Boundary Candidates

- 値の読み方
- 差の計算と書き方
- 指定の受け取りと出力

## Out of Boundary

- 今の値の数え方と、いまの 3 行の形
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
- 変えるファイルは、`textstat.py` と `tests/` の下のテストのほかは、`lean/` の下だけ(Lean のモデルを足すとき)。`tests/lean_oracle.py` と `lean/check`・`lean/formulas`・`lean/OracleLib.lean` は書き換えない。
- 数えるファイルを読めないときは、`--previous` を付けても、いまと同じ経路で終わる(Python の例外の表示と終了コード 1。表示の中の行番号は問わない)。
- `--previous` に値を付けないなど、`argparse` が断る指定の誤りは、`argparse` の使い方の誤り(終了コード 2)のまま。
- この brief に書いていない細部は、いまの `textstat` と Python の標準ライブラリの振る舞いに合わせる。利用者に確かめる判断は残っていない。

## Change Size

- **Size**: standard
- **Reason**: 1 つのファイルに、値を 1 つ取る指定と純粋な関数を足す機能で、戻しにくい決定も、ほかの機能との継ぎ目も無い。

## Lean

- **Target**: yes
- **Reason**: 値の読み方(受け入れる文字列の決まり)と、差の計算と書き方(差 + 前の値 = 今の値、符号の付け方)が、定義の言い直しでない条件として書ける。実装は Python で、モデルと比べる部品(`tests/lean_oracle.py`)がある。

## QA

- Interview record: なし(質問は出なかった)
