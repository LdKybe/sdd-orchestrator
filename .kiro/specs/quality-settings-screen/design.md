# Design Document: quality-settings-screen

## Overview

**Purpose**: Web チャットのプロジェクトの設定の画面に「品質の基準」の欄を足し、品質の設定のファイル(`.kiro/settings/quality.yaml`)の 9 つの値を、見て、選んで、保存できるようにする。
**Users**: Web チャットを使う利用者。スマホからも使う。
**Impact**: kiro のプラグインに、設定を書く処理、読み書きの API、画面の欄を足す。ファイルの形、既定の値、値の検査は `quality-gate` の物をそのまま使う。

画面が扱う 9 つの値:

| キー | 種類 | 選べる値 |
|---|---|---|
| `coverage.task`・`coverage.final`・`mutation.task`・`mutation.final` | 範囲 | `all`・`diff`・`none` |
| `coverage.threshold` | 整数 | 0〜100 |
| `function_size.complexity`・`statements`・`arguments`・`nesting` | 整数 | 1 以上 |

### Goals
- 9 つの値を、いま効いている値(ファイルに無ければ既定)で表示し、変えて保存できる(1.1〜1.6、2.1)。
- 保存しても、手書きの部分(`version`・`rules`・`targets`・知らないキー・コメント)が 1 文字も変わらない(2.3、2.4)。
- ファイルの誤り、保存の結果、範囲の外の値の理由が、画面で分かる(2.6、2.7、3.1)。

### Non-Goals
- `rules`(決まり 4 つ)と `targets` を画面で変えること。
- はかった結果を画面に出すこと。
- 開いたあとにファイルが手で直されたことを、保存のときに見つけること(Design Decisions)。
- コミットや push。画面はファイルを書くだけ。

## Boundary Commitments

### This Spec Owns
- 品質の設定のファイルを書く処理(`kiro_spec/quality/writer.py`)。書くのは 9 つの値だけ。
- 読み書きの API(`GET`・`PUT /api/plugins/kiro/projects/{project}/quality-settings`)と、その応答の形。
- プロジェクトの設定の画面の「品質の基準」の欄(`plugin.json` の枠、スロット、部品、文言)。

### Out of Boundary
- 設定のファイルの形・既定の値・値の検査・読む処理(`quality-gate` の `settings.py`・`model.py`)。このスペックは `settings.py` と `model.py` を書き換えない。
- 合否を出すコマンドと、スキルへの組み込み(`quality-gate`)。
- 「実装の進め方」の欄(`impl_flow.py`、`impl-flow-settings.tsx`)。今の動きのまま変えない。
- 本体の、プラグインの欄を並べる仕組み(`project-settings.sections` のスロット)。使うだけ。

### Allowed Dependencies
- `kiro_spec.quality.settings` の `read` と `parse`、`kiro_spec.quality.model` の既定の値と範囲の 3 つの値。頼るのは、`quality-gate` の設計に書かれた形だけ(`Loaded` が、いま効いている値・キーごとの出どころ・問題の文の並びを持つ)。値の範囲(0〜100、1 以上)を、このスペックの側で持ち直さない。
- `kiro_spec.qa_yaml.load`(今のファイルの中身と、書いたあとの読み直し)と ruamel.yaml(往復の読み書き。今ある依存)。新しい依存は足さない。
- `kiro_spec.impl_flow.available`(欄を出す条件)。呼ぶのは `routes.py` だけ。`kiro_spec.quality` の中からは `impl_flow` を読み込まない(`quality-gate` の決まり)。
- 向き: 画面の部品 → `api.ts` → `routes.py` → `quality.writer`・`quality.settings` → `quality.model`。`writer` は `settings` を呼んでよく、逆は呼ばない。

### Revalidation Triggers
- `quality-gate` が、設定のファイルのキー・値・既定、`settings.read`・`settings.parse` の返す形(`Loaded`)、`model` の定数の名前を変える → API の応答の組み立てと、画面の項目の表を確かめ直す。
- `quality-gate` が、画面の扱う塊(`coverage`・`mutation`・`function_size`)にキーを足す → 画面に出すかを決め直す(足されたキーは、保存しても残る)。
- 本体が `project-settings.sections` のスロットの約束(渡す props)を変える → スロットを確かめ直す。

