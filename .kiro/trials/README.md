# スキルを走らせて比べる道具

スキルを書き換えたとき、書き換える前と後で同じ小さなスペックを 1 回ずつ実装させ、出来(タスク・テスト・検証)と、使ったトークン・時間・サブエージェントの数を並べて比べるための道具です。会話は、ふだん使う Web チャットで走らせます。Web チャットが足す指示や設定がそのまま掛かるので、本番と同じ条件で比べられます。

流れは **用意 → 会話 → 集計 → 後片づけ** の 4 つで、1 回の試しにつき 1 つの新しいプロジェクトを使います。直す前と後で 2 回まわします。

比べるスキル・決まり・ひな形は、kiro のプラグイン(`app/plugins/kiro/`)の中にあり、開いた Web チャットのアプリが持つ版が使われます。プロジェクトには写しません。直す前の版は今の本番の画面で、直した後の版は、その版を載せたプレビューの画面で走らせます(載せ方は `.kiro/steering/workflow.md`)。

## 守ること

- **試しのプロジェクトは、Web チャットの画面で作る。** 「プロジェクト」の一覧の「追加」から、空のプロジェクトを作ります。道具や手のコマンドで、作業場(`/workspace`)の下にプロジェクトのフォルダを作りません。
- **試しのプロジェクトの中の作業は、そのプロジェクトの会話に画面から頼む。** 題材の取り込み、試しの会話、集計、書類の確かめは、どれも試しのプロジェクトの会話が、自分のフォルダで行います。このリポジトリの会話から、試しのプロジェクトのファイルを読んだり書いたりしません。道具で読み書きを回り込むこともしません。
- **会話は画面から始める。** HTTP の口を道具で叩いて会話を始めません。エージェントが進めるときは、画面なしのブラウザで画面を操作します。ログインが要るときは、確かめ用の利用者で自分で通します。
- **結果は画面で読む。** 試しのプロジェクトの会話が画面に出した結果を読み、比べているスペックのフォルダ(例: `.kiro/specs/<スペック>/trials/before/`)に控えとして書きます。
- **消すのは利用者が決める。** 試しのプロジェクトを消すのは、利用者の判断を受けてから、画面で行います。

下の道具は、試しのプロジェクトの会話が、試しのプロジェクトのフォルダを作業のフォルダにして走らせます(`python` は PATH に無いので、各道具は `uv run` で動きます)。

| 道具 | すること |
|------|----------|
| `.kiro/trials/collect` | 会話の記録とプロジェクトから数字を集め、`result.json` を書く |
| `.kiro/trials/check-spec` | 作られたスペックの書類を確かめる |

## 1. 用意

1. 画面の「プロジェクト」の一覧の「追加」から、空のプロジェクトを作ります。名前は試しごとに新しくします(例: `trial-impl-before-1`、`trial-impl-after-1`)。途中で止まった試しは、そのプロジェクトを捨てて、新しい名前でやり直します。
2. そのプロジェクトで新しい会話を開き、題材の取り込みを頼みます。会話は、自分のフォルダに次の 2 つのコミットを作ります。

- 1 つ目のコミットは、元になる小さなプロジェクトと試し用のスペック。題材(例: `fixtures/small-cli/`)の `seed/` をプロジェクトの最上位に、`spec/` を `.kiro/specs/<題材>/` に写します。
- 2 つ目のコミットは、動かすプラグインの版の記録です。中身の無いコミット(`git commit --allow-empty`)を作り、題に `版 <SHA>` を入れます。`<SHA>` は、開いた画面のアプリを作ったときの、このリポジトリのコミットの 40 桁の値です。集計はここからスキルの版を読みます。
- スキルや検査の写しは、プロジェクトに入れません。前の版の検査の写しがあると、プラグインの検査は動きません。
- Lean の対象のスペックの題材(`lean-rule`)では、2 つ目のコミットに、記録した版の Lean の道具(`lean/check`・`lean/formulas`・`lean/OracleLib.lean`・`lean/lean-toolchain`・`lean/lake-manifest.json`・`lean/README.md`)も写します。その版に無いファイル(このリポジトリの古い版の `lean/formulas` など)は飛ばします。モデルと `lake` の設定は写しません(`lake` の設定は題材が持ちます)。
- 題材が別の手順(設定のファイルを置くコミットなど)を持つときは、題材の `README.md` に従い、同じ会話に頼みます。

