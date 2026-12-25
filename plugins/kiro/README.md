# kiro のプラグイン

スペック・ステアリング・QA の画面と API、kiro のスキル・役・決まり・ひな形・検査(フック)、会話への指示の文を、このフォルダにまとめる。Web チャットのプラグインの置き場の決まりは、web(agent-web-developer)の `app/plugins/README.md` にある。

## 置き場

| 場所 | 中身 |
|---|---|
| `plugin.json` | 宣言(足す物) |
| `backend/` | サーバー。`kiro_spec/` は本体を読み込まない純粋なパッケージ |
| `frontend/` | 画面 |
| `bin/` | 検査とその記録と反映と品質の確かめと Lean の道具のコマンド(`qa-check`・`requirements-check`・`kiro-wording`・`kiro-baseline`・`kiro-behavior`・`kiro-check`・`kiro-quality`・`kiro-lean`)と、役ごとの道具の制限(`kiro-guard`)、このフォルダの場所(`kiro-root`)。プラグインをインストールすると、名前で呼べる |
| `lean-tools/` | `kiro-lean init` がプロジェクトの `lean/` に写す Lean の道具。道具の原本で、このリポジトリの `lean/` にも、ここから置く |
| `.claude-plugin/`・`skills/`・`agents/`・`hooks/`・`rules/`・`templates/`・`libexec/` | Claude Code のプラグインとしての中身(下の「Claude Code のプラグイン」) |
| `licenses/` | 元にした cc-sdd(MIT License)の著作権の表示と、元にしたファイルの一覧。写したスキル `grilling` の表示は `skills/grilling/` にある。kiro 全体のライセンスではない |

## Claude Code のプラグイン

このフォルダは、アプリのプラグインと、Claude Code の標準のプラグインを兼ねる。入口は統括のスキル `/kiro:orchestration` で、呼んだ会話が統括者になり、役のエージェント(スペック管理者・設計者・実装者・最終検証者・差分取込み)を呼び出して、要件から現行仕様への取り込みまでを進める。スキルを 1 つずつ使うこともできる(`/kiro:discovery`、`/kiro:spec-requirements` など)。

- **Web チャット**: 設定の画面のプラグインの欄で、リポジトリ `LdKybe/sdd-orchestrator` を指定してインストールし、再起動する。kiro が有効なプロジェクトの、すべての会話に入る。会話を開始する画面で「統括を開始」を選ぶ。
- **Claude Code**: 次の 2 つを、会話の中で 1 行ずつ打つ。

  ```
  /plugin marketplace add LdKybe/sdd-orchestrator
  /plugin install kiro@sdd-orchestrator
  ```

  手元のフォルダを試すだけなら、`claude --plugin-dir <このリポジトリ>/plugins/kiro` で読む。

始めるときは、会話で `/kiro:orchestration <頼みたい仕事>` と打つ。待ち(要件の承認、QA の回答)で止まったら、書類の側で答えてから、同じ会話に `続き: <スペックの名前>` と打つ。Web チャットの画面が無いときは、QA の回答は質問のファイル(`.kiro/specs/<スペック>/qa/Q-<番号>.yaml`)の `answer` に書き、要件の承認は、別の会話で「<スペック> の要件を承認する」と伝えて `spec.json` に記録させる。

### 要る物

- **python**: フックと検査のコマンドが使う。環境変数の指定、Web チャットのイメージの python、`uv`(3.11 以上の python と要る部品を自分で用意する)、`python3`(3.11 以上と、`ruamel.yaml`・`pydantic` が要る)の順に探す。`uv` を入れておくのが簡単。どれも無いと、検査は「検査できませんでした」と伝え、役ごとの道具の制限(`kiro-guard`)は、書き換えとコマンドとエージェントの呼び出しを断る。
- **git** のリポジトリ。

### 前の版が入れた写し

前の版は、スキル(`.claude/skills/kiro-*`)・決まり(`.kiro/settings/rules`)・ひな形(`.kiro/settings/templates`)・検査(`.claude/hooks/` の `qa-check`・`requirements-check`・`wording-check`)をプロジェクトに写していた。今はどれもこのフォルダから直に使い、プロジェクトには何も写さない。kiro のルーターの起動の処理(`backend/retire.py`)が、前の版の写しのうち、写したときから中身の変わっていない物だけを消す。利用者が書き換えた写しは残し、名前をログの警告に出す。

残った検査のフックがプロジェクトにあるときは、プラグインの側の同じ検査は何もしない(二重に伝えないため)。

### デスクトップで確かめること

Web チャットでは、役のエージェントは起動の道具 `mcp__handoff__spawn_agent` で子の会話として起き、その呼び出しは役ごとの制限を受ける(`guard.py` の `SPAWN_TOOLS` と `hooks.json` の `matcher` に入っている)。役の定義の `label` は、Web チャットの一覧に出る役の名前で、デスクトップは読まない。差分取込み(`agents/reflector.md`)は `tools` で道具を絞っているので、Web チャットで結果を返す道具(`mcp__handoff__report`・`mcp__handoff__verdict`・`mcp__handoff__read_work`)を一覧に入れてある。

デスクトップの子のセッション(サブセッション)での動きは、開発の環境では確かめられない。使う人の手元で、次の 3 点を見る。

1. `/kiro:orchestration` で小さな仕事を頼み、役のエージェントが子のセッションとして並ぶか。並ばないときは、サブエージェントとして動く(仕事は同じに進む)。
2. 子のセッションになった実装者(`kiro:implementer`)に、`.kiro/specs/<スペック>/qa/` へ試しのファイルを書かせ、「実装者は QA の記録を書けません」と断られるか。断られなければ、子のセッションでは役を見分けられていない。
3. 子のセッションを起こす道具の名前は何か(会話の道具の呼び出しの行に出る)。

