# 統括とエージェントのプラグイン(kiro)

> `plugins/kiro/`・`.claude-plugin/`・`lean/` はこのリポジトリの場所である。`app/backend/…`・`app/frontend/…` と、本体のファイル(`chats.py`・`agent.py` など)、Lean の `ChatLifecycle`・`PluginHost` は、web(agent-web-developer)のリポジトリにある。

## 概要

スペック駆動の進め方(統括、設計、実装、最終の検証、現行仕様への取り込み)を、Claude Code の標準のプラグイン 1 つで動かす。プラグインの根は `plugins/kiro/` で、スキル・エージェントの定義・フックを持つ。入口は統括のスキル `kiro:orchestration` で、それを呼んだ会話が統括者になり、役のエージェント(スペック管理者・設計者・実装者・最終検証者・差分取込み)を呼び出す。

役ごとの道具の制限は、1 つの判定(呼んだ側・道具の種類・書き換える場所 → 通す/断る)にまとめ、プラグインのフックと統括のスキルのフックの両方から呼ぶ。

kiro はリポジトリ sdd-orchestrator にあり、Web チャットと Claude Code には、そこからインストールして使う。Web チャットは、インストールしたプラグインを、有効にしてあるプロジェクトの会話に渡す。会話を始める画面では、統括を始めることと、作業用フォルダ(ワークツリー)で始めることを選べる。前の版がプロジェクトに写したスキルなどは、利用者が変えていなければ、起動のときに消す。

## 境界

### 受け持つ物
- Claude Code のプラグインとしての `plugins/kiro/`: `.claude-plugin/plugin.json`、`skills/`、`agents/`、`hooks/`、`rules/`、`templates/` と、最上位の `.claude-plugin/marketplace.json`
- 統括のスキル `kiro:orchestration`、取り込みのスキル `kiro:reflect`、役のエージェントの定義 5 つ
- 道具の制限の判定(`kiro_spec/guard.py`、コマンド `kiro-guard`、Lean のモデル `OrchestrationGuard`)と、統括の印
- スペックのアーカイブの記録(`spec.json` の `archived_at`)と、それを書くコマンド `kiro-baseline archive`
- 続きの合図の形(統括者の会話に届く 1 行 `続き: <スペックの名前>`)
- 修正の依頼を読む口(`rules/revision-requests.md` の置き場)。記録の形そのものは持たない
- Web チャットの、会話を始める画面、会話の始め方の差し込みの口(`chat.start`)、プラグインを会話に渡すこと
- 前の版がプロジェクトに写した、kiro のスキル・決まり・ひな形・フックの片づけ(`retire.py`)

### 受け持たない物
- git リポジトリからのインストール、版の固定と更新、インストールしたプラグインを読み込む仕組み(web の今の仕様の `plugins`)
- エージェント同士の道具、仕事の記録
- 会話の記録と、エージェントのワークツリーの割り当てと片づけの規則(`chats.py`、Lean の `ChatLifecycle`)
- 要件の承認・QA の回答・要件の修正の依頼を画面で受けることと、続きの合図を送ること
- デスクトップのサブセッションを起こす道具そのもの(Claude Code の持ち物)

## 構成

