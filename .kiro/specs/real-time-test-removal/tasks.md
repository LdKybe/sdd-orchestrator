# Implementation Plan

始める前に確かめること:

- kiro-plugin-repo-split のタスク 5.2 が済んでいること。sdd の `main` の `.kiro/specs/kiro-plugin-repo-split/cutover.md` に、本番の分の結果があることを見る。無ければ、始めずにスペック管理者に報告する。
- 要件の承認の状態(`spec.json` の `approvals.requirements.approved`)。このタスクは、要件の承認を待たずに書いた(`requirements.md` の「要件の承認について」)。未承認のまま実装を始めるかは、スペック管理者の指示に従う。承認を記録したコミットが無い間は、既存の動きの検査(`kiro-behavior final`)が終了コード 2 になり、最終の検証は終えられない。

このスペックは、試験と決まりの文だけを変える。kiro の本体は変えない。時々落ちる試験を探すために、試験を繰り返し走らせることはしない。

- [ ] 1. 決まりとスキルの文から、実時間を待ってよい場合をなくす
  - 試験の決まりの、終わりの合図を待つ項と、固まったプロセスの例外の項を、設計の「例外は、別の確かめ方に置き換える」にある文に替える。マーカーの文も、同じ所にある文に替える
  - タスクのレビュー(5.6)、最終の検証(G.7)、実装者への指示のひな形の文を、設計の表のとおりに替える。ほかの節は変えない
  - 文面を確かめる試験は書かない(試験の決まりが禁じている)
  - 使えなくするのは、要件の Behavior Removals の D-1 と D-2 だけである
  - 完了の条件: `plugins/kiro/` を `stuck-process`・`stuck process`・`real timeout`・`is allowed`・`is fine` で検索し、見つかった所を読むと、時間について「〜してよい」と書いた文が 1 つも残っていない。`scripts/host test` の trials と lint が通る
  - _Boundary: plugins/kiro/rules/test-rules.md, plugins/kiro/skills/review/SKILL.md, plugins/kiro/skills/validate-impl/SKILL.md, plugins/kiro/skills/impl/templates/implementer-prompt.md_
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2_

- [ ] 2. サーバーの試験を、時間切れを試験の側から起こす形にする
- [ ] 2.1 時間切れを起こす補助を作り、品質検査の道具の試験を書き直す
  - 決めたコマンドのときだけ、プロセスの終わりを待つ処理を時間切れにする補助を作る。最初の出力を合図として待つこと、渡された上限を記録すること、上限が無ければすぐに失敗すること、失敗のときに止まるための 60 秒の上限、試験の終わりの後始末は、設計の「時間切れは、`communicate` だけを替えて起こす」に従う
  - 終わらない道具の役をするスクリプトに、待ちに入る前に合図の 1 行を出させる。動きの説明のコメントも合わせる
  - `test_hung_tool_is_stopped_at_the_timeout` を消し、`test_tool_that_times_out_is_stopped` を書く。偽の道具が時間切れのときに返すのと同じ結果が返ること、渡した上限が設定の秒数であること、道具のプロセスが強制終了されていることを確かめる。マーカー `boundary` を付ける
  - ファイルの説明の、本物の時間切れについての文を直す
  - 消した試験が確かめていた動きを、どの試験で確かめるかを、スペックの `behavior.md` に書く
  - 完了の条件: `test_kiro_boundary_quality_tools.py` の全部が通り、上限の秒数を短い値に替える試験が、このファイルに残っていない
  - _Boundary: plugins/kiro/backend/tests/expired_process.py, plugins/kiro/backend/tests/quality_boundary.py, plugins/kiro/backend/tests/test_kiro_boundary_quality_tools.py, .kiro/specs/real-time-test-removal/behavior.md_
  - _Interfaces: base.spawn_tool_
  - _Requirements: 1.3, 3.1, 3.2_