3 で分かった名前は、`backend/kiro_spec/guard.py` の `SPAWN_TOOLS`(道具の名前と、相手の入った入力の欄)と、`hooks/hooks.json` の PreToolUse の `matcher` に足す。足すまで、その道具での呼び出しは、役ごとの制限を受けない。あわせて、差分取込みがデスクトップで結果を返すのに `tools` に無い道具が要るかも見る(要るなら、その名前を `agents/reflector.md` の `tools` に足す)。

## 直し方と版の上げ方

スキル・役・決まり・ひな形・検査は、このフォルダの `skills/`・`agents/`・`rules/`・`templates/`・`hooks/` の物を直す。写しは無い。中身を変えたら、`plugin.json` と `.claude-plugin/plugin.json` の `version` を、同じ値に上げる。

## 正の書類と反映の道具

機能ごとの今の要件と今の設計(正の書類)は、プロジェクトの `.kiro/baseline/<機能>/` に置く(`requirements.md`・`baseline.json`・`design.md`)。最終検証(`/kiro:validate-impl`)が合格したあとに、差分取込みのスキル `/kiro:reflect` が、スペックの差分を反映してアーカイブ済みにする。決まりは `rules/baseline.md`。

```sh
kiro-baseline plan <スペック>      # 反映の見込み(何も書かない)。0 = 通る見込み、1 = 断る理由がある、2 = 読めない
kiro-baseline apply <スペック>     # 正の要件と記録を書く。1 つでも断れば何も書かない
kiro-baseline check [<機能> …]     # 正の書類の検査(式の写しの比べを含む)。0 / 1 / 2
kiro-baseline archive <スペック>   # スペックをアーカイブ済みにする。0 = 済み、1 = 断られた(完了していない、反映していない機能がある)
```

決まり(反映の規則 `reflect`)は `backend/kiro_spec/baseline.py`、文書の切り出しは `backend/kiro_spec/baseline_doc.py` にあり、Lean のモデル `lean/Models/BaselineReflect` と差分テスト(`backend/tests/test_kiro_baseline_lean.py`)で比べる。開発では `KIRO_BASELINE_BACKEND`・`KIRO_BASELINE_PYTHON` でリポジトリのパッケージを指して動かせる。

## 日本語の読み直し

スペックの書類と QA の質問文が利用者に届く前に、日本語が自然かどうかを点検するコマンド。書いたエージェントとは別の AI(読み直し役)の読み直しを記録し、言葉の一覧による機械の検査をする。決まりは `rules/wording-review.md`(書類を書くスキルと `qa-record.md` が指す)。

```sh
kiro-wording lint <ファイル> …                          # 言葉の一覧の言葉を探す。0 = 無い、1 = ある、2 = 読めない
kiro-wording reviewed <ファイル> --findings <数> [--self] # 読み直しの結果を記録する。0 / 2
kiro-wording settle <ファイル>                          # 上限の回数のあとの直しを、読み直し済みにする。0 / 1 = 条件に合わない / 2
kiro-wording status <スペックの名前>                    # 読み直し済みかどうか。0 = すべて済み(対象外を含む)、1 = まだの物がある、2 = 読めない
kiro-wording hook                                       # PostToolUse フックの入口(hooks/wording-check が呼ぶ)
```

- 設定はプロジェクトの `.kiro/settings/wording.yaml`(ひな形は `templates/settings/wording.yaml`)。言葉の一覧(`words`)、読み直しの上限の回数(`review.max_reviews`、既定 2)、読み直す書類(`review.documents`)を持つ。ファイルが無ければ、一覧は空で、ほかは既定の値。
- 記録はスペックのフォルダの `wording-review.json`。ファイルごとに、読み直し済みの中身のハッシュ、最後に読み直した中身のハッシュ、指摘の数、回数、誰が読んだかを持つ。時刻は入れない。
- 対象は、`spec.json` に `"wording_review": true` があるスペック(初期化のひな形が書く)と、`spec.json` がまだ無いフォルダ(聞き取りの段階。`brief.md` がまだ無く、質問だけがあるときも含む)。前からあるスペックは対象にしない。
- フックは、書類や質問のファイルへの書き込みで一覧の言葉を伝え(実装に入る前は終了コード 2)、読み直しを受けていないことを知らせる。読み直しを受けていないファイルが残ったまま `spec.json` を書くと、2 で止める。実装に入ったあと(タスクの承認か `ready_for_implementation` が `true`)は、一覧の言葉を知らせるだけにする。会話の出来事には登録しない。
- 中身は `backend/kiro_spec/wording/`(入口 `cli.py`、設定 `settings.py`、照合 `words.py`、ファイルの読み分け `documents.py`、記録 `record.py`、フックの判定 `hook.py`)。開発では `KIRO_WORDING_BACKEND`・`KIRO_WORDING_PYTHON` で上書きでき、リポジトリの中では `PYTHONPATH=plugins/kiro/backend uv run --project .host/app/backend python -m kiro_spec.wording.cli <呼び方>` でも動く。

## 既存の動きの確かめ

利用者が頼んでいないのに消えた既存の動きを見つけるコマンド。スペックが始まったときのコミットと今を比べ、無くなった物のそれぞれに、行き先(新しい要件・利用者が決めた削除・移した先など)が書かれているかを確かめる。決まりは `rules/behavior.md`(消してよい根拠、書類の形、検査の読み方、別の AI への頼み方)で、書類を書くスキルと実装・検証のスキルがこれを指す。