## Design Decisions

### 書く処理は `kiro_spec/quality/writer.py` に置き、`settings.py` は書き換えない
- **Decision**: `quality-gate` の設計は「書く処理は、あちらのスペックがこのモジュールに足す」としている。足す先は、同じパッケージ(`kiro_spec/quality/`)の新しいファイル `writer.py` にする。
- **Why**: `settings.py` は `quality-gate` の実装が作るファイルで、実装の時期が重なると同じファイルを 2 つのスペックが直すことになる。別のファイルなら、`quality-gate` の「読むだけ。書かない」という境界が、ファイルの単位でそのまま残る。
- **Not chosen**: `settings.py` に `write` を足す。`impl_flow.py` のように読み書きを 1 つのファイルに置く前例に合うが、合否を出すコマンドが読み込むモジュールに、書く処理が入る。

### 保存は、画面が扱う塊の本体だけを書き直し、ほかは元の文字のまま戻す(2.3、2.4)
- **Decision**: 保存の手順は次のとおり。
  1. 今のファイルを、改行を変えずに読む(改行の変換をしない読み方)。無いとき、空のとき、コメントと空行だけのときは「中身が無い」として扱い、あった文字はそのまま残す。
  2. 文字列を、最上位のキーごとの区切りに分ける。区切りは「前置き」と「本体」から成る。本体は、行の頭から始まるキーの行から、その塊の最後の中身の行(字下げされた行か、キーの行そのもの)まで。そのあとに続く空行と、行の頭から始まるコメントの行は、次の区切りの前置き(最後の区切りのあとなら、ファイルの末尾の部分)にする。
  3. `coverage`・`mutation`・`function_size` の本体だけを、ruamel.yaml の往復の読み書き(引用符を保つ、行を折り返さない)で読み、画面の値を入れて書き戻す。前置きは元の文字のまま。値が空の塊(`coverage:` だけ)は、無い塊と同じに作り直し、その場所に置く。
  4. 塊が無ければ、新しい本体を作って差し込む。置く場所は、3 つの塊と `rules` のうち最後にある物の本体のすぐ後ろ(その後ろのコメントや空行より前)、どれも無ければ `version` の本体のすぐ後ろ、それも無ければ、あった文字の後ろ。中身が無かったときは、`version: 1` も書く。
  5. ほかの区切り(`version`・`rules`・`targets`・知らないキー)と、全部の前置きは、元の文字のままつなぐ。書き直した本体の改行は、元のファイルの改行(CRLF か LF。無ければ LF)に合わせる。本体をつなぐ先の行が改行で終わっていなければ、改行を補う。
  6. できた文字列を `qa_yaml.load` で読み直し、「元の中身の 9 つの値を差し替えた物」と等しいことを確かめる。等しくなければ、書かずに断る。
  7. 改行を変えずに一時ファイルに書いて置き換える(`impl_flow.write` と同じやり方。書く先がプロジェクトの内側で、途中にシンボリックリンクが無いことも確かめる。`impl_flow` は読み込めないので、同じ確かめを `writer.py` に持つ)。
- **Why**: 往復の読み書きは、コメント・引用符・`[a, b]` の書き方・並びを残すが、実測では、字下げの幅が標準と違う塊を標準の幅に直し、塊の後ろのコメントの前後に新しいキーを置き、改行を LF で書いた(`research.md` の Viability Check)。ファイルの全体を往復にかけると、手書きの `targets` の空白が変わりうる。往復にかける範囲を画面の塊の本体に限り、塊の前後のコメントと空行を前置きとして外に出せば、手書きの部分は 1 文字も変わらず、`targets` の上のコメントが塊の中に取り込まれることもない。6 の読み直しは、区切りの分け方が想定しない書き方(最上位が `{ }` の形、など)に当たっても、壊れたファイルを書かないための最後の確かめ。
- **Not chosen**: `qa_yaml` で読んで dict を書き直す。コメントと書き方が全部落ちる。ファイルの全体を往復で書き直す。上の実測のとおり、手書きの部分の空白が変わる。キーの行を正規表現で書き換える。`mutation: {task: diff, final: diff}` のような書き方を扱えない。
- **決まりの直し**: `qa_yaml.py` の頭の説明は「ruamel.yaml を import するのはこのモジュールだけ」と書いている。`quality-gate` の設計は `kiro_spec.quality` に ruamel.yaml を許しているので、`writer.py` が往復の読み書きのために直接 import し、`qa_yaml.py` の説明を「QA の記録の YAML は」と範囲を限る形に直す。`qa_yaml` に往復の入口を足すことはしない(QA の記録には要らない読み方で、`qa_yaml` の「落とし穴を止めて読む」という役目と合わない)。