| 置き場 | 役目 |
|---|---|
| `.claude-plugin/marketplace.json` | このリポジトリを入れ先にし、kiro のプラグインを指す |
| `plugins/kiro/.claude-plugin/plugin.json` | Claude Code のプラグインの宣言。版はアプリのプラグインの版と同じ |
| `plugins/kiro/skills/` | 統括(`orchestration`)、取り込み(`reflect`)と、スペックの各段のスキル |
| `plugins/kiro/agents/` | 役の定義 `spec-manager`・`designer`・`implementer`・`validator`・`reflector`。頭の `label` は、Web チャットの一覧に出す役の名前 |
| `plugins/kiro/hooks/` | `hooks.json` と、QA・要件・日本語の点検の絞り込み。前の版が写したフックが残っているプロジェクトでは抜ける |
| `plugins/kiro/rules/`・`templates/` | スキルが読む決まりとひな形 |
| `plugins/kiro/bin/kiro-guard`、`backend/kiro_spec/guard.py` | 判定のコマンドと、判定(`actor`・`area`・`judge`)・フックの入口・統括の印。標準ライブラリだけで動く |
| `plugins/kiro/libexec/run-python` | `kiro-guard` と `kiro-root` のほかのコマンドの共通の頭。backend の場所と python を決める |
| `plugins/kiro/frontend/index.tsx` の `starts` | 始め方「統括を開始」 |
| `plugins/kiro/backend/retire.py` | 前の版がプロジェクトに写した物の片づけ(起動のとき) |
| `app/backend/app/chats.py` | 会話の記録(store.json の表 `plain`)と、作業用フォルダの用意・片づけ |
| `app/backend/app/plugin_host.py` の `claude_plugin_dirs`、`agent.py` の `with_plugins` | 会話に渡すプラグインの場所を決め、接続の設定に足す |
| `app/frontend/src/routes/new-chat.tsx` | 始める画面(始め方の欄、作業用フォルダの切り替え、最初の送信) |
| `lean/Models/OrchestrationGuard/` | 判定の規則のモデル |

本体は kiro を読み込まず、プラグインの場所を会話に渡し、プラグインが登録した関数を呼ぶ。プラグインの `backend/` は本体の `app` を使い、`backend/kiro_spec/` だけは本体を読み込まない。呼び出しの入れ子は、会話 → スペック管理者 → 設計者・実装者・最終検証者 → 役でないサブエージェントの 3 層。

## 決めたこと

### kiro は独立したリポジトリに置き、インストールして使う
_From: kiro-plugin-repo-split_
- **決めたこと**: kiro のプログラムの全部を sdd-orchestrator に置き、web(agent-web-developer)には残さない。名前、スキルの呼び名、書類のフォルダの名前(`.kiro`)は、移す前と同じにする。プラグインとしてインストールされるのは `plugins/kiro/` だけである。
- **理由**: kiro を直す場所が 1 か所になり、Web チャットと分けて管理できる。

### web とは、web のコミットを固定してつなぐ
_From: kiro-plugin-repo-split_
- **決めたこと**: `host.json` に、使う web のコミットを書き、開発とテストは、そのコミットの web の上で走らせる。kiro が使ってよい本体の物は、web の `app/plugins/README.md` の「プラグインが使ってよい物」とする。web のコードは、このリポジトリのファイルを読み込まない。
- **理由**: kiro のサーバーと画面は本体のモジュールを約 20 個使うので、本物の本体と走らせれば、使い方の食い違いがテストで見つかる。コミットを固定すれば、web の変更で kiro のテストが突然落ちることがない。
- **開発の道具**: `scripts/host` が、固定したコミットの web を `.host/` に用意し、kiro をその中のプラグインの場所へリンクして、テストを走らせる。`.host/` は使い捨てで、中を直さない。

### git の履歴は移さず、写したコミットを `web-import` に置く
_From: kiro-plugin-repo-split_
- **決めたこと**: `web-import` ブランチには、web の中身を変えずに写したコミットだけを置き、直しは `main` で行う。品質検査に渡す比較の起点は、`web-import` の最新のコミットか、それより後にする。
- **理由**: 移す前の経緯は、web の履歴と過去のスペックで読める。写す前を起点にすると、kiro の全部の関数が「変えた関数」になり、前からある大きな関数で不合格になる。

### `plugins/kiro/` を Claude Code のプラグインの根にする
_From: kiro-orchestration_
- **決めたこと**: アプリのプラグインのフォルダに `.claude-plugin/plugin.json`・`skills/`・`agents/`・`hooks/`・`rules/`・`templates/` を足し、同じフォルダを Claude Code のプラグインとして配る。リポジトリの最上位の `.claude-plugin/marketplace.json` が、このフォルダを指す。
- **理由**: `bin/` のコマンドと `backend/kiro_spec` を、アプリと Claude Code で 1 つにできる。写しを作らないので、2 つの置き場がずれない(要件 1.1)。