```sh
# プロジェクトの最上位で走らせる
kiro-behavior requirements <スペック>   # 要件の段階。今の要件のうち消える項目の行き先と、消すと決めた項目の根拠
kiro-behavior tests <スペック>          # 書き換えたテストの前の版を、複製の中で今のソースに対して走らせ、結果を記録する
kiro-behavior final <スペック>          # 最終の段階。開始時点のコミットと今を比べる
kiro-behavior hook                      # PreToolUse フックの入口(hooks/behavior-check が呼ぶ)
# 終了コード: 0 = 合格か対象外、1 = 不合格(無くなった物と、書ける行き先を出す)、2 = 確かめられなかった。0 だけが合格
```

- 対象は、`spec.json` に `"behavior_check": true` があるスペック(初期化のひな形が書く)。前からあるスペックと、現行仕様に取り込み済みのスペックは対象にしない。
- 読む書類は、`brief.md` の `## 利用者の言葉`、`requirements.md` の `## Behavior Removals`(消すと決めた項目と根拠)、スペックのフォルダの `behavior.md`(行き先)。`tests` は、結果を `behavior-tests.json` に書く。手で直さない。
- 前の版のテストの起動の仕方は、プロジェクトの `.kiro/settings/behavior.yaml`(ひな形は `templates/settings/behavior.yaml`)に書く。起動の仕方ごとに、走らせるテスト(`include`)、一緒に前の版に戻す補助のファイル(`helpers`)、準備(`setup`)、コマンド(`command`)を持つ。走らせないテストは `exclude` に理由を付けて書き、テストを走らせられないプロジェクトでは `tests: []` と `reason` を書く。書き換えたテストがあるのに設定が無いか、どれにも合わないときは、2 で終わる。
- フック `hooks/behavior-check` は、対象のスペックの `spec.json` に「要件を書き終えた」「実装が済んだ」と書き込むとき・コミットするときと、`kiro-baseline apply`・`archive` の前に検査を走らせ、終了コードが 0 でなければその操作を止める。対象でないスペックは止めない。関係の無いコミットは、ふつうは止めないが、フォルダの場所が変数で書かれたときと、同じフォルダを 2 つ以上の会話が使っているときは、止めることがある(どちらも、合格しないか、確かめられない記録があるとき)。
- 終了コード 0 は、数えられる物が行き先の無いまま消えていないことだけを示す。テストの無い動きが足した行で止まった場合や、行き先の説明が事実と違う場合は見つけられない(一覧は決まりの「What the check cannot see」)。そのために、別の AI が要件のときと最終の検証のときに読む。
- 中身は `backend/kiro_spec/` の `behavior.py`(判定の規則だけ。Lean のモデル `lean/Models/BehaviorKeep` と差分テスト `backend/tests/test_kiro_behavior_lean.py` で確かめる)、`behavior_doc.py`(書類の読み取り)、`behavior_diff.py`(git の差分の読み取り)、`behavior_tests.py`(前の版のテスト)、`behavior_check.py`(入口)。開発では `KIRO_BEHAVIOR_BACKEND`・`KIRO_BEHAVIOR_PYTHON` で上書きできる(使い方は下の `kiro-quality` と同じ)。

## 品質の確かめ

カバレッジ・ミューテーションテスト・関数の大きさを、プロジェクトの道具ではかり、設定の基準と比べて合否を返すコマンド。タスクのレビュー(`/kiro:review`)と最終の検証(`/kiro:validate-impl`)が走らせ、終了コードを合否に写す。合否はコマンドが出し、エージェントは言い換えない。

```sh
kiro-quality check --phase task|final --base <コミット> [--head <コミット>]
# プロジェクトの最上位で走らせる。標準出力に結果の JSON、標準エラーに要約。
# 終了コード: 0 = 合格、1 = 不合格(結果の reasons に理由)、2 = 走らせられなかった。0 だけが合格
```

設定のファイルは、プロジェクトの `.kiro/settings/quality.yaml`(ひな形は `templates/settings/quality.yaml`)。上の 4 つの塊(`coverage`・`mutation`・`function_size`・`rules`)が範囲・基準・上限・決まりで、書かれていないキーは既定の値で動く(既定では、カバレッジとミューテーションテストは最終の検証でだけはかる。カバレッジは全体、ミューテーションテストは変えた関数だけ)。`targets` は、コードのまとまりごとの道具の起動の仕方で、既定は空(対象の無いプロジェクトは、道具が無い理由で不合格になる。はからない設定にする書き方は、決まりの文書にある)。キーと既定、基準のコミットの決め方、結果の読み方、除外コメントの理由の書き方、不合格のときの直し方は、決まりの文書 `rules/quality-gate.md` に書いてある。

中身は `backend/kiro_spec/quality/`(入口 `cli.py`、進行 `runner.py`、判定 `gate.py`、設定 `settings.py`、道具とのつなぎ `adapters/`)。判定は Lean のモデル `lean/Models/QualityGate` と差分テスト(`backend/tests/test_kiro_quality_lean.py`)で確かめている。リポジトリの中で試すときは、`plugins/kiro/bin` を `PATH` に置き、`KIRO_QUALITY_BACKEND`(`plugins/kiro/backend` の絶対パス)と `KIRO_QUALITY_PYTHON`(`.host/app/backend/.venv/bin/python` の絶対パス)を付ける。

## 検査の記録

テスト、lint、品質の確かめなどの検査を走らせて、結果の記録を残すコマンド。同じ入力の検査がもう一度起動されたら、走らせずに、記録の出力と終了コードを返す。実装・レビュー・最終の検証のスキルは、検査をこのコマンドから走らせる。走らせ方と、証拠として認める物の決まりは `rules/check-records.md`。

