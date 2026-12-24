# 設計の下書き: quality-settings-screen

> **承認されていない下書き。** 要件の承認のあと、これを材料に書類を書く。
> 変更の大きさは `large` なので、`design.md` にするときは、ひな形の節を全部書く。Lean のモデルを先に作り、`## Lean Model` の節も書く。

## Overview

**Purpose**: Web チャットのプロジェクトの設定の画面に「品質の基準」の欄を足し、`.kiro/settings/quality.yaml` の 9 つの値を、見て、選んで、保存できるようにする。
**Users**: Web チャットを使う利用者。スマホからも使う。
**Impact**: kiro のプラグインに、設定を書く処理、読み書きの API、画面の欄を足す。品質検査のコマンドは、設定をプロジェクトのフォルダから読むようになる。ファイルの形、既定の値、値の検査は、今の品質検査の物をそのまま使う。

9 つの値:

| キー | 選べる値 |
|---|---|
| `coverage.task`・`coverage.final`・`mutation.task`・`mutation.final` | `all`・`diff`・`none` |
| `coverage.threshold` | 0〜100 の整数 |
| `function_size.complexity`・`statements`・`arguments`・`nesting` | 1 以上の整数 |

### Goals
- 9 つの値を、いま効いている値で表示し、変えて保存できる。
- 保存しても、手書きの部分が変わらない。
- 作業用フォルダでの検証も、保存した値をすぐに使う。
- ファイルの誤り、保存の結果、保存できない理由が画面で分かる。

### Non-Goals
- 検証の決まり 4 つ(`rules`)と、`targets` を画面で変えること。
- はかった結果を画面に出すこと。
- 画面を開いたあとにファイルが手で直されたことを、保存のときに見つけること。

## Boundary Commitments

### This Spec Owns
- `quality.yaml` の 9 つの値を書く処理。
- 読み書きの API(`GET`・`PUT /api/plugins/kiro/projects/{project}/quality-settings`)と、応答の形。
- 設定の画面の「品質の基準」の欄。
- 品質検査のコマンドが、設定を読むフォルダの決め方。

### Out of Boundary
- ファイルの形、既定の値、値の検査、読む処理(`quality/settings.py`・`quality/model.py`)。使うだけで、書き換えない。変えるのは、`settings.read` に渡すフォルダだけである。
- 合否の決め方と、計測の道具を動かすフォルダ。道具は、今と同じく作業用フォルダで動かす。
- 「実装の進め方」と「Lean による証明」の欄。
- 欄を画面に並べる、本体の仕組み。

### Allowed Dependencies
- 向き: 画面の部品 → `api.ts` → `routes.py` → `quality/screen.py`・`quality/writer.py` → `quality/settings.py`・`quality/model.py`・`qa_yaml.py`・`files.py`。
- `ruamel.yaml` を読み込むのは、今と同じく `yaml_engine.py` だけにする。
- `kiro_spec` は、本体の `app/` を読み込まない。新しいパッケージは足さない。

### Revalidation Triggers
- `rules/project-settings.md` の「Where to read」の決まりが変わったとき。
- `quality.yaml` のキーか既定の値、`settings.read`・`settings.parse` の返す形が変わったとき。
- `coverage`・`mutation`・`function_size` に、新しいキーが加わったとき。画面に出すかを決め直す。
- 本体が、設定の画面の欄に渡す値を変えたとき。

## Design Decisions

### 値の文字だけを差し替え、ほかは 1 文字も変えない(2.3、2.4)
- **Decision**: 9 つの値が書かれている位置を調べ、値の文字だけを差し替える。字下げ、空白、コメント、引用符、改行の種類は変えない。無いキーは、そのブロックの終わりに、ブロックの字下げに合わせて足す。値が空のキー(`nesting:`)は、`:` のすぐ後ろに空白と値を入れる。ブロックが無ければ、3 つのブロックと `rules` のうち最後にある物のすぐ後ろに足す。どれも無ければ `version` の後ろ、それも無ければ終わりに足す。ファイルが無いか、中身が無ければ、`version: 1` も書く。
- **Why**: YAML として読んで書き戻すと、字下げや空白が変わる(`../web-copy/research.md` の実測)。要件 2.4 は「書かれていたとおりに残す」である。
- **Not chosen**: web のように、3 つのブロックだけを読んで書き戻す(ブロックの中の空白が変わる)。値の行を正規表現で書き換える(`mutation: {task: none, final: diff}` のような 1 行の書き方を扱えない)。