### スキルは `kiro:<名前>` で呼び、決まりとひな形をプラグインの中に持つ
_From: baseline-source-sync_
- **決めたこと**: スキルはプラグインの `skills/<名前>` に置き、`/kiro:<名前>` で呼ぶ。スキルが読む決まりとひな形は、プラグインの `rules/`・`templates/` に置く。プロジェクトごとの設定(`qa-style.yaml`・`quality.yaml`・`wording.yaml`・`lean.yaml`・`impl-flow.yaml`)は、プロジェクトの `.kiro/settings/` に置く(`qa-style.yaml` だけは、その下の `.kiro/settings/rules/`)。複数のスペックの書類をまとめて書くスキルは、`/kiro:spec-batch` として持つ(restore-subsession-nesting が戻した)。
- **理由**: 標準のプラグインには、プロジェクトへ写す段が無い。決まりをプラグインが持てば、入れるコマンド 1 つで使える。

### 前の版が写したスキルなどは、起動のときに、変えられていない物だけを消す
_From: baseline-source-sync_
- **決めたこと**: 前の版は、スキル(`kiro-<名前>`)・決まり・ひな形・フックをプロジェクトに写し、写した物の中身の印を記録していた。kiro のプラグインの起動の処理(`retire.run`)が、プラグインが有効なプロジェクトで、印が今の中身と同じ写しだけを消し、フックは設定の登録も外す。利用者が変えた写しは残し、名前を警告のログに出す。消した物と残した物の記録は外し、消せなかった物の記録は残して、次の起動でやり直す。失敗しても起動は止めない。
- **理由**: 写しが残ると、旧い名前と `kiro:<名前>` の 2 つのスキルが見え、旧い決まりで動くことがある。利用者が書き換えた物は、アプリが勝手に消さない。
- **引き受けること**: 二重のフック。プラグインの QA・要件・日本語の検査のフックは、プロジェクトに旧いフック(`.claude/hooks/` の同じ名前のファイル)が残っていれば、黙って抜ける。

### 制限は 1 つの判定に集め、2 つの入口から呼ぶ
_From: kiro-orchestration_
- **決めたこと**: 判定 `guard.judge`(呼んだ側・道具の種類・場所)を 1 つ書く。プラグインの `hooks.json` の PreToolUse が、どの会話とサブエージェントからも呼ぶ。統括のスキルのフロントマターのフックも同じコマンドを `--orchestrator` を付けて呼び、会話を統括者として扱わせる。
- **理由**: 実物で確かめたとおり、スキルのフックは会話そのものだけに掛かり、サブエージェントには及ばない。一方、プラグインのフックの入力にはエージェントの種類が載る。役ごとの制限はプラグインのフックでしか掛けられない。統括者の編集はスキルのフックで断る(要件 2.3)。

### 統括の印を残し、再開のあともプラグインのフックで断る
_From: kiro-orchestration_
- **決めたこと**: 統括のスキルのフックは、会話そのものからの最初の道具の呼び出しで、会話の id の名前の空のファイル(統括の印)を作る。プラグインのフックは、会話そのものからの呼び出しで印を見て、あれば統括者として判定する。印の置き場は、`CLAUDE_CONFIG_DIR`(無ければ `~/.claude`)の下の `kiro/orchestrating/` の 1 つだけ。2 つの入口が、同じ決め方で同じ場所を読む。
- **理由**: 実物で確かめたとおり、スキルのフックは、会話を再開した新しいプロセスでは消える。デスクトップでは会話を開き直すのがふつうなので、スキルのフックだけでは、開き直したあと統括者が編集できてしまう。
- **引き受けること**: 複製した会話は id が変わるので、印を引き継がない。統括のスキルを呼び直せば、また統括者になる。