- [ ] 2.2 既存の動きの検査の試験を書き直す
  - `test_command_that_takes_too_long` を消し、`test_command_that_times_out_is_stopped_with_its_children` を書く。`kiro-behavior tests` が呼び出す関数(`behavior_check.main`)を使って、子プロセスを起動し、自分も終わらずに待ち続けるコマンドを走らせる。そのうえで、2.1 の補助で時間切れを起こす。終了コードとエラーの文、渡した上限、シェルと子プロセスの両方が止まったことを確かめる。両方が止まったことは、設計のとおり、名前付きパイプの読む側に EOF が届くことで確かめる。合図の 1 行は、両方がパイプを開いたあとに出させ、EOF を待つ所には 60 秒の上限を付ける
  - 設定の上限は 1 秒をやめ、ふだんの長さ(60 秒)にする。試験の中で動く git は、本物のまま動かす
  - `test_git_that_takes_too_long` を消し、`test_git_that_times_out_cannot_be_checked` を書く。渡した秒数がそのまま上限になることと、時間切れの理由の文を確かめる
  - `test_time_limit_of_the_real_clock` を消す。同じ動きは `test_kiro_behavior.py` の `test_time_limit` が確かめているので、代わりは足さない
  - 消した 3 個が確かめていた動きを、どの試験で確かめるかを、スペックの `behavior.md` に書く
  - 完了の条件: `test_kiro_boundary_behavior.py` と `test_kiro_behavior.py` の全部が通る。0 秒や 1 秒の上限を使う試験が、`test_kiro_boundary_behavior.py` に残っていない
  - _Boundary: plugins/kiro/backend/tests/test_kiro_boundary_behavior.py, .kiro/specs/real-time-test-removal/behavior.md_
  - _Interfaces: behavior_check.main, behavior_check.git_
  - _Depends: 2.1_
  - _Requirements: 1.2, 1.3, 3.1, 3.2_

- [ ] 3. (P) 画面の試験の待ち時間の上限を、1 か所で決める
  - 上限(20 秒)の定数と、それを付けて `vi.waitFor` を呼ぶ関数を作る。画面の試験の準備のファイルを作り、`findBy` と `waitFor` の上限を同じ定数にする
  - 画面の試験の設定に、web の準備のファイルのあとに読む物として kiro の準備のファイルを足す。また、各試験の前後に走る処理(`afterEach` など)の上限を 30 秒にする。設定のファイルの初めの説明も合わせる
  - `vi.waitFor` を直に呼ぶ 28 か所を、作った関数に替える。5 秒を書いた 2 か所の値は消す
  - 完了の条件: `scripts/host test` の frontend・scripts・lint が通る。`plugins/kiro/frontend` の試験を検索すると、`vi.waitFor` を呼ぶのは、作った関数だけである
  - _Boundary: plugins/kiro/frontend/test/, scripts/vitest.config.ts, plugins/kiro/frontend/pages/qa.test.tsx, plugins/kiro/frontend/pages/spec-actions.test.tsx, plugins/kiro/frontend/components/qa-answers.test.tsx_
  - _Interfaces: kiro の画面の部品_
  - _Requirements: 1.4, 3.1, 3.3_

- [ ] 4. 試験を消しても、品質が下がっていないことを確かめる
  - 本体を変えていないので、ふだんの品質検査では、消した試験が実行していた関数が試されない。設計の「変えていない本体の関数でも、ミューテーションテストの生き残りが無いことを確かめる」にある 5 つの関数を、名前で指定して、ミューテーションテストを走らせる。走らせ方は `plugins/kiro/backend/setup.cfg` の初めのコメントと `.kiro/settings/quality.yaml` に、関数を名前で指定する書き方(`<モジュール>.<鍵>__mutmut_*`)は `plugins/kiro/backend/kiro_spec/quality/adapters/mutmut.py` にある。前の写し `plugins/kiro/backend-mutants/` があれば、先に消す
  - 生き残り(ミューテーションテストが本体をわざと書き換えたのに、どの試験も気づかなかった箇所)が出たら、設計の「Test Interfaces」の表にある関数を呼び出して、その書き換えに気づく試験を足す。除外のコメントと、対象から外す設定は使わない。品質検査の設定も変えない
  - 設計の「実時間を待たずには確かめられない動き」の表が、実装した試験と合っていることを読んで確かめる。合わなければ、直さずにスペック管理者に報告する
  - 完了の条件: 5 つの関数のどれにも、ミューテーションテストが実際に試した書き換えが 1 つ以上あり、生き残りが 0 である。`scripts/host test` の全部と、`kiro-quality check --phase final`(起点は `CLAUDE.md` にある値)が合格する
  - _Boundary: plugins/kiro/backend/tests/_
  - _Interfaces: base.spawn_tool, behavior_tests.run, behavior_check.git, behavior_check.main_
  - _Depends: 1, 2.2, 3_
  - _Requirements: 3.4, 4.1, 4.2, 4.3_
