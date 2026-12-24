# スペックの進め方(作り方・分け方・QA の記録)

## 概要

頼みごとからスペックを作り、聞き取りで複数に分かれたときにスペックごとに別の会話で進め、どの段階でも利用者の判断を尋ねる質問を QA の記録に書く、という kiro のスキルの流れを受け持つ。利用者は、どのスペックについても、判断の質問に QA の画面などで答え、その経緯をスペックのフォルダの QA の記録で追える。

スペックの要る頼みごとは、既存の機能を変えるものも含めて、必ず新しいスペックになる(小さな直しなど、スペックの要らない物はそのまま直す)。聞き取り(`/kiro:discovery`)で複数のスペックに分かれたときは、スペックごとに別の会話で進める。統括のスキルで進めているときは、設計者が分け方を呼び元に返し、統括者がスペックごとにスペック管理者を割り振る。聞き取りのフォルダの名前が分けた先のどれとも違えば、そのフォルダに分割の印を残す。分けた先のスペックに要る確定済みの質問を、分けた先の QA の記録に写す。

作り方と試験の書き方も受け持つ。設計が試験の対象にするインタフェースを一覧にし、タスクの序盤の骨組みのタスク(トレーサーバレット)がそれを固定値を返す形で端から端までつなぐ。以降のタスクは、一覧のインタフェースだけを呼ぶ試験を書き、固定値(または今の振る舞い)との食い違いで落ちることを確かめてから中身を作る。レビューと最終の検証は、足した試験が一覧のインタフェースだけを通っているかを確かめる。small では、同じことを実装の最初に行い、一覧を実装の記録に書く。

試験の決まりも受け持つ。決まりの本文 `app/plugins/kiro/rules/test-rules.md` は、実時間を待たないこと(sleep を使わず、完了の知らせを待ち、時間は偽の時計で確かめる。固まったプロセスを止める試験だけは短い本物の時間切れを使う)、試験の入口を機能のいちばん外の関数だけにすること(画面の部品・フック・計算の関数と、共通のモジュールの例外も決める)、偽物にしてよいのは設計の `### Test Boundaries` に載せた外のつなぎ目(ほかのプロセスの起動、ファイルの書き出し、ネットワークと HTTP の口、時計)だけで(試験のブラウザに無い働きの補いは例外)、つなぎ目ごとに少数の本物の試験にマーク `boundary` を付けること、不審な試験(いつも飛ばされる、時間を比べる、ソースの文面を読む、スキルや規則の文面を固定する)を書かないことを、言語を問わずに書く。実装はこれに従い、レビュー(5.6)と最終の検証(G.7)は、足した・直した試験をこれで読む。

プロジェクトで Lean を使うかの設定(`.kiro/settings/lean.yaml`)の扱いも受け持つ。スキルは対象を決めるときに設定を読み、使わない設定では、スペックを対象にせず、尋ねない(利用者が対象にすると言ったスペックと、設定を変える前に対象と記録したスペックは、対象のままにする)。使う設定(既定)で道具の無いプロジェクトでは、対象のスペックが `kiro-lean init` で道具を入れる。設定の画面が書く設定(`lean.yaml`・`impl-flow.yaml`)は、ワークツリーで動いていてもプロジェクトのフォルダから読み、読んだ場所と値を知らせる。

品質の確かめも受け持つ。コマンド `kiro-quality check` が、カバレッジ・ミューテーションテスト・関数の大きさをプロジェクトの道具ではかり、設定 `.kiro/settings/quality.yaml` と比べて、合否を終了コードで返す(0 合格、1 不合格、2 確かめられなかった)。タスクのレビューと最終の検証は、終了コードを合否に写し、結果の除外コメントと基準を緩めた変更を報告に写す。範囲が「差分」のミューテーションテストは、変えた関数(行を足した・変えた・消した関数)だけを書き換えて試し、同じ範囲で見逃しを数える。同じ試験の中で動く、変えていない関数には広げない。カバレッジは、既定では最終の検証だけではかる。

日本語の点検も受け持つ。スペックの書類と QA の質問文は、利用者に知らせる前に、書いたエージェントとは別の AI が読み直し、指摘された言葉の一覧による機械の検査を受ける。スペック管理者が書いた質問は、本人が点検し、本人が点検したことを伝える。機械の検査は、書いた直後に Hook から走る。読み直しは Hook から起動できないので、コマンド `kiro-wording` が読み直した中身のハッシュを記録し、今の中身と違えば「まだ読み直しを受けていない」と伝える。会話欄の返事と報告は点検しない。

既存の動きを残すことも受け持つ。スペックに書かれていない既存の動きは残す物とし、消すと決める根拠は、利用者の言葉か、確定した質問の回答だけにする。コマンド `kiro-behavior` が、スペックを始める前のソースと今のソースを比べて、無くなった物(現行仕様の条件、テスト、ファイル、行、前の版が通らなくなったテスト)を数え、行き先の書かれていない物が 1 つでもあれば止める。要件を書くときと最終の検証で走り、完了の記録と現行仕様への取り込みの前には、フックが走らせる。機械で決められない文の意味は、書いた本人ではない AI が読む。

## 境界

### 受け持つ物
- `/kiro:discovery` の道筋のうち、頼みごとを新しいスペックにすること(既存のスペックに書き足す道を持たない)
- 複数のスペックに分かれたときの進め方: `/kiro:discovery` の次の手の案内、設計者の定義が分け方を返すことと統括のスキルの割り振り方、`/kiro:spec-batch` の使いどころ、`CLAUDE.md` の「Multi-spec」の行
- 分割の印 `.kiro/specs/<聞き取りの名前>/split.json` を書くことと、分けた先への QA の転記(`/kiro:discovery` の Split marker と QA transfer)
- 試験の対象にするインタフェースの一覧(設計の `### Test Interfaces`、small は実装の記録の `## Test Interfaces`)の形と書き方・点検の決まり、タスクの並びの中の骨組みのタスクと注記 `_Interfaces:_`、実装の RED の確かめ方(コミットの `Red:` の値 `n/a (skeleton)`・`n/a (tests only)` を含む)、レビューの `Test interfaces:` と検証の `- TEST_INTERFACES:` の行
- 試験の決まり `app/plugins/kiro/rules/test-rules.md`、外のつなぎ目の表(設計の `### Test Boundaries`、small は実装の記録の `## Test Boundaries`)の形と書き方、マーク `boundary`、レビューの確かめ 5.6 と `Test rules:` の行、検証の G.7 と `- TEST_RULES:` の行、steering のひな形 `templates/steering-custom/testing.md` の試験の節
- スペックの作業の判断の質問の決まり: 共通の QA の規則 `app/plugins/kiro/rules/qa-record.md` の適用範囲・記録先の決め方・関門・カードの扱い・サブエージェントの扱い、各スキルの、判断の質問を記録先に書く決まり、エージェントへの指示の QA の項目
- プロジェクトで Lean を使うかの設定の扱い(`lean-model.md` の「Whether the project uses Lean」と「Installing the tools」、それを読む discovery・設計・small の実装・spec-quick の手順)、道具を入れるコマンド `kiro-lean init` とその原本の置き場 `app/plugins/kiro/lean-tools/`
- 答えの受け取り方: `qa-record.md` の Answers while agents do the work(スペック管理者と設計者が QA の記録から受け取り、ほかの役は決まった結論を読む)
- 設定の画面が書く設定の読み場所の決まり(`app/plugins/kiro/rules/project-settings.md`)と、それを指すスキルの文
- 品質の確かめ: コマンド `kiro-quality`(引数、終了コード、結果の JSON の形)、設定のファイル `.kiro/settings/quality.yaml` の形・既定の値・検査(読むだけ)、合否の判定の規則(`kiro_spec/quality/gate.py` と Lean のモデル `lean/Models/QualityGate/`)、道具とのつなぎ(coverage.py の JSON、lcov、mutmut、StrykerJS、ruff、oxlint)、除外コメントの見分け方と理由の書き方、スキルの中の品質の確かめの手順と報告の行、決まりの文書 `app/plugins/kiro/rules/quality-gate.md`。範囲が「差分」のミューテーションテストの範囲の規則と数え方(`kiro_spec/quality/scope.py` と Lean のモデル `lean/Models/MutationScope/`)、差分から行を消した所を読むこと(`diff.Repo.cuts`)、関数の単位の表(`functions.py`)
- 日本語の点検: コマンド `kiro-wording`(`lint`・`reviewed`・`settle`・`status`・`hook`)、Hook `app/plugins/kiro/hooks/wording-check` とその登録、言葉の一覧と設定 `.kiro/settings/wording.yaml` の形、読み直しの記録 `.kiro/specs/<名前>/wording-review.json` の形、読み直し役の決まり `app/plugins/kiro/rules/wording-review.md`、書類を書く各スキルが読み直しを受ける手順、`spec.json` のキー `wording_review`
- 既存の動きを残すこと: 決まり `app/plugins/kiro/rules/behavior.md` と、それを指すスキルとエージェントの定義の文、消すと決めた項目の一覧(`requirements.md` の `## Behavior Removals`)、無くなった物の行き先の記録 `.kiro/specs/<名前>/behavior.md` の形、コマンド `kiro-behavior`(`requirements`・`tests`・`final`・`hook`)と Hook `app/plugins/kiro/hooks/behavior-check`、判定の規則(`kiro_spec/behavior.py` と Lean のモデル `lean/Models/BehaviorKeep/`)、テストの起動の設定 `.kiro/settings/behavior.yaml` と前の版のテストの結果 `.kiro/specs/<名前>/behavior-tests.json` の形、`spec.json` のキー `behavior_check`

### 受け持たない物
- スペックを進めている会話の記録の形と、決め方(`spec-viewer`)。この機能のスキルの手順はそれを記録せず、スペックのフォルダに書いた会話をアプリが記録する
- 分割の印を読んで一覧から外すこと、「会話に戻る」と QA の送り先(`spec-viewer`)
- QA の記録の YAML の形、ひな形、自動の検査、QA のボタン、QA に答える画面、スペックの画面
- discovery の面談の進め方そのもの(grilling との関係、面談の終わり、質問の書き方)。`discovery-qa.md` と `qa-record.md` の書き方の節は、この機能では今の物を前提に使う
- 正の書類の置き場と反映の手順(`app/plugins/kiro/rules/baseline.md`)
- 変更の規模と Lean の対象の基準そのもの(`change-size.md`、`lean-model.md` の「Which specs are targets」)
- 設定の画面の欄と、設定のファイルの読み書きの部品(`project-settings`)
- 前からある試験の書き直し
- 品質の設定の画面と、設定を書く処理(今は無い。`quality.yaml` は手で書く)。品質の確かめの道具そのものの直しと、CI での実行
- Lean のモデルと差分テストの決まり
- `/kiro:spec-batch` の手順そのもの、役の呼び出し方と道具の制限(`kiro-orchestration`)、受け渡しの道具(`spawn_agent`・`request_work`・`report`)、ワークツリーの作り方
- 画面の文言の検査(`ui-wording.ts`)、ロードマップと steering の書類の日本語の点検、読み直しを受けていない質問を画面で隠すこと
- すでに消えた動きを戻すこと、済んだスペックの書類、スペックを使わない修正での、既存の動きの検査
- 要件の出どころの印の決まり(`requirements-sources.md` の印の付け方)

## 構成