### サブセッションでは、役の見分けをエージェントの種類だけに頼る
_From: kiro-orchestration_
- **決めたこと**: 判定は、どう起こされたかを見ず、フックの入力のエージェントの種類だけで役を決める。エージェントの定義で始めた会話(`--agent`)にはエージェントの種類が載ると確かめてあるので、子のセッションが役のエージェントの定義で起こされれば、同じ制限が掛かる。呼び出しと見る道具の名前と、相手の入った入力の欄は、判定のコードの 1 つの表(`SPAWN_TOOLS`。`Agent`・`Task` と、Web チャットの `mcp__handoff__spawn_agent`)に持ち、デスクトップで子のセッションを起こす道具の名前が分かったら、この表と `hooks.json` の `matcher` に足す。スペック管理者の定義には、道具の許可の一覧を書かない(子のセッションを起こす道具を締め出さないため。書き換えと呼び出しの制限は判定が掛ける)。
- **理由**: デスクトップのサブセッション(要件 9.1)は、この開発の環境では動かせず、起こす道具の名前も、子のセッションのフックの入力も確かめられない。
- **引き受けること**: 道具の名前を足すまで、デスクトップで子のセッションを起こす呼び出しは「そのほかの道具」として通り、呼ぶ相手の制限(スペック管理者は 3 つの役だけ、など)が掛からない。子のセッションの入力にエージェントの種類が載らなければ、役の書き換えの制限も掛からない。どちらも、利用者の手元のデスクトップで確かめ(まだ確かめていない)、結果に合わせて道具の名前を足す。

### 統括者はコマンドも使えず、役でないサブエージェントも呼び出せない
_From: kiro-orchestration_
- **決めたこと**: 統括者の会話では、書き換えの道具に加えて、コマンドを動かす道具(Bash のほか、Monitor と PowerShell)と、役でないサブエージェントの呼び出しを断る。
- **理由**: 要件 2.3 は編集を断ると言う。コマンドの中身からは書き換えを見分けられず、役でないサブエージェントは何でも書き換えられるので、どちらも通すと 2.3 が抜け道を持つ。統括者は進行だけを受け持つ(要件 2.2)ので、読む道具と、役のエージェントの呼び出しがあれば足りる。

### スペック管理者は QA の記録だけを書き、実装者は QA の記録と Lean のモデルを書けない
_From: kiro-orchestration_
- **決めたこと**: 書き換えの場所の制限は、この 2 つの役だけに置く。設計者・最終検証者・差分取込みには置かない。スペック管理者は、役でないサブエージェントも呼び出せない。
- **理由**: 要件はスペック管理者に「QA の記録を書ける」(3.3)、実装者に「QA の記録を自分で書かない」(5.2)と言う。スペック管理者の受け持ちは進行と QA なので、ほかの書き換えは受け持ちの外(要件 8 の狙い)。実装者が Lean のモデルを書けないのは、条件の変更をモデルの持ち主に頼む決まり(`lean-model.md`)に合わせるため。

### 進み具合は書類だけに残し、エージェントは待たずに返る
_From: kiro-orchestration_
- **決めたこと**: 役のエージェントは、利用者の答えや承認が要る所まで進めたら、書類(QA の記録、`spec.json`)に書いてコミットし、「何を待っているか」を返して終わる。待ち合わせはしない。呼び直されたエージェントは、書類から続きを決める。同じ会話の中で終わったエージェントを続けられるとき(`SendMessage`)は、それを使ってよい。
- **理由**: サブエージェントは利用者に質問できず、会話が開き直されると消える。書類が正なら、どの環境でも、いつ呼び直しても続きから進む。統括者は中身を運ばずに済む(要件 2.2、2.7)。

