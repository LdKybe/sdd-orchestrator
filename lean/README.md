# Lean のモデル

機能の規則を Lean で書き、守るべき条件を証明し、実装(Python のバックエンドか、TypeScript の画面)と同じ入力を流して比べる(差分テスト)ための Lake のプロジェクト。本番のアプリ(`app/backend/app/`、`app/frontend/src/`)は Lean に頼らない。テストと検査だけが使う。

| モデル | 題材 | 説明 |
|---|---|---|
| `Models/QaAnswer` | QA の回答の保存(状況・版・選択・経緯、版を確かめる書き込み) | `Models/QaAnswer/README.md` |
| `Models/PartGroups` | 返事の部品のまとめ方(本文で区切った連なりをまとめの行にする、まとめの行の数えとエラー) | `Models/PartGroups/README.md` |
| `Models/AgentMessageCard` | エージェントからのメッセージのカード(道具が本文と短い報告を受け付けるか断るかの判定と相手に届く物、短い報告の無い前のメッセージで閉じたカードに出す本文の頭) | `Models/AgentMessageCard/README.md` |
| `Models/OrchestrationGuard` | 統括の役ごとの道具の制限(呼んだ側・道具の種類・書き換える場所から、通すか断るかを決める規則)。実装は `app/plugins/kiro/backend/kiro_spec/guard.py` | `Models/OrchestrationGuard/README.md` |
| `Models/SpecAttention` | 利用者の操作を待つスペック(承認待ち・回答待ちの判定、画面からの承認・修正の依頼・アーカイブ、QA の一覧の並び、端末への通知を出すかどうか、会話の QA のボタンが開く QA)。実装は `app/plugins/kiro/backend/kiro_spec/attention.py` | `Models/SpecAttention/README.md` |
| `Models/ChatLifecycle` | 会話の開始・続きの送信・アーカイブ・一覧へ戻す・削除と、作業用フォルダの片づけ。実装は `app/backend/app/chats.py` | `Models/ChatLifecycle/README.md` |
| `Models/RoleRemoval` | ロールから始めた会話を、ロールなしの会話の表へ移す規則。実装は `app/backend/app/role_removal.py` | `Models/RoleRemoval/README.md` |
| `Models/ProjectIsolation` | 別のプロジェクトを読み書きさせない規則(場所の見分けと、道具を使う前の判定)。実装は `app/backend/app/project_isolation.py` | `Models/ProjectIsolation/README.md` |
| `Models/SpecHolders` | スペックを進めている会話の記録と引き継ぎ、スペック一覧の行、仕事の記録の担当の移し替え。実装は `app/plugins/kiro/backend/kiro_spec/holders.py` | `Models/SpecHolders/README.md` |
| `Models/QualityGate` | 品質の確かめ(設定と、道具ではかった結果から決まる検証の合否と不合格の理由、基準を緩めた設定の変更の挙げ方) | `Models/QualityGate/README.md` |
| `Models/SkillCommand` | スキルの呼び出しの表示(Claude Code が残す記録の文を、利用者の送った文に戻す規則) | `Models/SkillCommand/README.md` |
| `Models/ChildSessions` | 子の会話(親と子の関係、だれがどの会話を終了・アーカイブできるか、アーカイブと戻す範囲、報告と合否の届け先)。実装は `app/backend/app/child_rules.py` | `Models/ChildSessions/README.md` |
| `Models/SidebarNesting` | 会話の一覧のネスト表示(終了していない会話と終了した会話の分け方、親の下に付ける行、折りたたみで隠れる行、隠れた会話のマーク)。実装は `app/frontend/src/lib/sidebar-groups.ts` | `Models/SidebarNesting/README.md` |
| `Models/AgentRunLimit` | 同時に動く会話の数の上限と、待ちの列。実装は `app/backend/app/run_limit.py` | `Models/AgentRunLimit/README.md` |
| `Models/BackgroundTasks` | バックグラウンドの作業の表(開始・更新・終了・一覧の知らせでの状態の変わり方と、終わったサブエージェントの再開)。実装は `app/backend/app/background_tasks.py` | `Models/BackgroundTasks/README.md` |
| `Models/ChildStopReport` | 子の会話が返事を終えるときに続けさせるかと、親の会話への知らせ。実装は `app/backend/app/stop_rules.py` | `Models/ChildStopReport/README.md` |
| `Models/WorkRecords` | 仕事の記録(出来事の並びから状態を決める規則)。実装は `app/backend/app/work_model.py` | `Models/WorkRecords/README.md` |
| `Models/PluginVersions` | git からインストールしたプラグインの版(インストール・更新・前の版に戻す・外す操作での記録の変わり方と、組み込みの物とインストールした物のどちらを使うかの規則)。実装は `app/backend/app/plugin_version_rules.py` | `Models/PluginVersions/README.md` |
| `Models/BehaviorKeep` | 既存の動きの確かめ(無くなった要件・テスト・ファイル・消えた行のまとまりの数え方と、行き先と根拠から決まる不合格の理由)。実装は `app/plugins/kiro/backend/kiro_spec/behavior.py` | `Models/BehaviorKeep/README.md` |
| `Models/NotificationHistory` | 通知の履歴(通知を残す、一覧を開いて既読にする、未読の数、続きの読み込み、3 か月を過ぎた通知を外す規則)。実装は `app/backend/app/notification_rules.py` | `Models/NotificationHistory/README.md` |
| `Models/ComposerDraft` | 会話の入力欄の書きかけ(送れなかった文と画像、未読から戻した文と画像の入れ方と、入力欄が出ていない間の受け取り待ち)。実装は `app/frontend/src/lib/composer-drafts.ts` | `Models/ComposerDraft/README.md` |