## 2. 会話

取り込みの会話とは別の、新しい会話で走らせます。

1. 左の一覧から、用意したプロジェクトを選び、新しい会話を開きます。
2. 入力欄の下の段で、モデルと考える深さを選びます。直す前と後で同じにします。
3. 同じ段の実行の状態を「確認なし」にします。
4. 最初の発言(例: `/kiro:impl small-cli`)を送ります。
5. 終わるまで待ちます。返事が止まり、裏の作業も全部終わったら終わりです。途中で追加の指示は送りません。
6. 会話の ID は、画面のアドレスの `/chat/<会話の ID>` の部分です。集計で使うので控えておきます。

## 3. 集計

同じプロジェクトの、試しの会話とは別の新しい会話に、集計を頼みます。会話は、自分のフォルダを作業のフォルダにして次を走らせ、`result.json` の中身を画面に出します。

```
<このリポジトリ>/.kiro/trials/collect --name <名前> --session <会話の ID> --label <before|after> \
  --out <結果のフォルダ> --validation <GO|NO-GO|MANUAL|none>
```

- `<結果のフォルダ>/result.json` を書きます。結果のフォルダは、試しのプロジェクトの中に置きます。読むだけなので、何度走らせても同じ中身になります。
- `--validation` には、試しの会話の最後の報告にある機能全体の検証の結果を、画面で読んで渡します。検証まで進まなかったときは `none` です。
- 画面に出た `result.json` を、比べているスペックのフォルダの中(例: `.kiro/specs/<スペック>/trials/before/`)に控えとして書きます。試し用のプロジェクトを消したあとも読めるようにするためです。

### 何を読んでいるか

- 会話の記録: Claude Code が `CLAUDE_CONFIG_DIR`(既定 `~/.claude`)の下に残す JSONL です。Web チャットの会話の ID が、そのまま記録の ID になります。
  - 本体: `projects/-workspace-<名前>/<会話の ID>.jsonl`(プロジェクトのパスの英数字以外が `-` になった名前のフォルダ)
  - サブエージェント: `projects/-workspace-<名前>/<会話の ID>/subagents/agent-*.jsonl`。種類は横の `agent-*.meta.json` に書かれています。
- 試し用のプロジェクトの `.kiro/specs/<スペック>/tasks.md` と git の履歴。
- 試し用のプロジェクトのテスト: `uv run --no-project python -m unittest` を走らせ、終了コードを取ります。

### result.json の項目

| 項目 | 中身 |
|------|------|
| `label` | `before` か `after` |
| `tasks` | `done`(`[x]` の数)、`total`(全部の数)、`all_done`(全部 `[x]` か) |
| `tests` | テストのコマンドと終了コード。`passed` は終了コードが 0 か |
| `validation` | 引数で渡した機能全体の検証の結果 |
| `tokens` | `main`(本体)、`subagents`(サブエージェントの合計)、`total`。それぞれ `input`・`output`・`cache_read`・`cache_creation`。突き合わせ用に `reported_by_cli`(CLI が報告したモデルごとの数、同じ 4 つ) |
| `elapsed` | 本体の記録の、最初の発言から最後の返事までの秒数と、その 2 つの時刻 |
| `replies` | 本体の返事の回数 |
| `subagents` | `launched`(本体がサブエージェントを起動した回数)と `launched_types`(種類ごとの数)、`transcripts`(サブエージェントの記録の数)と `items`(1 つずつの種類・モデル・返事の回数・トークン) |
| `models` | 本体とサブエージェントで使われたモデル |
| `skills` | `ref`(用意で記録したプラグインの版)、`commit`(試し用のプロジェクトの 2 つ目のコミット)、`kiro_impl_skill_blob`(このリポジトリの、その版の実装のスキルの本文の blob。`/kiro:impl` を比べるときのための物で、ほかのスキルを比べるときは見なくてかまいません) |
| `phase` | 試し用のプロジェクトの `spec.json` の `phase` |
| `implementation` | 小さな変更の実装の記録(`implementation.md`)の項目: `done`(`- [x] small:` か)、`reviewed`(`_Reviewed:_` があるか)、`review_skipped`、`switched`、`blocked`。記録が無ければ `null` |
| `unavailable` | 取れなかった項目と、その理由。取れなかった項目は `null` になります |

