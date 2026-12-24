# 調査と設計の判断: kiro-plugin-repo-split

確かめた日は 2026-12-23。コードは、ブランチ `agent/role-unit-removal` の内容を調べた。

## Summary
- **Feature**: `kiro-plugin-repo-split`
- **Discovery Scope**: Discovery (pre-requirements)
- **Key Findings**:
  - kiro のサーバーと画面は、Web チャット本体のモジュールと部品を直接使う。別のリポジトリに移すと、これらの使い方について、2 つのリポジトリの間で取り決めが必要になる。
  - kiro のテストは、本体のテスト用の共通コードを使う。sdd-orchestrator だけでテストを走らせるには、この共通コードに代わる物を用意する必要がある。
  - 最近の kiro のコミットのうち約 17% は、本体も同時に変えていた。移したあとは、この種の変更を 2 つのリポジトリで順番に進めることになる。
- 似た仕組みの調査と技術の候補の調査は、このスペックでは行っていない。取り込み方の調査は `plugin-git-install` の `research.md` にある。

## Research Log

### 今のコードのつながり
- **Context**: kiro を移すと、コードのどのつながりが切れて動かなくなるかを調べる。
- **Sources Consulted**: `git grep`・`git log`(ブランチ `agent/role-unit-removal`)
- **Findings**:
  - サーバー: `app/plugins/kiro/backend/` の直下のモジュールが、本体の `chats`・`files`・`project_dirs`・`runs`・`sessions`・`plugin_host`・`push`・`write_watch`・`store` などを読み込む。kiro の規則を実装したパッケージ `kiro_spec/` は、本体のモジュールを読み込まない。
  - 画面: 本体の `@/components/ui/*`・`@/lib/*`・`@/plugin-host/*` などを使う。会話の仕組みとのつなぎは `ScreenHost`(サーバー)と `SpecScreensHost`(画面)の 2 つの型にまとまっている。
  - 試験: サーバーの試験は、本体の `tests.chat_helpers`・`tests.lean_oracle` などを使う。画面の試験は `@/test/*` を使う。
  - 逆向き: 本体のテスト用の共通コード(`app/backend/tests/conftest.py` など)が、kiro の `kiro_spec.files` を読み込む。
  - フォルダの外: `.kiro/settings/quality.yaml`、`.kiro/trials/`、`.claude-plugin/marketplace.json`、`lean/Models/` のうち kiro の規則のモデル、README と steering の説明が kiro を指す。
  - 品質検査や QA の検査のコマンドは、コンテナイメージのビルドのときに PATH の通った場所に置かれる。インストールした kiro のコマンドをどう呼べるようにするかを決める必要がある。
- **Implications**: 規則(`kiro_spec/`)は、そのまま移せる。本体とのつなぎの部分は、`plugin-git-install` が決める「プラグインが使ってよい部品」の範囲に収まるかを確かめる。

### 移す先のリポジトリ
- **Context**: 利用者は sdd-orchestrator という新しいリポジトリを選んだ(Q-01)。
- **Findings**: sdd-orchestrator は、利用者の GitHub アカウントにはまだ見つからない。前に用意された claude-sdd には、古い書類と Lean の道具の写しだけがある。
- **Implications**: 実装を始める前に、利用者がリポジトリを用意する必要がある。

### Viability Check
- **Findings**: 取り込みの仕組みについては `plugin-git-install` の `research.md` に書いた。実現を妨げる問題は見つからなかった。
- **調べていないこと**: 履歴を残したままフォルダを切り出す方法、sdd-orchestrator での試験の自動実行。

## Architecture Pattern Evaluation

設計で書く。

## Design Decisions

設計で書く。