## 版と置き場

- 版は `lean-toolchain` が正(今は `leanprover/lean4:v4.36.0`)。
- 開発コンテナのイメージは、ビルドのときにこの版を `/opt/elan`(`ELAN_HOME`)に入れる。`lean`・`lake`・`elan` は `/usr/local/bin` から呼べる。`/opt/elan` は root の持ち物で、node は書けない。
- イメージのビルドは、版のディレクトリがあることと `lean --version` がその版を返すことを確かめ、違えば止まる。動作確認(`healthcheck.sh` の `lean` の区切り)も、同じ版で動くことと、node の利用者で bubblewrap が名前空間を作れることを確かめる。
- ビルドの生成物は `.lake/` に出る(git の管理の外)。

## 走らせ方

```sh
# 検査(版の確かめ → lake build --wfail → 危うい書き方の検索 → lake comparator)
cd lean && ./check

# 差分テスト(バックエンドのふだんのテストと一緒に走る)
cd app/backend && uv run pytest ../plugins/kiro/backend/tests/test_kiro_qa_lean.py
# 結果の種類の内訳を見る
cd app/backend && uv run pytest ../plugins/kiro/backend/tests/test_kiro_qa_lean.py --hypothesis-show-statistics

# 画面(TypeScript)の差分テスト(画面のふだんのテスト npm test と一緒に走る)。
# 手助けは app/frontend/src/test/lean-oracle.ts(バックエンドの tests/lean_oracle.py と同じ約束)
cd app/frontend && npx vitest run src/lib/part-groups.lean.test.ts

# 設計書の式の節を、モデルのフォルダから写す・比べる(「設計書への写し」)
lean/formulas sync .kiro/specs/<スペック>/design.md
lean/formulas check .kiro/specs/<スペック>/design.md

# 検査のコマンドと写しの道具のテスト(リポジトリの最上位で)
uv run --no-project python -m unittest discover -s lean/tests
```

`./check` の終了コードは次のとおり。

| 終了コード | 意味 |
|---|---|
| 0 | 全部通った |
| 1 | どれかが落ちた(版のずれ、警告、危うい語、文の食い違い、証明の抜け、許していない公理) |
| 2 | 落ちた物は無いが、サンドボックスつきの比較を走らせていない(`--no-sandbox`、または bubblewrap が使えない)。「通った」と数えない |

差分テストは、足りない物をビルドの前に自分で用意する。`lean/OracleLib.lean` が無ければ `kiro-lean init` で置き、`lake` が無ければ `kiro-lean run` を通してビルドする。

差分テストは、`kiro-lean` も無い・ビルドが失敗する・実行ファイルが答えない、のどれでも失敗する(飛ばさない)。Lean も kiro も入っていない場所(ホストなど)では落ちる。

差分テストのモデルのビルドは、走らせごとに 1 回だけ行う。`lakefile.toml` の全部の `*_oracle` を 1 つの `lake build` でまとめてビルドし、テストのファイルやモデルごとにはビルドしない。

- バックエンド(`tests/lean_oracle.py`): その走らせで最初にモデルを起動するときにビルドし、結果を使い回す。
- 画面(`src/test/lean-oracle.ts`): vitest の globalSetup(`src/test/lean-build.global.ts`)が走らせの初めにビルドし、結果を `startOracle` に渡す。

Lake は別のプロセスのビルドとの重なりを防がない。そこで、どちらもビルドの間は `lean/.lake/test-build.lock` の錠(flock)を持つ。バックエンドと画面のテストを同時に走らせたときは、後の方が先のビルドの終わりを待つ。

