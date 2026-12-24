# Research & Design Decisions

## Summary
- **Feature**: `quality-settings-screen`
- **Discovery Scope**: Discovery (pre-requirements)
- **Key Findings**:
  - 選ぶ項目は、はかる範囲(全体・差分・なし)が 4 つ(カバレッジとミューテーションテストのそれぞれの、タスクの検証と最終の検証)と、合格の基準(Q-03、Q-05、Q-06)。
  - 実装の流れの設定は、今もプロジェクトの設定の画面で選べる。設定のファイルは `.kiro/settings/impl-flow.yaml`、読み書きは `app/plugins/kiro/backend/kiro_spec/impl_flow.py`。同じ作りに沿える。
  - 設定のファイルの形と既定の値は `quality-gate` が定める。このスペックは形を変えない。
- 似た仕組みの調べ(Similar systems)、技術の選択肢の調べ(Technology options)、成り立つかの確かめ(Viability)は、このスペックについては行っていない。今ある設定の画面に項目を足す変更で、新しいライブラリを使わず、やり方が利用者の回答(Q-08)で決まっているため。

## Research Log

### Similar Systems
- **Context**: 行っていない(上の理由)。
- **Open items**: 関数の大きさの基準(Q-09)の値を画面でも選べるようにするかは、利用者の回答に無い。Q-08 で尋ねたのは、カバレッジとミューテーションテストの設定である。要件を書くときに確かめる。

## Architecture Pattern Evaluation

## Design Decisions

## Risks & Mitigations
- 設定のファイルの形が `quality-gate` の実装で変わる — このスペックの設計は、`quality-gate` の設計がコミットされてから書く。

## References
- `.kiro/specs/quality-gate/brief.md` — 設定の中身
- `.kiro/specs/test-standard/qa/` — 聞き取りの記録(Q-03、Q-08)

---

# Gap Analysis(今ある作りとの差。2026-12-17)

## Summary
- 画面・API・設定の読み書きは、実装の流れの設定(`impl_flow.py`、`routes.py` の `/projects/{project}/impl-flow`、`impl-flow-settings.tsx`)が前例で、同じ並びに足せる。
- 読む・検査する・既定で埋める処理は `quality-gate` が `kiro_spec/quality/settings.py`・`model.py` に作る(まだ実装されていない)。このスペックが足すのは、書く処理と、API と、画面。
- 一番の課題は、保存のときに手書きの部分(`version`・`targets`・知らないキー)を書かれていたとおりに残すこと(2.4)。今の YAML の読み書き(`qa_yaml`)は、読んで dict にして書き直すので、コメントと書き方が落ちる。
- 書き方が壊れたファイルは、手書きの部分を取り出せないので、画面から保存できるかどうかを設計で決める。

## Requirement-to-Asset Map