## Risks & Mitigations
- 切り替えの途中で、スペックの承認と質問への回答ができなくなる — インストールした kiro で使えることを本番で確かめてから、組み込みの kiro を外す。
- 組み込みの kiro とインストールした kiro が同時にあり、同じ名前のスキルや画面がぶつかる — `plugin-git-install` の要件で、名前が重なったときの扱いを決める。
- kiro を外したあとの Web チャットのリポジトリで、検査のコマンドが動かなくなる — インストールした kiro のコマンドで動くことを、外す前に確かめる。

## References
- `.kiro/specs/plugin-git-install/research.md` — 取り込み方の調査と点検
- `.kiro/specs/plugin-host/design.md` — 今のプラグインの仕組み

---

# 今のコードとの差(2026-12-23)

承認された要件と、`role-unit-removal` が済んだあとの姿(ブランチ `agent/role-unit-removal` の `f53c57f0`)を比べた。インストールの機能は、`plugin-git-install` の要件の文書を読んで前提にした。その設計はまだ無い。

## 要約

- kiro のプログラムは新しく作る物がほとんど無く、作業の中心は、置き場所の移動と、2 つのリポジトリの間のつながりの整理である。
- Claude Code のプラグインとしての中身と、規則のパッケージ(`kiro_spec/`)は、Web チャット本体に頼らないので、そのまま移せる。
- 画面とサーバーは本体のモジュールを直接使う。sdd-orchestrator だけでテストを走らせる方法が、いちばん大きな課題になる。
- Lean の道具は、今は Web チャットのリポジトリの `lean/` が原本である。原本を sdd-orchestrator に移し、Web チャットに残るモデルを、インストールした kiro の道具で検査できるようにする必要がある。
- 組み込みの kiro とインストールした kiro が同時にある間は、コマンドだけが組み込みの版で動くおそれがある。

## 要件と今ある物の対応

区分: 「無い」は作る必要がある物、「制約」は今の作りから来る制限、「未確認」は設計で調べる物。

| 要件 | 今ある物 | 差 | 区分 |
|---|---|---|---|
| 1.1 全部を持つ | `app/plugins/kiro/`、`.kiro/trials/`、`.claude-plugin/marketplace.json`、`lean/` の道具と kiro の規則のモデル 7 個 | sdd-orchestrator がまだ無い。利用者が用意する | 無い |
| 1.2 修正とテスト | サーバーのテストのファイル 78 個のうち、本体かそのテスト用のコードを直接読み込む物は 29 個。画面のテストは 28 個で、多くが `@/test/*` を使う。pytest・vitest・リンタの設定は本体にある | テストの設定と、本体の代わりになる物が無い | 無い |
| 1.3 名前を変えない | プラグインの名前は `kiro`。リポジトリの名前とは別に決められる | なし | — |
| 2.1 今の仕様 | `.kiro/baseline/` の 5 つの機能 | 移した先で `kiro-baseline check` が通るかを確かめる。スペックの内容を今の仕様に反映するコマンドは、1 つのリポジトリの中でしか動かない | 制約 |
| 2.2 過去のスペック | `.kiro/specs/` | なし(移さずに残す) | — |
| 3.1、3.2 会話で使う | `.claude-plugin/plugin.json` があり、すべての会話に渡している | インストールした場所から渡す部分は `plugin-git-install` が作る | 制約 |
| 3.3 Claude Code | プラグイン一覧のファイル(`.claude-plugin/marketplace.json`)が `./app/plugins/kiro` を指す | sdd-orchestrator の側にプラグイン一覧のファイルを置く。前に登録した人は、登録し直す | 無い |
| 4.1 画面 | 画面は本体のビルドのときに、サーバーは本体の起動のときに、本体と一緒に組み込まれる | 本体のモジュールを、インストールしたプラグインにどう渡すかは `plugin-git-install` の設計で決まる | 未確認 |
| 5.1、5.2 残さない | 下の「外すときに直す所」 | kiro を指す箇所の片づけ | 制約 |
| 5.3 開発で使い続ける | スキルはプラグインから読み込まれる | 検査のコマンドと Lean の道具を、インストールした kiro から使えることを確かめる | 未確認 |
| 6.1、6.2 切り替え | 組み込みの kiro が本番で動いている | 同じ名前の 2 つの kiro の優先順位が決まっていない | 未確認 |