食い違いが出ると、入力とモデルの結果と実装の結果を示して失敗する。バックエンドの差分テストでは、Hypothesis が `@reproduce_failure(...)` の指定を出し、その指定をテストの関数に付けると同じ入力で走らせ直せる。画面の差分テストは種を固定した乱数で入力を作るので、走らせ直すと同じ入力になる(失敗の文に入力の JSON が出る)。

## 検査が止める物

- 証明の抜け(`sorry` を `Statements.lean` の外で使う)と、警告(`lake build --wfail`)。
- 危うい書き方: `axiom`・`native_decide`・`unsafe`・`partial`・`implemented_by`・`extern`・`#guard_msgs`・`set_option`。`Defs.lean`・`Statements.lean`・`Proofs.lean` の元の文から探す(コメントや文字列の中の語でも止まる。説明のコメントにもこれらの語を書かない)。
- 条件の文の食い違い: `lake comparator` が、`Statements.lean` の定理と `Proofs.lean` の定理が同じ文であること、文が使う定義の中身まで同じであることを確かめる。
- 許していない公理: `propext`・`Quot.sound`・`Classical.choice` のほかに頼る証明。
- `lake comparator` は bubblewrap のサンドボックスの中で走る。開発コンテナは、そのために seccomp を緩めている(`infra/seccomp/README.md`)。

点検済みの条件の文の書き換えは、機械では止めない(`lean-model-pilot` の QA の Q-02)。条件の文を変えるときは、モデルのフォルダを書き換えられる会話が変え、要件と読み比べて点検し、注記を残す(kiro のプラグインの `rules/lean-model.md` の「Changing conditions」)。

## 説明を書く場所

条件の式と日本語の説明は、機能ごとのモデルのフォルダに 1 回だけ書く。スペックが完了したあとも、正はここに残る。スペックの設計書に載る式と説明は、`lean/formulas` が写した物で、手では書かない。

| 書く物 | 場所 |
|---|---|
| 状態の型と操作の説明 | `Defs.lean` の各宣言の直前の説明のコメント(`/-- … -/`) |
| 条件の日本語の説明 | `Statements.lean` の各定理の直前の説明のコメント。1 行目に意味、要れば 2 行目から式の読み方 |
| モデルの仮定 | モデルの `README.md` の `## 仮定` の節 |
| 証明できなかった条件と代わりのテスト | 名前を `unproved.txt`(1 行に 1 つ)に、代わりに確かめるテストを `README.md` の `## 証明できなかった条件` の節に |

モデルの `README.md` に条件の表は置かない(`Statements.lean` を指す)。要件の番号は、スペックごとの物なのでモデルのフォルダに書かず、設計書の式の節の、写しの枠の外に書く。

## 写せる形

`lean/formulas` は Lean の文を読み解かず、行の形だけで切り出す。次の形に合わないファイルは、理由を示して断る(終了コード 2。何も書き換えない)。

- `Statements.lean`: 条件ごとに、行頭の `/--` で始まる説明のコメント、そのすぐ次の行頭の `theorem <名前>`、行がちょうど `  sorry`(空白 2 つ)の行で終わる。式は `theorem` の行から `sorry` の前の行まで(終わりの `:= by` は写さない)。行頭の `theorem` の数と、切り出せた条件の数が同じであること。
- `Defs.lean`: 宣言を空行で区切る。行頭の `structure`・`inductive` の塊が状態の定義、行頭の `def` の塊が操作。どちらも直前に説明のコメントを持つ。塊の中に空行を入れない。
- `README.md`: `## 仮定` の節がある(見出しはちょうどこの形)。`unproved.txt` に名前があるときは `## 証明できなかった条件` の節もある。

## 設計書への写し

設計書の式の節(`## Lean Model`)の中の、次の枠の中を `lean/formulas` が書く。枠の外(条件と要件の番号の対応の表など)は手で書き、道具は書き換えない。

```
<!-- lean-formulas:begin model=<名前> -->
<!-- lean-formulas:end -->
```

| 呼び方 | すること | 終了コード |
|---|---|---|
| `lean/formulas render <名前>` | 枠の中身(写しであることと正の場所、状態の定義、操作、条件、証明できなかった条件、仮定)を出す。証明の中身は出さない | 0 / 2 |
| `lean/formulas sync <設計書>` | 設計書の全部の枠を書き直す。2 回続けても 2 回目は何も変えない | 0 / 2 |
| `lean/formulas check <設計書>` | 枠の中を作り直して比べ、違う条件・定義・節の名前を示す | 0 同じ / 1 違う / 2 |
| `lean/formulas diff <名前> --base <git の版>` | その版と今のモデルの、状態の定義と条件を名前ごとに「文が変わった」「説明だけ変わった」「足した」「消した」に分ける。操作と証明は比べない | 0 変わりなし / 1 変わりあり / 2 |
| `lean/formulas count <名前>` | 条件の数と、証明できなかった数 | 0 / 2 |