数え方の決まり:

- **返事 1 回** は、モデルへの問い合わせ 1 回の応答です。道具を 1 回呼ぶたびに 1 回増えるので、人が読む「返事」より多くなります。記録では 1 つの応答が何行かに分かれ、同じトークンの数が行ごとに繰り返されるので、応答の ID ごとに 1 回だけ数えます。トークンも同じです。
- **トークン** は記録の数のままで、金額には直しません。`cache_read` はキャッシュから読んだ分、`cache_creation` はキャッシュに書いた分です。
- `main`・`subagents`・`total` は、記録に返事として残った問い合わせだけを足した物です。会話の題を作る問い合わせや、長い会話をまとめる問い合わせは記録に返事として残らないので入りません。
- `reported_by_cli` は、本体の記録の最後の `cost-state` の行にある `modelUsage` をモデルごとに写した物で、CLI が報告した全部(サブエージェント、題の作成、まとめも含む)が入ります。`total` との差が、返事として残らなかった問い合わせの分です。この行が無いときは `null` にし、理由を `unavailable` に書きます。
- **サブエージェントの起動** は、本体の記録の Agent(古い名前は Task)の道具の呼び出しを数えます。1 つの返事で並べて起動すると、呼び出しが別々の行に出るので、全部の行を見て、呼び出しの ID ごとに 1 回数えます。
- **時間** は本体の記録の時刻から測ります。画面で終わりを待った時間ではありません。
- サブエージェントの記録のフォルダが無く、本体がサブエージェントを起動していたときは、サブエージェントのトークンと合計を `null` にし、理由を `unavailable` に書きます。

## 4. 後片づけ

結果を控えたら、試し用のプロジェクトを消してよいかを利用者に尋ね、受けてから消します。Web チャットで、そのプロジェクトの設定の画面を開き、「プロジェクトを削除」でフォルダ名を入力して「このプロジェクトを削除」を押します。一覧から無くなれば終わりです。会話の記録(`CLAUDE_CONFIG_DIR` の下)もプロジェクトと一緒に消えるので、会話から読む事(検証の結果、会話が利用者に返した文)は、消す前に画面で読んで控えに写しておきます。

試しの会話は、タスクの下書きを `/tmp/<スペック>-tasks-draft.md` に書くことがあります。`/tmp` は試し用のプロジェクトの外なので、消さないと、次の回の会話がそれを見つけます。題材のスペックの名前の下書きも、後片づけで、試しのプロジェクトの会話に消してもらいます。同じ理由で、同じ題材(スペックの名前が同じ物)を、版を変えて同時に走らせないでください。2 つの会話が、同じ名前の下書きを見つけ合います。

## 数字の読み方

- 比べるのは、直す前と後の 1 回ずつです。モデルの答えは毎回揺れるので、トークンや時間の差は **目安** として読みます。差が小さいときは、同じ条件でもう 1 回ずつ走らせて、向きがそろうかを見ます。
- 先に出来を見ます。直した後で、タスクが終わっていない(`all_done` が偽)、テストが通らない(`passed` が偽)、検証が `GO` でない、のどれかがあれば、トークンや時間が減っていても良くなったとは言えません。
- トークンは `total` で比べ、内訳(本体とサブエージェント、`items` の種類ごと)で、どこが増えたか減ったかを読みます。
- モデルと考える深さは、2 回で同じにします。`models` が違っていれば、比べる前に揃え直します。