### 画面で扱わない未知の項目は、保存で消えず、値も変わらない(2.4)
- **Decision**: 最上位のブロックも、3 つのブロックの中のキーも、文字のとおりに残す。書く直前に、できた文字列を読み直し、9 つの値のほかが元と同じことを確かめる。違えば、書かずに断る。
- **Why**: ほかの仕事が `quality.yaml` に項目を足す予定である。画面が知らないうちに消すと、検査の対象や条件が変わる。
- **Not chosen**: 知っている項目だけで書き直す。`impl-flow.yaml` はこの形だが、`quality.yaml` には手書きの部分がある。

### 検証が使う設定は、プロジェクトのフォルダのファイルにする(2.2、5.1〜5.3)
- **Decision**: `check` は、次の順でフォルダを決め、そこの `quality.yaml` の全部を読む。
  1. 作業用フォルダ(`git rev-parse` の `--git-dir` と `--git-common-dir` が違う)でなければ、起動したフォルダ。今と同じである。
  2. 作業用フォルダなら、`--git-common-dir` の親に、`--show-prefix`(最上位からの相対)をつないだフォルダ。そこに `.kiro/` があれば使う。
  3. 2 のフォルダに `.kiro/` が無ければ、起動したフォルダ。
  決めたフォルダにファイルが無ければ、既定の値を使う。結果には、読んだファイルの場所を 1 つ加える。
- **Why**: 利用者が、プロジェクトに 1 つのファイルを正とすると決めた。リポジトリの最上位にあるプロジェクトでは、`impl-flow.yaml`・`lean.yaml` と同じ結果になる。
- **Not chosen**: 9 つの値だけをプロジェクトのフォルダから読み、`targets` は作業用フォルダから読む(1 つのファイルの正が 2 つに分かれる)。「Where to read」をそのまま使う(上と下のフォルダの両方に `.kiro/` があると、下のプロジェクト自身の設定が使われなくなる)。

### 緩めた設定と壊れた設定は、今までどおり結果に出す(5.4、5.5)
- **Decision**: 作業用フォルダのファイルも読み、誤りがあれば、今と同じ `settings_invalid` で不合格にする。誤りが無ければ、基準のコミットの設定と、使った設定を比べる。基準のコミットの設定と、作業用フォルダの設定も比べる。ファイルが無いときは、既定の値と対象なしとして比べる。同じ項目は 1 回だけ載せる。計測の対象を狭めた変更も同じにする。
- **Why**: 使った設定とだけ比べると、その仕事の変更に含まれる、緩めた設定が報告から消える。その設定は、`main` に入ったあとに効く。
- **Not chosen**: 使った設定とだけ比べる。

### 保存のたびに、9 つの値を全部書く(2.1)
- **Decision**: 変えていない値も書く。
- **Why**: 画面に見えていた値とファイルの値が、必ず一致する。既定の値があとで変わっても、保存した値は変わらない。おかしな値も、保存で直る。
- **Not chosen**: 変えた値だけを書く。

### 書き方が壊れたファイルには保存しない(2.4、2.6)
- **Decision**: YAML として読めないとき、または 3 つのブロックのどれかが「キー: 値」の並びでも空でもないときは、409 で断り、理由を返す。256 KB を超えるファイルと、文字コードが UTF-8 でないファイルも、同じ 409 にする。値だけがおかしいファイル(`threshold: 150`)には保存できる。
- **Why**: 読めないファイルからは、手書きの部分を取り出せない。
- **Not chosen**: 既定の値で新しく作り直す。手書きの部分が消える。

### 値の範囲は、品質検査と同じ検査で確かめる(2.7)
- **Decision**: サーバーは、9 つのキーがそろっていることと、値の型を確かめたあと、`settings.parse` に通す。誤りは 422 で、理由を 1 つの文字列で返す。画面が送る前に確かめるのは、数値の欄が整数であることだけにする。
- **Why**: 0〜100 などの範囲を 2 か所に書くと、食い違う。本体の共通の通信の処理は、理由が 1 つの文字列のときだけ、画面にそのまま渡す。
- **Not chosen**: API の本文を型で受ける。誤りが文の並びになり、画面に理由が出ない。