終了コード 2 は、写せる形でない、ファイルや枠が無い、枠が閉じていない、版が読めない。理由は標準エラーに出る。

## 確かめる範囲と確かめない範囲

- **証明が確かめる**: モデル(`Defs.lean`)が条件(`Statements.lean`)を満たすこと。
- **差分テストが確かめる**: 作った入力の範囲で、実装がモデルと同じ結果を返すこと。
- **確かめない**: モデルの仮定の外(モデルごとの `README.md` の「仮定」。ファイルの失敗、同時の書き込み、文字の正規化など)。作った入力に出なかった値。条件の文が利用者の意図を言い表しているか(モデルを書いたエージェントが要件と読み比べ、利用者は完了の報告で読む)。

## 版の上げ方

版は、利用者が頼んだときだけ上げる(エージェントが自分の判断で上げない)。

1. `lean-toolchain` の版を変える。
2. 開発コンテナで `cd lean && lake update` を走らせ、`lake-manifest.json` を更新する(依存は今は無い)。
3. `./check` と差分テストを通す。証明が新しい版で通らなければ直す。
4. イメージのビルドを頼む(`scripts/deploy build`)。ビルドが新しい版を入れて確かめる。プレビューで動作確認と `./check` を通してから promote する。

## モデルを足す手順

Lean の対象のスペックでは、設計の段階で 1〜6 を書き、タスクで 7 を書く(kiro のプラグインの `rules/lean-model.md`)。条件は利用者の承認を受けず、モデルを書いたエージェントが要件と読み比べて点検する。実装者の役は `lean/Models` を書き換えられないので、テストから呼ぶ入口まで設計で書いてコミットしておく。

**設計で書く物**

1. `Models/<名前>/` に 3 つのファイルを、「写せる形」と「説明を書く場所」のとおりに置く。
   - `Defs.lean`: 状態の型と操作。各宣言に説明のコメント。
   - `Statements.lean`: 条件の文と説明のコメント。本体は `sorry`。
   - `Proofs.lean`: 同じ名前・同じ文の定理と証明。
2. `Models/<名前>/README.md` に、ファイルの一覧、`## 仮定`、要れば `## 証明できなかった条件` を書く。証明できなかった条件は文から外さず、`unproved.txt` に入れる。
3. `Oracle.lean`: JSON との変換と操作の入口。`OracleLib.run` に、操作を扱う関数を渡す(`{"op":"reset"}` は `OracleLib` が扱う)。最後に `def main : IO Unit := OracleLib.run <初めの状態> <扱う関数>`。
4. `lakefile.toml` に足す。
   - 定義・証明のライブラリ(`roots = ["Models.<名前>.Defs", "Models.<名前>.Proofs", "Models.<名前>.Oracle"]`)を `defaultTargets` に入れる。
   - 文のライブラリ(`roots = ["Models.<名前>.Statements"]`)は既定の対象に入れない(本体が `sorry` なので)。
   - 実行ファイル(`[[lean_exe]]`、`name = "<名前の小文字>_oracle"`、`root = "Models.<名前>.Oracle"`)。
5. `./check` を通す(終了コード 0)。設計書の `## Lean Model` に枠を置き、`lean/formulas sync` で写す。
6. 条件の 1 つずつを、受け持つ要件と読み比べ、結果をスペックの `research.md` に残す。合わなければモデルを直して 5 に戻る。モデルのフォルダと `lakefile.toml` をコミットする。

**タスクで書く物**

7. 差分テストを、実装の言語に合わせて書く。部品は書き換えない。`./check`・`lean/formulas check`・差分テストを通す。
   - バックエンド(Python): `app/backend/tests/test_<名前>_lean.py` に書く。`tests/lean_oracle.py` の `session_oracle("<名前の小文字>")` で、セッションに 1 回だけ実行ファイルを起動する fixture を作り、`call(op, ...)` と `reset()` で動かす。
   - 画面(TypeScript): `app/frontend/src/**/<対象>.lean.test.ts` に書く。先頭に `// @vitest-environment node` を置き、`src/test/lean-oracle.ts` の `startOracle("<名前の小文字>")`(実行ファイルの名前から `_oracle` を除いた物。バックエンドの `session_oracle` と同じ)を `beforeAll` で 1 回だけ起動し(ビルドの済むのを待つことがあるので時間切れを長めにとる)、`call(op, args)` と `reset()` で動かし、`afterAll` で `close()` する。失敗は理由つきの `LeanOracleError`。例は `src/lib/part-groups.lean.test.ts`。

Lean は囲まない日本語を名前として読まないので、日本語の名前は `«未回答»` のように «» で囲む。