### 続きの合図
_From: kiro-orchestration_
- **決めたこと**: 統括者の会話に `続き: <スペックの名前>` の 1 行が届いたら、統括者はそのスペックのスペック管理者を呼び直す。答えの中身は運ばない。利用者が自分の言葉で続きを頼んだときも同じに扱う。
- **理由**: 要件の承認と QA の回答は画面で行われ(Q-05)、統括者は受け渡しをしない(要件 2.7)。画面の側(spec-side-menu)が、待っている仕事を動かすための、中身を持たない入口が 1 つ要る。

### 取り込みは別のスキルと別の役にし、アーカイブは `spec.json` に書く
_From: kiro-orchestration_
- **決めたこと**: 取り込みの手順は、`kiro:validate-impl` に入れずに `kiro:reflect` に分け、差分取込みのエージェントが行う。`kiro:validate-impl` は GO の記録で終わる。取り込みが済んだら `kiro-baseline archive <スペック>` が `spec.json` に `archived_at`(時刻)を書く。スペックのフォルダは動かさない。
- **理由**: 取り込みは統括者が呼ぶ別の役の仕事(要件 7.1)。フォルダを動かすと、ベースラインの記録や、ほかの書類からの参照が切れる。印なら、画面(spec-side-menu)が読んで分けて出せる。

### 会話の作業の場所は、会話ごとの記録に持つ
_From: baseline-source-sync_
- **決めたこと**: 画面から始めた会話を、`chats.py` が store.json の表 `plain` に記録する(プロジェクト、作業用フォルダ、ブランチ)。作業用フォルダで始めるときは、`worktrees.create` で会話ごとの名前(`chat-<id の頭 8 文字>`)のワークツリーを作る。複製した会話には、同じ作業用フォルダを指す記録を作り、作業用フォルダは、それを使う会話が全部終わったとき(終了・アーカイブ・削除)に片づける。プロジェクトを消すときは、そのプロジェクトの記録と作業用フォルダを全部片づける。片づけの規則は、エージェントのワークツリーの機能(Lean の `ChatLifecycle`)が持つ。作業用フォルダの変更を本体に取り込むのは、統括の外で行う(利用者が別の会話で頼む。統括者はコマンドを使えない)。
- **理由**: Q-06 の結論(始めるときに選べる。統括は作業用フォルダが初めの選択)。作業フォルダの記録がメモリの中だけだと、再起動で失われる。

### 「統括を開始」は、プラグインが足す会話の始め方にする
_From: kiro-orchestration_
- **決めたこと**: 本体に、差し込みの口 `chat.start` を足す。プラグインは、始め方(見出し、説明、最初の送信の頭に付ける言葉、作業用フォルダの初めの選択)を値で渡す。kiro は「統括を開始」(`/kiro:orchestration`、作業用フォルダが初めの選択)を渡す。始める画面は、始め方を選ぶ欄と、作業用フォルダの切り替えを出し、最初の送信の頭にその言葉を付けて送る。
- **理由**: 本体は kiro を知らないまま、メニューを出せる(要件 10.2、10.3)。口を足すだけなので、プラグインの宣言の種類(Lean の `PluginHost`)は変わらない。最初の送信がスキルの呼び出しになるので、Claude Code で `/kiro:orchestration` と打つのと同じ道を通る。

### コマンドは自分の場所から backend を探し、python を順に探す
_From: baseline-source-sync_
- **決めたこと**: `bin/` のコマンドは、自分の実体の場所から `../backend` を既定の backend にする。`kiro-root` は、プラグインの根の場所を出すだけで、python を使わない。ほかのコマンドの python は、環境変数の上書き → イメージの python(あれば)→ `uv`(`ruamel.yaml` と `pydantic` を添えて走らせる)→ `python3` の順に探す。見つからないときは、検査のコマンドは「検査できませんでした」を伝える。`kiro-guard` は `run-python` を通らない。標準ライブラリだけで動くので、`uv` を使わず、イメージの python(あれば)→ `python3` の順に探して `guard.py` をファイルとして動かす。見つからなければ、その呼び出しを断って(終了コード 2)理由を伝える。
- **理由**: 前のコマンドは、イメージの絶対の道筋を既定にしていて、Claude Code では動かない。制限の判定が動かないまま通すと、制限が黙って外れる。