| 要件 | 今ある物 | 差 |
|---|---|---|
| 1.1 同じ画面に項目を出す | `plugin.json` の `project-settings.sections` に `impl-flow` の節。`frontend/index.tsx` の `sections`、`slots/impl-flow-section.tsx` | Missing: 品質の設定の節(`plugin.json` の節の宣言、スロット、部品) |
| 1.2〜1.5 値の表示と選択 | `impl-flow-settings.tsx` のラジオの部品(`Choices`)。数値の入力欄の前例は、この部品には無い | Missing: 範囲 4 つの選択、数値 5 つの入力 |
| 1.6 既定の値で表示 | `quality-gate` の `settings.read`(`Loaded` が、いま効いている値とキーごとの出どころを持つ) | Constraint: `quality-gate` の実装が先。形は設計(`Loaded`)に従う |
| 2.1・2.3 ファイルに書く | `impl_flow.write`(一時ファイルに書いて置き換える。シンボリックリンクとプロジェクトの外を断る `_target`) | Missing: `quality.yaml` を書く処理。`impl_flow._target` は `impl-flow.yaml` 専用 |
| 2.2 保存した値で検証 | `quality-gate` のコマンドが同じファイルを読む | 差なし(同じファイルを書けば満たす) |
| 2.4 手書きの部分を残す | `qa_yaml.load`(safe で dict に読む)・`qa_yaml.dump`(dict から決まった形で書く) | Missing: コメントと書き方を保ったままキーを書き換える手段 |
| 2.5 手で直した値を表示 | `impl-flow-section.tsx` は、開くたびに読む | 差なし(同じ作りにする) |
| 2.6 保存の結果の表示 | `impl-flow-settings.tsx` の「保存しました」と失敗の文 | 同じ作りにする |
| 2.7 範囲の外の値を断る | `routes.py` は pydantic の `Literal` と `extra="forbid"` で断る(422)。画面は理由を出していない | Missing: 数値の範囲の検査と、理由の日本語の文 |
| 3.1 ファイルの誤りの表示 | `impl_flow` の `problems`(`key` と `reason`)。`quality-gate` の `Loaded` は問題の文の並びを持つ | Unknown: `Loaded` の問題が、どの項目かを機械で読める形で持つか(設計の文は「問題の文の並び(日本語)」)。文に項目の名前が入るなら足りる |
| 4.1 スマホ幅 | `impl-flow-settings.tsx` は `min-w-0`・`overflow-wrap:anywhere` で収めている | 同じ作りにする。確かめは 390x844 |
| 4.2 自然な日本語 | 画面の文言は部品の中の定数 | 文言を設計で決める |

## Options(保存で手書きの部分を残す手段)

- **A: `qa_yaml` で読んで dict を書き直す** — 今ある関数だけで済む。`targets` の値は残るが、コメント・引用符・`[a, b]` の書き方・空行が落ちる。「書かれていたとおりに残す」(2.4)に合わない。
- **B: ruamel.yaml の往復の読み書き(round-trip)で、4 つの塊のキーだけを書き換える** — コメントと並びが残る。`ruamel.yaml` を import するのは `qa_yaml` だけ、という決まりがあるので、`qa_yaml` に往復の入口を足すことになる。引用符や流れの書き方(`[a, b]`)が細部まで同じに戻るかは、実測が要る。
- **C: 文字列のまま、画面が扱うキーの行だけを書き換える** — 手書きの部分は 1 バイトも変わらない。キーの行を見つける処理を自分で書くことになり、YAML の書き方の幅(塊が無い、キーが無い、流れの書き方で塊が書かれている)を扱う必要がある。
- **Effort**: A は S、B は M、C は M。**Risk**: A は High(要件に合わない)、B は Medium(往復で変わる書き方が残るおそれ)、C は Medium(書き方の幅の取りこぼし)。

## Recommendations for the design phase
- 読む側は `quality-gate` の `settings.read` と `model` の定数をそのまま使う。値の範囲(範囲の 3 つの値、基準 0〜100、上限 1 以上)を二重に持たない。
- 書く側は B か C を、実測(Viability Check)で決める。確かめる点: `quality-gate` の設計の例の `quality.yaml`(コメント、流れの書き方、引用符つきの文字列)を、値を 1 つ変えて書き戻したとき、手書きの部分が 1 文字も変わらないか。
- 書き方が壊れたファイルへの保存の扱い(断って理由を出すか、既定から書き直すか)を決める。断るなら 2.4 を守れる。
- 画面を出す条件(`impl-flow` は実装のスキルがあるプロジェクトだけ)を決める。
- 節は `impl-flow` とは別の節にする(別のファイル、別の保存)。`quality-gate` の設計が「`impl-flow.yaml` には足さない」と決めている。

## Unknowns and assumptions
- `quality-gate` の `Loaded` の問題の形(項目の名前を別に持つか)は、設計の文からは決まらない。要るなら `quality-gate` の設計者に形を相談する(統括者が取り次ぐ)。
- `quality-gate` は未実装なので、`settings.py`・`model.py` の実際の名前は、設計の「Service Interface」と「Data Models」を前提にする。