## 調べて分かったこと

### 本体とのつながり

- **サーバー**: `backend/` の直下のモジュールが、本体の 20 個ほどのモジュールを読み込む(`chats`・`clock`・`files`・`runs`・`sessions`・`store`・`project_dirs`・`projects`・`push`・`write_watch`・`background_tasks`・`plugin_host`・`plugin_install_items`・`plugin_install_store`・`plugin_install_manifest`・`notify_tool`・`titles` など)。
- そのうち `retire.py`(古い呼び名のスキルの片づけ)と `owner_migration.py`(担当の記録の移し替え)は、一度だけ実行される移行の処理である。本番で済んだあとなら、移すときに要らなくなる可能性がある。
- **画面**: `@/components/ui/*`・`@/components/markdown`・`@/lib/*`・`@/plugin-host/types` を使う。`app/plugins/README.md` が読み込みを認めていない `@/plugin-host/state`・`registry`・`routes`、`@/router`、`@/routes/root` を使うのは、テストの 2 つのファイルだけである(`chat-panel.test.tsx`・`gate.test.tsx`)。
- **保存データ**: スペックを進めている会話の記録は、本体の `store` を通して保存する。プラグインの置き場が変わっても、同じ保存先を読める必要がある。

### コマンド

- Claude Code は、有効なプラグインの直下の `bin/` を、Bash の道具の `PATH` に加える(v2.1.91 から)。利用者の `PATH` のあとに並ぶ。kiro のコマンドは `bin/` にあるので、インストールした kiro のコマンドも会話の中から名前で呼べる見込みがある。
- 今の組み込みの kiro のコマンドは `/usr/local/bin` にリンクされ、`PATH` で先に見つかる。組み込みの kiro が残っている間は、インストールした kiro のスキルが組み込みの版のコマンドを呼ぶ。フックは、呼び出すコマンドの場所を `${CLAUDE_PLUGIN_ROOT}` で指定しているので、この問題は起きない。
- 会話の外(SSH の端末など)では、`PATH` に入らない。
- `libexec/run-python` は、コンテナイメージの Python(`/opt/app/backend/.venv`)、`uv`、`python3` の順に探す。インストールした場所からでも、Web チャットのコンテナの中では同じ Python で動く。

### Lean

- kiro の規則のモデルは 7 個: `BaselineReflect`・`MutationScope`・`OrchestrationGuard`・`QaAnswer`・`QualityGate`・`SpecAttention`・`SpecHolders`。
- Web チャットのリポジトリに残す、Web チャットの規則のモデルは 10 個: `AgentMessageCard`・`ChatLifecycle`・`PartGroups`・`PluginHost`・`PluginInstall`・`ProjectIsolation`・`PushSubscriptions`・`RoleRemoval`・`SidebarWidth`・`SkillCommand`。サーバーと画面の両方のテストが使う。
- 道具(`check`・`formulas`・`OracleLib.lean`・`tests/`)は `lean/` が原本で、kiro の `lean-tools/` はその写しである。今の `kiro-lean init` は、写しをプロジェクトの `lean/` に置く作りになっている。
- `lean/lakefile.toml` は 2 つに分ける必要がある。`SpecAttention` は、今の既定のビルドの対象(`defaultTargets`)に入っていない。
- コンテナイメージの Lean の版は `lean/lean-toolchain` から取る。このファイルは Web チャットのリポジトリに残す。

### 外すときに直す所