| 置き場 | 受け持つこと |
|---|---|
| `app/plugins/kiro/skills/discovery/SKILL.md` | 道筋(Path B〜E。既存のスペックに書き足す道は無い)、Step 7 の Split marker と QA transfer、Step 8 の次の手(スペックごとに別の会話で `/kiro:spec-init` から始める) |
| `app/plugins/kiro/skills/discovery/rules/discovery-qa.md` | 面談だけの決まり。先に `qa-record.md` を読む |
| `app/plugins/kiro/rules/qa-record.md` | 段階に依らない QA の決まり(When this applies、Core rules、Where to write、The gate、カード、書き方と受け取り方、だれが書くか(Who writes the questions)、エージェントが進めているときの答え(Answers while agents do the work)) |
| `app/plugins/kiro/skills/` の、判断の質問をする手順を持つスキルの「Rules that always hold」の節(`impl` は `## Questions to the user` の節) | その段階で判断の質問を記録先に書く入口と、その段階の区切りの確認 |
| `app/plugins/kiro/skills/spec-batch/SKILL.md` | 会話の指示が名指ししたときだけ使う、という使いどころの一文 |
| `app/plugins/kiro/skills/orchestration/SKILL.md` | 分け方が返ったときの割り振り(スペックごとにスペック管理者を 1 つ、頼る先が済んでから順に) |
| `app/plugins/kiro/agents/designer.md`・`spec-manager.md` | 設計者が分け方を返すこと、設計書を自分で書くこと、スペック管理者が分け方を統括者に上げること、答えを QA の記録から受け取ること |
| `app/plugins/kiro/prompt.md` | エージェントへの指示の QA の項目(スペックの判断の質問は QA の記録に書き、質問のカードで出さない。会話欄で尋ねるのは要件の承認だけ) |
| `app/plugins/kiro/templates/specs/design.md`、`app/plugins/kiro/skills/spec-design/`(`SKILL.md`、`rules/design-principles.md`、`rules/design-review-gate.md`) | `### Test Interfaces` の表(欄: Interface・Contract・Status・Fixed value・Calls・Requirements)、インタフェースと固定値の選び方、その点検 |
| `app/plugins/kiro/skills/spec-tasks/`(`SKILL.md`、`rules/tasks-generation.md`)、`app/plugins/kiro/templates/specs/tasks.md` | 並び Foundation → Skeleton → Core → Integration → Validation、骨組みのタスクの決まり、`_Interfaces:_`、試験だけのタスクにしてよい場合 |
| `app/plugins/kiro/skills/impl/`(`SKILL.md` の Skeleton and RED、`templates/implementer-prompt.md`、`templates/reviewer-prompt.md`)、`app/plugins/kiro/templates/specs/implementation.md` | タスクの種類(骨組み・振る舞い・試験だけ・振る舞いなし)ごとの手順、RED の決まり、small の `## Test Interfaces` |
| `app/plugins/kiro/skills/review/SKILL.md`、`app/plugins/kiro/skills/validate-impl/SKILL.md` | 確かめ 5.5 と `Test interfaces:` の行、G.6 Tests Through Interfaces と `- TEST_INTERFACES:` の行 |
| `app/plugins/kiro/rules/test-rules.md`、設計のひな形の `### Test Boundaries`、実装の記録のひな形の `## Test Boundaries`、`kiro:review` の 5.6、`kiro:validate-impl` の G.7、`templates/steering-custom/testing.md` | 試験の決まりの本文(待ちと時間、入口、つなぎ目と偽物、マーク、書かない試験、点検と検証の読み方)。各スキルはこのファイルを指し、決まりを書き直さない(向きは スキル → ルール) |
| `CLAUDE.md` | Minimal Workflow の「Multi-spec」と `/kiro:spec-batch` の行、実装の説明と small の説明の骨組みとインタフェースへの試験の文 |
| `.kiro/specs/<聞き取りの名前>/split.json` | 分割の印。`{"split_into": ["<名前>", ...], "date": "YYYY-MM-DD"}` |
| `app/plugins/kiro/rules/lean-model.md` の「Whether the project uses Lean」、`kiro:discovery`・`kiro:spec-design`・`kiro:impl`・`kiro:spec-quick` の該当の文 | Lean を使うかの設定の読み方、使わない設定では尋ねないこと、道具が無いときの `kiro-lean init` |
| `app/plugins/kiro/rules/project-settings.md` | 画面が書く `lean.yaml`・`impl-flow.yaml` を、`git rev-parse --path-format=absolute --git-common-dir` の親(`.kiro/` が無ければ上にたどった最上位)から読む |
| `app/plugins/kiro/bin/kiro-lean`、`backend/kiro_spec/lean_tools.py`、`lean-tools/`、`scripts/sync-installed` | 道具を無いファイルだけプロジェクトの `lean/` に写すコマンドと、その原本の写し(原本はこのリポジトリの `lean/`。`sync-installed` が 6 つを写す。`lakefile.toml` と `.gitignore` は、`lean-tools/` に手で置いた物) |
| `app/plugins/kiro/bin/kiro-quality`、`backend/kiro_spec/quality/`(`cli`・`result`・`runner`・`settings`・`diff`・`exclusions`・`gate`・`model`・`scope`・`functions`・`adapters/`) | 品質の確かめのコマンド。向きは `cli` → `result` → `runner` → `adapters`・`functions`・`diff`・`exclusions`・`settings` → `scope`・`gate`・`model`。`gate` は `model` だけに頼る純粋な関数。`scope` は範囲が「差分」のミューテーションテストの範囲の規則(`select`)と数え方(`tally`)で、道具もファイルも読まない純粋な関数(Lean のモデル `MutationScope` の写し)。`functions` は Python(`ast`)と TypeScript(oxlint の関数の範囲)の関数の単位の表を作る。`kiro_spec.quality` は本体の `app` と `kiro_spec` のほかのモジュール(`files` と `qa_yaml` を除く)を読み込まない |
| `app/plugins/kiro/rules/quality-gate.md`、`app/plugins/kiro/templates/settings/quality.yaml`、`kiro:review` の確かめ 6.5、`kiro:validate-impl` の D.7、`kiro:impl` のレビュー役への基準のコミットの渡し方 | 品質の確かめの使い方の決まり、設定のひな形、スキルの手順と報告の行(`Quality gate:`、`- QUALITY_EXCLUSIONS:`、`- QUALITY_LOOSENED:`) |
| `.kiro/settings/quality.yaml`(このプロジェクト) | このプロジェクトの範囲・基準と、`targets`(バックエンド、プラグインの `kiro_spec`、フロントエンド)の道具の起動の仕方。カバレッジは最終の検証だけではかる(`coverage.task: none`・`final: all`) |
| `app/plugins/kiro/bin/kiro-wording`、`backend/kiro_spec/wording/`(`cli`・`settings`・`words`・`documents`・`record`・`hook`) | 日本語の点検のコマンド。`cli` が入口で、記録の読み書きは `record` の保存先(`RecordStore`)だけを通す。`kiro_spec` のほかのモジュールは `files` と `qa_yaml` だけを読み込む |
| `app/plugins/kiro/hooks/wording-check` | スペックのフォルダの直下の Markdown・質問のファイル・`spec.json` への書き込みだけを通し、判定は `kiro-wording hook` に渡す |
| `app/plugins/kiro/rules/wording-review.md`、`qa-review.md`、`qa-record.md`、書類を書く各スキル | 読み直し役に渡す物・見る観点・返し方・回数・一覧の育て方・知らせる直前の確かめは `wording-review.md` だけに書き、スキルと質問の決まりはそこを指す |
| `.kiro/settings/wording.yaml`(ひな形は `templates/settings/wording.yaml`) | プロジェクトの言葉の一覧(`words`)、読み直しの回数の上限(`review.max_reviews`)、対象の書類(`review.documents`) |
| `app/plugins/kiro/bin/kiro-behavior`、`backend/kiro_spec/` の `behavior.py`・`behavior_doc.py`・`behavior_diff.py`・`behavior_tests.py`・`behavior_check.py` | 既存の動きの検査のコマンド。`behavior` は判定だけの純粋な関数(Lean のモデル `BehaviorKeep` の写し)で、ほかの `kiro_spec` のファイルを読み込まない。`behavior_doc` は書類とテストの名前、`behavior_diff` は git の差分、`behavior_tests` は前の版のテストの起動と記録、`behavior_check` は入口。向きは `files`・`baseline_doc` → `requirements_check`・`baseline`・`qa_yaml` → `behavior_doc`・`behavior_diff`・`behavior_tests` → `behavior_check`(左が読み込まれる側) |
| `app/plugins/kiro/hooks/behavior-check` | `spec.json` への書き込みと、`git commit`・`kiro-baseline` を含む Bash のコマンドの前に動き、`kiro-behavior` に渡す。対象のスペックかどうかは `kiro-behavior` が決める |
| `app/plugins/kiro/rules/behavior.md` | 消す根拠、理由として認めない推論、書類の形、検査の読み方、別の AI への頼み方、途中で検査する条件。各スキルはここを指し、その段階で走らせるコマンドだけを書く |
| `.kiro/settings/behavior.yaml`(ひな形は `templates/settings/behavior.yaml`) | 前の版のテストの起動の仕方(`tests`)と、走らせないテストとその理由(`exclude`) |

依存の向きは、指示とスキル → 共通の QA の規則 → QA のひな形の一方向。共通の規則がスキルや役の名前を挙げるのは、適用範囲を示す所、聞き取りだけの決まり(`discovery-qa.md`)を指す所、だれが何をするか(質問を書く、答えを受け取る、承認を記録するなど)を言う所。

## 決めたこと

### discovery の Path A を消し、ほかの道の名前は変えない
_From: spec-baseline_
- **決めたこと**: Path A(既存のスペックの延長)と、Path E の「Existing Spec Updates」を消す。既存の機能を変える頼みごとは Path C か D(新しいスペック)にする。brief の `Existing Spec Touchpoints` の `Extends` の行は、変える機能を書く `## Baseline` の節に置き換える。Path B〜E の名前は変えない。
- **理由**: 既存のスペックに書き足す道を無くし、頼みごとは必ず新しいスペックにすると決まった。名前を詰めると、ほかのスキルや記録の「Path C」が別の道を指す。

### 複数のスペックに分かれたら、スペックごとに別の会話で進める
_From: baseline-source-sync_
- **決めたこと**: 1 つの会話で進めているときは、`/kiro:discovery` が、依存の順で最初のスペックをこの会話で、ほかのスペックを 1 つずつ別の会話で、`/kiro:spec-init` から始めるよう案内する。ほかのスペックに頼るスペックは、要件は待たずに書け、設計は頼る先の設計がコミットされてから書く。統括のスキルで進めているときは、聞き取りをした設計者は分けたスペックを受け持たず、分け方(名前、受け持つ範囲、頼る順)をスペック管理者に返し、スペック管理者が統括者に上げる。統括者は、スペックごとにスペック管理者を 1 つずつ割り振り、頼る先のあるスペックは頼る先が済んでから始める。同時には動かさず、1 つが承認や回答の待ちになったら、頼る関係の無い次のスペックに進んでよい。
- **理由**: 承認待ちや質問待ちがスペックごとに分かれ、進み具合が見える。設計は頼る先の設計を読んで書く。統括の会話で割り振った役は同じ作業フォルダで働くので、同時に動かすと変更がぶつかる。

### まとめて書くスキルは「指示が名指ししたときだけ」とスキルに書く
_From: baseline-source-sync_
- **決めたこと**: `/kiro:spec-batch` の文と `CLAUDE.md` に「会話の指示がこのスキルを名指ししているときだけ使う」と書く。`/kiro:discovery` は、分かれたときの次の手として案内しない。役の名前は出さない。
- **理由**: このスキルの文は、役の無い会話や Web チャットの外(Claude Code)でも読まれる。何も言わなければ、スペックを 1 つずつ書く進め方になる。

### 設計書は、スペックを受け持つ会話か設計者が自分で書く
_From: baseline-source-sync_
- **決めたこと**: 設計書は、スペックを受け持つ会話(統括のスキルで進めているときは設計者)が自分で書く。サブエージェントに任せるのは、調べ物と点検だけにする。例外は、名指しされたときの `/kiro:spec-batch` で、設計もサブエージェントが書く。
- **理由**: 聞き取りと要件の経緯を持つ会話が書けば、写しの中で細かい点が落ちない。

### 分割の印は、聞き取りのフォルダの split.json
_From: spec-ownership_
- **決めたこと**: `/kiro:discovery` は、Path D・E で 2 つ以上のスペックに分けたとき、聞き取りのフォルダの名前が分けた先のどれとも違えば、そのフォルダに `split.json`(`{"split_into": [...], "date": "YYYY-MM-DD"}`。分けた先をロードマップの依存の順に)を書き、その段の書類と一緒にコミットして main に届くようにする。同じ名前なら、そのフォルダは分けた先のスペックそのものなので書かない。中身は人が読むための記録で、一覧はファイルがあるかどうかで外す。
- **理由**: 聞き取りのフォルダは spec.json を持たないので、スペックの段階(`phase`)と混ぜずに印を置ける。ほかのスペックの brief から推し量らずに済む。

### 分けた先に要る確定済みの質問を、分けた先の QA の記録に写す
_From: spec-ownership_
- **決めたこと**: 分けたとき、分けた先のスペックに要る確定済みの質問(`status: 確定`)を、分けた先の `qa/` に Write で写す。番号と中身は変えず、`interview` を分けた先の名前にし、`history` に「<元の名前> の Q-NN から転記」を足し、`version` を 1 上げる。分けた先の `interview.yaml` が無ければ作り、`findings` に元の記録の場所を書く(`qa-record.md` の「Where to write」のとおり)。聞き取りの名前と同じ名前のスペックには写さない(その記録が元)。
- **理由**: 分けた先のスペックの画面に、そのスペックの決まったことが出る。元の記録は動かさず、参照でたどれる。

### スペックを進めている会話は、スキルの手順では記録しない
_From: baseline-source-sync_
- **決めたこと**: 会話がスペックを作ったり書いたりしたときの、進めている会話の記録は、アプリが、書き換えの道具(Write・Edit・MultiEdit)でのスペックのフォルダへの書き込みを見て行う(`spec-viewer`)。`/kiro:spec-init` などのスキルの手順に、記録する手順を足さない。
- **理由**: 記録用の道具を持たない会話でも記録でき、スキルの手順を飛ばしても記録が残る(コマンドで書いた分は記録されない)。聞き取りの段階(spec.json がまだ無い)でも記録できる。

### 段階に依らない QA の決まりを、共通の規則 1 つにまとめる
_From: baseline-source-sync_
- **決めたこと**: `app/plugins/kiro/rules/qa-record.md` に、段階に依らない決まり(適用範囲、書いてから知らせる、記録先、関門、カード、サブエージェントの扱い、書き方・受け取り方・取り下げ・再開)を英語で置く。`discovery-qa.md` は、先に共通の規則を読むよう書き、面談だけの決まりを持つ。共通の規則は適用範囲を「スペックの作業」として書き、スキルや役の名前は、適用範囲を示す所、聞き取りだけの決まりを指す所、だれが何をするかを言う所で挙げる。
- **理由**: 規則を直すときに 1 か所を直せば全段階に効く。

### 記録先はスペック自身のフォルダの qa/
_From: spec-qa-everywhere_
- **決めたこと**: discovery の面談は聞き取りの名前のフォルダ。それより後の段階は、スペック自身のフォルダの QA の記録に書き、既にあれば最も大きい番号の続きに書く。無ければ作り、`interview.yaml` の `purpose` に段階を書き、discovery の記録が別のフォルダにあるときはそのパスを `findings` の 1 項目に書く(既存の項目だけで表し、ひな形と検査を変えない)。名前が決まる前は推す名前のフォルダに作り、名前が変わっても動かさない。段階ごとに記録を分けない。
- **理由**: スペックごとに何が決まったかを、そのスペックの画面の 1 か所で確かめられる。