---

# Design Discovery(設計の調べ。light。2026-12-17)

## Viability Check: 書き戻しで手書きの部分が変わらないか
- **やったこと**: `quality-gate` の設計の例に近い `quality.yaml`(行末のコメント、`[a, b]` と `{a: b}` の書き方、引用符つきの文字列、字下げの幅が違う知らないキー)を、ruamel.yaml 0.19.1 の往復の読み書き(`YAML()`、`preserve_quotes = True`)で読み、`coverage.task`・`coverage.threshold`・`mutation.final` を変え、`function_size.arguments` を足して書き戻し、元と行ごとに比べた。
- **結果**: 変えたキーの行だけが変わり、行末のコメント・引用符・流れの書き方・空行・キーの並びは残った。ただし、字下げの幅が標準と違う塊(知らないキーの下の 4 つ空け)は、標準の幅に直された。
- **Implication**: ファイルの全体を往復で書き直すと、手書きの部分の空白が変わりうる。手書きの部分を 1 文字も変えないには、往復で書き直す範囲を、画面が扱う塊に限る必要がある。

## Design Decisions(調べの結論)
- **書き方**: ファイルを最上位のキーごとの区切りに分け、画面が扱う塊(`coverage`・`mutation`・`function_size`)の区切りだけを往復の読み書きで書き直し、ほかの区切りは元の文字のまま戻す。書いたあとの中身を読み直して、画面が扱う 9 つの値のほかが元と同じであることを確かめ、違えば保存しない。
- **Generalization**: 9 つの項目は「キー・種類(範囲か整数)・下限と上限」の同じ形で扱える。API も画面も、項目ごとの分岐を持たず、項目の表を回す。
- **Build vs Adopt**: YAML の往復は ruamel.yaml(今ある依存)を使う。値の検査と既定は `quality-gate` の `settings.read` と `model` の定数を使い、自分で持たない。
- **Simplification**: 楽観ロック(開いたあとに手で直された場合の食い違いの検出)は作らない。保存は、そのときのファイルを読んで 9 つの値だけを差し替えるので、ほかの所の手の直しは残る。`impl-flow` の画面も持っていない。
- **決めきれなかった点**: `quality-gate` の `Loaded` の問題が「文の並び」だけだと、どの項目の問題かを画面が見分けられない(3.1)。問題ごとに項目のキーを持つ形を、`quality-gate` の設計者に頼む必要がある。

---

# 設計の点検で分かったこと(2026-12-17。点検は別の AI)

- **往復の読み書きの実測(追加)**: 塊のすぐ後ろに行の頭からのコメントがある区切りにキーを足すと、新しいキーがコメントの後ろに出た。CRLF の区切りは LF と混ざって出た。→ 塊の後ろのコメントと空行は「次の区切りの前置き」として往復の外に出し、改行は元のファイルに合わせる。
- **空のファイル**: `qa_yaml.load` は空やコメントだけのファイルを断るが、`quality-gate` は「既定で動く。問題にしない」。→ 中身が無いファイルは、壊れているとは扱わない。
- **`quality-gate` の設計に無い物**: `Loaded` の問題は文の並びだけで、項目のキーを持たない。`model` に下限・上限の定数は書かれていない。→ 値の検査と、項目ごとの問題は、値を `settings.parse` に通して作る。`quality-gate` の形は変えない。
- **422 の文**: 本体の共通の呼び出し(`app/frontend/src/lib/api.ts` の `request`)は、`detail` が文字列のときだけ、その文を画面に渡す。→ 形の誤りも、ハンドラが文字列の `detail` で返す。
- **`rules`**: `quality-gate` の設計は、画面が読み書きする塊に `rules` を含めて書いているが、Q-11 で画面には足さないと決まった。画面は `rules` を読まず、書かず、そのまま残す。`quality-gate` の側の記述との違いは、統括者を通して伝える。