### 役は環境に合う道具で起こし、補助はサブエージェントで呼ぶ
_From: restore-subsession-nesting_
- **決めたこと**: 役のエージェントは、Web チャットでは `mcp__handoff__spawn_agent` で子の会話として、Claude デスクトップではサブセッションとして、どちらの道具も無い CLI 版では Agent の道具でサブエージェントとして起こす。チェックなどの補助は、どこでも Agent の道具で呼ぶ。使い分けは、統括のスキルとスペック管理者の定義の「呼び出し方」に書く。差分取込みの定義は道具を一覧で絞っているので、`mcp__handoff__report`・`mcp__handoff__verdict`・`mcp__handoff__read_work` の 3 つを一覧に入れる。
- **理由**: 役の仕事は会話の一覧で追え、補助は一覧を増やさない(R-9)。差分取込みは、一覧に無い道具では結果を返せない。

### 実装の担当は、設定と起動の指定で選ぶ
_From: restore-subsession-nesting_
- **決めたこと**: `impl-flow.yaml` のキー `implementer`(`main`・`subagent`、既定は `main`)と、`/kiro:impl` の `--implementer` で、実装するのがスキルを実行しているエージェント自身か、サブエージェントかを選ぶ。設定の画面で、今の値を見て変えられる。
- **理由**: 前からあった設定を、プラグインに移ったあとも使えるようにする(R-11)。

## Lean Model

<!-- lean-formulas:begin model=OrchestrationGuard -->

> この枠の中は、`lean/formulas sync` がモデルのフォルダ `lean/Models/OrchestrationGuard/` から写した物です。正はモデルのフォルダにあり、ここを手で書き換えません。証明の中身は載せません。

### 状態の定義

#### `Role`

プラグインがエージェントの定義を持つ役。スペック管理者、設計者、実装者、最終検証者、差分取込み。

```lean
inductive Role where
  | manager | designer | implementer | validator | reflector
  deriving DecidableEq, Repr
```

#### `Actor`

道具を呼んだ側。統括者の会話、統括をしていないふつうの会話、役のエージェント、役でないサブエージェント(チェックなどに使う物)。

```lean
inductive Actor where
  | orchestrator
  | plain
  | role (r : Role)
  | helper
  deriving DecidableEq, Repr
```

#### `Area`

書き換える場所の種類。QA の記録、Lean のモデルのフォルダ、そのほか。

```lean
inductive Area where
  | qa | model | elsewhere
  deriving DecidableEq, Repr
```

#### `Call`

道具の 1 回の呼び出し。書き換え(`path` は書き換えるファイルの、フォルダやファイルの名前の並び)、コマンド、エージェントの呼び出し(`target` は呼ぶ相手の役。役でない相手は `none`)、そのほかの道具。

```lean
inductive Call where
  | write (path : List String)
  | command
  | spawn (target : Option Role)
  | other
  deriving DecidableEq, Repr
```

#### `Verdict`

判定の結果。通す、道具を理由に断る、場所を理由に断る、呼ぶ相手を理由に断る。

```lean
inductive Verdict where
  | allow | denyTool | denyPath | denyTarget
  deriving DecidableEq, Repr
```

### 操作