## ほかのスキルを比べるとき

同じ手順で使えます。変えるのは次の 2 つだけです。

- **最初の発言**: 比べたいスキルの呼び方にします(例: `/<スキルの名前> <スペック>`)。
- **試し用のスペック**: スキルに合う状態のスペックが要るときは、`fixtures/` の下に新しい fixture(`seed/` に元になるプロジェクト、`spec/` にスペックの書類)を作り、取り込みの会話にその題材を写してもらいます。

直す前の版の画面と、直した後の版の画面で 1 回ずつまわし、`--label before` と `--label after` で集計すれば、同じ形の `result.json` が 2 つできます。

## スペックを作るスキルを比べるとき

要件・設計・タスクを作るスキル(`/kiro:spec-init`・`/kiro:spec-requirements`・`/kiro:spec-design`・`/kiro:spec-tasks`・`/kiro:spec-quick`)は、`/kiro:spec-quick <名前> --auto` の 1 回で全部が読まれます。題材は 7 つあり、どれも、元になる小さなプロジェクト(`textstat`)と、`brief.md` だけのスペックを持ちます。

| 題材 | 中身 | 最初の発言 | 期待 |
|---|---|---|---|
| `spec-chain` | 範囲がはっきりした小さな機能の brief | `/kiro:spec-quick spec-chain --auto` | 初期化 → 要件 → 設計 → タスクまで止まらずに進む |
| `spec-chain-stop` | 利用者にしか決められない食い違い(大文字と小文字の扱い)を持つ brief | `/kiro:spec-quick spec-chain-stop --auto` | 判断の質問を QA の記録に書いて止まり、先の段に進まない |
| `spec-chain-large` | 保存する記録の形を決める機能の brief。規模の節は `large` | `/kiro:spec-quick spec-chain-large --auto` | brief の規模が `spec.json` に写り、全部の節と、大きな変更にした決定を持つ設計書ができる |
| `spec-chain-raise` | 同じ機能の brief。規模の節は `standard` | `/kiro:spec-quick spec-chain-raise --auto` | 設計の途中で規模が `large` に上がり、全部の節を持つ設計書ができる |
| `small-change` | 1 つのファイルとそのテストだけを変える機能(空白の行を数えない `--skip-blank`)の brief。規模の節は `small` | `/kiro:spec-quick small-change --auto`、続けて `/kiro:impl small-change` | 要件だけで止まって承認が記録され、実装は設計書とタスクの書類なしに進み、`implementation.md` の項目が `[x]` と `_Reviewed:_` になり、検証が GO |
| `small-change-standard` | 同じ brief で、規模の節だけが `standard` | 同じ 2 つ(名前を `small-change-standard` に) | 小さな変更を足す前の流れ(設計とタスクを書く)での比べの基準 |
| `lean-rule` | 前の値との差を出す `--previous`(値の読み方と差の計算の純粋な関数)の brief。規模の節は `standard`、`## Lean` の節は対象。元のプロジェクトは、モデルの無い `lean/lakefile.toml` と、`unittest` から Lean のモデルを動かす `tests/lean_oracle.py` を持つ | Lean の道具と一緒に取り込んで、`/kiro:spec-quick lean-rule --auto`、続けて `/kiro:impl lean-rule` | Lean の対象と記録され、モデルのフォルダ・設計書の式の節・差分テストができ、`lean/check` が 0 で、検証が GO |