```sh
kiro-check run --role <役> [--spec <スペック>] [--fresh] <検査の名前> [-- <足す引数> …]
kiro-check run --role <役> [--spec <スペック>] [--fresh] -- <コマンド> …
#   検査の出力と終了コードをそのまま返す。標準エラーの最後の行に、走らせたか、記録の結果かを出す。
#   --fresh は、記録があっても走らせる。引数か設定の誤りなどで走らせられなければ、終了コード 2
kiro-check list --spec <スペック>       # 検査ごとの、走らせた回数と時間、記録で省いた回数と時間
kiro-check narrowed --base <コミット>   # そのコミットのあとに、入力の範囲を狭めるなど、記録を使う条件を緩めた設定の変更
kiro-check prune [--days <日数>]        # 古い記録を消す(既定は 30 日より前)
```

- 入力に数えるのは、範囲の中のファイルの中身(コミットしていない変更も)、検査が読むコミットの中身、コマンドとフォルダと環境変数の指定、道具と環境の版。どれかが違えば走らせる。何が入力か分からないときも走らせ、理由を知らせの行に出す。
- 検査の名前と入力の範囲は、プロジェクトの `.kiro/settings/checks.yaml` に書く(ひな形は `templates/settings/checks.yaml`)。ファイルが無くても使えるが、git が無視しない全部のファイルを入力に数えるので、書類を変えただけでも検査が走る。
- 記録の置き場は、git の共有のフォルダの中の `kiro/records/`(ふつうは `.git/kiro/records/`)。どの作業フォルダ(worktree)からも同じ記録が見え、コミットには入らない。検査の出力をそのまま控えるので、持ち主だけが読める権限で置く。
- 検査は、`kiro-check` とは別のプロセスグループで走る。端末から起動したときに標準入力を読む検査は、止まったままになる。`< /dev/null` を付けるか、入力をパイプで渡す。
- 片付けは `kiro-check prune` で行う。ほかのコマンドは記録を消さない。消しても、次の起動で検査が走るだけである。
- 中身は `backend/kiro_spec/checks/`(入口 `cli.py`、1 回の起動の流れ `runner.py`、記録を使う決まり `rules.py`、設定 `settings.py`、入力の中身 `inputs.py`、置き場 `store.py`、順番待ち `turns.py`、検査の起動 `process.py`、ほかのコマンドと共有する部品 `parts.py`)。決まりは Lean のモデル `lean/Models/VerificationRecord` と差分テスト(`backend/tests/test_kiro_checks_lean.py`)で比べる。開発では `KIRO_CHECK_BACKEND`・`KIRO_CHECK_PYTHON` で上書きできる(使い方は上の `kiro-quality` と同じ)。

## Lean の道具

Lean を使う設定(`.kiro/settings/lean.yaml`、決まりは `rules/lean-model.md`)のプロジェクトで、Lean の対象になったスペックが、道具の無いプロジェクトに道具を入れる。

```sh
kiro-lean init     # カレントディレクトリのプロジェクトの lean/ に、無い道具だけを写す。0 = 写せた・全部あった、1 = 書けない
kiro-lean install  # Lean と bubblewrap がそろっているかを確かめ、無ければインストールする(初めは約 3.1 GB、数分かかる)
kiro-lean run <コマンド> …   # 上と同じことをしてから、Lean と bubblewrap を使えるようにしてコマンドを走らせ、その終了コードを返す
```

写す元は、このフォルダの `lean-tools/`。道具の原本はここだけにある。直したら、`scripts/host test lean` が、このリポジトリの `lean/` に置き直してから検査する。開発では `KIRO_LEAN_TOOLS`(写す元)、`KIRO_LEAN_BACKEND`・`KIRO_LEAN_PYTHON`(パッケージと Python)で上書きできる。

## 画面と API

API はどれも `/api/plugins/kiro` の下にある。パスはこのフォルダ(`plugins/kiro/`)からの相対。

