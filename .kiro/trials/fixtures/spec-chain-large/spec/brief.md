# Brief: spec-chain-large

## Problem

`textstat` の利用者は、文章を書き進めながら、前に数えたときからどれだけ増えたか減ったかを知りたいことがある。いまの `textstat` は、その回の行数・単語数・文字数しか出さないので、前回の数字を自分で控えて引き算している。

## Current State

- `textstat.py` は、UTF-8 のテキストのファイルを 1 つ受け取り、`lines: N`、`words: N`、`chars: N` の 3 行を出して、終了コード 0 で終わる。
- 数えた結果は、どこにも保存していない。
- テストは `tests/test_textstat.py`(`unittest`)にあり、いまは全部通る。
- 標準ライブラリだけを使っている。

## Desired Outcome

- `--history HISTORY` を付けると、いまの 3 行のあとに、HISTORY に保存してある前回の記録との差を `diff lines: +2`、`diff words: -5`、`diff chars: 0` の 3 行で出し、今回の結果を HISTORY に保存する。
- HISTORY のファイルがまだ無いときは、差の 3 行は出さず、今回の結果を保存するだけにする。
- `--history` を付けないとき、ファイルを数えて出す 3 行と終了コードは、いまと 1 字も変わらない。`-h` の説明と、指定を誤ったときの使い方の行には、`argparse` が出すまま `--history HISTORY` が加わる。

## Approach

`textstat.py` の中で、数えた結果を 1 つの JSON のオブジェクトとして HISTORY に書く。形は `{"version": 1, "lines": N, "words": N, "chars": N}`(キーはこの順、区切りは `json.dumps` の既定、UTF-8、末尾に改行を 1 つ)で、毎回ふつうに上書きする。次の回は、このファイルを読んで前回との差を出す。記録の読み書きは、数える処理や出力の組み立てとは別の関数にして、テストから直接呼べるようにする。標準ライブラリ(`json`)だけを使う。

## Scope

- **In**: `--history HISTORY` の指定。保存する記録の形(上の JSON。`version` は 1)。差の出し方(増えたら `+N`、減ったら `-N`、同じなら `0`)。HISTORY が無いときは保存だけすること。HISTORY が壊れているとき(JSON として読めない、オブジェクトでない、`version` が 1 でない、`lines`・`words`・`chars` のどれかが 0 以上の整数でない。真偽値は整数に数えない。ほかのキーがあっても壊れているとはしない)と、HISTORY はあるのに開けないとき(読む権限が無い、フォルダである、UTF-8 として読めない)に、標準エラーに `textstat: history file is not readable: HISTORY` の 1 行を出し、いまの 3 行も差も出さず、HISTORY を書き換えず、終了コード 1 で終わること。今回の結果を HISTORY に保存できないとき(置き場のフォルダが無い、書く権限が無い)に、出した 3 行と差はそのままにして、標準エラーに `textstat: history file is not writable: HISTORY` の 1 行を出し、終了コード 1 で終わること。どちらの 1 行も、`HISTORY` の所には、指定されたパスをそのまま入れる。これらのテスト。
- **Out**: 2 回より前の記録を残すこと(記録は前回の 1 つだけ)。一時ファイルを使った置き換えでの保存。数えるファイルと HISTORY に同じパスを渡したときの扱い。数えたファイルの名前を記録に入れること(別のファイルを数えても、差は前回の記録との差)。複数のファイル。JSON のほかの保存の形。標準入力からの読み込み。新しい依存の追加。

## Boundary Candidates

- 記録の読み書き(形の確かめを含む)
- 差の計算と、出力の組み立て
- 指定の受け取り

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
- `--history` を付けないとき、ファイルを数えて出す 3 行と終了コードを変えない。
- 数えるファイルを読めないときは、`--history` を付けても、いまと同じ経路で終わる(Python の例外の表示と終了コード 1。表示の中の行番号は問わない)。HISTORY は読みも書きもしない。
- `--history` に値が無いなど、指定の誤りは、`argparse` の使い方の誤り(終了コード 2)のまま。
- この brief に書いていない細部は、いまの `textstat` と Python の標準ライブラリの振る舞いに合わせる。利用者に確かめる判断は残っていない。
- 順番は、HISTORY を読む → いまの 3 行と差を出す → HISTORY に保存する。
- 保存した記録は、あとの版の `textstat` でも読めること(`version` で形を見分ける)。

## Change Size

- **Size**: large
- **Reason**: 保存する記録の形を決める。あとから形を変えると、すでに保存された記録を読めるように手を入れ直すことになる(戻しにくい決定)。

## Lean

- **Target**: no
- **Reason**: 試しの題材として、Lean のモデルの段を通さずにタスクまで進める(Lean の対象の題材は `lean-rule`)。

## QA

- Interview record: なし(質問は出なかった)