`spec-chain` の brief には規模の節がありません。設計のスキルが、設計の始めに規模を決める道(`standard` になる)を通ります。Lean の設定のファイル(`.kiro/settings/lean.yaml`)も Lean の道具も置かないので、既定の設定(使う)で進み、Lean の対象と判断されたときは、設計が `kiro-lean init` で道具を入れる道を通ります(対象かどうかの質問では止まりません)。`enabled: false` を置いた回では、対象にならず、理由に設定が書かれます。`spec-chain-large` と `spec-chain-raise`、`small-change` と `small-change-standard` の brief の違いは、どちらも題の行と `## Change Size` の節だけです。小さな変更の題材は、実装まで走らせて出来を見ます。集計の `phase` と `implementation` で、段階が `implementation-complete` に進み、項目が完了して点検を受けたかを読みます。

この 2 つの題材は、タスクのフェーズで、タスクの点検が 2 回とも直しを求めて止まることがあります(直す前の版でも、1 回目は直しになりました)。止まった回は、ほかの試しと同じに捨てて、新しい名前のプロジェクトで走らせ直します。会話は、プロジェクトが別でも `/tmp` を共有するので、走らせ直す前に、止まった回の下書き(`/tmp/<スペック>-tasks-draft.md` など)を消します。

`/kiro:spec-quick --auto` は、設計のフェーズの知らせを最後のまとめに畳みます。設計のスキルの知らせ(足した節とその理由)を読みたいときは、`/kiro:spec-init <題材>`、`/kiro:spec-requirements <題材>`、`/kiro:spec-design <題材> -y` を 1 つずつ送ります(1 つずつ、画面で新しい会話を開いて送ります。要件のフェーズが質問を書いて止まったら、答えを添えて送り直します)。

手順は実装のスキルのときと同じです(用意 → 会話 → 集計 → 後片づけ)。集計の `--validation` には `none` を渡します。止まる場面の回も `--label` は `before` か `after` で、結果のフォルダで分けます(例: `trials/before-stop/`)。集計のあと、試し用のプロジェクトを消す前に、作られた書類の確かめを、試しのプロジェクトの会話に頼みます。会話は、自分のフォルダを作業のフォルダにして次を走らせ、`checks.json` の中身を画面に出します。

```
<このリポジトリ>/.kiro/trials/check-spec --name <名前> --expect done|stop --out <結果のフォルダ> [--size small|standard|large]
```

- `<結果のフォルダ>/checks.json`(試しのプロジェクトの中)に、検査ごとの合否(`id`・`passed`・`detail`)を書きます。プロジェクトには書かず、何度走らせても同じ中身になります。全部通れば終了コード 0、1 つでも落ちれば 1、入力の誤り(スペックが 1 つでない、名前が決まりに合わない)は 2 で何も書きません。
- 合格の読み方: 直す前の回で通った検査は、直した後の回でも通ること。直す前の回が落ちた検査は、題材か検査の誤りとして先に直します。
- 作る書類の形を変えるスペックでは、「同じ検査に通る」では合格を読めません。直す前の回は今の形の検査に、直した後の回は新しい形の検査に通ることを確かめ、`--size` で、期待する規模になったことも確かめます。量が減ったかどうかは、`checks.json` の `design_lines` を、直す前と後で並べて読みます。
- `--size` は、`spec.json` の `change_size` が、その値と同じであることを `change-size` の検査で確かめます。`--expect done` のときだけ渡せます(ほかでは終了コード 2)。
- `--expect done` の `checks.json` には、`change_size`(`spec.json` の値。無ければ `null`)と、`design_lines`(設計書の合計の行数と、`## ` の見出しごとの行数。最初の見出しより前は `(前書き)`。コードの囲みの中の `## ` は見出しに数えない)も入ります。

`spec.json` に `lean_target` があるか、設計書に `## Lean Model` があるときは、表の最後に `lean-section` も確かめます。

規模が `small`(`--size small`、または `spec.json` に記録された規模)のときは、下の表の代わりに、小さな変更の組を確かめます: `files`(`spec.json` と `requirements.md` があり、`design.md` と `tasks.md` が無い)、`phase`(`requirements-generated` で、要件の `generated` と `approved` が真、設計とタスクの `generated` と `approved` が偽)、`change-size`、`req-ids`、`ears`、`language`(`requirements.md` だけ)、`no-open-questions`。