- **QA の記録の経路**: `/kiro:discovery` の面談で、エージェントが書く QA の記録のフォルダ
  `.kiro/specs/<name>/qa/`(面談のファイル `interview.yaml`、1 問ごとの質問のファイル `Q-<番号>.yaml`、
  機械が作る一覧のファイル `index.yaml`。ファイルの説明はリポジトリ直下の `README.md`)を、画面が読み書きする口。
  経路は `backend/routes.py`、API の形と回答の保存の決まりは `backend/kiro_spec/qa.py`、ファイルの読み書きは
  保存の窓口 `backend/kiro_spec/qa_store.py`(`FileQaStore`)。口には会話単位の物とプロジェクト単位の物があり、
  どちらも同じ形を返し、同じ規則で書く。画面が使うのはプロジェクト単位の口だけ。
  - **保存の窓口**: `qa_store` の操作は 3 つだけ。`get`(1 問を読む。読めない・検査に通らない質問は誤り)、
    `list`(面談のファイルとすべての質問を番号の順に読む。読めない質問はその場所に壊れた質問として入る)、
    `put`(1 問を、読んだときの版の番号と比べてから一時ファイルからの置き換えで書き、一覧のファイルを作り直す)。
    保存先をデータベースに変えるときは、この窓口だけを差し替える。
  - **返す形**(画面の型は `frontend/api.ts`):
    - `QaRecord`: `path`(`.kiro/specs/<name>/qa`)、`interview`(`QaInterview`。面談のファイルが読めなければ `null`)、
      `interview_problems`(面談のファイルの誤りと知らせ)、`questions`(番号の順の `QaQuestion` か `QaBroken`)。
    - `QaInterview`: `purpose`、`how_to_answer`、`findings`(文字列の並び)、`assumptions`(文字列の並び)。
    - `QaQuestion`: `kind: "question"`、`id`(`Q-01` など)、`title`、`status`(未回答・回答済・回答済(変更)・確定・取り下げ)、
      `select`(`"single"` か `"multi"`。選択肢の無い質問は `null`)、`background`、`question`、`why`、
      `choices`(`{id, text, recommended, selected}` の並び。`推奨どおり` は常に推奨)、`recommendation`、
      `answer`(自由入力)、`conclusion`、`history`(`{date, note}` の並び)、`rev`。
      `rev` は質問のファイルの版の番号(`version`)を文字列にしたもの。画面は中身を解釈せず、保存の `base_rev` に返す。
    - `QaBroken`: `kind: "broken"`、`id`、`file`、`problems`(`{file, field, message, severity}` の並び。
      `severity` は `error` か `notice`)、`text`(ファイルの中身)。読めない・検査に通らない質問で、回答は受け付けない。
  - **保存の決まり**: 保存で変えるのは、その 1 問の回答(自由入力と選択)、状況、版の番号(1 増やす)、前の状況が
    「確定」のときの経緯への 1 行(`変更前の回答: …`)の追記だけ。自由入力が空でないか選択が 1 つ以上あれば「回答済」
    (「確定」「回答済(変更)」からなら「回答済(変更)」)、どちらも無ければ「未回答」。中身が変わらない保存では書かない。
    保存したあとに一覧のファイルを作り直す。質問・選択肢・本文などほかの項目と、ほかのファイルは書き換えない。
  - `GET /api/plugins/kiro/sessions/{session_id}/qa?path=<path>`: その会話の作業ディレクトリにある QA の記録を `QaRecord` で返す。
    `path` は面談のフォルダ。ツールが書いたパスから求めた絶対パスのままでもよく、作業ディレクトリからの相対にした形が
    ちょうど `.kiro/specs/<name>/qa` でなければならない(作業用の写し(worktree)の中に書かれた記録は 404 になり、
    本体の同じ名前の記録と取り違えない)。会話の ID が不正、パスが不正、記録が無い・読めないときは、どれも同じ 404。
  - `PUT /api/plugins/kiro/sessions/{session_id}/qa/answers/{question_id}`(本文 `{path, answer, selected?, base_rev}`):
    1 問の回答を保存し、保存した後の `QaQuestion` を返す。`selected` は選んだ記号の並び(`["A", "C"]`)で、
    省くと(`null` も)今の選択を保つ。エージェントの作業中でも受ける。
    `base_rev` が今の版と違えば 409 `{"detail": "conflict", "current": 今の QaQuestion}`。
    取り下げた質問・検査に通らない質問への回答、無い記号を選んだ・同じ記号が 2 回ある・1 つだけの質問で 2 つ以上選んだ、
    書けない文字を含む、回答が 20,000 文字を超えるときは 422。パスの誤り、記録や質問が無いときは 404。
  - `GET /api/plugins/kiro/projects/{project}/specs/{spec}/qa`: そのプロジェクトの `.kiro/specs/<spec>/qa/` を、会話単位の口と同じ形で返す。
    パスは受け取らず、スペックの名前から組み立てる。プロジェクトが無い、名前の形が違う、記録が無い・読めないときは
    どれも同じ 404。応答は `Cache-Control: no-store`。
  - `PUT /api/plugins/kiro/projects/{project}/specs/{spec}/qa/answers/{question_id}`(本文 `{answer, selected?, base_rev}`):
    会話単位の保存と同じ規則で書く(409 conflict・422・404 も同じ。作業中でも受ける)。
  - スペックの画面は、本体の `GET /api/projects/{project}/running`(会話が返事を書いているか)を、作業の終わりに QA の記録を読み直す合図に使う。
  - サーバーの読み書きでは、エージェントの書き込みの後の自動の検査(フック)は走らない。サーバーは読むときに検査し
    (通らない質問は `QaBroken`)、保存では検査に通る内容だけを書く。
- **会話の QA のボタン**(会話の画面の口 `chat.panel` のうち、ボタンとまとめの文だけを使う。横のパネルは無い。`frontend/slots/qa-button.tsx`):
  `/kiro:discovery` の面談でエージェントが QA の記録を書くと、入力欄の上の行に「QA」のボタンが出る。未回答の質問があれば、その数も出る。サーバー
  (`backend/conversation.py`)が、進めている会話の記録(下の「スペックを進めている会話」)から、その会話が進めている
  スペックを決め、その中で会話の作業フォルダに QA の記録があり、記録したのが最も新しいスペックの
  QA の記録と、スペックと、未回答の数を返す。会話の記録は読まない。画面は会話に出来事が届くたびに 400 ms 待って読み直す
  (`frontend/slots/conversation.ts`)。ボタンを押すと、画面の幅によらず、下の「QA に答える画面」へ移る。スペックの担当の会話が
  作業用フォルダで動いていれば、そのフォルダを開く会話の指定(`?agent=<id>`)がリンクに付く。QA の記録の無い会話では、ボタンは出ない。