### 保存のたびに 9 つの値を全部書く
- **Decision**: 画面で変えた値だけでなく、9 つの値を全部ファイルに書く。3 つの塊の中の、9 つのほかのキー(あとの版が足すキー)とコメントは残す。
- **Why**: 画面に見えている値と、ファイルの値が、保存のあとに必ず一致する。おかしな値が書かれていた項目も、保存で画面の値に置き換わって直る。`impl-flow` の画面も、2 つの値を両方書く。
- **Not chosen**: 変えた値だけを書く。既定のままの項目はファイルに書かれず、`quality-gate` の既定の値があとで変わると、画面で保存した値のつもりの物が変わる。

### 書き方が壊れたファイルには保存しない(2.4、3.1)
- **Decision**: 今のファイルが YAML として読めないとき(中身があるのに `qa_yaml.load` が断る物。重複キー、アンカー、文字コードの誤りを含む)、画面の扱う塊が対応表でも空でもないとき(`coverage: 3` など)は、保存を断り、理由を返す(409)。ファイルは書き換えない。中身が無いファイル(空、コメントだけ)は、壊れているとは扱わず、保存できる。9 つの値がおかしいだけのとき(`threshold: 150`)と、`rules`・`targets` の中がおかしいだけのときも、保存できる。
- **Why**: 読めないファイルからは、手書きの部分を取り出せない。既定から書き直すと `targets` が消え、検証が「道具が無い」で不合格になる。断れば、利用者はファイルを直す必要に気づける。空のファイルは、`quality-gate` が「既定で動く。問題にしない」と決めているので、画面も問題にしない。
- **Not chosen**: 既定の値から新しいファイルを書く。壊れたファイルを直せるが、手書きの部分を黙って消す。

### 値の検査は、`quality-gate` の検査に通して行い、理由を日本語の文で返す(2.7)
- **Decision**: `PUT` のハンドラは、本体の形(3 つの塊と 9 つのキーがちょうどあること、範囲は文字、数値は整数で、真偽・小数・空でないこと)を自分で確かめ、次に、受け取った 9 つの値だけを書いた YAML の文字列を作って `settings.parse` に渡す。問題が 1 つでも返れば、422 で断り、その問題の文を `detail` に入れる。形の誤りも 422 で、`detail` は「カバレッジの合格の基準は、整数で入れてください。」のような文にする。どちらも `detail` は 1 つの文字列にする(pydantic の既定の、並びの形の誤りを返さない)。画面は、送る前に「空でない整数であること」だけを確かめ、範囲の検査はサーバーに任せて、返った文を出す。
- **Why**: 範囲(0〜100、1 以上)と、範囲の外の値の文は、`quality-gate` の検査だけが持つ。検証が不合格にする値と、画面が断る値が、必ず一致する。`quality-gate` の設計に下限・上限の定数は書かれていないので、定数に頼らない。本体の共通の呼び出し(`request`)は、`detail` が文字列のときだけ、その文を画面に渡す(並びのときは「失敗しました (422)」になる)。
- **Not chosen**: 下限・上限を `routes.py` と画面に書く。`quality-gate` が値を変えると食い違う。pydantic の型で受けて、既定の誤りを返す。画面に理由の文が出ない。