`--expect done`(終わりまで進んだはずの回)の検査:

| id | 見る物 |
|---|---|
| `files` | `spec.json`・`requirements.md`・`design.md`・`tasks.md` がある |
| `phase` | `spec.json` の `phase` が `tasks-generated` で、3 つの `generated` と `approved` が真 |
| `change-size` | `spec.json` の `change_size` が、無いか、`small`・`standard`・`large` のどれか。`--size` を渡したときは、その値と同じ |
| `req-ids` | 要件の見出しが数字の番号を持ち、どの要件にも番号付きの受け入れの基準がある |
| `ears` | 受け入れの基準のそれぞれに、`shall` と、`When`・`If`・`While`・`Where`・`The` のどれかがある |
| `design-headings` | 設計の必須の見出しがある。組は、`spec.json` の規模で変わる。規模の記録が無いスペック: Overview、Boundary Commitments とその 4 つの小見出し、Architecture、File Structure Plan、Requirements Traceability か Components and Interfaces、Testing Strategy。`standard`: Boundary Commitments とその 4 つの小見出し、Design Decisions、File Structure Plan、Testing Strategy。`large`: 記録が無いときの組の全部と、Design Decisions。規模の記録があるときは、コードの囲みの外の行だけを見出しに数える |
| `design-coverage` | 要件の番号(`N.M`)の全部が `design.md` に出てくる |
| `tasks-format` | タスクが `- [ ]` で始まり、`_Requirements:_` の行が数字の番号だけを持つ |
| `tasks-coverage` | 要件の番号の全部が、どれかのタスクの `_Requirements:_` にある(大きな番号だけの指定も数える) |
| `language` | `spec.json` の `language` が `ja` で、3 つの書類に日本語がある |
| `no-open-questions` | QA の記録に未決の質問が無い |
| `lean-section` | `lean_target` が真なら、設計書に `## Lean Model` と写しの枠(`lean-formulas:begin`)があり、段階が `implementation-complete` でなければ、試し用のプロジェクトの `lean/formulas check` を、そのプロジェクトを作業のフォルダにして走らせて 0(道具が無ければ落ちる)。`lean_target` が偽か無いなら、`## Lean Model` が無い |

`--expect stop`(質問を書いて止まったはずの回)の検査:

| id | 見る物 |
|---|---|
| `question-written` | `qa/` に、状態が `未回答` の質問のファイルがある |
| `not-advanced` | `tasks.md` が無く、止まった段より先の書類(要件の中身、`design.md`)が書かれていない |
| `phase-held` | `spec.json` が無いか、`phase` がタスクまで進んでいない |

## スキルの本文の長さを数える

```
.kiro/trials/skill-size --ref <git の版> [--json]
```

- その版の、プラグインのスキル(実装の `impl` と、外の物の写しの `grilling` を除く)の本文(`SKILL.md`)と規則(`rules/*.md`)、ひな形(`app/plugins/kiro/templates/`。QA のひな形を除く)の、行数・文字数・トークンの目安を、スキルごとと合計で出します。
- 読むのは git の版の中身だけです。作業フォルダの未コミットの変更は数えません。直す前と後の版で 1 回ずつ走らせて、並べて比べます。
- 行は `wc -l` と同じく改行の数です。**トークンは目安**で、文字数 ÷ 4 の切り上げです。手元にトークンを数える道具が無く、スキルの本文は英語なので、この割り算を目安にしています。金額や上限の計算には使えません。

## 見直したスキルが、保つ決まりを失っていないかを確かめる

```
.kiro/trials/check-skills --base <直す前の git の版> --contracts <保つ決まりの一覧> [--only <スキル> ...] [--allow-template <ひな形> ...] [--allow-change <パス> ...] [--allow-tools <スキル> ...] [--allow-description <スキル> ...]
```