### 未決着の質問がある間は、その段階を仕上げない
_From: spec-qa-everywhere_
- **決めたこと**: その段階で書いた質問が未決着の間は、その段階の書類を仕上げず、`spec.json` を進めない。書いたら知らせて止まる。自動の指定(`-y`、`--auto`)でも同じ。すべて決着したら、その段階を続ける。
- **理由**: 利用者が答える前に、推測で書類を仕上げない。

### QA の記録に書くのは、1 つの会話で進めているときはその会話、役で分けているときは設計者とスペック管理者だけ
_From: baseline-source-sync_
- **決めたこと**: 役の無い会話は、自分の質問を自分で書く。役で分けて進めているときは、設計者が自分の仕事(聞き取り・要件・設計・タスク)の質問を書き、スペック管理者が、ほかの役から【質問】で上がった質問を書く。実装者・最終検証者・差分取込みと、点検や調べ物のサブエージェントは書かず、判断が要る事柄を、事実と推奨を添えて呼んだ側に返す。統括者は書かない。決まりは `qa-record.md` の「Who writes the questions」に置く。
- **理由**: 質問の経緯と回答の受け取りを持つ役を絞り、1 つの記録に同じ質問が重ならないようにする。

### 判断の質問をするスキルの本文に、記録先に書く決まりを置く
_From: baseline-source-sync_
- **決めたこと**: 判断の質問をする手順を持つスキルは、頭の「Rules that always hold」の節(`kiro:impl` は「Questions to the user」の節)に、判断の質問は `qa-record.md` に従ってそのスペックの QA の記録に書くことと、そのスキル固有の扱いを書く。本文に、記録先を指定しない「ask the user」を残さない。どこがこのリポジトリでの追加かは、本文には印を付けず、`UPSTREAM.md` を持つスキルでは、取り込み元から変えた所と理由を、同じフォルダのそのファイルに書く。
- **理由**: どの段階でも、スキルの中で記録先が分かる。

### エージェントへの指示に、スペックの判断の質問をカードで出さないと書く
_From: spec-qa-everywhere_
- **決めたこと**: エージェントへの指示の QA の項目に、スペックの作業での判断の質問はどの段階でも QA の記録に書き、質問のカード(AskUserQuestion)では出さないこと、会話欄で尋ねるのは要件の承認であること(answered-qa-not-asked-again で「段階の承認や『次へ進んでよいか』の確認」から改めた)、スペックと関係のない作業ではカードを使ってよいことを書く。「質問のカード(AskUserQuestion)では出さないでください」の言い回しは、規則の側がカードを使わない場合の判断に使うので変えない。
- **理由**: Web チャットでは、回答欄で答えた内容がそのまま記録に残る。

### 区切りの確認の例から、discovery の確認を外す
_From: discovery-interview-end_
- **決めたこと**: 共通の QA の規則の区切りの確認の例に、面談の終わりの確認と方向の最終確認を挙げない。discovery が会話欄で返事を待つ確認は無い(道筋の確認と外部調査の許可の確認は、answered-qa-not-asked-again でなくした)。
- **理由**: 規則の例に従って、なくした確認をまた尋ねないようにする。認識が合っているかは、各スペックの要件の承認で確かめる。

### 答えは、エージェントの間で受け渡さず、QA の記録から読む
_From: baseline-source-sync_
- **決めたこと**: `qa-record.md` に Answers while agents do the work の節を置く。利用者は QA の画面か質問のファイルで答え、続きを頼む。スペック管理者は、呼ばれるたびに最初に QA の記録を読み、届いている答えを受け取って「確定」にし、書類を変える答えは設計者に渡す。設計者は、続きを頼まれたら記録を読み、スペック管理者がまだ受け取っていない答えを同じように受け取る。実装者・最終検証者・差分取込みは、「確定」の質問の結論を読むだけで、記録を変えない。統括者は答えを受け取らず、中身も運ばず、QA の画面か質問のファイルで答えるよう利用者に伝える。
- **理由**: 記録が 1 つの正になり、だれが呼び直されても同じ答えから続けられる。答えを写して渡すと、渡し忘れや古い「答え待ち」が残る。

### discovery は道筋を尋ねずに決めて知らせ、外部調査の許可を尋ねない
_From: answered-qa-not-asked-again_
- **決めたこと**: `/kiro:discovery` は道筋(スペックを作るか、いくつに分けるか)を利用者に確かめずに決め、聞き取りと調べで合わなくなったら Step 6 で決め直し、Step 8 で手順の中の呼び名を使わない普通の言葉で知らせる。分け方は QA の質問にしない(QA に残すのは案の選択と範囲の判断)。外部調査の許可は尋ねず、プロジェクトの名前などを入れないと問えない問いは調べずに `research.md` の "not searched" に理由とともに書く。エージェントへの指示の文は、会話欄で尋ねる確認を要件の承認だけにする。
- **理由**: 利用者は道筋をエージェントに任せ、ネットで調べることを許可済みとした。名前を外の検索に出さない決まりは、許可とは別の守りなので残す。

### インタフェースの一覧は、設計の Testing Strategy の中の表にする
_From: interface-first-impl_
- **決めたこと**: 設計の `## Testing Strategy` の最初に `### Test Interfaces` の表を置く。`Status` は `New`・`Extended`・`Existing`。コードのインタフェースが無いときは `No test interface: <reason>` の 1 行にする。載せるのは外から呼ばれる入口で、内側の入口は外から振る舞いを起こせないか確かめきれないときだけ足す。一覧は設計の中で決め、利用者への質問にしない。
- **理由**: タスク・実装・レビュー・検証が同じ 1 つの表を読めば、線引きが人ごとに変わらない。Testing Strategy は standard の設計にも必ずある。

### 固定値は設計で決め、どの試験も期待しない値にする
_From: interface-first-impl_
- **決めたこと**: `New` と `Extended` のインタフェースごとに、骨組みが返す固定値を `Fixed value` に書く。内側の結果をそのまま返す外側は `passes on <interface>` と書く。値は Testing Strategy のどの項目も期待しない、骨組みと分かる値にする。
- **理由**: 固定値が試験の期待する値と重なると、試験が最初から通り RED が成り立たない。

### 骨組みのタスクは、準備のあと・中身の前に置き、試験を残さない
_From: interface-first-impl_
- **決めたこと**: `New` か `Extended` のインタフェースがあるときだけ、骨組みのタスクを Foundation のあと・Core の前に置く。境界をまたぐことを明示したタスクとして、全部を固定値でつなぎ、いちばん外の入口(画面があれば画面)を 1 回動かして固定値を見る。確かめの試験はコミットせず、`Red: n/a (skeleton)` とする。レビューの確かめ 7 は、骨組みのタスクでは中身が入っていないことを確かめる。
- **理由**: 準備が済まないと骨組みを動かせない。固定値を確かめる試験を残すと、中身を作った時点で必ず壊れる。

### RED は検証の文での食い違いで確かめ、Feature Flag Protocol をやめる
_From: interface-first-impl_
- **決めたこと**: 振る舞いのタスクは、製品のコードを変える前に試験を書いて走らせ、期待する値と、骨組みの固定値(今あるインタフェースなら今の振る舞い、前のタスクが同じインタフェースに残した振る舞い)との食い違いで落ちたときだけ RED と数える。読み込みの失敗や検証の文に届く前の例外は数えない。試験だけのタスク(Lean の差分テストなど)は RED を求めず `Red: n/a (tests only)` とする。
- **理由**: 固定値の骨組みがあれば、フラグ無しで「新しい振る舞いが無い状態」で試験を走らせられ、RED の取り方が 1 つになる。

### 試験が呼んでよいのは一覧のインタフェースだけで、確かめるのはこのスペックで足した・直した試験だけ
_From: interface-first-impl_
- **決めたこと**: 試験は一覧のインタフェースだけを呼び、差し替えてよいのは設計の `### Test Boundaries` に載せた外のつなぎ目だけ(test-rules で改めた。下の決定)。届かない振る舞いは設計の不足として扱う。振る舞いのタスクは `_Interfaces:_` に試験が通るインタフェースを書く。レビューと検証は、その範囲のコミットで足した・直した試験だけを確かめ、前からある試験は指摘にしない。
- **理由**: 「インタフェースに対してのみ」を差分から確かめられる形にする。前からある試験の書き直しは範囲の外。

### small は、実装の記録に一覧を書いてから骨組み・試験へ進む
_From: interface-first-impl_
- **決めたこと**: small の実装では、`/kiro:impl` を実行しているエージェントが最初に一覧を決め、実装の記録の `## Test Interfaces`(`## Implementation Notes` の前)に設計と同じ欄で書く。`New` か `Extended` があれば、試験より先に固定値でつなぐ。small から切り替わったスペックは設計の表を一覧とし、前の `Task: small` のコミットの試験だけを実装の記録の一覧で確かめる。
- **理由**: small には設計が無く、実装の記録が唯一の実装の書類である。

### 試験の呼び先は、振る舞いはタスクの注記、読み戻しは一覧のどれでも
_From: skill-wording-fixes_
- **決めたこと**: 試験が確かめる振る舞いを起こすのはタスクの `_Interfaces:_` のインタフェース(注記の無いタスクは一覧のどれでも)。副作用の読み戻しは一覧のどのインタフェースでもよい。`kiro:impl` とレビュー 5.5 を同じ書き方にし、レビューは注記に無い一覧のインタフェースでの読み戻しを指摘にしない。
- **理由**: 読み出しの入口を呼ぶ読み戻しは内部に寄らない正しい試験の形で、実装とレビューで範囲が食い違うと、正しい試験が指摘される。

### 検証の G の small の一文は、G の確かめだけに効く
_From: skill-wording-fixes_
- **決めたこと**: small には設計が無いので G の確かめは当てはまらず、G.5 と G.6 はそれぞれの small の扱いで確かめる、と範囲を名指して書く。
- **理由**: G.5・G.6 は G の下に続く見出しで、「this check」の及ぶ範囲が読めなかった。

### Lean を使うかはプロジェクトの設定で決め、使わない設定では尋ねない
_From: skill-wording-fixes_
- **決めたこと**: 対象を決める所(discovery、記録が無いときの設計)は最初に `.kiro/settings/lean.yaml` を読む。`enabled: false` なら対象にせず、理由に設定を書き、尋ねない。それ以外(ファイル無しを含む)は今の基準で決め、道具の有無は判断に入れない。利用者がスペックごとに言った言葉は設定より先で、記録済みのスペックは設定を変えても記録のまま。`/kiro:spec-quick --auto` は対象かどうかの判断で止まらない。
- **理由**: 道具の無いプロジェクトで、対象かどうかの質問で止まらないようにする。設定は判断の材料で、利用者の判断を覆さない。

### 道具が無いときは、対象のスペックがモデルを書く手前で `kiro-lean init` を走らせる
_From: baseline-source-sync_
- **決めたこと**: 道具の有無は `lean/check` があるかで見る。設計の段 4(small は実装でモデルを書く手前)で `kiro-lean init` を走らせ、入れた道具をモデルと同じコミットに入れる。コマンドは原本の 8 つのファイルのうち無い物だけを写し、`check`・`formulas` に実行の権限を付け、写した物と飛ばした物を 1 行ずつ出す。書けないときは終了コード 1 で、設計は書かずに止まる。写す元は `app/plugins/kiro/lean-tools/` に置く。8 つのうち `check`・`formulas`・`OracleLib.lean`・`lean-toolchain`・`lake-manifest.json`・`README.md` の 6 つは、このリポジトリの `lean/` から `sync-installed` で写し、`lakefile.toml` と `.gitignore` は手で置く。
- **理由**: 使わないプロジェクトには何も入らず、毎回同じ物が入る。イメージに入るのは `app/plugins` だけなので、写しをプラグインの中に置く。

### 画面が書く設定は、ワークツリーでもプロジェクトのフォルダから読む
_From: skill-wording-fixes_
- **決めたこと**: `lean.yaml` と `impl-flow.yaml` は、`git rev-parse --path-format=absolute --git-common-dir` の親(そこに `.kiro/` が無い・git の外なら、上にたどって `.kiro/` を持つ最上位)から読み、ワークツリーの中の同じ名前のファイルは読まない。読んだ場所と値を判断の知らせに添える。決まりは `project-settings.md` の 1 か所に書き、ほかの文はそれを指す。`quality.yaml` は対象の外。
- **理由**: 画面はコミットせずにプロジェクトのフォルダに書くので、コミットから作るワークツリーには値が届かない。

### 品質の合否はコマンドが出し、スキルは終了コードを写す
_From: quality-gate_
- **決めたこと**: 合否は `kiro-quality check --phase task|final --base <コミット>` が決める。タスクのレビュー(確かめ 6.5)と最終の検証(D.7)は、終了コードを合否に写し(1 → `REJECTED` / `NO-GO`、2 → `REJECTED` / `MANUAL_VERIFY_REQUIRED`)、結果の JSON の中身を報告に写す。エージェントが結果を数え直したり、合否を言い換えたりする手順は書かない。使い方は決まりの文書 `quality-gate.md` に置き、スキルには短い手順と報告の行だけを足す。
- **理由**: 変えた範囲の計算、結果の数え方、除外コメントの検出を、手順でなくコマンドが受け持てば、同じ入力で同じ合否になる。