### 応答は、いま効いている値と既定の値だけを持つ(1.2、1.4〜1.6)
- **Decision**: 項目ごとに `{value, default}` を返す。値がファイルの物か既定かは返さない。
- **Why**: 要件が求めておらず、画面も使わない。今の `settings.read` も返さない。
- **Not chosen**: 出どころを `settings.read` に足す。品質検査に要らない値が増える。

### ファイルの誤りには、項目のキーを添える(3.1)
- **Decision**: `problems` は `{key, reason}` の並びにする。`key` は `coverage.threshold` のような項目のキーか、`file` である。ファイルに書かれた値を 1 つずつ `settings.parse` に通し、出た誤りをその項目の物とする。残った誤りは `file` にする。画面は、項目の誤りをその項目の下に、`file` の誤りを欄の先頭に出す。
- **Why**: `settings.read` の誤りは文だけで、どの項目の物かを持たない。
- **Not chosen**: 文の中のキーの名前を探す。文を直すと壊れる。

### 欄は「Lean による証明」のすぐ後ろに置く(1.1)
- **Decision**: 並びは、実装の進め方、Lean による証明、品質の基準にする。kiro が無効のプロジェクトでは、API が 404 を返し、欄を出さない。
- **Why**: 今の仕様が、Lean の欄を実装の進め方のすぐ後ろと決めている。
- **Not chosen**: web と同じく、2 つの欄の間に入れる。今の仕様の決定を変えることになる。

### 応答の組み立てと検査は `quality/screen.py` に置く
- **Decision**: `routes.py` に置くのは、2 つの関数と、誤りの HTTP の状態への読み替えだけにする。
- **Why**: `routes.py` は薄い層と決まっている。`kiro_spec/` に置けば、カバレッジとミューテーションテストの対象にも入る。
- **Not chosen**: web と同じく `routes.py` に置く。

### 数を入れる欄とメニューを使う(1.3〜1.5、4.1、4.2)
- **Decision**: はかる範囲はドロップダウンのメニュー、数値は数字のキーボードが出る入力欄にする。既定の選択肢には「（既定）」を付け、数値の横には「既定 90」のように出す。
- **Why**: 4 つのはかる範囲をラジオボタンで並べると、スマホで縦に長くなる。
- **Not chosen**: ほかの 2 つの欄と同じラジオボタン。

画面の言葉:

| 場所 | 言葉 |
|---|---|
| 見出しと説明 | 「品質の基準」「検証のときに、テストの質をどこまで確認するかを決めます。」 |
| `coverage` | 「カバレッジ」(テストで実行されたコードの割合)、「タスクの検証」「最終の検証」「合格の基準（%）」 |
| `mutation` | 「ミューテーションテスト」(コードをわざと壊して、テストが気づくかを確認する)、「タスクの検証」「最終の検証」 |
| `function_size` | 「関数の大きさの上限」(変更した関数がこれを超えると不合格)、「分岐の多さ」「文の数」「引数の数」「入れ子の深さ」 |
| はかる範囲 | 「全体」「差分」「なし」 |
| 保存 | 「保存」「保存しました」 |

## File Structure Plan

### Directory Structure
```
plugins/kiro/
├── backend/kiro_spec/quality/
│   ├── writer.py                 # 新規。9 つの値を書く (2.1, 2.3, 2.4)
│   └── screen.py                 # 新規。応答の組み立てと、送られた値の検査 (1.2, 1.4〜1.6, 2.5, 2.7, 3.1)
├── backend/tests/
│   ├── test_kiro_quality_saving.py        # 新規。保存で書かれるファイルのテスト (2.1, 2.3, 2.4)
│   └── test_kiro_quality_settings_api.py  # 新規。応答、検査、誤りのテスト (1.2, 1.4〜1.6, 2.1, 2.5〜2.7, 3.1)
└── frontend/
    ├── components/quality-settings.tsx    # 新規。欄の表示、選択、保存 (1.2〜1.5, 2.1, 2.6, 2.7, 3.1, 4.1, 4.2)
    ├── components/quality-settings.test.tsx
    ├── slots/quality-section.tsx          # 新規。開くたびに今の値を読む (1.1, 2.5)
    └── slots/quality-section.test.tsx
```

