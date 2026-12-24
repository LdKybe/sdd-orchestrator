# Brief: small-change

## Problem

`textstat` の利用者は、空の行で段落を区切った文章を数えるとき、中身のある行がいくつあるかを知りたいことがある。いまの `textstat` は空の行も行数に数えるので、空の行を自分で数えて引いている。

## Current State

- `textstat.py` は、UTF-8 のテキストのファイルを 1 つ受け取り、`lines: N`、`words: N`、`chars: N` の 3 行を出して、終了コード 0 で終わる。
- 行は `text.splitlines()` で分けて数えている。
- テストは `tests/test_textstat.py`(`unittest`)にあり、いまは全部通る。
- 標準ライブラリだけを使っている。

## Desired Outcome

- `--skip-blank` を付けると、`lines:` の数に、空の行と空白だけの行を数えない。
- `--skip-blank` を付けないとき、ファイルを数えて出す 3 行と終了コードは、いまと 1 字も変わらない。`-h` の説明と、指定を誤ったときの使い方の行には、`argparse` が出すまま `[--skip-blank]` が加わる。

## Approach

`textstat.py` の中で、いまと同じく `text.splitlines()` で行に分け、`--skip-blank` のときは `line.strip()` が空になる行を除いて数える。空白かどうかは、Python の `str.strip()` の決まりのままにする(タブや全角の空白だけの行も、空白だけの行に数える)。`words:` と `chars:` の数え方は変えない。標準ライブラリだけを使う。

## Scope

- **In**: `--skip-blank` の指定(値を取らない)。指定したときの `lines:` の数え方。空のファイルと、空の行だけのファイルでは `lines: 0` になること。指定の位置は、`argparse` の既定のまま(ファイルの前でも後でもよい)。これらのテスト。
- **Out**: `words:` と `chars:` の数え方を変えること。空の行の数を別の行で出すこと。ほかの指定の追加。複数のファイル。標準入力からの読み込み。新しい依存の追加。

## Boundary Candidates

- 指定の受け取り
- 行の数え方

## Out of Boundary

- `words:` と `chars:` の数え方と、出力の形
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
- 変えるファイルは `textstat.py` と `tests/test_textstat.py` だけ。
- `--skip-blank` を付けないとき、ファイルを数えて出す 3 行と終了コードを変えない。
- 数えるファイルを読めないときは、`--skip-blank` を付けても、いまと同じ経路で終わる(Python の例外の表示と終了コード 1。表示の中の行番号は問わない)。
- `--skip-blank` に値を付けるなど、指定の誤りは、`argparse` の使い方の誤り(終了コード 2)のまま。
- この brief に書いていない細部は、いまの `textstat` と Python の標準ライブラリの振る舞いに合わせる。利用者に確かめる判断は残っていない。

## Change Size

- **Size**: small
- **Reason**: 変えるのは `textstat.py` とそのテストだけで、値を取らない指定を 1 つ足す。保存する形や外への約束は決めず、ほかの機能との継ぎ目も無い。

## QA

- Interview record: なし(質問は出なかった)