### 品質の設定は `.kiro/settings/quality.yaml`。範囲・基準の部分と、プロジェクトのつなぎの部分を分ける
_From: baseline-source-sync_
- **決めたこと**: 上の 4 つの塊(`coverage`・`mutation`・`function_size`・`rules`)が範囲・基準・上限・決まりで、`targets` は、コードのまとまりごとの道具の起動の仕方。どちらも手で書く(設定の画面は無い)。`version: 1` を持ち、無いキーは既定の値で動く。既定は、カバレッジがタスク「なし」・最終「全体」・基準 90%(下の mutation-scope-review の決定)、ミューテーションテストがタスク「なし」・最終「差分」。設定に問題があれば、既定に置き換えずに不合格(`settings_invalid`)にする。
- **理由**: 範囲と基準はプロジェクトごとに選び、道具の起動の仕方はプロジェクトの置き方で決まる。ミューテーションテストはタスクの区切りでは重すぎる。

### 道具とのつなぎは作り付けで、差分はコマンドが `git diff` の行と突き合わせる
_From: baseline-source-sync_
- **決めたこと**: 道具の出力を 3 つの形にそろえるつなぎはコマンドに作り付けで持ち、設定には起動の仕方(`tool`・`command`・`cwd`・`env`・`report`・`probe`・`timeout_seconds`)だけを書く。範囲が「差分」のときは `git diff -U0 <base>..<head>` の足した行と道具の結果を突き合わせる(ミューテーションテストの範囲は、下の mutation-scope-review の決定のとおり関数で決める。関数の大きさは、範囲が変えた行に重なる関数だけを見る)。
- **理由**: どの道具にも基準のコミットからの差分のモードが無く、道具の終了コードは見逃しがあっても 0 を返す。

### はかれなかったことを合格にしない
_From: baseline-source-sync_
- **決めたこと**: 道具の起動の失敗・時間切れ、結果が無い・読めない、報告に範囲のファイルが無い、範囲が「全体」で、ファイルがあるのにミュータントが全部で 0 個、のどれかなら、確かめられなかったとして不合格にする。範囲に対象のファイルが無いときは理由を出さない。見逃しは「生き残った」と「どの試験も通らない」のミュータントで、時間切れは気づいたに数える。
- **理由**: 道具とその組み合わせには、誤って合格を返す動きがある。

### 除外コメントは足した行から見つけ、理由を求める。基準を緩めた変更は結果に載せる
_From: quality-gate_
- **決めたこと**: 差分で足した行から道具ごとの除外の書き方を探し、理由は同じコメントの中か、すぐ上の `理由:`・`reason:` の行で認める。関数の大きさはリンタをプロジェクトの lint の設定を読まない形で走らせるので、止めるコメントも除外コメントとして数える。基準のコミットの設定と今の設定を比べ、範囲を弱めた・基準を下げた・上限を上げた・決まりを無効にした・対象を狭めた変更を `loosened` に載せる(合否は変えない)。
- **理由**: mutmut の除外は道具の出力に残らない。基準を下げて通すことを、報告で見えるようにする。

### 品質の確かめの試験は、コマンドと、決めた内側の入口だけを通す
_From: baseline-source-sync_
- **決めたこと**: 試験が呼ぶのは `kiro-quality check` の入口(`cli.main`)、判定の入口(`gate.judge_all`・`gate.loosened`)、設定の文を読む入口(`settings.parse`)、ミューテーションテストの範囲の規則(`scope.select`・`scope.tally`)。設定のファイルの読み取り・つなぎ・差分・除外コメントは、偽の道具と偽の差分(`FakeRepo`)でコマンドを通して確かめる。差分の読み取り(`diff.Repo`)と道具の起動(`adapters.base.spawn_tool`)のつなぎ目だけは、マーク `boundary` の試験が、本物の git とプロセスで直に確かめる。判定は Lean のモデル `QualityGate` との差分テストで比べる。
- **理由**: 判定は入力の組み合わせが多く Lean と同じ入力で比べ、`settings.parse` は、既定の値を Lean のモデルと比べ、読んだ結果の形を直に確かめるために約束する。

### 試験の決まりは 1 つのルールのファイルに置き、各スキルはそこを指す
_From: test-rules_
- **決めたこと**: 試験の決まりは `app/plugins/kiro/rules/test-rules.md` に置き、設計・実装・点検・検証のスキルと起動文は、自分の段ですること(設計は表を書く、実装は従う、点検は読んで確かめる)だけを書く。決まりは言語と試験の道具の名前に頼らずに書き、道具の名前は「たとえば」の例にとどめる。
- **理由**: 同じ決まりが何か所にも重なると言い方がずれる。プラグインと一緒に全部のプロジェクトへ配られる。

### 試験の入口は機能のいちばん外の関数だけ。HTTP の口やコマンドの起動はつなぎ目
_From: test-rules_
- **決めたこと**: 入口は、HTTP の経路・コマンドの起動・画面の出来事が要求を渡す先の関数で、試験は同じプロセスの中で直に呼ぶ(画面が振る舞いの機能では画面の部品)。組み合わせが多いときなどに内側の入口を足す例外は無い(画面の計算の関数だけは例外。下の frontend-test-rework の決定)。共通のモジュールは自分のいちばん外の関数を入口にしてよいが、機能の内部を試す抜け道にしない。
- **理由**: 内側の入口と、外のプロセスまで通す e2e に近い試験の両方を避ける(Q-08)。

### 偽物にしてよいのは `### Test Boundaries` に載せた外のつなぎ目だけ。マークは `boundary` の 1 つ
_From: test-rules_
- **決めたこと**: 設計の `### Test Boundaries`(small は `## Test Boundaries`)に、つなぎ目(ほかのプロセスの起動、ファイルの書き出し、ネットワークと HTTP の口、時計)ごとに `Boundary`・`Real check`・`Fake`・`Requirements` を書く。試験が偽物にしてよいのは表のつなぎ目だけ(表の無い前からの設計では 4 種類)で、プロセスの中の物と Lean のオラクルは本物のまま。つなぎ目を本物で通す少数の試験と、固まったプロセスを止める試験にマーク `boundary` を付け、Lean の差分の試験には付けない。設計のひな形の E2E を 3〜5 本求める文は、マークの付いた最低限の接続の試験の文に替えた。
- **理由**: プロセスとファイルの出力は限られた試験で保証し、ほかは偽物にする。プロセスの中の偽物はつなぎ目の外を確かめなくする。

### 実時間を待たない。不審な試験の 4 種類を書かない。点検は 5.6、検証は G.7 で読む
_From: test-rules_
- **決めたこと**: sleep と眠りながら見に行くループを使わず、完了の知らせを待つ(上限は失敗時に止めるためだけ)。時間は偽の時計で確かめ、固まったプロセスの試験だけ短い本物の時間切れを使う。いつも飛ばされる・時間を比べる・ソースの文面を読む・スキルや規則の文面を固定する試験を書かない(書類を読むコードの試験は別)。レビューの 5.6 と検証の G.7 は、範囲で足した・直した試験を読み、外れを `REJECTED`・`NO-GO` にする。
- **理由**: 試験を速く、負荷で揺れないものにし、外れた試験が紛れたまま完了にならないようにする(Q-02、Q-09、Q-10)。

### 画面の試験は、部品を単独で描き、フックは部品を通す。jsdom に無い働きの補いだけをプロセスの中の偽物の例外にする
_From: frontend-test-rework_
- **決めたこと**: test-rules の「Entry points」の画面が振る舞いの機能に、ファイルに分けた部品(ページ・フォーム・パネルなど)を単独で描いて利用者と同じ操作で試してよいこと、フックはそれを使う部品を通して試し、テスト以外で 2 つ以上のファイルが import するフックだけを直に試してよいこと(数えるのはフックの単位で、フックの入ったモジュールの単位ではない)を書いた。画面を描かず入力から結果を計算する関数は、使う画面が 1 つでも直に試してよい(内側の入口を足さない決まりの、画面での唯一の例外。表示の整形の助けは当たらない)。「Boundaries and fakes」には、試験のブラウザ(jsdom など)に無い働き(配置の大きさ、スクロール、メディアの問い合わせ、要素の監視など)を作り物で補うことを唯一の例外として書き、補いは全部の試験が共有する 1 か所に置き、試験のファイルの中で prototype を書き換えず、本物の働きは本物のブラウザの試験で確かめるとした。点検と検証のスキルは変えず、この文で画面の試験を読む。
- **理由**: 一般的な画面の試験の書き方(Testing Library の考え、renderHook は共通のフック向け)に合わせ、決まりのために試験をゆがめない(Q-04)。jsdom の足りない所は本物のブラウザ無しには補うしかなく、例外の範囲を 1 か所に集めて見えるようにする(Q-05)。計算の関数は関数で場合を確かめる方が読みやすい(Q-08)。

### 範囲が「差分」のミューテーションテストは、変えた関数だけを選ぶ純粋な規則で決め、Lean のモデル `MutationScope` と比べる
_From: mutation-scope-review_
- **決めたこと**: `scope.select(units, added, cuts)` が、1 つのファイルの関数の単位の表と、足した行・行を消した所から、変えた単位の番号を返す。`runner` が変えたファイルごとに呼んで合わせ、範囲のほかの単位は道具に渡さない。Python にも TypeScript にも同じ関数を使う。数え方は `scope.tally(範囲, 書き換え)` で、見逃しに数える範囲は、書き換えて試す範囲と同じ。範囲が「全体」のときは、quality-gate のまま。モデルは `QualityGate` と別の `MutationScope` で、差分テストは決まりの関数を直に比べる。
- **理由**: 変えていない関数に広げると、少しの変更でも長く待ち、変えていない関数の見逃しで不合格になる(Q-01)。1 つの純粋な関数にすると、両方の言語の決め方がずれず、モデルと直に比べられる。変えた行だけを試すと、変えた関数の厳しさが下がる。

### 行を消しただけの変更は、消した所のすぐ前の行と、消した行の字下げで関数に結ぶ
_From: mutation-scope-review_
- **決めたこと**: `diff.Repo.cuts(base, head)` が、消した行のある塊ごとに、変更のあとのファイルでのすぐ前の行の番号 `after` と、消した行のうち空でない初めの行の字下げ `indent` を返す。前の行も次の行も関数の中にあるとき、または、関数の終わりの行のあと(空の行と、関数より深い行が続く間)で、消した行が関数の始まりの行より深いときに、その関数を変えたとみなす。消した所は、ミューテーションテストだけが使う。
- **理由**: 足した行だけを読むと、消しただけのファイルが丸ごと落ちる。隣の行を変えた行とみなすと、関数を 1 つ消しただけで、隣の変えていない関数まで試す。
- **残る限界**: 関数のすぐ上のデコレータの行だけを消したときは、変えたとみなさない。TypeScript で、関数を渡す呼び出しの残りの引数を消したときは、その関数を変えたとみなす。

### 関数の外の行は、TypeScript だけ単位にする。範囲が空なら道具を起動しない
_From: mutation-scope-review_
- **決めたこと**: TypeScript のどの関数にも入らない足した・変えた行は、続いた行ごとに 1 つの単位 `(module)` にする。Python の関数の外の行は単位にしない(mutmut が書き換えない)。関数の外の行を消しただけのときは、単位を作らない。範囲が空なら、道具を起動せず、書き換え 0 個の測れた結果にする。
- **理由**: StrykerJS を空の範囲で起動すると、全部のファイルを試してしまう。

### 範囲を決めるのにカバレッジを取らず、道具は 1 回だけ走らせる
_From: mutation-scope-review_
- **決めたこと**: Python は構文木、TypeScript は oxlint の関数の範囲だけで範囲を決める。カバレッジの設定が無い対象でも走る。試験ごとのカバレッジの記録、TypeScript の 2 回目の走らせ、共通の置き場(`targets[].common`)、結果の `common_changes`・`mutation.runs`・`mutation.range[].changed` は無くした。前の設定に `common` が残っていても、読み飛ばして問題にしない。設定と結果の版は 1 のまま。
- **理由**: 試験と関数の対応も共通モジュールの扱いも、範囲を広げるためだけに使っていた(Q-02)。

### カバレッジの既定は、タスクの検証では「なし」、最終の検証では「全体」
_From: mutation-scope-review_
- **決めたこと**: `coverage.task` の既定を `none` にし、モデル `QualityGate` の `defaults` と、このプロジェクトの設定もそろえた。`coverage.task` を書いていないプロジェクトは、プラグインを更新すると、タスクの検証ではカバレッジをはからなくなる。
- **理由**: 仮のコードだけを作る作業が、まだ試験が無いことを理由に止まらないようにする(Q-03)。

### 範囲に書き換えが無いのは測れた扱い、範囲の書き換えに結果が無いのは確かめられなかった
_From: baseline-source-sync_
- **決めたこと**: 範囲が「差分」のとき、範囲の書き換えが 0 個なら見逃し 0 として測れた扱いにする。範囲の書き換えのうち、mutmut の終了コードが `null` の物、StrykerJS の状態が `Pending` の物、範囲の単位なのに報告に無い物(StrykerJS の標準出力の数から、渡したファイルに書き換えが 1 つも作られなかったと言えるときは、0 個として扱う)があれば、確かめられなかった(`mut_unreadable`)にする。quality-gate の「ミュータントが全部で 0 個なら確かめられなかった」は、範囲が「全体」のときだけに当たる。
- **理由**: 範囲を絞ると、書き換えが 0 個の変更は普通に起きる(関数の外だけ、デコレータの付いた関数だけの変更)。一方、名前の型が道具とずれて走らなかった物を合格にしない。