### Modified Files
- `backend/kiro_spec/yaml_engine.py`・`qa_yaml.py` — 値が書かれている位置を返す関数を足す(2.4)
- `backend/kiro_spec/quality/runner.py`・`diff.py` — 設定を読むフォルダを決め、緩めた変更の比べ方を直す(2.2、5.1〜5.5)
- `backend/tests/` の品質検査のテスト — 作業用フォルダとプロジェクトのフォルダで設定が違う場合を足す(5.1、5.2)
- `rules/quality-gate.md` — 設定を読む場所の説明を直す(5.1、5.2)
- `backend/routes.py` — `GET` と `PUT` を足す(1.2、2.1、2.6、2.7)
- `backend/tests/test_kiro_boundary_http_routes.py` — HTTP を通すテストを 1 つ足す(2.1)
- `backend/tests/test_kiro_plugin.py`、`frontend/gate.test.tsx` — 期待する欄の並びに `quality` を足す(1.1)
- `frontend/api.ts` — 型と、読み書きの呼び出しを足す(1.2、2.1)
- `frontend/index.tsx`、`plugin.json` — 欄を登録する。`plugin.json` の版は変えない(1.1)
- `README.md` — 欄と API の説明を足す
- `rules/project-settings.md` — 画面が書くファイルを 3 つに直す。「Not covered」から `quality.yaml` を外し、コマンドが同じ決まりで読むことを書く(5.1)

## API Contract

| Method | Endpoint | Request | Response | Errors |
|---|---|---|---|---|
| GET | `/api/plugins/kiro/projects/{project}/quality-settings` | — | `QualitySettings` | 404、503 |
| PUT | 同上 | `QualityValues` | `QualitySettings`(書いたあとに読み直した物) | 404、409、422、500、503 |

```ts
type Scope = 'all' | 'diff' | 'none'
type QualityItem<T> = { value: T; default: T }
type QualityValues = {
  coverage: { task: Scope; final: Scope; threshold: number }
  mutation: { task: Scope; final: Scope }
  function_size: { complexity: number; statements: number; arguments: number; nesting: number }
}
type QualitySettings = {
  coverage: { task: QualityItem<Scope>; final: QualityItem<Scope>; threshold: QualityItem<number> }
  mutation: { task: QualityItem<Scope>; final: QualityItem<Scope> }
  function_size: Record<'complexity' | 'statements' | 'arguments' | 'nesting', QualityItem<number>>
  problems: { key: string; reason: string }[]
}
```

| 場面 | 応答 | 画面 |
|---|---|---|
| プロジェクトが無い、kiro が無効 | 404 | 欄を出さない |
| 形か値の誤り | 422、理由の文 | 理由を出し、入力を残す |
| ファイルの書き方が壊れている | `GET` は 200 で、既定の値と `problems`。`PUT` は 409、理由の文 | 理由を出し、入力を残す |
| 書けない(権限、行き先がリンク) | 500、「保存できませんでした: …」 | 理由を出し、入力を残す |
| YAML のパッケージを用意できない | 503(今ある処理のまま) | 読むときは欄を出さない。保存のときは理由を出す |

応答には、どれも `Cache-Control: no-store` を付ける。

## Testing Strategy

### Test Interfaces

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|---|---|---|---|---|---|
| `QualitySection` | `project` を受け取り、今の値を読んで欄を出す | New | `QualitySettings` の固定の表示 | `routes.get_quality_settings`、`QualitySettings` | 1.1、2.5 |
| `QualitySettings` | `project` と `initial` を受け取り、表示、選択、保存をする | New | 見出しと、応答の `problems` の文だけ。「保存」を押すと、決まった 9 つの値を送る | `routes.put_quality_settings` | 1.2〜1.5、2.1、2.6、2.7、3.1、4.2 |
| `routes.get_quality_settings` | API Contract の `GET` | New | どの項目も、テストで使わない仮の値(はかる範囲は `diff`、数値は 97)。`problems` に「仮の応答」を 1 件 | — | 1.2、1.4〜1.6、2.5、3.1 |
| `routes.put_quality_settings` | API Contract の `PUT` | New | `GET` と同じ値。ファイルは書かない | — | 2.1、2.3、2.4、2.6、2.7 |
| `quality.settings.read` | 品質検査が設定を読む、今ある入口。保存した結果を確かめるために呼ぶ | Existing | — | — | 2.1、2.3 |

`kiro-quality check` の入口(`cli.main`。今ある物)も呼び、保存した値で合否が決まることを確かめる(2.2、5.1、5.2)。

### Test Boundaries