- 本体のテスト: `app/backend/tests/conftest.py`、`tests/fakes/files.py`、`tests/files_contract.py`、`tests/test_files_fixtures.py`、`tests/test_files_memory.py`、`tests/boundary/conftest.py`、`tests/boundary/test_files.py` が `kiro_spec.files` を扱う。`tests/boundary/test_http_frontend.py` は kiro の API を呼ぶ。
- 設定: `.kiro/settings/quality.yaml` の対象 `kiro-spec` と、`backend` の対象のカバレッジの指定。
- コンテナイメージ: `Dockerfile` にある、QA の記録の読み取りに使うライブラリが入っているかを確かめる手順(kiro のための確認)。プラグインのコマンドをリンクする手順は、kiro の名前を書いていないので変えなくてよい。
- 説明: `README.md`・`app/README.md`・`app/plugins/README.md`・`CLAUDE.md`・`.kiro/steering/`・`lean/README.md`。

## 進め方の選択肢

### sdd-orchestrator でのテスト

- **A: Web チャットのリポジトリを取得して、その中で走らせる**: 今のテストをほとんど変えずに済み、本物の本体との組み合わせを確かめられる。sdd-orchestrator だけでは完結せず、取得する版の管理が要る。
- **B: 本体の代わりをするテスト用のコード(フェイク)を sdd-orchestrator に置く**: 単独で速く走る。本体が変わったときに代わりのコードが古くなり、食い違いに気づけない。サーバーのテストのファイル 29 個と、画面のテストの多くを直す必要がある。
- **C: 組み合わせる**: 規則・コマンド・画面の部品は単独で、本体とのつなぎ(`ScreenHost`、`SpecScreensHost`、会話の記録)は、特定の版に固定した本体と一緒に走らせる。テストを 2 つに分ける手間がかかる。

### Web チャットに残る Lean のモデルの検査

- **A: インストールした kiro の道具を直接呼ぶ**: 写しが残らず、要件 5.1 に合う。kiro をインストールしていない環境では、Lean のテストが走らない。
- **B: `kiro-lean init` で写しを置く**: 今の作りのまま使える。Web チャットのリポジトリに道具の写しが残り、要件 5.1 に反する。
- **C: 道具を、使うときに git で管理しない場所へ置く**: リポジトリには残らず、`lake` の設定も今に近い形で済む。置く処理を新しく作る。

### 移す順番

- **A: 一度に移して外す**: 二重の管理が無い。問題が出たときに戻す範囲が大きい。要件 6.2 に合わない。
- **B: 写す → 本番でインストールして確かめる → 外す**: 要件 6.2 のとおり。写してから外すまでの間は、組み込みの kiro を直さない取り決めが要る。

## 作業の量とリスク

- **作業の量**: 多い(S・M・L・XL の 4 段階の L。1〜2 週間に当たる)。新しい機能は少ないが、2 つのリポジトリ、テストの作り直し、Lean の道具の分割、本番での切り替えがある。
- **リスク**: 高い。開発に使っている道具そのものを入れ替えるので、失敗するとスペックを使った開発が止まる。本番で確かめてから外す順番と、組み込みの版に戻せることで抑える。

## 設計への申し送り

- 勧める方向: テストは C、Lean の道具は A か C、移す順番は B。
- `plugin-git-install` の設計に伝えること:
  - kiro が動くために必要な物は、スキル・エージェント・フック・画面・サーバーのほかに、`bin/` のコマンド、起動と終了のときの処理(サーバーの `lifespan`)、保存データの読み書き、書き込みの知らせ(`write_watch`)、端末への通知(`push`)である。
  - 組み込みのプラグインと、同じ名前のインストールしたプラグインが同時にあるときの優先順位を決めてほしい。
- 設計で調べること:
  - 2 つの kiro が同時にある間に、コマンドの版をそろえる方法。
  - `retire.py` と `owner_migration.py` を移すか。
  - git の履歴を残してフォルダを切り出す方法。kiro のフォルダを変えたコミットは 441 件ある。
  - sdd-orchestrator でのテストの自動実行。Web チャットのリポジトリの GitHub Actions は、コンテナイメージのビルドだけに使っている。
  - 今の仕様を移す順番(このスペックの変更を今の仕様に反映してから移すか、移してから反映するか)。