### 読み直しを受けたことを、中身のハッシュの記録で確かめる
_From: spec-japanese-check_
- **決めたこと**: 読み直し役は読み終えたファイルごとに `kiro-wording reviewed` を走らせ、中身のハッシュと指摘の数を `wording-review.json` に残す。Hook と `kiro-wording status` は、読み直し済みの中身のハッシュと今の中身を比べる。質問のハッシュは質問文の欄だけから取り、回答や結論を書き込んでも読み直し済みのままにする。
- **理由**: 読み直しは Hook から起動できないので、受けたかどうかを後から機械で確かめられる形にする。書いたエージェントが自分で記録を作る抜け道は残る。

### 利用者に知らせる直前に、状態を確かめる
_From: spec-japanese-check_
- **決めたこと**: 知らせる文を出す直前と `spec.json` を更新する前に `kiro-wording status <名前>` を走らせ、終了コードが 0 でなければ先に読み直しを受ける。手順は `wording-review.md` の 1 か所に書く。
- **理由**: Hook が見るのは道具での書き込みだけで、`spec.json` を書かずに知らせる場合と、Bash での書き換えには効かない。

### 読み直しは最大 2 回で終える
_From: spec-japanese-check_
- **決めたこと**: 2 回目にも指摘があれば、直したあとに `kiro-wording settle` で読み直し済みにする。`settle` は、指摘のあった読み直しが上限の回数に達し、そのあと中身が変わっているときだけ通る。
- **理由**: 別の AI は読むたびに何かを指摘しがちで、上限が無いと終わらない。

### 言葉の一覧は `.kiro/settings/wording.yaml` に置き、質問文だけに使う 8 語とは分ける
_From: spec-japanese-check_
- **決めたこと**: 指摘された言葉は `wording.yaml` の `words` に加える。`qa-style.yaml` の語は質問文だけに使う。かぎ括弧の中、コードの囲み、`allow` の形に入った言葉は数えない。
- **理由**: 8 語には書類でふつうに使う語がある。決まりの文書はプラグインの `rules/` にあって全部のプロジェクトで同じなので、プロジェクトで加えた言葉を置けない。

### 読み直しを Hook で確かめるのは、実装に入るまで
_From: spec-japanese-check_
- **決めたこと**: `approvals.tasks.approved` か `ready_for_implementation` が `true` になったあとは、一覧の言葉を知らせるだけにする。`spec.json` への書き込みは、書く前の値で判定する。
- **理由**: 実装中は `tasks.md` のチェックのたびにハッシュが変わり、報告し続けると作業の妨げになる。

### 点検の対象は、キー `wording_review` を持つスペックと、`spec.json` がまだ無いフォルダ
_From: wording-status-early_
- **決めたこと**: `"wording_review": true` のあるスペックと、`spec.json` がまだ無いフォルダ(聞き取りの段階)を点検する。`spec.json` の無いフォルダは、`brief.md` の有無も、分けたあとの聞き取りの記録(`split.json`)かどうかも見ずに対象にする。コマンドと Hook は同じ判定 `documents.is_target` を使う。読み直すのは 5 つの書類と、確定でも取り下げでもない質問。会話の出来事には Hook を登録しない。
- **理由**: 前からあるスペックには記録が無く、書き換えるたびに報告される。`spec.json` が無いのは初期化の前だけなので、中身で条件を分けると、質問だけがあるときのような見落としが起きる。普段の会話は妨げない。

### 検査できなかったときは、黙って通さずに伝える
_From: spec-japanese-check_
- **決めたこと**: コマンドが無いとき、設定・`spec.json`・記録・質問が読めないとき、予期しない誤りのときは、わけを添えて「検査できませんでした」を終了コード 2 で伝える(書き込みは取り消さない)。
- **理由**: 検査が黙って抜けるより、抜けたことが分かる方がよい。

### 消えた物は、始める前のソースとの差分で見つける
_From: keep-existing-behavior_
- **決めたこと**: 最終の検証は、スペック開始時点のコミット(`baseline_start`)と今のコミットを比べ、消えたテストの名前・ファイル・行のまとまり(空行で区切る)と、外れた実行の権限を、無くなった物に数える。現行仕様の書類やテストが無い動きも、行が消えていれば数える。要件の段階ではまだ差分が無いので、書き換えるか消す現行仕様の条件だけを数える。
- **理由**: 仕様にもテストにも書かれていない動きがあり、正しいのはソースだけである。

### 書き換えと移動は機械で見分けて除き、除いた物は「読む物」に出す
_From: keep-existing-behavior_
- **決めたこと**: 同じ場所に足された 1 行に語が全部残る行(書き換え)、英数字と日本語の文字が 20 以上ある並びのまま同じ種類のファイルに移った行(移動)、コメントだけの行、語の無い行には、行き先を求めない。足された行 1 つは、消えた行 1 つにしか対応させない。ロックファイル、画像、空白だけの変更、テストの中で消えた行なども合否に使わない。空行のほかは、除いた物と数えない物の場所を、別の AI が読む一覧「読む物」に出す。
- **理由**: 語で比べれば言語によらない。数えない物が黙って残ると、無いことと見分けられない。

### 書き換えたテストは、前の版を今のソースに対して走らせる
_From: keep-existing-behavior_
- **決めたこと**: `kiro-behavior tests` が、名前を残して中身を変えたテストの、始める前の版を今のソースに対して走らせ、始める前は通っていて今は落ちるか走らない物を、無くなった物に数える。補助のファイルは前の版で試し、落ちたら今の版で試す。走らせるのは、書き換えたテストのあるファイルだけ。結果は、ソースの内容から計算した値と一緒に `behavior-tests.json` に記録する。`final` はテストを走らせずにこれを読み、今のソースと合わなければ終了コード 2 にする。実装が全部済んだときと、最終の検証のときに 1 回ずつ走らせる。
- **理由**: 行を足すだけで動きを止めた変更は、消えた行に出ない。ソースと結び付ければ、古い記録は使えない。

### 無くなった物には行き先を 1 つずつ書かせ、無ければ止める
_From: keep-existing-behavior_
- **決めたこと**: `behavior.md` の `## Accounts` に、移した先・消すと決めた項目(`D-番号`)・このスペックの要件の番号・利用者から見える動きではない(`internal: 理由`)・別の変更が消した(`commit <SHA>`)のどれかを書く。現行仕様の条件には `internal` を使えず、条件の移した先は、このスペックで新しく書いた条件に限る。`*` でまとめて書けるのは、行き先が `D-番号` のときだけで、残ったファイルには使えない。現行仕様の無い機能では、`## Sources` に今の動きを作っているファイルを書く。
- **理由**: 文の意味が同じかは機械で決められないが、書かれずに消えたことは数えられる。

### 消す根拠は引用で書かせ、機械で突き合わせる
_From: keep-existing-behavior_
- **決めたこと**: `## Behavior Removals` の項目の末尾に、利用者の言葉の引用か質問の番号を書く。引用は brief の `## 利用者の言葉`(brief が無ければ `## Project Description (Input)`)に同じ文があること、質問は確定していて回答があることを確かめる。承認のあとに足した項目は、回答を根拠に持たなければ不合格にする。消す物が無くても `- なし` と書く。brief の Scope は根拠にしない。
- **理由**: エージェントの推論に「依頼から決まること」という出どころが付いた例があり、印だけでは防げない。

### 文の意味は、書いた本人ではない AI が 2 回読み、その判定で止める
_From: keep-existing-behavior_
- **決めたこと**: 要件を書くときは、消す項目が「利用者が決めた」か「推論」か、書き換えた条件が「同じ」か「弱くなった」か、一覧に無いのに消える動きが無いかを見る。最終の検証では、「読む物」とコードの差分を読む。書き手の理由は渡さない。残った指摘があれば、承認を求めず、`GO` にしない。`/kiro:spec-batch` では、サブエージェントが要件を書いた所で一度呼んだ側に返し、呼んだ側が点検を頼む。
- **理由**: 書いた本人は自分の推論を根拠と見なす。サブエージェントは別の AI を起動できない。

### 実装の途中では、戻せない物を消す作業の前だけ確かめる
_From: keep-existing-behavior_
- **決めたこと**: タスクごとの点検には入れない。git で戻せない物(保存されたデータ、検証の前の本番への反映)を消す作業があるときだけ、その作業を独立したタスクにし、直前のタスクに `_Behavior check: <理由>_` を付けて、点検で `kiro-behavior final` を走らせる。`--review none` でも、印のあるタスクは点検する。
- **理由**: ほかの物は、最終の検証で見つけて戻せる。毎回走らせると時間と使用量が増える(Q-01)。

### 比べる起点は、ほかの変更を取り込んだ所にも置き、別のスペックだけが消した物は除く
_From: keep-existing-behavior_
- **決めたこと**: 開始時点に加えて、マージの親と、このスペックのコミットか、ブランチに直接入ったスペックの名前が無いコミットの親も起点にする。開始時点のほかの起点では、ほかのコミットが開始時点よりあとに足した物だけを数える。同じ物は 1 回だけ数える。コミットメッセージの先頭のスペックの名前と `git blame` で、だれの変更かを決める。
- **理由**: 起点を分かれ目に動かすと、途中で main に入れた分の削除が見つからない。開始時点だけでは、別のスペックがあとから足した動きの削除が見つからない。

### 完了の記録と取り込みは、検査に合格するまでフックが断る
_From: keep-existing-behavior_
- **決めたこと**: 終了コードは 0 が合格(対象外を含む)、1 が不合格、2 が確かめられなかった。`spec.json` に「要件を書き終えた」「実装が完了した」と書く前、その記録をコミットする前、`kiro-baseline apply`・`archive` の前に、フックが検査し、0 でなければ断る。取り込みの前は、完了の記録を信じずに検査をやり直す。検査するフォルダは、書き込む場所か、コマンドの `cd`・`git -C` から決める。検査は 9 分を上限とし、超えたら 2 にする。取り込みが断られたら、差分取込みが理由を統括者に返し、スペック管理者が最終検証者を呼び直す。`baseline_start` の書き換えと、`behavior_check` を外すことは、履歴から見つけて不合格にする。
- **理由**: スキルの文だけでは、飛ばされたときに止まらない。取り込みの手順(`kiro-baseline`)は変えずに止められる。

### 対象は `behavior_check` が `true` のスペックだけにする
_From: keep-existing-behavior_
- **決めたこと**: 初期化のひな形が `"behavior_check": true` を書く。キーの無いスペックと、取り込みの済んだスペックは対象外で、終了コード 0。git の外と、コミットの無いリポジトリでは、キーを書かず、検査が動かないことを利用者に伝える。
- **理由**: 前からの書類を誤りにしない。始める前のソースが無ければ比べられない。
- **残る限界**: 終了コード 0 は「動きが消えていない」という意味ではない。テストの無い動きを、行や語を足して変えたとき、行き先に誤ったことを書いたとき、ソースの外(データ、外部のライブラリ、本番の設定)で動きが変わったときなどは、機械では見つからない。検査で見つからない物は `rules/behavior.md` に挙げてある。

## Lean Model

<!-- lean-formulas:begin model=QualityGate -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/QualityGate/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Scope`

はかる範囲。`all` は全体、`diff` は差分(その検証の対象の変更で変えたコード)、`skip` は「なし」(はからない)。

```lean
inductive Scope where
  | all
  | diff
  | skip
  deriving DecidableEq, Repr
```

#### `Phase`

検証の種類。`task` はタスクの検証、`final` は最終の検証。

```lean
inductive Phase where
  | task
  | final
  deriving DecidableEq, Repr
```

#### `Kind`

除外コメントの種類。`coverage` はカバレッジの対象から外す物、`mutation` はミューテーションテストの対象から外す物、`lint` は関数の大きさの検査を止める物。

```lean
inductive Kind where
  | coverage
  | mutation
  | lint
  deriving DecidableEq, Repr
```

#### `Rules`

設定で有効・無効を選べる 4 つの決まり。`exclusionReason` は理由の無い除外コメントを不合格にする、`lintSuppression` は関数の大きさの検査を止めるコメントを除外コメントと同じに扱う、`loosenedSettings` は基準を緩めた変更を報告に出す、`functionSizeTool` は関数の大きさをはかる道具が無いときに不合格にする。

```lean
structure Rules where
  exclusionReason : Bool
  lintSuppression : Bool
  loosenedSettings : Bool
  functionSizeTool : Bool
  deriving DecidableEq, Repr
```

#### `Limits`

関数の大きさの上限。分岐の多さ、文の数、引数、入れ子の深さ。

```lean
structure Limits where
  complexity : Nat
  statements : Nat
  arguments : Nat
  nesting : Nat
  deriving DecidableEq, Repr
```

#### `Settings`

プロジェクトごとの設定。カバレッジとミューテーションテストの、タスクの検証と最終の検証の範囲、カバレッジの合格の基準(百分率の整数)、関数の大きさの上限、4 つの決まり。

```lean
structure Settings where
  covTask : Scope
  covFinal : Scope
  mutTask : Scope
  mutFinal : Scope
  threshold : Nat
  limits : Limits
  rules : Rules
  deriving DecidableEq, Repr
```

#### `Fn`

道具が調べた 1 つの関数。`changed` はその検証の対象の変更で変えた関数か、`over` は上限を超えた指標の数。

```lean
structure Fn where
  changed : Bool
  over : Nat
  deriving DecidableEq, Repr
