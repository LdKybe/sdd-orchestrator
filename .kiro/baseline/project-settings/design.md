# プロジェクトの設定の画面(kiro の欄)

## 概要

Web チャットのプロジェクトの設定の画面に、kiro のプラグインが欄を足す。利用者は、ファイルを開かずに(スマホからも)、スペックの実装の進め方(だれが実装するか、いつレビューするか)と、プロジェクトで Lean による証明を使うかを選べる。

欄は、プロジェクトのフォルダの設定のファイル(`.kiro/settings/impl-flow.yaml`、`.kiro/settings/lean.yaml`)を読み書きする。画面は git の操作をせず、保存した値はコミットされずにプロジェクトのフォルダに残る。kiro のスキルは、ワークツリーで動いていてもプロジェクトのフォルダのファイルを読むので、保存した値はすぐに効く。

## 境界

### 受け持つ物
- 設定の画面の kiro の欄: 「実装の進め方」と「Lean による証明」。今の値・選択肢と説明・保存・保存した/失敗したの表示・ファイルの問題の表示
- 欄の API: `GET/PUT /projects/{project}/impl-flow`、`GET/PUT /projects/{project}/lean-setting`
- 設定のファイルの読み・検査・書き(`kiro_spec/impl_flow.py`、`kiro_spec/lean_setting.py`)。欠けや誤りは既定の値で動き、問題を日本語の文で返す。書くのは決まった鍵と値だけ

### 受け持たない物
- スキルが設定をどこから読み、どう使うか(`spec-workflow`。kiro のプラグインの `rules/project-settings.md`・`rules/lean-model.md`、`/kiro:impl`)
- プラグインの有効・無効の欄と、設定の画面への差し込みの口(プラグインの仕組み)
- 試験の質の設定(`quality.yaml`)。画面の欄は無く、手で書く

## 構成

| 置き場 | 受け持つこと |
|---|---|
| `app/plugins/kiro/frontend/components/impl-flow-settings.tsx`、`slots/impl-flow-section.tsx` | 実装の進め方の欄と、開くたびに今の値を読むスロット |
| `app/plugins/kiro/frontend/components/lean-settings.tsx`、`slots/lean-section.tsx` | Lean による証明の欄と、そのスロット |
| `app/plugins/kiro/frontend/api.ts` | `fetchImplFlow`・`saveImplFlow`、`fetchLeanSetting`・`saveLeanSetting` |
| `app/plugins/kiro/plugin.json` | `project-settings.sections` に `impl-flow`、そのすぐ後ろに `lean` |
| `app/plugins/kiro/backend/routes.py` | 欄の API(薄い層) |
| `app/plugins/kiro/backend/kiro_spec/impl_flow.py`、`lean_setting.py` | 設定のファイルの読み・検査・書き |

依存の向きは、欄 → `api.ts` → API → 読み書きの部品 → `files.py`・`qa_yaml.py`。`lean_setting.py` と `impl_flow.py` は本体の `app/` を読み込まない。

## 決めたこと

### 実装の進め方は `impl-flow.yaml` の `implementer`・`review`
_From: baseline-source-sync_
- **決めたこと**: 欄は `implementer`(`main`/`subagent`、既定 `main`)と `review`(`task`/`major`/`none`、既定 `major`)を選ぶ。欠けた鍵は既定、知らない鍵は保存で残さない。kiro のプラグインが無効のプロジェクトでは、API が 404 を返し、欄を出さない。画面は git の操作をしない。
- **理由**: ファイルを開かずに、いつもの進め方を切り替えられるようにする。画面が書けるのは決まった項目と値だけにする。

### Lean を使うかは `lean.yaml` の `enabled: true | false`
_From: baseline-source-sync_
- **決めたこと**: 新しいファイル `.kiro/settings/lean.yaml` に鍵 `enabled`(真偽)を 1 つ置く。ファイルや鍵が無い、値が真偽でない、読めないときは `true`(使う)で動く。値が真偽でないときと読めないときは、問題も返す。保存は `enabled` の 1 行だけを書く。API は厳密な真偽だけを受け(`"false"` の文字や `0`、余分な鍵は 422)、kiro のプラグインが無効のプロジェクトは 404、書けない場所は 500。鍵と値の綴りは、後の版のスキルと画面が読むので変えない。
- **理由**: Lean の判断は discovery と設計が読む物で、実装の段の `impl-flow.yaml` とは読む段が違う。真偽の方が画面と読み書きで誤りが少ない。

### Lean の欄は実装の進め方の欄のすぐ後ろ
_From: baseline-source-sync_
- **決めたこと**: 見出しは「Lean による証明」、選択肢は「使う」(既定)と「使わない」で、それぞれ、選ぶと何が起きるかの説明を添える。保存のボタンと表示は実装の進め方の欄と同じ。kiro のプラグインが無効のプロジェクトでは何も描かない。スマホの幅(390x844)でも 1 列で読める。
- **理由**: 同じ種類の設定を 1 か所で選べるようにする。