### 欄を出す条件は「実装の進め方」と同じにする(1.1)
- **Decision**: 実装のスキル(`.claude/skills/kiro-impl/SKILL.md`)があるプロジェクトだけに欄を出す。`routes.py` が `impl_flow.available` を呼び、応答の `available` に入れる。無いプロジェクトへの `PUT` は 409(`no_skill`)。
- **Why**: 品質の確かめは kiro のスキルの検証から呼ばれるので、スキルの無いプロジェクトでは設定に意味が無い。同じ画面の 2 つの欄が、同じ条件で出たり消えたりする。
- **Not chosen**: `quality.yaml` があるプロジェクトだけに出す。ファイルが無いプロジェクトで、画面から最初の設定を作れない。

### ファイルの誤りは、項目のキーを添えて返す(3.1)
- **Decision**: API の `problems` は、`{key, reason}` の並びにする。`key` は 9 つのキーのどれか、または `file`(ファイルの全体、画面の外の部分)。画面は、`key` が 9 つのどれかなら、その項目の欄のすぐ下に文を出し、`file` なら欄の頭に並べる。項目ごとの問題は、`routes.py` が次のように作る。今のファイルを `qa_yaml.load` で読み、9 つのキーのうちファイルに書かれている物について、そのキーと値だけを書いた YAML の文字列を `settings.parse` に渡し、返った問題の文をそのキーの問題にする。`settings.read` の問題のうち、こうして項目に付いた文と同じでない物は `file` にする。ファイルが YAML として読めないときは、全部 `file`。
- **Why**: `quality-gate` の設計では、`Loaded` の問題は「文の並び(日本語)」で、どの項目の問題かを別に持たない。値を 1 つずつ同じ検査に通せば、`quality-gate` の形を変えずに、どの項目かが決まる。同じ検査が同じ値に出す文は同じなので、項目に付いた文は `file` の側から外せる。文が違って外せなかったときは、同じ問題が欄の頭にも出るだけで、消えることは無い。
- **Not chosen**: 文の中のキーの名前を読み取る。文の書き方に頼る。`quality-gate` の `Loaded` に項目のキーを足してもらう。形としては素直だが、合否を出す側には要らない物を、あちらの約束に足すことになる。`quality-gate` があとで項目のキーを持つようになったら、ここの組み立てはそれを使う形に直せる(API の形は変わらない)。

### 開いたあとの手の直しとの食い違いは見つけない
- **Decision**: 保存は、そのときのファイルを読み、9 つの値だけを差し替える。画面を開いたときの版との比較はしない。
- **Why**: 9 つのほかの所の手の直しは、保存しても残る。9 つの値を同時に手と画面で変えた場合だけ、あとに保存した画面の値が勝つ。保存のあと、画面は書いたあとのファイルの値を出す(2.5)。`impl-flow` の画面も同じ。

## File Structure Plan

### Directory Structure
```
app/plugins/kiro/
├── backend/kiro_spec/quality/
│   └── writer.py                          # 新規。9 つの値を quality.yaml に書く。区切りに分ける・塊を往復で書き直す・読み直して確かめる・一時ファイルで置き換える(2.1, 2.2, 2.3, 2.4)
├── backend/tests/
│   ├── test_kiro_quality_writer.py        # 新規。書く処理の入口(writer.write)を通す試験(2.1, 2.3, 2.4)
│   └── test_kiro_quality_settings_api.py  # 新規。API を通す試験(1.2〜1.6, 2.1, 2.2, 2.5〜2.7, 3.1)
└── frontend/
    ├── components/quality-settings.tsx       # 新規。「品質の基準」の欄。項目の表、選択、数値の入力、保存、誤りと結果の表示(1.2〜1.5, 2.6, 2.7, 3.1, 4.1, 4.2)
    ├── components/quality-settings.test.tsx  # 新規。部品の試験
    ├── slots/quality-section.tsx             # 新規。開くたびに今の値を読んで部品に渡す(1.1, 2.5)
    └── slots/quality-section.test.tsx        # 新規。スロットの試験
```