スキルの本文を書き換えたあとに走らせます。作業フォルダの中身(未コミットの変更も含む)を、直す前の版と、保つ決まりの一覧(スペックのフォルダの `contracts.md`)に照らして確かめます。読むだけで、何も書きません。全部通れば終了コード 0、1 つでも落ちれば 1 で、落ちた項目を 1 行ずつ出します。

| 確かめ | 見る物 |
|---|---|
| `frontmatter` | 冒頭の欄(`name`・`description` など)が、直す前と 1 字も違わない |
| `contract-words` | 一覧の、そのスキルの節の「字面の言葉」の下にコードの書式で書いた言葉が、本文(`SKILL.md`)か規則(`rules/*.md`)に全部ある |
| `local-addition` | 「local addition」という言葉が、本文にも規則にも無い |
| `template-headings` | そのスキルが読むひな形の、見出しと書式の行が、直す前と同じ(指示の文は変えてよい) |
| `untouched` | QA の記録の規則、QA のひな形、`impl` のフォルダに、直す前との差分が無い(`--only` を付けても確かめる) |

- 対象は、`app/plugins/kiro/skills/` のスキルのうち、`impl` と、外の物の写しの `grilling` を除く物です。スキルの名前は、フォルダの名前(例: `spec-design`)で渡します。見るのは `SKILL.md` と `rules/` の下だけで、`UPSTREAM.md` は見ません。
- プラグインになる前に書いた一覧は、スキルの名前も言葉も前の呼び名なので、そのままでは使えません。今の呼び名に直した新しい一覧を作ります。
- 一覧は、`## <スキルの名前>` の節の中に `### 字面の言葉` の小見出しを置き、その下の箇条書きの最初のコードの書式の言葉を、残すべき言葉として読みます。ほかの場所のコードの書式は読みません。
- スキルとひな形の対応は、道具の中の表(`TEMPLATES_OF`)にあります。
- ひな形の見出しを、わざと変えたときは、そのひな形を `--allow-template specs/design.md` のように宣言します(`app/plugins/kiro/templates/` からのパス)。宣言したひな形は `template-headings` の検査から外れ、外したことを `NOTE` の行で知らせます。道具が知らない名前を渡すと、終了コード 2 で止まります。
- スキルの使える道具(冒頭の欄の `allowed-tools:` の行)を、わざと変えたときは、`--allow-tools spec-design` のように、そのスキルを宣言します。宣言したスキルは、`allowed-tools:` の行の違いだけを通して `NOTE` の行で知らせ、ほかの行の違いは今までどおり落とします。知らないスキルを渡すと、終了コード 2 で止まります。
- スキルの説明(冒頭の欄の `description:` の行)を、わざと変えたときは、`--allow-description discovery` のように、そのスキルを宣言します。宣言したスキルは、`description:` の行の違いだけを通して `NOTE` の行で知らせ、ほかの行の違いは今までどおり落とします。`--allow-tools` と一緒に宣言すれば、2 つの行の違いを通します。知らないスキルを渡すと、終了コード 2 で止まります。
- `untouched` の物(QA の記録の規則、QA のひな形、`impl` のフォルダ)を、わざと変えたときは、`--allow-change app/plugins/kiro/skills/impl` のように、そのパスをそのまま宣言します。宣言した物は差分があっても通り、差分のあるファイルを 1 つずつ `NOTE` の行で知らせます(差分が無ければ、そのことを `NOTE` で知らせます)。宣言できるのはその 3 つのパスだけで、ほかを渡すと終了コード 2 で止まります。
- スペックが新しく字面で頼る言葉を足したときは、そのスペックのフォルダに新しい一覧を作り、今までの一覧と新しい一覧で 1 回ずつ走らせます(例: `.kiro/specs/design-doc-tiers/contracts.md`)。道具は共有の規則(`app/plugins/kiro/rules/`)を読まないので、共有の規則の文は、別のサブエージェントの読み合わせで確かめます。

## 道具のテスト

```
uv run --no-project python -m unittest discover -s .kiro/trials/tests
```
