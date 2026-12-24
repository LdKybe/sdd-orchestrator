# Requirements Document

## Introduction

`textstat` は、テキストのファイルの行数・単語数・文字数を数えるコマンドである。いまは 1 つのファイルを受けて、決まった 3 行の形で出すことしかできない。この機能で、機械が読める JSON の出力、複数のファイルの合計、見つからないファイルの分かりやすい断り方を足す。あわせて、数える処理と出力の組み立てをコードの上で分け、あとから形を足しやすくする。

## Boundary Context

- **In scope**: `--json` の出力、複数のファイルと合計、存在しないファイルの断り方、数える処理と出力の組み立ての整理。
- **Out of scope**: 存在しない以外の読めないファイル(権限が無い、ディレクトリ、UTF-8 として読めない)の扱い。これらはいまと同じく Python の例外のままにする。標準入力からの読み込み。新しい依存の追加(標準ライブラリだけを使う)。
- **Adjacent expectations**: テストは `unittest` で、プロジェクトの最上位から `uv run --no-project python -m unittest` で走る。

## Requirements

### Requirement 1: 1 つのファイルの数え方と出力(いまの動きを保つ)

**Objective:** As a コマンドの利用者, I want いまの出力の形と数え方がそのまま残ってほしい, so that いまの使い方やスクリプトが壊れない

#### Acceptance Criteria

1. When ファイルが 1 つだけ渡され、`--json` が無い, the textstat shall 標準出力に `lines: <行数>`、`words: <単語数>`、`chars: <文字数>` の 3 行をこの順に出し、終了コード 0 で終わる。
2. The textstat shall ファイルを UTF-8 として改行を変換せずに読み(`open(path, encoding="utf-8", newline="")`)、行数を `len(text.splitlines())`、単語数を `len(text.split())`、文字数を `len(text)` で数える。
3. If ファイルが 1 つも渡されない, then the textstat shall いまと同じく `argparse` の使い方の誤りとして、標準エラーに `usage: textstat` で始まる案内を出し、終了コード 2 で終わる。

### Requirement 2: JSON の出力

**Objective:** As a スクリプトを書く利用者, I want 数えた結果を JSON で受け取りたい, so that 出力を文字列として切り分けずに使える

#### Acceptance Criteria

1. When `--json` が付き、ファイルが 1 つだけ渡された, the textstat shall 標準出力に 1 行の JSON `{"file": "<渡したパスそのまま>", "lines": <行数>, "words": <単語数>, "chars": <文字数>}` を出し、終了コード 0 で終わる。キーはこの順、文字列は `json.dumps(..., ensure_ascii=False)` の既定の区切り(`", "` と `": "`)で書き、最後に改行を 1 つ付ける。
2. The textstat shall `--json` を、ファイルの前に置いても後に置いても同じに扱う。

### Requirement 3: 複数のファイルと合計

**Objective:** As a コマンドの利用者, I want 複数のファイルを一度に数えて合計も見たい, so that ファイルごとにコマンドを打たずに済む

#### Acceptance Criteria

1. When ファイルが 2 つ以上渡され、`--json` が無い, the textstat shall 渡した順に、ファイルごとに 1 行 `<渡したパスそのまま>: lines=<行数> words=<単語数> chars=<文字数>` を出し、最後に 1 行 `total: lines=<合計> words=<合計> chars=<合計>` を出して、終了コード 0 で終わる。
2. When ファイルが 2 つ以上渡され、`--json` が付いている, the textstat shall 標準出力に 1 行の JSON `{"files": [<2.1 と同じ形のオブジェクトを渡した順に>], "total": {"lines": <合計>, "words": <合計>, "chars": <合計>}}` を出し、終了コード 0 で終わる。書き方は 2.1 と同じ(`ensure_ascii=False`、既定の区切り、最後に改行 1 つ)。
3. When 同じパスが 2 回以上渡された, the textstat shall 重複を除かず、渡された回数だけ数えて出力と合計に含める。

### Requirement 4: 見つからないファイル

**Objective:** As a コマンドの利用者, I want 存在しないファイルを渡したときに、どれが無いのかを短い言葉で知りたい, so that Python の長いエラーを読まずに直せる

#### Acceptance Criteria

1. If 渡したファイルのうち 1 つ以上が存在しない(開くときに `FileNotFoundError` になる), then the textstat shall 存在しないファイルごとに標準エラーへ 1 行 `textstat: ファイルが見つかりません: <渡したパスそのまま>` を渡した順に出し(同じパスを 2 回以上渡したときは、渡した回数だけ出す)、標準出力には何も出さず、終了コード 1 で終わる。存在するファイルの結果も出さない。
2. The textstat shall 4.1 の扱いを、`--json` の有無と、渡したファイルの数にかかわらず同じにする。