| 名前 | 説明 |
|---|---|
| `roleOf` | エージェントの種類の名前から役を決める。プラグインのエージェントの名前でなければ `none`。 |
| `actor` | 呼んだ側を決める。`agentType` はフックの入力にあるエージェントの種類(会話そのものからの呼び出しでは `none`)、`marked` はその会話が統括を始めた印を持つか。 |
| `qaHead` | 名前の並びの頭が、QA の記録のフォルダ(`.kiro/specs/<スペック>/qa`)か。 |
| `modelHead` | 名前の並びの頭が、Lean のモデルのフォルダ(`lean/Models`)か。 |
| `scan` | 名前の並びのどこかから先が、`head` の形で始まるか。 |
| `area` | 書き換える場所の種類を決める。道筋のどこかに QA の記録のフォルダがあれば QA の記録、無くて Lean のモデルのフォルダがあれば Lean のモデル、どちらも無ければそのほか。 |
| `team` | スペック管理者が呼び出せる役か。設計者、実装者、最終検証者。 |
| `writeVerdict` | 役のエージェントの書き換えの判定。スペック管理者は QA の記録だけ、実装者は QA の記録と Lean のモデルのほか、残りの役はどこでも書き換えられる。 |
| `helpers` | 役のエージェントが、役でないサブエージェントを呼び出せるか。スペック管理者だけは呼び出せない。 |
| `judge` | 道具を使う前の判定。そのほかの道具と、ふつうの会話の呼び出しは、いつも通す。統括者の会話は、書き換えとコマンドを断り、役のエージェントだけを呼び出せる。役のエージェントは、書き換えを場所で判定し、役のエージェントを呼び出せるのはスペック管理者が設計者・実装者・最終検証者を呼ぶときだけ。役でないサブエージェントは、役のエージェントを呼び出せない。 |

### 条件

#### `orchestrator_is_marked_main`(証明済み)

**統括者として扱われるのは、統括を始めた印のある会話そのものからの呼び出しだけ(統括者の制限は、呼び出したエージェントの中には及ばない)。**

`actor t m` が統括者であることと、エージェントの種類が無く(`t = none`)印がある(`m = true`)ことは同じ。

```lean
theorem orchestrator_is_marked_main (t : Option String) (m : Bool) :
    actor t m = .orchestrator ↔ t = none ∧ m = true
```

#### `orchestrator_cannot_edit`(証明済み)

**統括者の会話は、どの場所のファイルも書き換えられず、コマンドも使えない。**

統括者からの書き換え(どの `p` でも)とコマンドは、どちらも道具を理由に断られる。

```lean
theorem orchestrator_cannot_edit (p : List String) :
    judge .orchestrator (.write p) = .denyTool ∧ judge .orchestrator .command = .denyTool
```

#### `orchestrator_calls_every_role`(証明済み)

**統括者の会話は、どの役のエージェントも呼び出せる。**

どの役 `r` でも、統括者からの呼び出しは通る。

```lean
theorem orchestrator_calls_every_role (r : Role) :
    judge .orchestrator (.spawn (some r)) = .allow
```

#### `manager_calls_team`(証明済み)

**スペック管理者が呼び出せる役は、設計者・実装者・最終検証者の 3 つで、ほかの役(スペック管理者、差分取込み)は呼び出せない。**

スペック管理者から役 `t` の呼び出しが通ることと、`t` が `team` に入ることは同じ。

```lean
theorem manager_calls_team (t : Role) :
    judge (.role .manager) (.spawn (some t)) = .allow ↔ team t = true
```

#### `role_called_only_from_above`(証明済み)

**役のエージェントを呼び出せるのは、統括者の会話か、ふつうの会話か、設計者・実装者・最終検証者を呼ぶスペック管理者だけ。**

呼んだ側 `a` から役 `t` の呼び出しが通るなら、`a` は統括者か、ふつうの会話か、スペック管理者で `t` が `team` に入る。

```lean
theorem role_called_only_from_above (a : Actor) (t : Role)
    (h : judge a (.spawn (some t)) = .allow) :
    a = .orchestrator ∨ a = .plain ∨ (a = .role .manager ∧ team t = true)
```

#### `team_calls_helpers`(証明済み)

**設計者・実装者・最終検証者は、チェックなどのために、役でないサブエージェントを呼び出せる。**

`team` に入る役 `r` からの、役でない相手(`none`)の呼び出しは通る。

```lean
theorem team_calls_helpers (r : Role) (h : team r = true) :
    judge (.role r) (.spawn none) = .allow
```

#### `qa_anywhere`(証明済み)