```

#### `Exclusion`

1 つの除外コメント。`kind` は種類、`isNew` はその検証の対象の変更で新しく足された物か、`hasReason` は理由が書いてあるか。

```lean
structure Exclusion where
  kind : Kind
  isNew : Bool
  hasReason : Bool
  deriving DecidableEq, Repr
```

#### `Facts`

1 つの対象(コードのまとまり)について、道具ではかった結果。`covTool`・`mutTool`・`sizeTool` は道具が入っているか。`covUnreadable`・`mutUnreadable`・`sizeUnreadable` は道具の結果から確かめられなかった(結果が無い・読めない、対象のファイルが結果に載っていない)。`covered` と `total` は、その検証の範囲で試験が通った行の数と数えられる行の数。`survivors` は、その検証の範囲の見逃しの数。

```lean
structure Facts where
  covTool : Bool
  mutTool : Bool
  sizeTool : Bool
  covUnreadable : Bool
  mutUnreadable : Bool
  sizeUnreadable : Bool
  covered : Nat
  total : Nat
  survivors : Nat
  fns : List Fn
  exclusions : List Exclusion
  deriving DecidableEq, Repr
```

#### `Reason`

不合格の理由。道具が無い(カバレッジ・ミューテーションテスト・関数の大きさ)、結果から確かめられなかった(カバレッジ・ミューテーションテスト・関数の大きさ)、カバレッジが基準を下回った、見逃しがある、変えた関数が上限を超えた、理由の無い除外コメントが足された。

```lean
inductive Reason where
  | coverageToolMissing
  | mutationToolMissing
  | sizeToolMissing
  | coverageUnreadable
  | mutationUnreadable
  | sizeUnreadable
  | coverageBelow
  | survivors
  | functionTooLarge
  | exclusionWithoutReason
  deriving DecidableEq, Repr
```

#### `Change`

基準を緩めた変更の種類。範囲を弱めた(4 つ)、カバレッジの基準を下げた、関数の大きさの上限を上げた(4 つ)、決まりを無効にした(4 つ)。

```lean
inductive Change where
  | coverageTask
  | coverageFinal
  | mutationTask
  | mutationFinal
  | threshold
  | complexity
  | statements
  | arguments
  | nesting
  | ruleExclusionReason
  | ruleLintSuppression
  | ruleLoosenedSettings
  | ruleFunctionSizeTool
  deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `defaults` | 設定に書かれていないときの値。ミューテーションテストはタスクの検証が「なし」で最終の検証が差分、カバレッジはタスクの検証が「なし」で最終の検証が全体、基準は 90、上限は 10・50・5・5、4 つの決まりは有効。 |
| `measured` | その範囲ではかるか。「なし」だけが偽。 |
| `covScope` | その検証でのカバレッジの範囲。 |
| `mutScope` | その検証でのミューテーションテストの範囲。 |
| `covReasons` | カバレッジについての不合格の理由。どちらの検証でも「なし」なら何も見ない。どちらかではかる設定なのに道具が無ければ不合格。この検証が「なし」ならはからない。結果から確かめられなければ不合格。通った行の割合が基準を下回れば不合格(割り算をせず、`covered * 100 < threshold * total` で比べる)。 |
| `mutReasons` | ミューテーションテストについての不合格の理由。道具と「なし」の扱いはカバレッジと同じ。見逃しが 1 つでもあれば、割合を見ずに不合格。 |
| `tooLarge` | 不合格にする関数か。変えた関数で、上限を超えた指標が 1 つでもある。 |
| `sizeReasons` | 関数の大きさについての不合格の理由。道具が無ければ、決まりが有効なときだけ不合格。道具があって、結果から確かめられなければ不合格(決まりの有効・無効によらない)。確かめられたら、変えた関数が上限を超えていれば不合格。 |
| `counted` | 除外コメントとして数えるか。関数の大きさの検査を止めるコメントは、決まりが有効なときだけ数える。 |
| `unexplained` | 理由の無い、新しく足された、数える除外コメントか。 |
| `exclusionReasons` | 除外コメントについての不合格の理由。決まりが有効で、理由の無い新しい除外コメントが 1 つでもあれば不合格。 |
| `listed` | 結果の一覧に載せる除外コメント。新しく足された、数える物だけ。 |
| `judge` | 1 つの対象の判定。不合格の理由を、カバレッジ・ミューテーションテスト・関数の大きさ・除外コメントの順に並べる。 |
| `passed` | 1 つの対象が合格か。不合格の理由が 1 つも無い。 |
| `passedAll` | 全部の対象を合わせた合否。どの対象も合格のときだけ合格。 |
| `weaker` | 範囲が弱くなったか。全体から差分か「なし」へ、差分から「なし」へ。 |
| `note` | 条件が真のときだけ、その変更を 1 つ挙げる。 |
| `loosened` | 前の設定 `o` から今の設定 `n` へ、基準を緩めた変更を挙げる。前の設定で「基準を緩めた変更を報告に出す」決まりが無効なら何も挙げない。 |

### 条件

#### `survivors_fail`(証明済み)

**ミューテーションテストをはかる検証では、見逃しが 1 つでもあれば、ほかの値がどうであっても合格にならない。**

その検証の範囲が「なし」でなく、`survivors` が 1 以上なら、`passed` は偽。

```lean
theorem survivors_fail (s : Settings) (p : Phase) (f : Facts)
    (hs : measured (mutScope s p) = true) (h : 0 < f.survivors) :
    passed s p f = false
```

#### `coverage_below_fail`(証明済み)

**カバレッジをはかる検証では、通った行の割合が基準を下回れば、ほかの値がどうであっても合格にならない。**

その検証の範囲が「なし」でなく、`covered * 100 < threshold * total` なら、`passed` は偽。

```lean
theorem coverage_below_fail (s : Settings) (p : Phase) (f : Facts)
    (hs : measured (covScope s p) = true) (h : f.covered * 100 < s.threshold * f.total) :
    passed s p f = false
```

#### `coverage_met_no_reason`(証明済み)

**カバレッジが基準に届いていれば、カバレッジの不足は不合格の理由にならない。**

`threshold * total ≤ covered * 100` なら、理由の並びに `coverageBelow` は無い。

```lean
theorem coverage_met_no_reason (s : Settings) (p : Phase) (f : Facts)
    (h : s.threshold * f.total ≤ f.covered * 100) :
    Reason.coverageBelow ∉ judge s p f
```

#### `skip_ignores_coverage`(証明済み)

**カバレッジの範囲が「なし」の検証では、カバレッジの値は判定に使わない。**

その検証の範囲が `skip` なら、通った行・数えられる行・確かめられなかったかを別の値に替えても、カバレッジの理由は同じ。

```lean
theorem skip_ignores_coverage (s : Settings) (p : Phase) (f : Facts) (c t : Nat) (u : Bool)
    (h : covScope s p = Scope.skip) :
    covReasons s p { f with covered := c, total := t, covUnreadable := u } = covReasons s p f
```

#### `skip_ignores_mutation`(証明済み)

**ミューテーションテストの範囲が「なし」の検証では、見逃しの数は判定に使わない。**

その検証の範囲が `skip` なら、見逃しの数と確かめられなかったかを別の値に替えても、ミューテーションテストの理由は同じ。

```lean
theorem skip_ignores_mutation (s : Settings) (p : Phase) (f : Facts) (n : Nat) (u : Bool)
    (h : mutScope s p = Scope.skip) :
    mutReasons s p { f with survivors := n, mutUnreadable := u } = mutReasons s p f
```

#### `tool_missing_fail`(証明済み)

**はかる設定なのに道具が無ければ、どちらの検証でも合格にならない。**

カバレッジ(またはミューテーションテスト)の範囲が、タスクの検証か最終の検証のどちらかで「なし」でなく、その道具が無ければ、`passed` は偽。

```lean
theorem tool_missing_fail (s : Settings) (p : Phase) (f : Facts) :
    ((measured s.covTask = true ∨ measured s.covFinal = true) → f.covTool = false →
      passed s p f = false) ∧
    ((measured s.mutTask = true ∨ measured s.mutFinal = true) → f.mutTool = false →
      passed s p f = false)
```

#### `skipped_everywhere_no_reason`(証明済み)

**どちらの検証でも「なし」の計測は、道具が無くても、結果がどうであっても、不合格の理由を出さない。**

タスクの検証も最終の検証も `skip` なら、その計測の理由は空。

```lean
theorem skipped_everywhere_no_reason (s : Settings) (p : Phase) (f : Facts) :
    (s.covTask = Scope.skip → s.covFinal = Scope.skip → covReasons s p f = []) ∧
    (s.mutTask = Scope.skip → s.mutFinal = Scope.skip → mutReasons s p f = [])
```

#### `unreadable_fail`(証明済み)

**はかる検証で、道具の結果から確かめられなければ、合格にならない(はかった物が無いことを合格にしない)。**

その検証の範囲が「なし」でなく、`covUnreadable`(または `mutUnreadable`)が真なら、`passed` は偽。関数の大きさは、道具があって `sizeUnreadable` が真なら、決まりの設定によらず `passed` は偽。

```lean
theorem unreadable_fail (s : Settings) (p : Phase) (f : Facts) :
    (measured (covScope s p) = true → f.covUnreadable = true → passed s p f = false) ∧
    (measured (mutScope s p) = true → f.mutUnreadable = true → passed s p f = false) ∧
    (f.sizeTool = true → f.sizeUnreadable = true → passed s p f = false)
```

#### `large_changed_fn_fail`(証明済み)

**変えた関数が上限を 1 つでも超えていれば、合格にならない。**

道具があり、`changed` が真で `over` が 1 以上の関数が並びにあれば、`passed` は偽。

```lean
theorem large_changed_fn_fail (s : Settings) (p : Phase) (f : Facts) (fn : Fn)
    (ht : f.sizeTool = true) (hm : fn ∈ f.fns) (hc : fn.changed = true) (ho : 0 < fn.over) :
    passed s p f = false
```

#### `unchanged_fns_ignored`(証明済み)

**変えていない関数の大きさは、判定に使わない。**

関数の並びから変えていない関数を除いても、関数の大きさの理由は同じ。

```lean
theorem unchanged_fns_ignored (s : Settings) (f : Facts) :
    sizeReasons s { f with fns := f.fns.filter (fun fn => fn.changed) } = sizeReasons s f
```

#### `size_tool_missing`(証明済み)

**関数の大きさをはかる道具が無いとき、決まりが有効なら合格にならず、無効なら関数の大きさの理由を出さない。**

`sizeTool` が偽のとき、`functionSizeTool` が真なら `passed` は偽、偽なら関数の大きさの理由は空。

```lean
theorem size_tool_missing (s : Settings) (p : Phase) (f : Facts) (ht : f.sizeTool = false) :
    (s.rules.functionSizeTool = true → passed s p f = false) ∧
    (s.rules.functionSizeTool = false → sizeReasons s f = [])
```

#### `unexplained_exclusion_fail`(証明済み)

**理由の無い除外コメントが新しく足されていれば、決まりが有効なら合格にならない。**

`exclusionReason` が真で、新しく、理由が無く、数える除外コメントが並びにあれば、`passed` は偽。

```lean
theorem unexplained_exclusion_fail (s : Settings) (p : Phase) (f : Facts) (e : Exclusion)
    (hr : s.rules.exclusionReason = true) (hm : e ∈ f.exclusions)
    (hn : e.isNew = true) (hh : e.hasReason = false) (hc : counted s.rules e = true) :
    passed s p f = false
```

#### `explained_exclusions_pass`(証明済み)

**新しく足された除外コメントの全部に理由が書いてあれば、除外コメントは不合格の理由にならない。**

新しい除外コメントがどれも `hasReason` なら、除外コメントの理由は空。

```lean
theorem explained_exclusions_pass (s : Settings) (f : Facts)
    (h : ∀ e ∈ f.exclusions, e.isNew = true → e.hasReason = true) :
    exclusionReasons s f = []
```

#### `old_exclusions_ignored`(証明済み)

**前からある除外コメントは、判定にも一覧にも入れない。**

除外コメントの並びから新しくない物を除いても、除外コメントの理由は同じで、一覧に載る物はどれも新しい。

```lean
theorem old_exclusions_ignored (s : Settings) (f : Facts) :
    exclusionReasons s { f with exclusions := f.exclusions.filter (fun e => e.isNew) } =
      exclusionReasons s f ∧
    ∀ e ∈ listed s.rules f.exclusions, e.isNew = true
```

#### `lint_suppression_rule`(証明済み)

**関数の大きさの検査を止めるコメントは、決まりが有効なら一覧に載り、無効なら判定にも一覧にも入れない。**

種類が `lint` で新しいコメントは、`lintSuppression` が真なら一覧に載る。偽なら、`unexplained` は偽で、一覧に載らない。

```lean
theorem lint_suppression_rule (r : Rules) (es : List Exclusion) (e : Exclusion)
    (hk : e.kind = Kind.lint) (hm : e ∈ es) (hn : e.isNew = true) :
    (r.lintSuppression = true → e ∈ listed r es) ∧
    (r.lintSuppression = false → unexplained r e = false ∧ e ∉ listed r es)
```

#### `reason_rule_off`(証明済み)

**「理由の無い除外コメントを不合格にする」決まりが無効なら、除外コメントは不合格の理由にならない。**

`exclusionReason` が偽なら、除外コメントの理由は空。

```lean
theorem reason_rule_off (s : Settings) (f : Facts) (h : s.rules.exclusionReason = false) :
    exclusionReasons s f = []
```