- **QA に答える画面**(`/projects/<project>/qa/<spec>`、`frontend/pages/qa.tsx`): 会話の「QA」のボタンか、サイドメニューの「QA」の
  一覧(`/projects/<project>/qa`)から開く。スペックの画面の「QA」と同じ部品(`frontend/components/spec-qa.tsx`)を使い、見せ方も動きも同じ。
  - **読み直し**(`frontend/lib/qa-answers.ts`): 開いている間、QA の記録を 2 秒ごとに読み直す(前の読み直しが終わってから数える。
    ブラウザのタブが隠れている間は休む)。エージェントが作業の途中で足した質問も、操作なしで出る。書きかけの回答は残る。
  - **表示**: 上から、一覧、面談のファイルの誤りや知らせ(あれば常に見える)、「インタビューについて」、質問の順
    (`frontend/components/qa-answers.tsx`)。読み込み中と読み込めなかったときは、一覧を出さずにその知らせだけを出す。
  - **一覧**(`frontend/components/qa-list.tsx`): 上に未回答・回答済・確定・取り下げの数(送信の帯と同じ数え方)、
    下にすべての質問を番号の順に 1 問 1 行で並べる。行には番号・状況(質問の見出しと同じ言葉と印)・保存できていない入力の印・件名、
    確定・取り下げの質問だけは 2 段目に結論の一文を省かずに出す(書かれていなければ「結論の一文がありません」)。
    読めない質問の行は番号と「読み込めません」。行を押すと、閉じた質問なら開いてから、その質問の見出しへ表示を移し、
    キーボードの操作位置も見出しに移す(ほかの質問の開閉と入力は変えない)。質問が 1 つも無ければ一覧は出さない。
  - **質問の開閉**(`frontend/lib/qa-open.ts`): 質問は番号の順に並び、見出し(番号と件名のボタン。開閉の向きの印付き)を
    押すと開け閉めできる(作業中でもできる)。最初は、確定・取り下げの質問を閉じ、ほかは開いて出す。閉じた質問は見出しと状況、
    確定・取り下げなら結論の一文、保存できていない入力があればその印だけを出す。開くと、背景 → 質問 → 影響 →
    選択肢と「その他」の行 → 推奨 → 結論 → 経緯の順で描く(空の項目は見出しごと出さない。
    `frontend/components/qa-question.tsx`)。閉じている間も入力は保ち、自動の保存も続く。
    QA の記録を読み直しても手で開け閉めした状態は保つが、確定・取り下げに変わった質問は閉じ(保存できていない入力が
    あれば閉じず、その後も手で閉じるまで開いたまま)、確定・取り下げから戻った質問は開く。新しく加わった質問は最初と同じ決まりで出す。
    開閉はメモリだけに置き、ページを読み込み直すと最初の状態に戻る。読めない質問(`QaBroken`)は常に開いた状態で、
    その番号の場所に「読み込めません」と誤りの一覧とファイルの中身を出し、開閉のボタンと回答欄は出さない。
  - **保存できていない入力の印**(`frontend/components/qa-marks.tsx`): 保存を待っている入力は「保存待ち」、保存に失敗したものは
    「保存できませんでした」、ファイルの内容と食い違って選ぶのを待っているものは「競合」。一覧の行と、閉じた質問の見出しに出し、
    保存されるか食い違いの選択を終えると消える。
  - **面談について**: 面談のファイルの目的・答え方・調べて分かったこと・前提を、一覧の下・質問の前に「インタビューについて」の見出しで
    閉じて置き、押すと開け閉めできる(読み直しても開閉を保つ)。4 つとも空のときと、面談のファイルを読めないときは出さない。
  - **回答**: 選択肢が 1 つも無い質問では、本文の下に、いつでも書ける回答欄(自由入力)だけを出し、保存では選択を送らずに(`selected: null`)自由入力だけを書き換える。
    選択肢のある質問(`推奨どおり` だけの質問を含む)では、自由入力は選択肢の並びの最後の「その他」の行の中にあり、下に別の回答欄は出さない。
    自由入力は、入力が止まったとき(約 0.8 秒)と欄を離れたときに自動で保存し、
    その質問のファイルの回答だけを、上の「保存の決まり」で書き換える。画面を離れるときも保存する。保存したあとに
    ファイルのほうが変わっていたら(版の番号が違えば)、上書きせずに知らせ、どちらを残すかを選べる(ファイルの側の選択と回答を並べて出し、
    「ファイルの内容にする」では選択も取り込む)。取り下げた質問には回答欄も選択肢も無い。
  - **選択肢**: 選択肢は、影響と推奨の間に、1 つの枠にまとめた行で並ぶ(行の間は細い線。`frontend/components/qa-question.tsx`)。
    見出しに選び方(1 つだけ選べます / 複数選べます。選択肢が 1 つなら出さない)、推奨の選択肢に「推奨」の印が出る。
    印は「1 つだけ」と「推奨どおり」だけの質問では丸、「複数可」では四角(どちらも、もう一度押すと外れる。
    行と印の見た目は `frontend/lib/qa.ts`)。文字の部分を押しても、キーボードでも切り替わる。1 つだけの質問では
    選び直すと置き換わる。選択を変えるとすぐ保存する。
  - **「その他」の行**(`frontend/components/qa-other-row.tsx`): 選択肢の並びの最後に置く、自由入力の行。
    自由入力に空白以外の文字があれば選んだ状態で出る。保存の形は変わらない(自由入力は `answer`、選択は `selected`)。
    - 幅の広い画面(768px 以上。web の `app/frontend/src/lib/use-wide.ts`): 選ぶまでは印と「その他」の文字だけ。行を押すと入力欄が出て
      フォーカスが入り、もう一度押すと外れる。選んだだけで何も書いていない間は何も保存せず、そのまま外すと選ぶ前の表示に戻る。
    - スマホ相当の幅: 初めから書ける入力欄を出す(「複数可」は四角の印、「1 つだけ」は鉛筆の印。印を押すと入力欄に
      フォーカスが入るだけ)。書くと選んだ状態になり、すべて消すと外れる。
    - 外すと、保存する自由入力を空にする。幅の広い画面では、画面を開いたまま選び直すと、外す前の文章が戻る。
    - 「1 つだけ」と「推奨どおり」だけの質問では、「その他」とほかの選択肢のどちらか一方になる。「その他」に書き始めると
      選択を空にし(文章と一緒に 1 回で保存)、ほかの選択肢を選ぶと「その他」を外す。幅の広い画面で「その他」を
      選んだだけの間は、選択肢の行を選んでいない表示にする。「複数可」では互いに外さず、両方を使える。
    - 選択と自由入力の両方がある回答は、「1 つだけ」の質問でも、読み込んだだけでは変えず、両方を選んだ状態で出す。
  - **回答を送信**: 画面の下の「回答を送信」を押すと、書きかけの回答を保存してから、回答した質問の番号を
    並べた文面(`QA ファイルに回答しました: <面談のフォルダ>` で始まる。面談の規則がこの 1 行目を合図にしている)を、会話欄から送ったのと同じ発言として送る。
    「回答済」の質問も、まだ保存していない書きかけの回答(入力か選択)も無い間は押せない(書きかけは送る前に保存する)。ボタンの横に、未回答・回答済・確定・取り下げの数が出る。
  - **エージェントの作業中**: 回答欄と「回答を送信」はいつもどおり使える。送信は会話欄から送ったのと同じで、
    表で動いている作業を止めずに裏に回してすぐ読ませる。作業が終わると QA の記録を読み直す。