## 参照

- [Add components to a plugin(Claude Code Docs)](https://code.claude.com/docs/en/plugins/components) — プラグインの `bin/`
- [What's new, Week 14(Claude Code Docs)](https://code.claude.com/docs/en/whats-new/2026-w14) — `bin/` が加わった版
- `app/plugins/README.md`(ブランチ `agent/role-unit-removal`) — プラグインが使ってよい物の決まり

---

# 設計のための調査(2026-12-23)

対象は、ブランチ `agent/role-unit-removal` と、`plugin-git-install` の設計(コミット `be363425`)。既存の仕組みを移す仕事なので、軽い調査(light discovery)で済ませた。外部の新しい技術は使わない。

## 試したこと: kiro を別のフォルダに置いて、今のテストを走らせる

一時フォルダに Web チャットのコードを取り出し、`app/plugins/kiro` を外のフォルダへのリンクにして走らせた。

| 試した形 | 結果 |
|---|---|
| サーバーのテスト(Lean を除く 67 ファイル)。リンクだけ | 73 件が失敗、82 件がエラー、2,604 件が通過。ファイルをメモリ上で扱うテスト用のコードが、リンク先のフォルダの読み込みをエラーにする |
| 同じテスト。リンク先のフォルダを、読んでよい場所に加えた | 13 件が失敗、2,746 件が通過 |
| 画面のテスト(32 ファイル)。リンクだけ | 全部のファイルを読み込めない。vitest がリンクをたどって実際の場所に置き換え、その場所にあるテストのファイルを見つけられない |
| 同じテスト。`resolve.preserveSymlinks: true` を加えた | 514 件が全部通過 |
| カバレッジの報告 | リンクではなく、実体のファイルの場所で記録される |

残った 13 件は、どれも置き場所に頼るテストである。

- `test_kiro_boundary_image_step.py`(イメージの手順)
- `test_kiro_claude_plugin.py` の 1 件(プラグインの一覧のファイル)
- `test_kiro_plugin.py` の 3 件(imozuru と同時に使えること、プロジェクトに何も置かないこと)
- `test_kiro_boundary_baseline_formulas.py` の 1 件(リポジトリの `lean/formulas`)
- `test_kiro_boundary_quality_tools.py` の 3 件(oxlint の場所)
- `test_kiro_boundary_sync_installed.py` の 2 件(Lean の道具の写し)
- `test_kiro_qa_yaml_reader.py` の 2 件(リポジトリにある実際の QA の記録)

ミューテーションテストは、設計の点検のときに 1 つのファイルで試し、この形で動いた。試していないこと: Lean の差分テストを、この形で走らせること。設定のファイルを `scripts/` に置いて vitest を走らせること。

## 確かめた事実

- `kiro-lean init` は、無いファイルだけを `lean/` に置く。すでにある `lean-toolchain`・`lakefile.toml`・`README.md` は変えない。動きを変えずに、管理から外した 3 つのファイルを置くのに使える。
- `kiro-baseline check` は、設計の文書に式の写しがあれば、プロジェクトの `lean/formulas` を使う。先に道具を置く必要がある。
- YAML のパッケージの扱いは、このあとの「無ければインストールする動き」で変えた。
- 本体の `pyproject.toml` は、`ruamel.yaml` と `ruamel.yaml.clib` を持つ。本体のコードも imozuru も使っていない。使うのは kiro だけである。
- GitHub Actions は、イメージのビルドだけに使っていて、kiro のコマンドを呼ばない。
- `sdd-orchestrator` は、2026-12-23 の時点で GitHub に見つからない。

## 設計のまとめ(Synthesis)

- **まとめられる物**: Lean の道具を置く方法は、web と sdd で同じにした。どちらも `kiro-lean init` を使い、写しを管理しない。
- **作らずに使う物**: テスト用の共通コード、依存パッケージ、lint の設定は、web の物をそのまま使う。sdd に写しを作らない。
- **やめた物**: 本体の代わりをするテスト用のコード、kiro を `.host/` に写す処理、履歴の切り出し、テストの自動実行。

## リスクと対策
- web のコミットを固定するので、web の変更に sdd が追いつかないことがある — web で「プラグインが使ってよい物」を変えるときは、`host.json` の更新を求める(設計の Revalidation Triggers)。
- 外したあとは、代わりに使える組み込みの kiro が無い — kiro を外した web を本番に反映する前に、kiro を一度更新して、前の版がある状態にしておく。
- kiro のテストが無くなり、web のカバレッジが基準を下回る — 外すタスクの中ではかり、足りなければテストを足す。
- 品質検査は、対象(`targets`)を減らしたことを報告に出さない — 対象のコードがリポジトリから無くなったことを、手で報告に書く。

## 無ければインストールする動き

要件 7 のために、kiro が頼っている物を、コードの import、コマンドの起動、スキルと決まりの文から洗い出した。イメージに入っていて kiro だけが使う物は、Lean、bubblewrap、YAML のパッケージの 3 つだった。

| 物 | 試したこと(`node` ユーザーで実行。管理者の権限なし) | 結果 |
|---|---|---|
| Lean 4.36.0 | elan 4.5.0 を一時フォルダに置き、版を指定してインストールした | 約 37 秒、3.1 GB |
| bubblewrap 0.8.0 | Debian のパッケージから `bwrap` を取り出し、今の動作確認と同じ引数で起動した | 隔離した環境を作れた。使うライブラリは、イメージのほかのパッケージも必要とするので、bubblewrap を外しても残る |
| ruamel.yaml 0.19.1、clib 0.2.15 | `uv pip install --target` で別のフォルダに入れ、そこだけを加えた Python で読み込んだ | 1 秒未満、3.4 MB。C で書かれた読み取り用の拡張モジュールも読み込めた |

- インストールした Lean と bubblewrap だけを使い、イメージの物を `PATH` から外して、今の `lean/check` を全部のモデルに走らせた。すべての検査が通り、終了コード 0 になった。
- 隔離した環境を作る権限(`infra/seccomp`)と、空のフォルダ `/run/user` は、コンテナの中の `node` ユーザーの権限では用意できない。`lake comparator` は `/run/user` が無いと失敗する。
- Debian のふつうの配布元は、古い版を消す。snapshot.debian.org は、同じ中身を SHA-1 のハッシュを含む URL で残している。
- `ruamel` を読み込むのは `kiro_spec/qa_yaml.py` だけである。このファイルが外に見せているのは `load`・`dump` など 6 つだけなので、入口と中身を分ければ、使うときに初めて読み込む形にできる。
- サーバーのコードの読み込みで例外を出すと、`plugin-git-install` は、その版を次の起動から読み込まない。読み込みのときにインストールすると、一時的な通信の失敗で kiro が外れたままになる。
- `plugin-git-install` は、取得した版のフォルダを書き換えないと決めている。そのため、入れた物は別の場所に置く。

## 設計の点検で見つかり、直したこと

別の AI が、設計のとおりの構成を一時フォルダに作って確かめた。

- kiro のモデルを消すと、4 つの機能の `kiro-baseline check` が落ち、反映が終わらない → 同じコミットで、設計の文書から式の写しを外す
- 取り込みより前を起点にすると、`kiro-quality` が今ある関数の大きさで不合格になる → 起点を取り込みのコミットに決めた
- ruff と画面の文の検査は、リンクの先を見ないまま成功する → 場所を直接渡し、0 個なら失敗にする
- `LeanOracle` の `lean_dir` の既定値は、あとから変えられない → kiro のテスト 7 個が場所を渡す
- `kiro-lean init` は、すでにある道具を新しくしない → sdd のテストは毎回置き直す
- web の `test_chats.py` の 1 件が、組み込みのプラグインが kiro であることを確かめている → 見本のプラグインを使う