#### `one_target_fails_all`(証明済み)

**対象が複数あるとき、1 つでも不合格なら全体は合格にならない。**

並びの中の対象 `f` の `passed` が偽なら、`passedAll` は偽。

```lean
theorem one_target_fails_all (s : Settings) (p : Phase) (fs : List Facts) (f : Facts)
    (hm : f ∈ fs) (h : passed s p f = false) :
    passedAll s p fs = false
```

#### `loosened_same`(証明済み)

**設定が変わっていなければ、基準を緩めた変更は 1 つも挙がらない。**

同じ設定どうしを比べると、`loosened` は空。

```lean
theorem loosened_same (s : Settings) :
    loosened s s = []
```

#### `threshold_change_listed`(証明済み)

**カバレッジの基準を下げると、基準を緩めた変更に挙がる。上げるか同じなら挙がらない。**

前の設定で決まりが有効なとき、`n.threshold < o.threshold` なら `threshold` が挙がる。`o.threshold ≤ n.threshold` なら挙がらない。

```lean
theorem threshold_change_listed (o n : Settings) :
    (o.rules.loosenedSettings = true → n.threshold < o.threshold →
      Change.threshold ∈ loosened o n) ∧
    (o.threshold ≤ n.threshold → Change.threshold ∉ loosened o n)
```

#### `scope_skipped_listed`(証明済み)

**はかっていた計測を「なし」にすると、基準を緩めた変更に挙がる。**

前の設定で決まりが有効なとき、4 つの範囲のどれについても、前が「なし」でなく今が `skip` なら、その範囲の変更が挙がる。

```lean
theorem scope_skipped_listed (o n : Settings) (h : o.rules.loosenedSettings = true) :
    (measured o.covTask = true → n.covTask = Scope.skip → Change.coverageTask ∈ loosened o n) ∧
    (measured o.covFinal = true → n.covFinal = Scope.skip → Change.coverageFinal ∈ loosened o n) ∧
    (measured o.mutTask = true → n.mutTask = Scope.skip → Change.mutationTask ∈ loosened o n) ∧
    (measured o.mutFinal = true → n.mutFinal = Scope.skip → Change.mutationFinal ∈ loosened o n)
```

#### `rule_disabled_listed`(証明済み)

**決まりを無効にすると、基準を緩めた変更に挙がる。「基準を緩めた変更を報告に出す」決まり自身を無効にしたときも挙がる。**

前の設定で `loosenedSettings` が真で今が偽なら、`ruleLoosenedSettings` が挙がる。

```lean
theorem rule_disabled_listed (o n : Settings)
    (h : o.rules.loosenedSettings = true) (hn : n.rules.loosenedSettings = false) :
    Change.ruleLoosenedSettings ∈ loosened o n
```

### 証明できなかった条件

ありません。

### 仮定

- はかった結果(道具があるか、通った行の数、見逃しの数、変えた関数か、上限を超えた指標の数、除外コメントが新しいか・理由があるか)は、判定を呼ぶ側が道具の結果と git の差分から正しく求めて渡す。道具を走らせること、結果のファイルの読み取り、差分の計算、除外コメントの書き方の見分けはモデルの外。
- 関数の指標と上限の比較は道具(リンタ)が行う。モデルは、上限を超えた指標の数(`over`)だけを受け取る。上限の値は、基準を緩めた変更を挙げる規則(`loosened`)だけが使う。
- 「その検証の範囲」での数(`covered`・`total`・`survivors`)は、呼ぶ側が範囲(全体か差分か)に合わせて数えて渡す。範囲が全体か差分かで、判定の式は変わらない。
- 見逃しの数には、試験が落ちなかった物と、どの試験も通らない行の物を数える。理由を書いた除外コメントで外した箇所は、道具がミュータントを作らないので、数に入らない。
- 設定のファイルが読めない、値が決まった形でない、というときの扱いはモデルの外(呼ぶ側が不合格にする)。モデルの設定は、いつも形の合った値を持つ。
- 対象(コードのまとまり)を狭める設定の変更(対象を消す、対象のファイルを減らす)を挙げる規則はモデルの外(呼ぶ側が、基準を緩めた変更と並べて挙げる)。
- カバレッジの基準は 0 以上 100 以下の整数。割合は割り算をせず、掛け算で比べる。数えられる行が 0 のときは、基準を下回ったと見なさない(確かめられなかったかどうかは、`covUnreadable` が別に伝える)。
- 関数の大きさの道具が入っているのに結果を読めなかった(起動の失敗、時間切れ、出力が読めない、関数の範囲を取れない)ことは、呼ぶ側が `sizeUnreadable` で伝える。そのとき `fns` の中身は判定に使わない。

<!-- lean-formulas:end -->

<!-- lean-formulas:begin model=MutationScope -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/MutationScope/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Fn`

範囲を決める単位(関数)。`id` は単位の番号、`first` と `last` は変更のあとのファイルでの始まりの行と終わりの行、`indent` は始まりの行の字下げの深さ、`reach` は、終わりの行のあとに続く、空の行と `indent` より深く字下げした行(関数の終わりのコメントなど)の最後の行の番号(無ければ `last`)。TypeScript の関数の外の続いた変えた行も、1 つの単位として渡す。

```lean
structure Fn where
  id : Nat
  first : Nat
  last : Nat
  indent : Nat
  reach : Nat
  deriving DecidableEq, Repr
```

#### `Cut`

行を消した所。`after` は、変更のあとのファイルで、消した所のすぐ前にある行の番号(ファイルの頭なら 0)、`indent` は、消した行のうち空でない初めの行の字下げの深さ(空の行だけを消したなら 0)。

```lean
structure Cut where
  after : Nat
  indent : Nat
  deriving DecidableEq, Repr
```

#### `Status`

書き換え 1 つの結果。`caught` は試験が気づいた(時間切れを含む)、`missed` は見逃し(生き残った、どの試験も通らない)、`other` は数えない物(作れなかった、除外コメントで外した)。

```lean
inductive Status where
  | caught
  | missed
  | other
  deriving DecidableEq, Repr
```

#### `Mutant`

書き換え 1 つ。`fn` は書き換えが属する単位の番号、`result` は結果で、走らなかった物は `none`。

```lean
structure Mutant where
  fn : Nat
  result : Option Status
  deriving DecidableEq, Repr
```

#### `Tally`

範囲の書き換えを数えた結果。`unreadable` は範囲の書き換えに結果の無い物があった(確かめられなかった)、`measured` は見逃しの数と気づいた数。

```lean
inductive Tally where
  | unreadable
  | measured (survived : Nat) (killed : Nat)
  deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `holds` | 行 `line` が単位 `g` の中にあるか。 |
| `cutIn` | 消した所 `c` が単位 `g` の中か。前の行も次の行も `g` の中なら、中とみなす。前の行が `g` の終わりの行か、そのあとの `reach` までの行のときは、消した行が `g` の始まりの行より深く字下げされていたときだけ、中とみなす(関数の終わりの文を消した)。 |
| `changed` | 単位 `g` を変えたか。足した・変えた行 `added` か、消した所 `cuts` のどれかが `g` の中にある。どちらも、`g` のあるファイルの物。 |
| `select` | 1 つのファイルの単位の表 `fs` から選んだ範囲(変えた単位の番号の並び)。 |
| `hasResult` | 結果 `s` を持つ書き換えか。 |
| `tally` | 範囲 `range` の書き換えを数える。範囲の外の書き換えは見ない。範囲の書き換えに走らなかった物が 1 つでもあれば確かめられなかった。そうでなければ、見逃しと気づいた数を数える。範囲に書き換えが 1 つも無ければ、どちらも 0。 |

### 条件

#### `added_line_in_range`(証明済み)

**足した・変えた行のある単位は、必ず範囲に入る。**

`fs` の単位 `g` の始まりから終わりまでに `added` の行があれば、`g` の番号は `select` に入る。

```lean
theorem added_line_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (line : Nat) (hg : g ∈ fs) (hl : line ∈ added) (h1 : g.first ≤ line) (h2 : line ≤ g.last) :
    g.id ∈ select added cuts fs
```

#### `cut_inside_in_range`(証明済み)

**単位の中の行を消しただけでも、その単位は範囲に入る。**

消した所の前の行と次の行(`after` と `after + 1`)がどちらも `g` の中なら、足した行が無くても、`g` の番号は `select` に入る。

```lean
theorem cut_inside_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (c : Cut) (hg : g ∈ fs) (hc : c ∈ cuts) (h1 : g.first ≤ c.after) (h2 : c.after + 1 ≤ g.last) :
    g.id ∈ select added cuts fs
```

#### `cut_tail_in_range`(証明済み)

**単位の終わりの文を消しただけでも、その単位は範囲に入る。**

消した所の前の行が `g` の始まりの行から `reach` までにあり、消した行が `g` の始まりの行より深く字下げされていれば、`g` の番号は `select` に入る。

```lean
theorem cut_tail_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (g : Fn)
    (c : Cut) (hg : g ∈ fs) (hc : c ∈ cuts) (h1 : g.first ≤ c.after) (h2 : c.after ≤ g.reach)
    (h3 : g.indent < c.indent) :
    g.id ∈ select added cuts fs
```

#### `other_function_out`(証明済み)

**別の単位の中だけを変えたとき、変えていない単位は範囲に入らない(範囲は、変えた単位から広がらない)。**

`reach` まで見ても行の重ならない 2 つの単位 `f` と `g` で、足した行が全部 `f` の始まりから終わりまで、消した所の前の行が全部 `f` の始まりから `reach` までにあれば、`changed` は `g` について偽。

```lean
theorem other_function_out (added : List Nat) (cuts : List Cut) (f g : Fn)
    (hf : f.last ≤ f.reach) (hg : g.last ≤ g.reach)
    (hd : f.reach < g.first ∨ g.reach < f.first)
    (ha : ∀ l ∈ added, f.first ≤ l ∧ l ≤ f.last)
    (hc : ∀ c ∈ cuts, f.first ≤ c.after ∧ c.after ≤ f.reach) :
    changed added cuts g = false
```

#### `cut_between_out`(証明済み)

**単位と単位の間を消しただけなら(関数を丸ごと消した、など)、その前の単位も後ろの単位も範囲に入らない。**

足した行が無く、どの消した所も `f` の終わりの行から `g` の始まりの行のすぐ前までにあり、消した行が `f` の始まりの行より深く字下げされていなければ、`changed` は `f` についても `g` についても偽。

```lean
theorem cut_between_out (cuts : List Cut) (f g : Fn)
    (hc : ∀ c ∈ cuts, f.last ≤ c.after ∧ c.after < g.first ∧ c.indent ≤ f.indent) :
    changed [] cuts f = false ∧ changed [] cuts g = false
```

#### `only_changed_in_range`(証明済み)

**範囲に入るのは、変えた単位だけである。**

`select` のどの番号にも、その番号を持ち `changed` が真の単位が `fs` にある。

```lean
theorem only_changed_in_range (added : List Nat) (cuts : List Cut) (fs : List Fn) (i : Nat)
    (h : i ∈ select added cuts fs) :
    ∃ g ∈ fs, g.id = i ∧ changed added cuts g = true
```

#### `missing_unreadable`(証明済み)

**範囲の書き換えに走らなかった物が 1 つでもあれば、確かめられなかったになる。**

範囲に属し `result` が `none` の書き換えが `ms` にあれば、`tally` は `unreadable`。

```lean
theorem missing_unreadable (range : List Nat) (ms : List Mutant) (m : Mutant)
    (hm : m ∈ ms) (hr : range.contains m.fn = true) (hn : m.result = none) :
    tally range ms = Tally.unreadable
```

#### `empty_range_measured`(証明済み)

**範囲に書き換えが 1 つも無ければ、確かめられなかったにはならず、見逃しは 0 になる。**

`ms` のどの書き換えも範囲に属さなければ、`tally` は `measured 0 0`。

```lean
theorem empty_range_measured (range : List Nat) (ms : List Mutant)
    (h : ∀ m ∈ ms, range.contains m.fn = false) :
    tally range ms = Tally.measured 0 0
```

#### `outside_ignored`(証明済み)

**範囲の外の書き換えは、数えた結果を変えない。**

範囲に属さない書き換え `others` を足しても、`tally` は変わらない。

```lean
theorem outside_ignored (range : List Nat) (ms others : List Mutant)
    (h : ∀ m ∈ others, range.contains m.fn = false) :
    tally range (ms ++ others) = tally range ms
```

#### `missed_counted`(証明済み)

**範囲の書き換えに見逃しがあれば、確かめられなかったか、見逃しが 1 以上と数える(見逃しを 0 と数えて合格にしない)。**

範囲に属し `result` が `some missed` の書き換えがあれば、`tally` は `unreadable` か、見逃しが 1 以上の `measured`。

```lean
theorem missed_counted (range : List Nat) (ms : List Mutant) (m : Mutant)
    (hm : m ∈ ms) (hr : range.contains m.fn = true) (hs : m.result = some Status.missed) :
    tally range ms = Tally.unreadable ∨ ∃ s k, tally range ms = Tally.measured s k ∧ 1 ≤ s
```

### 証明できなかった条件

ありません。

### 仮定

