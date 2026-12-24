# Brief: quality-settings-screen

## Problem

カバレッジとミューテーションテストの設定は、プロジェクトごとに選ぶ項目が多い(はかる範囲が 4 つと、合格の基準)。
ファイルだけだと、変えるたびにファイルを直すか、エージェントに頼むことになる。スマホからは変えにくい。

## Current State

- 実装の流れの設定(誰が実装し、いつレビューするか)は、Web チャットのプロジェクトの設定の画面で選べる(`.kiro/settings/impl-flow.yaml`、`app/plugins/kiro/backend/kiro_spec/impl_flow.py`)。
- カバレッジとミューテーションテストの設定は、`quality-gate` がプロジェクトごとのファイルとして定める。画面は無い。

## Desired Outcome

- プロジェクトの設定の画面で、カバレッジとミューテーションテストのはかる範囲と合格の基準を選べる。
- 画面で選んだ値がファイルに書かれ、検証がその値で動く。

## Approach

実装の流れの設定と同じ画面に、項目を足す。画面は `quality-gate` が定めた設定のファイルを読み書きし、ファイルの形は変えない。
ファイルを手で直しても、画面から直しても、同じ結果になる。

## Scope

- **In**:
  - カバレッジとミューテーションテストの設定を、Web チャットのプロジェクトの設定の画面(実装の流れの設定と同じ画面)でも選べるようにする(Q-08)
  - 選べるのは、カバレッジとミューテーションテストのそれぞれの、タスクの検証と最終の検証のはかる範囲(全体・差分・なし)と、合格の基準(Q-03、Q-08)
- **Out**:
  - 設定のファイルの形と、合否を出すコマンド。`quality-gate` で扱う(Q-10)
  - トレーサーバレットの作り方と、インタフェースへの試験の決まり。`interface-first-impl` で扱う(Q-10)

## Boundary Candidates

- 設定を読み書きする API(ファイルの検証を含む)
- プロジェクトの設定の画面の項目

## Out of Boundary

- 設定のファイルの形の変更
- はかった結果を画面に出すこと

## Upstream / Downstream

- **Upstream**: `quality-gate`(設定のファイルの形と既定の値)、実装の流れの設定の画面
- **Downstream**: なし

## Existing Spec Touchpoints

- **Adjacent**: `impl-flow-settings`(実装の流れの設定の画面)、`ui-wording`(画面の文言)

## Baseline

- **Changes**: プロジェクトの設定の画面(`impl-flow-settings` のスペックが作った機能) -- no baseline yet(gathered from the earlier specs at reflection; `.kiro/settings/rules/baseline.md`)。機能の名前は要件を書くときに決める
- **New features**: なし

## Constraints

- 設計は、`quality-gate` の設計がコミットされてから書く(設定のファイルの形に従うため)。
- 画面はスマホ幅(390x844)でも確かめる。画面の文言は自然な日本語にする。
- 新しいライブラリは足さない。

## Change Size
- **Size**: standard
- **Reason**: `large` のどちらの基準にも当たらない(設定のファイルの形は `quality-gate` が定めた物をそのまま使い、継ぎ目を変えない)。変えるファイルは、API・画面・その型で 5 を超える見込み。

## Lean
- **Target**: no
- **Reason**: 足すのは設定の値を選ぶ画面と、その読み書きで、値を確かめる規則は `quality-gate` の物を使う。新しい規則を足さない。

## QA
- Interview record: `.kiro/specs/test-standard/qa/`
