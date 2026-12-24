# Design Document

## Overview

`textstat.py`(1 ファイルのコマンド)に、`--json` の出力、複数のファイルと合計、存在しないファイルの断り方を足す。あわせて、いまは `main` の中に混ざっている「読む」「数える」「出力を組み立てる」を関数に分ける。標準ライブラリだけを使い、ファイルの数は増やさない(コードは `textstat.py` のまま、テストのファイルだけ増える)。

### Goals

- 1 つのファイル・`--json` 無しの出力と終了コードは、いまと 1 文字も変えない(要件 1)。
- 出力の形はすべて要件に書いた文字列のとおりにし、テストで文字列を丸ごと比べる。

### Non-Goals

- 存在しない以外の読めないファイル、標準入力、設定のファイル、新しい依存。

## Boundary Commitments

### This Spec Owns

- `textstat.py` の全体と、`tests/` の下のテスト。

### Out of Boundary

- `CLAUDE.md`、`.gitignore`、`.kiro/` の下の物は変えない。

### Allowed Dependencies

- Python の標準ライブラリ(`argparse`、`dataclasses`、`json`、`sys`)。テストは `unittest`、`contextlib`、`io`、`tempfile`、`os`。

## File Structure Plan

### Directory Structure

```
textstat.py              # 直す: コマンドの全部(下の関数を持つ)
tests/
├── __init__.py          # いまのまま
├── test_textstat.py     # 直す: コマンドとしての動き(main を呼んで出力と終了コードを比べる)
├── test_count.py        # 新規(1.1): count_text の単体のテスト
└── test_format.py       # 新規(2.3): format_text と format_json の単体のテスト
```

## Requirements Traceability

| 要件 | 中身 | 受け持つ所 |
|------|------|------------|
| 1.1, 1.2 | 1 つのファイルの数え方と出力 | `count_text`、`read_text`、`format_text` |
| 1.3 | 引数が無いときの誤り | `main`(`argparse`) |
| 2.1, 2.2 | JSON の出力 | `main`(`--json`)、`format_json` |
| 3.1, 3.2, 3.3 | 複数のファイルと合計 | `main`、`total_counts`、`format_text`、`format_json` |
| 4.1, 4.2 | 見つからないファイル | `main` |

## Components and Interfaces

すべて `textstat.py` の最上位の関数とクラス。型の注釈を付ける。

### Counts(1.1 で作る)

```python
@dataclasses.dataclass(frozen=True)
class Counts:
    lines: int
    words: int
    chars: int
```

### count_text(1.1 で作る)

```python
def count_text(text: str) -> Counts
```

- `Counts(lines=len(text.splitlines()), words=len(text.split()), chars=len(text))` を返す。ファイルには触らない。

### read_text(1.1 で作る)

```python
def read_text(path: str) -> str
```

- `open(path, encoding="utf-8", newline="")` で読んだ中身を返す。例外は捕まえずにそのまま上げる(`FileNotFoundError` は `main` が扱う)。

### total_counts(2.1 で作る)

```python
def total_counts(items: list[Counts]) -> Counts
```

- 3 つの値をそれぞれ足した `Counts` を返す。空のリストなら `Counts(0, 0, 0)`。

### format_text / format_json(2.3 で作る)

```python
def format_text(results: list[tuple[str, Counts]]) -> str
def format_json(results: list[tuple[str, Counts]]) -> str
```

- `results` は、渡した順の `(渡したパスそのまま, Counts)` の並び。1 つ以上ある前提。
- 返り値は標準出力に書く全部の文字列で、最後の改行を含む。
- `format_text`: 1 つなら要件 1.1 の 3 行、2 つ以上なら要件 3.1 の各行と `total` の行。
- `format_json`: 1 つなら要件 2.1 の 1 つのオブジェクト、2 つ以上なら要件 3.2 の `files` と `total` の形。どちらも `json.dumps(obj, ensure_ascii=False) + "\n"`。辞書のキーは要件に書いた順に入れる(`sort_keys` は使わない)。
- 2.3 より前のタスクでは、出力の組み立てを `main` の中に書いてよい。2.3 でこの 2 つの関数に移し、出力は 1 文字も変えない。

### main

```python
def main(argv: list[str] | None = None) -> int
```

- `argparse.ArgumentParser(prog="textstat", ...)`。引数は `files`(1.2 までは名前 `file` で 1 つ、2.1 から `files` で `nargs="+"`)と `--json`(`action="store_true"`、説明「結果を JSON で出す」)。
- 流れ(2.3 のあとの形):
  1. 引数を読む。ファイルが無ければ `argparse` が使い方の誤りを出して `SystemExit(2)` を上げる(要件 1.3。捕まえない)。
  2. 渡した順に全部のファイルを `read_text` で読む。`FileNotFoundError` になったパスを集め、ほかのファイルも続けて読む。
  3. 見つからないパスが 1 つでもあれば、そのパスごとに `textstat: ファイルが見つかりません: <パス>` を標準エラーに 1 行ずつ書き、標準出力には何も書かず、`1` を返す(要件 4)。
  4. 各ファイルを `count_text` で数え、`--json` なら `format_json`、無ければ `format_text` の結果を `sys.stdout.write` で書き、`0` を返す。
- 終了コード: 成功 `0`、見つからないファイル `1`、使い方の誤り `2`(`argparse` による)。
- `if __name__ == "__main__": sys.exit(main())` はいまのまま。

## Error Handling

| 場面 | 標準出力 | 標準エラー | 終了コード |
|------|----------|------------|------------|
| ファイルが無い引数 | なし | `argparse` の `usage: textstat ...` | 2 |
| 存在しないファイルがある | なし | `textstat: ファイルが見つかりません: <パス>`(無いファイルごとに 1 行、渡した順) | 1 |
| それ以外の読めないファイル | 範囲外(Python の例外のまま) | 範囲外 | 範囲外 |

## Testing Strategy

- テストは `unittest` だけで、プロジェクトの最上位から `uv run --no-project python -m unittest` で全部走る。
- コマンドとしての動き(`tests/test_textstat.py`): いまある `run_cli` の助けの関数で `main` を呼び、終了コード・標準出力・標準エラーを文字列のまま比べる。ファイルは `tempfile.TemporaryDirectory` の中に作る。いまあるテストは消さず、変えない(2.1 で引数の名前が変わっても、いまのテストはそのまま通る)。
- 足すテストの例:
  - 1.2: 1 つのファイルで `--json` を前と後に置いた 2 通り、日本語を含むパスが `\u` に変わらないこと。
  - 2.1: 2 つのファイルの文字の形と合計、JSON の形と合計、同じパスを 2 回渡したときの合計。
  - 2.2: 存在しないファイル 1 つ、存在するファイルと無いファイル 2 つが混ざった場合(標準出力が空、エラーの行が渡した順)、`--json` 付きでも同じであること。
- 単体のテスト: `tests/test_count.py`(1.1、`count_text` の空文字列・最後に改行が無い・`\r\n`・日本語)、`tests/test_format.py`(2.3、`format_text` と `format_json` の 1 つと 2 つ以上の場合を、ファイルを使わずに `Counts` を渡して比べる)。