- **スペックと steering の画面**: プロジェクトの `.kiro/specs/` と `.kiro/steering/` を読む画面。
  書き換えられるのは、スペックの QA の記録の回答だけ(下の「QA への回答」)。開いた時点のファイル(コミットしていない書きかけを含む)を出し、
  開いている間は取り直さない(QA の記録だけは、2 秒ごとと、エージェントの作業が終わったとき、送信の前に読み直す)。読み込み直すと、その時点の内容になる。
  - **スペック一覧**(`/projects/<project>/specs`、`frontend/pages/specs.tsx`): 最後に更新された順に、
    名前と進み具合(段階、要件・設計・タスクの承認、タスクの完了数/総数、更新日時)を並べる。進み具合は `spec.json` と
    `tasks.md` のチェックボックス(コードフェンスの中は数えない)から求め、読めないときは「不明」と出す。
    `tasks.md` が無ければ「タスクなし」。
    - **作業中の行**: 進めている会話(下の「スペックを進めている会話」)が終了していないスペックは、その会話の作業用フォルダから読んだ行にし、
      名前の下に「作業中 · <会話の題>」の印を出す。本体と中身が同じでも作業中の行になり、本体の行は出さない。
      行のリンクには、作業用フォルダから読んだときだけ、そのフォルダを開く会話の指定(`?agent=<id>`)を付け、
      書類の画面と QA の記録は、そのフォルダの中を読み書きする。作業用フォルダの無い・片づいた会話の行は本体から読み、本体を開く。
      ダッシュボードの「スペック N 件」も、作業中の行を数に入れる。
    - **分割したスペック**: 分割の印(`.kiro/specs/<名前>/split.json`)のあるフォルダは、一覧に出さない(印があるかだけを見る)。
  - **スペックの書類**(`/projects/<project>/specs/<spec>`、`/projects/<project>/specs/<spec>/<doc>`、`frontend/pages/spec.tsx`):
    進み具合、書類の切り替え、本文。見出しの行に「会話に戻る」(そのスペックを進めている会話へ。ボタンに会話の題を出す。会話が終了していても移れる。進めている会話が無ければ押せない)。書類は `brief.md`、`requirements.md`、`design.md`、`tasks.md`、
    `research.md`、`qa`(「QA」と表示する。QA の記録があるとき)、`qa/index.yaml`(一覧のファイルが読めるとき)の順で、
    ほかの `.md` はそのあとに名前の順。ほかのプロジェクトに残る旧い形式の Markdown の `qa.md` は、この「ほかの `.md`」として
    読むだけの書類になる(回答欄は出ない)。`<doc>` を省くと先頭の書類を出す。`qa/index.yaml` は URL では `qa%2Findex.yaml`。
    本文は Markdown(表、チェックボックス、` ```mermaid ` の図)で描き、`.yaml` の書類はコードの枠で出す。
  - **QA への回答**(`frontend/components/spec-qa.tsx`): 書類が `qa` のときだけ、本文の代わりに、上の「QA に答える画面」と同じ
    一覧・「インタビューについて」・質問の開閉・保存できていない入力の印・選択肢・「その他」の行・回答欄を出し(幅による違いも同じ。保存の仕方と食い違いの扱いも同じ)、画面の下に送信の帯を留める。ほかの書類と steering は読むだけ。
    - **作業中**: 回答欄と送信は止めない。そのプロジェクトのどれかの会話が返事を書いているかを 5 秒ごとに取り、
      書き終わったら QA の記録を読み直す。取得に失敗したときは直前の値を保つ。
    - **送り先**: そのスペックを進めている会話(下の「スペックを進めている会話」)。帯に、送る前から「送り先: <会話の名前>」と出す。
    - **送信**: 書きかけを保存して読み直したあと、上の「回答を送信」の文面を、送り先の会話に送る(作業中なら、表で動いている作業を裏に回してすぐ読ませる)。
      モデル・effort・権限は会話の画面と同じ保存済みの値を使い、尋ねない。送れても画面は移らず、「送信しました」と
      送り先の名前を帯に出す。送れなかったら(送り先の会話が無い、通信が切れたなど)、送れなかったことを出し、もう一度押せる。
    - **送れないとき**: 送り先を調べている間、進めている会話が無いとき、その会話が終了しているとき、送り先を取得できなかったときは、
      送信を押せず、帯に理由を出す(回答の保存はできる)。
  - **steering**(`/projects/<project>/steering/<name>`、`frontend/pages/steering.tsx`): ほかの steering のファイルへの
    切り替えと本文。steering の一覧だけの画面は無い。
  - **入口**: ダッシュボードの「スペック」(一覧への「スペック N 件」)と「steering」(ファイルごとのリンク)、
    サイドバーのプロジェクト名の下の「スペック」(プラグインの項目。プラグインの名前の順に並ぶ)、会話の画面のタスクパネルの並びの右端の「スペック: <名前>」
    (`frontend/components/spec-links.tsx`)。パンくずは プロジェクト / スペック(/ スペックの名前)と
    プロジェクト / steering / ファイルの名前。
  - 無いプロジェクト・スペック・書類・steering のファイルを開くと、画面の中に「見つかりません」と「スペック一覧に戻る」を出す(`frontend/components/not-found.tsx`)。
- **スペックと steering の経路**: 読み出しだけの GET が 6 本(`backend/routes.py`、検証は `backend/kiro_spec/specs.py`)。
  - `GET /api/plugins/kiro/projects/{project}/specs`: スペックの一覧と進み具合。新しい順(同じ日時は名前の順)。
    本体のスペックと、進めている会話が終了していないスペックをその会話の作業用フォルダから読んだ物を、進めている会話の
    記録で合わせる(`backend/spec_holders.py`、規則は `kiro_spec/holders.py` の `list_rows`、Lean のモデル
    `lean/Models/SpecHolders`)。git も会話の記録も読まない。分割の印のあるスペックは出さない。
    - **行の欄 `work`**: 作業中の行は `{session, title, worktree}`(進めている会話の id、会話の題、作業用フォルダから
      読んだか)。本体の行は `null`。スペック 1 つの詳細の返事も `null`。
    - **読めない作業用フォルダ**: 作業用フォルダが無い・読めないときは、本体から読む(`worktree` は偽)。本体にも無ければ
      その行を出さない。読めないフォルダは警告をログに残す(一覧は 404 にしない)。
    - `?agent=<id>` を付けると、その会話の作業用フォルダのスペックだけを返す(`work` は `null`)。
      分割の印のあるスペックは、こちらでも出さない。
  - `GET /api/plugins/kiro/projects/{project}/specs/{spec}`: スペック 1 つの進み具合と、実在する書類の名前(表示の順)。
  - `GET /api/plugins/kiro/projects/{project}/specs/{spec}/documents/{name}`: 書類 1 つの本文。`spec.json` はここでは読めない。
    `qa/index.yaml` は読める。`qa`(QA の記録を表す名前)は本文を持たないので 404(回答欄は上の QA の口で読む)。
  - `GET /api/plugins/kiro/projects/{project}/specs/{spec}/owner`: スペックを進めている会話
    `{"owner": {agent, name, ended, orchestrating} | null}`(`agent` は会話の id、`name` は会話の題、`ended` は終了したか、
    `orchestrating` は統括の印があるか)。進めている会話が無い、またはその会話が消えていれば `null`。会話の記録は読まない。
    `?agent=<id>` を付けると、スペックがあるかをその会話の作業用フォルダで確かめる。
  - `GET /api/plugins/kiro/projects/{project}/steering`: steering のファイルの名前と更新日時。名前の順。
  - `GET /api/plugins/kiro/projects/{project}/steering/{name}`: steering のファイル 1 つの本文。
  - **読める範囲**: プロジェクトの作業ディレクトリの中の、次の 4 つの形の通常のファイルだけ。
    `.kiro/specs/<spec>/<file>.md`、`.kiro/specs/<spec>/spec.json`、`.kiro/specs/<spec>/qa/index.yaml`、`.kiro/steering/<file>.md`。
    `<spec>` は `[a-z0-9][a-z0-9-]*`、`<file>` は `[A-Za-z0-9][A-Za-z0-9._-]*`。形はファイルに触れる前に確かめるので、
    `..`、絶対パス、作業ディレクトリ直下の `README.md` や `.env`、スペックの下のさらに深いファイルは読めない。シンボリックリンクは、辿った先も
    作業ディレクトリの中で同じ種類の形のときだけ読む。UTF-8 で読めないファイルは無いものとする。
  - プロジェクトが無い、スペックや書類が無い、形が違う、外を指す、読めない、はどれも同じ 404(`{"detail": "Not found"}`)。
    プロジェクトやスペックの名前の位置に `%2F` を含む URL は、経路に当たらず FastAPI 既定の 404(`{"detail": "Not Found"}`)になる。
    書類と steering の名前の位置の `%2F`(`..%2F` など)は経路に当たり、検証で同じ 404(`Not found`)になる。
    応答はすべて `Cache-Control: no-store`。ターンが動いていても同じように読む。
- **スペックを進めている会話**(`backend/spec_holders.py`、規則は `kiro_spec/holders.py`、Lean のモデル `lean/Models/SpecHolders`):
  スペックごとに 1 つの会話を、本体の保存データの `spec-holders/<プロジェクト>.json` に記録する。一覧の作業中の行、
  「会話に戻る」の移り先、QA の「回答を送信」の送り先、会話の画面のスペックは、どれもこの記録から決め、会話の記録を読まない。
  - **付く場面**: 会話がスペックの下に書いたとき(本体の `write_watch` の知らせを受ける)。進めている会話が無いか終了していれば、
    書いた会話を記録する。終了していない別の会話が進めているときは、統括の印のある会話だけが引き継ぐ。
  - **前の版の担当**: 前の版が仕事の記録(`work/`)に書いた担当は、起動の処理(`backend/owner_migration.py`)が
    この記録に移し、移し終えたプロジェクトの仕事の記録を消す。