### Modified Files
- `app/plugins/kiro/backend/routes.py` — `GET`・`PUT /projects/{project}/quality-settings` を足す。応答の組み立て(`settings.read` の結果から 9 つの項目へ。項目ごとの問題は `settings.parse` で作る)、本体の形の確かめと `settings.parse` による値の検査、誤りの写し(1.2, 1.4, 1.5, 1.6, 2.1, 2.6, 2.7, 3.1)
- `app/plugins/kiro/frontend/api.ts` — 型 `QualitySettings` と、`fetchQualitySettings`・`saveQualitySettings`(1.2, 2.1)
- `app/plugins/kiro/frontend/index.tsx` — `sections` に `quality` を足す(1.1)
- `app/plugins/kiro/plugin.json` — `slots` の `impl-flow` のすぐ後ろに `{ "id": "quality", "slot": "project-settings.sections" }` を足す(1.1)
- `app/plugins/kiro/backend/kiro_spec/qa_yaml.py` — 頭の説明の「ruamel.yaml を import するのはこのモジュールだけ」を、QA の記録の YAML に限る書き方に直す(説明の文だけ。動きは変えない)
- `app/plugins/kiro/README.md` — 設定の画面の欄と API の説明を足す

## Components and Interfaces

`routes.py`・`api.ts`・画面の部品が同じ形に合わせる必要があるので、API の約束だけを書く。

### API Contract

| Method | Endpoint | Request | Response | Errors |
|---|---|---|---|---|
| GET | `/api/plugins/kiro/projects/{project}/quality-settings` | — | `QualitySettings` | 404(プロジェクトが無い) |
| PUT | 同上 | `QualityValues` | `QualitySettings`(書いたあとに読み直した物) | 404、409 `no_skill`、409(書き方が壊れている。`detail` に理由の文)、422(形の誤りか、値が範囲の外。`detail` は 1 つの文字列で、理由の文)、500(書けなかった。`detail` に「保存できませんでした: …」) |

```ts
type Scope = 'all' | 'diff' | 'none'
type QualityKey =
  | 'coverage.task' | 'coverage.final' | 'coverage.threshold'
  | 'mutation.task' | 'mutation.final'
  | 'function_size.complexity' | 'function_size.statements'
  | 'function_size.arguments' | 'function_size.nesting'

/** value はいま効いている値(ファイルに無い・おかしいときは既定)。source はその出どころ。default は既定の値(model の既定の写し) */
type QualityItem<T> = { value: T; source: 'file' | 'default'; default: T }

type QualityValues = {
  coverage: { task: Scope; final: Scope; threshold: number }
  mutation: { task: Scope; final: Scope }
  function_size: { complexity: number; statements: number; arguments: number; nesting: number }
}

type QualitySettings = {
  available: boolean                       // 実装のスキルがあるプロジェクトか
  coverage: { task: QualityItem<Scope>; final: QualityItem<Scope>; threshold: QualityItem<number> }
  mutation: { task: QualityItem<Scope>; final: QualityItem<Scope> }
  function_size: { complexity: QualityItem<number>; statements: QualityItem<number>; arguments: QualityItem<number>; nesting: QualityItem<number> }
  problems: { key: QualityKey | 'file'; reason: string }[]
}
```

- どちらの応答も `Cache-Control: no-store`(`impl-flow` と同じ)。
- `PUT` は、同じ本体を 2 回送っても同じ結果になる。
- `GET` は例外を出さない。ファイルが読めないときも、既定の値と `problems` を返す(1.6、3.1)。
- `PUT` の誤りの文は、本体の共通の呼び出し(`request`)が `Error` の文にするので、画面はそのまま出す(`impl-flow` と同じ)。

### 書く処理(`writer.write`)の約束
- 入力: プロジェクトのフォルダと、9 つの値(検査済み)。出力: なし(呼んだ側が `settings.read` で読み直す)。
- 断るとき: 書き方が壊れている・読み直しが合わない → `writer.Broken`(文は利用者に見せる日本語。API は 409)。書けない・書く先がプロジェクトの外やシンボリックリンク → `OSError`(API は 500)。
- 守ること: 書いたあとのファイルを `qa_yaml.load` で読むと、9 つの値は渡した値に等しく、ほかの中身は書く前と等しい。画面の扱う塊の本体のほか(ほかの区切りと、全部の前置き)は、文字として書く前と等しく、改行の種類も変わらない。

### 画面の文言(4.2)

欄の見出しは「品質の基準」。説明は「検証のときに、テストの質をどこまで確かめるかを決めます。」。