**道筋のどこかに QA の記録のフォルダがあるファイルは、どこに置いたプロジェクトでも(作業用フォルダでも)、QA の記録として扱う。**

前の並び `pre` のあとに `.kiro`・`specs`・スペックの名前 `s`・`qa` が続く道筋の種類は `qa`。

```lean
theorem qa_anywhere (pre rest : List String) (s : String) :
    area (pre ++ ".kiro" :: "specs" :: s :: "qa" :: rest) = .qa
```

#### `manager_and_designer_write_qa`(証明済み)

**スペック管理者と設計者は、QA の記録を書ける。**

種類が `qa` の場所 `p` への書き換えは、スペック管理者からも設計者からも通る。

```lean
theorem manager_and_designer_write_qa (p : List String) (h : area p = .qa) :
    judge (.role .manager) (.write p) = .allow ∧ judge (.role .designer) (.write p) = .allow
```

#### `manager_writes_only_qa`(証明済み)

**スペック管理者が書き換えられるのは、QA の記録だけ。**

スペック管理者からの `p` への書き換えが通るなら、`p` の種類は `qa`。

```lean
theorem manager_writes_only_qa (p : List String)
    (h : judge (.role .manager) (.write p) = .allow) : area p = .qa
```

#### `implementer_writes_elsewhere`(証明済み)

**実装者は、QA の記録と Lean のモデルのほかの場所だけを書き換えられる(QA の記録は自分で書けない)。**

実装者からの `p` への書き換えが通ることと、`p` の種類が `elsewhere` であることは同じ。

```lean
theorem implementer_writes_elsewhere (p : List String) :
    judge (.role .implementer) (.write p) = .allow ↔ area p = .elsewhere
```

#### `other_roles_write_anywhere`(証明済み)

**設計者・最終検証者・差分取込みは、どの場所も書き換えられる。**

スペック管理者でも実装者でもない役 `r` からの書き換えは、どの `p` でも通る。

```lean
theorem other_roles_write_anywhere (r : Role) (p : List String)
    (hm : r ≠ .manager) (hi : r ≠ .implementer) :
    judge (.role r) (.write p) = .allow
```

#### `other_tools_pass`(証明済み)

**書き換え・コマンド・エージェントの呼び出しのほかの道具(読む道具、スキルなど)は、だれからでも通る。**

どの呼んだ側 `a` でも、そのほかの道具の呼び出しは通る。

```lean
theorem other_tools_pass (a : Actor) :
    judge a .other = .allow
```

#### `plain_untouched`(証明済み)

**統括をしていないふつうの会話は、何も断られない。**

ふつうの会話からの呼び出しは、どの `c` でも通る。

```lean
theorem plain_untouched (c : Call) :
    judge .plain c = .allow
```

### 証明できなかった条件

ありません。

### 仮定

- 道具の名前から呼び出しの種類(書き換え、コマンド、エージェントの呼び出し、そのほか)を決めること、書き換えるファイルの道筋を名前の並びに分けること、会話が統括を始めた印を持つかを読むことは、モデルの外で済ませる。実装のふつうのテストで確かめる。
- コマンド(Bash)の中身は見ない。コマンドを使える役が、コマンドでファイルを書き換えることは止めない。統括者の会話は、コマンドそのものを使えない。
- 役でないサブエージェントは、だれが呼んだかを見分けられないので、書き換えの場所の制限を受けない(実装者が呼んだチェックのサブエージェントも同じ)。
- エージェントの定義の道具の一覧(起動のときに渡す道具)は扱わない。ここで扱うのは、道具を使う前の判定だけ。
- フックが呼ばれること(プラグインが有効で、フックの入力にエージェントの種類が載ること)は扱わない。
- 呼び出しと見る道具は、実装が名前の一覧で持つ。一覧に無い道具(名前の分かっていない、子のセッションを起こす道具など)は、そのほかの道具として通る。子のセッションのフックの入力にエージェントの種類が載らないときは、役のエージェントとして扱えない。

<!-- lean-formulas:end -->
