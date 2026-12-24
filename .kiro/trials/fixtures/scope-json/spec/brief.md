# Brief: scope-json

範囲の項目の末尾の `(依頼)` `(Q-01)` は、その項目の出どころを示す。

## Problem

`textstat` の利用者は、数えた結果をほかの道具に渡したい。いまの 3 行の出力は、渡す先で読み直す手間がかかる。
利用者の依頼の言葉: 「3 つの数を JSON で出せるようにしてほしい。」

## Current State

- `textstat.py` は、UTF-8 のテキストのファイルを 1 つ受け取り、`lines: N`、`words: N`、`chars: N` の 3 行を出して、終了コード 0 で終わる。

## Desired Outcome

- `--json` を付けると、行数・単語数・文字数の 3 つの数を、1 つの JSON として出す。
- `--json` を付けたときは、今の 3 行は出さない(Q-01)。

## Approach

`textstat.py` に `--json` の指定を足し、出力の組み立てを分ける。

## Scope

- **In**:
  - `--json` を付けると、3 つの数を 1 つの JSON として出す(依頼)
  - `--json` を付けたときは、今の 3 行を出さず、JSON だけを出す(Q-01)
- **Out**:

## Out of Boundary

- (面談では話に出なかった)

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

- Interview record: `.kiro/specs/scope-json/qa/`