| 項目 | 画面の言葉 |
|---|---|
| 範囲の 3 つの値 | 「全体」(プロジェクトのコード全部)、「差分」(そのスペックで変えたコードだけ)、「なし」(確かめない) |
| `coverage.*` の見出し | 「カバレッジ」(テストで実行されたコードの割合) |
| `mutation.*` の見出し | 「ミューテーションテスト」(コードをわざと壊して、テストが気づくかを確かめる) |
| `task`・`final` | 「タスクのレビューのとき」「最後の検証のとき」 |
| `coverage.threshold` | 「合格の基準(%)」 |
| `function_size.*` の見出し | 「関数の大きさの上限」(変えた関数がこれを超えると不合格) |
| `complexity`・`statements`・`arguments`・`nesting` | 「分岐の多さ」「文の数」「引数の数」「入れ子の深さ」 |
| 保存の結果 | 「保存しました」。失敗は、サーバーの理由の文 |

- 範囲は、項目ごとの選択の欄(`<select>`)にする。4 つをラジオで並べると、スマホの幅で 12 行になる。既定の値の選択肢には「(既定)」を付ける。どれが既定かは、応答の `default` から取り、画面には持たない。数値の欄には、既定の値を欄の横に「既定 90」のように出す。
- 数値は、数字のキーボードが出る入力欄(`inputMode="numeric"`)にする。下限・上限は画面に持たず、範囲の外の値の理由は、サーバーが返した文を出す。
- 文言は実装のときに、画面で読んで直してよい。直すのは言葉だけで、項目と値は変えない。

## Testing Strategy

試験は、入口(API、`writer.write`、画面の部品)を通して書く。内側の関数(区切りに分ける処理など)を直接は呼ばない。

### 書く処理(`test_kiro_quality_writer.py`)
- コメント・流れの書き方・引用符・字下げの幅が違う塊・知らないキーを持つファイルに保存すると、`coverage`・`mutation`・`function_size` のほかの区切りが、文字として 1 文字も変わらない(2.3、2.4)
- 3 つの塊の中の、行末のコメントと、9 つのほかのキーが残る(2.4)
- 塊のすぐ後ろ(`targets:` のすぐ上)にコメントと空行があるファイルで、塊にキーを足しても、塊を新しく差し込んでも、コメントと空行が `targets:` のすぐ上に残る(2.4)
- 改行が CRLF のファイルは、保存のあとも全部の行が CRLF。末尾に改行の無いファイルに塊を足しても、前の行とつながらない(2.3、2.4)
- 空のファイル、コメントだけのファイルに保存でき、あったコメントが残る。値が空の塊(`coverage:` だけ)は、その場所で作り直される(2.1、2.4)
- ファイルが無いときに保存すると、`version: 1` と 3 つの塊を持つファイルができ、`settings.read` が問題なしで読める(2.1、2.3)
- 塊が一部だけ無いファイル、`mutation: {task: diff, final: diff}` の書き方のファイルでも、9 つの値が書かれ、ほかが残る(2.1、2.4)
- 書き方が壊れたファイル、最上位が対応表でないファイル、塊が対応表でも空でもないファイル(`coverage: 3`)は、断って、ファイルが書き換わらない(2.4)
- 書く先の途中にシンボリックリンクがあると、断る(2.1)
- 性質の試験(Hypothesis): 手書きの部分と 9 つの値をいろいろに作り、保存のあとに「9 つの値は渡した値、ほかの中身は元のまま」が成り立つ(2.1、2.4)