- 単位の表(どの関数があるか、始まりと終わりの行、始まりの行の字下げ、終わりのあとに続く空の行と深い行の最後 `reach`)、足した行、消した所は、呼ぶ側が変更のあとのファイルと差分から求めて渡す。求め方はモデルの外。
- `select` は 1 つのファイルの分を選ぶ。全体の範囲は、ファイルごとの範囲を合わせた物。
- 行の番号は、どれも変更のあとのファイルの番号。消した行そのものは変更のあとのファイルに無いので、消した所のすぐ前の行で表す。
- 関数の終わりの文を消したことは、消した行の字下げで見分ける。関数の終わりの行の続きに、関数の外の、関数より深く字下げした行があり(TypeScript の、関数を渡す呼び出しの残りの引数など)、それを消したときは、その関数を変えたとみなす(範囲は広めになる)。
- 関数のすぐ上のデコレータの行だけを消したときは、関数の中の行を消したとはみなさない。
- 同じ所で行を消して別の行を足したときも、消した所を渡す。足した行は `added` に入る。
- TypeScript の、どの関数にも入らない変えた行は、続いた行ごとに 1 つの単位として渡す。関数の外で行を消しただけのときは、試す行が残らないので、単位を作らない。
- 道具が書き換えを作らない関数(デコレータの付いた関数など)は、書き換えが 0 個の単位になる。範囲に入っても、数える物が無い。
- 書き換えの結果の読み方(道具の状態を `caught`・`missed`・`other` に分けること、走らなかった物を `none` にすること)はモデルの外。分け方は quality-gate の決まり(見逃しは生き残ったとどの試験も通らない、時間切れは気づいた)のまま。
- 数えた結果を合否にするのは quality-gate の判定(モデル `QualityGate`)。`unreadable` は「確かめられなかった」、`measured` の見逃しの数は「見逃し」として渡す。
- 範囲が「全体」と「なし」のときは、このモデルを使わない。

<!-- lean-formulas:end -->

<!-- lean-formulas:begin model=BehaviorKeep -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/BehaviorKeep/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Kind`

物の種類。`criterion` は現行仕様の条件、`code` はテスト、ファイル、ソースの行のまとまり。

```lean
inductive Kind where
  | criterion
  | code
  deriving DecidableEq, Repr
```

#### `Item`

比べる物の 1 つ。`key` は物を指す名前(重ならない)、`name` は前と今で同じ物かを見分ける文字列(条件の文、テストの名前、ファイルの場所)。

```lean
structure Item where
  kind : Kind
  key : String
  name : String
  deriving DecidableEq, Repr
```

#### `Fate`

無くなった物の行き先。`moved` は書き換えた先か移した先の物、`internal` は利用者から見える動きではない、`foreign` は別の変更が消した(`true` はそのコミットを確かめられたこと)、`removed` は消すと決めた項目の番号。

```lean
inductive Fate where
  | moved (target : String)
  | internal
  | foreign (confirmed : Bool)
  | removed (id : Nat)
  deriving DecidableEq, Repr
```

#### `Claim`

行き先の記録の 1 行。`key` は無くなった物の名前。

```lean
structure Claim where
  key : String
  fate : Fate
  deriving DecidableEq, Repr
```

#### `Removal`

消すと決めた項目の 1 つ。`sourced` は根拠(利用者の言葉の引用か、確定した質問の回答)があること、`agreed` は承認された要件にあるか、回答を根拠に持つこと。

```lean
structure Removal where
  id : Nat
  sourced : Bool
  agreed : Bool
  deriving DecidableEq, Repr
```

#### `Problem`

不合格の理由。`noFate` は行き先が無い、`badTarget` は移した先が正しくない、`notInternal` は条件を内部の物として扱った、`notForeign` は別の変更が消したと確かめられない、`noRemoval` は消すと決めた項目が無い、`unsourced` は根拠が無い、`notAgreed` は承認も回答も無い。

```lean
inductive Problem where
  | noFate (key : String)
  | badTarget (key : String)
  | notInternal (key : String)
  | notForeign (key : String)
  | noRemoval (key : String)
  | unsourced (id : Nat)
  | notAgreed (id : Nat)
  deriving DecidableEq, Repr
```

#### `Line`

開始時点のソースにあって、今は無い行。`words` は行の中の語、`elsewhere` は同じ行が、まとまって別の場所に移っていること、`others` は、消したのが別のスペックのコミットだけであること。

```lean
structure Line where
  words : List String
  elsewhere : Bool
  others : Bool
  deriving DecidableEq, Repr
```

#### `Piece`

続けて消えた行を、空行で区切ったまとまり。行き先は、このまとまりごとに書く。

```lean
structure Piece where
  key : String
  lines : List Line
  deriving DecidableEq, Repr
```

#### `Hunk`

差分の 1 か所。`pieces` は消えた行のまとまり、`added` は、同じ場所に足された行の 1 つずつの語。

```lean
structure Hunk where
  pieces : List Piece
  added : List (List String)
  deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `dropName` | 並びから、名前が `n` の最初の物を 1 つ取り除く。 |
| `missing` | 前にあって今は無い物。名前が同じ物を 1 つずつ組にして、組にならなかった前の物を、前の順に並べる。 |
| `fresh` | 今あって前には無かった物。名前が同じ物を 1 つずつ組にして、組にならなかった今の物。 |
| `fateOf` | 無くなった物の行き先を探す。同じ物の行き先が 2 つあれば、先に書かれている方を使う。 |
| `targetOk` | 移した先として正しいか。条件の移した先は、このスペックで新しく書いた条件に限る(前からそのままある条件を指すと、無くなったことが隠れる)。ほかの物の移した先は、今ある物ならよい。 |
| `examine` | 無くなった物の 1 つを確かめる。正しい行き先があれば `none`、無ければ不合格の理由。 |
| `examineRemoval` | 消すと決めた項目の 1 つを確かめる。根拠が無ければ `unsourced`、承認も回答も無ければ `notAgreed`。 |
| `covers` | 足された行 `added` に、消えた行の語 `words` が全部残っているか。 |
| `takeCover` | 消えた行の語が全部残っている最初の足された行を、書き換えた先として使う。使った行は取り除く。無ければ `none`。 |
| `matters` | 行き先を調べる行か。語の無い行(記号だけの行)、別の場所に移った行、別のスペックだけが消した行は調べない。 |
| `scanLines` | まとまりの行を順に見て、消えた行(書き換えた先の無い行)があるかと、残った足された行を返す。 |
| `scanPieces` | 差分の 1 か所から、消えた行のあるまとまりを、無くなった物として取り出す。足された行は、1 か所の中で 1 度しか使わない。 |
| `lostPieces` | 差分の全部から、消えた行のあるまとまりを取り出す。 |
| `judge` | 検査。無くなった物、消えた行のあるまとまり、消すと決めた項目の 1 つずつを確かめ、不合格の理由を並べる。空なら合格。 |
| `countName` | 物 `x` の名前が、並びに出る回数。 |
| `countMatters` | まとまりの並びにある、行き先を調べる行の数。 |

### 条件

#### `criterion_never_lost`(証明済み)

**合格したなら、前にあった現行仕様の条件は、今もあるか、新しく書いた条件に移っているか、根拠があり、承認か回答もある削除の対象になっている。**

`judge` が空のとき、前の条件 `x` は、同じ文が今もあるか、行き先が新しい条件を指す `moved` か、根拠があり承認か回答もある項目を指す `removed`。

```lean
theorem criterion_never_lost (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hj : judge before now hunks claims removals = []) (hx : x ∈ before) (hk : x.kind = .criterion) :
    (∃ y ∈ now, y.name = x.name) ∨
      (∃ t, fateOf claims x.key = some (.moved t) ∧ ∃ y ∈ fresh before now, y.key = t) ∨
      (∃ r ∈ removals, fateOf claims x.key = some (.removed r.id) ∧ r.sourced = true ∧ r.agreed = true)
```

#### `no_silent_loss`(証明済み)

**合格したなら、無くなった物には必ず行き先が書かれている(黙って消えた物は無い)。**

`judge` が空のとき、前にあって今は無い物 `x` の行き先は `none` ではない。

```lean
theorem no_silent_loss (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hj : judge before now hunks claims removals = []) (hx : x ∈ missing before now) :
    fateOf claims x.key ≠ none
```

#### `criterion_never_internal`(証明済み)

**現行仕様の条件を、「利用者から見える動きではない」という理由で片付けることはできない。**

無くなった物 `x` が条件で、行き先が `internal` なら、`judge` は空にならない。

```lean
theorem criterion_never_internal (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (x : Item)
    (hx : x ∈ missing before now) (hk : x.kind = .criterion) (hf : fateOf claims x.key = some .internal) :
    judge before now hunks claims removals ≠ []
```

#### `no_silent_line_loss`(証明済み)

**合格したなら、語が消えた行を含むまとまりには、必ず行き先が書かれている(残ったファイルの中から、黙って消えた行は無い)。**

`judge` が空のとき、まとまり `p` に、行き先を調べる行 `l` があり、`l` の語が全部残る行が同じ場所に足されていなければ、`p` の行き先は `none` ではない。

```lean
theorem no_silent_line_loss (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal)
    (h : Hunk) (p : Piece) (l : Line)
    (hj : judge before now hunks claims removals = []) (hh : h ∈ hunks) (hp : p ∈ h.pieces) (hl : l ∈ p.lines)
    (hm : matters l = true) (hn : ∀ a ∈ h.added, covers l.words a = false) :
    fateOf claims p.key ≠ none
```

#### `one_added_line_answers_once`(証明済み)

**1 つの足された行を、いくつもの消えた行の書き換えた先として使うことはできない。**

`judge` が空で、差分の 1 か所で、行き先を調べる行の数が足された行の数より多ければ、行き先の書かれたまとまりが、そこに 1 つはある。

```lean
theorem one_added_line_answers_once (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal)
    (h : Hunk) (hj : judge before now hunks claims removals = []) (hh : h ∈ hunks)
    (hc : h.added.length < countMatters h.pieces) :
    ∃ p ∈ h.pieces, fateOf claims p.key ≠ none
```

#### `refuses_unfounded_removal`(証明済み)

**根拠の無い削除か、承認も回答も無い削除が 1 つでもあれば、合格しない。**

項目 `r` の `sourced` か `agreed` が `false` なら、`judge` は空にならない。

```lean
theorem refuses_unfounded_removal (before now : List Item) (hunks : List Hunk) (claims : List Claim) (removals : List Removal) (r : Removal)
    (hr : r ∈ removals) (hb : r.sourced = false ∨ r.agreed = false) :
    judge before now hunks claims removals ≠ []
```

#### `counts_every_loss`(証明済み)

**同じ名前の物がいくつもあるとき、減った数だけ「無くなった」と数える。**

名前が `n` の、無くなった物の数は、前の数から今の数を引いた値(今の方が多ければ 0)。

```lean
theorem counts_every_loss (before now : List Item) (n : String) :
    countName n (missing before now) = countName n before - countName n now
```

#### `adding_only_passes`(証明済み)

**既存の物を残したまま足すだけの変更は、何も書かなくても合格する。**

今ある物の並びが、前にあった物をすべて並べたあとに、新しく足した物を並べた形で、差分のどこにも消えた行が無ければ、行き先も削除も無しで `judge` は空。

```lean
theorem adding_only_passes (before added : List Item) (hunks : List Hunk) (hp : ∀ h ∈ hunks, h.pieces = []) :
    judge before (before ++ added) hunks [] [] = []
```

### 証明できなかった条件

ありません。

### 仮定

- 前にあった物と今ある物の一覧と、差分の一覧は、モデルの外で作る。書類とテストの名前の読み取り、git の差分の読み取り、行を語に分けること、空行での区切り、コメントだけの行を除くことは、実装のふつうのテストで確かめる。
- `elsewhere`(別の場所に移った行)と `others`(別のスペックだけが消した行)は、モデルの外で決めた結果を受け取る。
- 行を消さずに動きを変える変更(途中で処理を終える行を足す、など)と、語が全部残る書き換えは、無くなった物に数えない。書き換えには、記号や順番だけの変更のほかに、語を足した物(`if a` を `if a and b` にする、など)と、同じ語が 2 つ以上あって、その数が減っただけの物(`f(a, a)` を `f(a, b)` にする、など)も入る。`covers` は、語があるかどうかだけを見て、数を見ない。
- 名前が同じ物は、同じ物として扱う。名前を残したまま中身を書き換えたテストは、前の版が今のソースで通らないときだけ、別の名前を付けた「前にあった物」として渡す。通るかどうかは、モデルの外で確かめた結果を受け取る。
- 移した先として今ある物を書けば、前の物と関係の無い物でも通る(条件だけは、このスペックで新しく書いた条件に限る)。移した先が正しいかは、別の AI が読む。
- 書き換えた先の条件が、前の条件と同じことを求めているかは扱わない(別の AI が読み比べる)。
- `sourced` は、引用した文が利用者の言葉の節にあるか、挙げた質問が確定していて回答があることを、モデルの外で確かめた結果。引用した文が本当に利用者の書いた物か、その文が削除を頼んでいるかは扱わない。
- `agreed` は、承認された時点の要件に同じ項目があるか、項目が回答を根拠に持つことを、モデルの外で確かめた結果。要件を書く段階では、まだ承認の前なので、いつも真として渡す。
- 種類の違う物の名前(`name`)は重ならない。実装は、名前の頭に種類の印を付けて作る。
- 物の名前(`key`)と、消すと決めた項目の番号は、重ならない。重なりがあれば、モデルに渡す前に、書類を読み取る段階で誤りとして扱う。
- `*` でまとめて書いた行は、モデルに渡す前に、当てはまる物 1 つにつき 1 行に展開する。

<!-- lean-formulas:end -->