| Boundary | Real check | Fake | Requirements |
|---|---|---|---|
| ファイルの読み書き(`kiro_spec.files`) | 下の HTTP のテストが、実際のファイルに 1 回書く | メモリの中のファイル | 1.2、1.4〜1.6、2.1、2.3〜2.7、3.1 |
| HTTP(サーバーの側) | `test_kiro_boundary_http_routes.py` の 1 つ。読む、保存する、形の誤りで断る | 関数を直接呼ぶ | 1.2、2.1、2.7 |
| 通信(画面の側) | 無し。実際の画面での確認で見る | `@/test/msw` | 1.1、2.1、2.5〜2.7 |

時計は使わない。別のプロセスの起動も、このスペックのコードには無い。YAML のパッケージを用意する処理は、今ある 503 のテスト(`test_kiro_boundary_http_routes.py`)に、足した `GET` の URL を加えて確かめる。

### Items

**`routes.put_quality_settings`**
- ファイルが無い、空、コメントだけ、ブロックの一部が無い、ブロックが 1 行の書き方、ブロックが空。どれも 9 つの値が書かれ、品質検査が誤りなしで読める(2.1、2.3)
- コメント、空行、引用符、字下げ、CRLF の改行、終わりの改行の有無が違うファイルで、3 つのブロックのほかが 1 文字も変わらない(2.4)
- 未知の項目が残る。最上位のブロックと、3 つのブロックの中のキー(複数行と 1 行の書き方)(2.4)
- 入力をいろいろに作るテスト: 9 つの値は送った値になり、ほかの中身は元のまま(2.1、2.4)
- 範囲の外の値と形の誤りは 422、壊れたファイルは 409、書けない場所は 500。大きすぎるファイルと、UTF-8 でないファイルは 409。どれもファイルは変わらず、理由は日本語の 1 つの文字列(2.4、2.6、2.7)
- 保存の途中で、行き先のフォルダがプロジェクトの外へのリンクに替わっても、外には書かない(2.6)
- 新しいファイルは、ほかの利用者も読める権限(0644)で作る。今あるファイルの権限は変えない(2.1)
- プロジェクトが無いとき、kiro が無効のときは 404 で、ファイルを作らない(1.1)
- 成功と失敗のどちらの応答にも `Cache-Control: no-store` が付く(2.5)

**`kiro-quality check`**
- 作業用フォルダとプロジェクトのフォルダで設定が違うとき、プロジェクトのフォルダの値で合否が決まる(2.2、5.1)
- プロジェクトのフォルダにファイルが無く、作業用フォルダにコピーがあるとき、既定の値を使う(5.2)
- プロジェクトのフォルダに `.kiro/` が無いとき、作業用フォルダのファイルを使う。作業用フォルダではない場所と、下のフォルダのプロジェクトでも、起動したフォルダのファイルを使う(5.3)
- 作業用フォルダでだけ緩めた設定と、狭めた対象も一覧に載る。両方で緩めた項目は 1 回だけ載る(5.4)
- 作業用フォルダでファイルを消したことも、緩めた変更として載る(5.4)
- 作業用フォルダのファイルだけが壊れているときも、`settings_invalid` で不合格になる(5.5)

**`routes.get_quality_settings`**
- ファイルが無いときと、一部だけ書かれているときの値と既定の値(1.2、1.4〜1.6)
- 手で書き換えたあとの値を返す(2.5)
- 値の誤りは項目のキー、ほかの誤りは `file`。同じ文を 2 回出さない(3.1)
- プロジェクトが無いとき、kiro が無効のときは 404(1.1)
- 成功と失敗のどちらの応答にも `Cache-Control: no-store` が付く。YAML のパッケージを用意できないときは 503(2.5)

**`QualitySettings` と `QualitySection`**
- 9 つの値、3 つの選択肢、既定の印を出す(1.2〜1.5、4.2)
- 保存で 9 つの値を送り、「保存しました」を出す。失敗したら理由を出し、入力を残す(2.1、2.6、2.7)
- 数値の欄が整数でなければ、送らずに理由を出す(2.7)
- 誤りを、項目の下か欄の先頭に出す(3.1)
- プロジェクトが変わると読み直す。読めなければ何も出さない(1.1、2.5)
- 欄の並びを確かめる今あるテスト 2 つで、`quality` が `lean` のすぐ後ろにある(1.1)

**実際の画面での確認**
- `.host/` の web で、390x844 の幅で開く。欄が横にはみ出さず、値を変えて保存できる(1.1、2.1、4.1、4.2)
- sdd の `quality.yaml` の写しに保存し、9 つの値のほかが変わらない(2.4)