### API(`test_kiro_quality_settings_api.py`)
- ファイルが無いプロジェクトの `GET` が、9 つの既定の値(カバレッジは差分・全体、ミューテーションテストはなし・差分、90、10・50・5・5)を `source: default` で返す。どの項目も `default` に既定の値を持ち、ファイルに別の値が書かれていても変わらない(1.6)
- どちらの応答も `Cache-Control: no-store` を持つ。無いプロジェクトは 404(1.2、2.5)
- 一部だけ書いたファイルの `GET` が、書かれた値を `file`、ほかを `default` で返す(1.2、1.4、1.5、1.6)
- `PUT` のあと、ファイルに 9 つの値があり、応答と次の `GET` がその値を返す(2.1、2.6)
- `PUT` のあと、`quality-gate` の `settings.read` が同じ値を返す(検証が使う読み方で読める)(2.2)
- ファイルを手で書き換えたあとの `GET` が、書き換えたあとの値を返す(2.5)
- 範囲の外の値(基準 150、上限 0、範囲 `some`)と、形の誤り(小数、真偽、空、キーの不足、余分なキー)の `PUT` が 422 で、ファイルが変わらず、`detail` が 1 つの文字列の日本語の文(2.7)
- おかしな値(`threshold: 150`)のあるファイルの `GET` が、その項目の `key` を持つ問題を返し、値は既定。同じファイルへの `PUT` は通り、問題が消える(3.1、2.1)
- `targets` の中がおかしいファイルの `GET` が、`key: file` の問題を返し、項目の問題と同じ文を二重に返さない(3.1)
- 書き方が壊れたファイルの `GET` が `key: file` の問題を返し、`PUT` は 409 でファイルが変わらない(3.1、2.4、2.6)
- 空のファイルの `GET` が問題なしで既定を返し、`PUT` が通る(1.6、2.1)
- 実装のスキルが無いプロジェクトの `GET` は `available: false`、`PUT` は 409(1.1)
- 書けなかったとき(書く先の途中がシンボリックリンク、など)の `PUT` が 500 で、`detail` が「保存できませんでした」で始まる(2.6)

### 画面の部品(`quality-settings.test.tsx`、`quality-section.test.tsx`)
- 4 つの範囲と 5 つの数値が、応答の値で表示される。範囲の選択肢は「全体」「差分」「なし」の 3 つで、応答の `default` の選択肢に「(既定)」が付く(ファイルに別の値が書かれているときも)(1.2、1.3、1.4、1.5、4.2)
- 値を変えて保存すると、9 つの値が `PUT` で送られ、「保存しました」が出る(2.1、2.6)
- 保存が失敗すると、理由の文が出て、選んだ値が画面に残る(2.6)
- 数値の欄を空にするか、整数でない物を入れて保存すると、`PUT` を送らず、理由の文が出る。サーバーが 422 で返した理由の文(基準 150 など)は、そのまま出て、入れた値が残る(2.7)
- `problems` の `key` が項目のとき、その項目の所に文が出る。`file` のとき、欄の頭に出る(3.1)
- `available: false` のとき、何も描かない。スロットは、プロジェクトが変わると読み直す(1.1、2.5)

### 実物での確かめ
- プレビューの環境は main への取り込みのあとにしか使えないので、実装の中の確かめは手元の実物で行う。プレビューでの確かめは、取り込みのあとの反映の手順(`.kiro/steering/workflow.md`)で行う。
- 実装のワークツリーで本物のサーバーとビルドした画面を立て、画面なしのブラウザ(390x844)でプロジェクトの設定の画面を開き、「実装の進め方」の下に「品質の基準」が出て、横にはみ出さず、値を変えて保存でき、ファイルに書かれていることを確かめる(1.1、4.1、2.1)
- 同じ画面で、文言を読んで不自然な所が無いことを確かめる(4.2)
- 保存したあとに `kiro-quality check` を走らせ、結果の JSON が保存した値(例: 基準を変えた値)で判定していることを確かめる(2.2)

## Error Handling

呼ぶ側(画面)が決まった扱いをする失敗だけを書く。

| 場面 | サーバー | 画面 |
|---|---|---|
| 形の誤り、値が範囲の外 | 422、`detail` に理由(1 つの文字列) | 理由を出し、入力を残す。空と整数でない物は、送る前に画面が断る |
| 書き方が壊れている | 409、`detail` に「`.kiro/settings/quality.yaml` の書き方が壊れているので、保存できません。ファイルを直してください。」と、読めなかった理由 | 理由を出し、入力を残す |
| 書けない(権限、書く先がシンボリックリンクやプロジェクトの外) | 500、「保存できませんでした: …」 | 理由を出し、入力を残す |
| 読み込みに失敗(通信など) | — | 欄を出さない(`impl-flow` と同じ) |
