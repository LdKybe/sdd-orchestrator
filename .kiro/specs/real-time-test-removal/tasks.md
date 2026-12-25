# Implementation Plan

始める前に確かめること:

- `origin/main` を、このブランチに取り込んであること。取り込んだ試験の中に、本物の時間切れに頼る試験や、待ち時間の上限が短すぎる試験が、新しく加わっていないかを、検索し、コードを読んで確かめる。加わっていれば、スペック管理者に報告する。

kiro-plugin-repo-split のタスク 5.2 の結果は、待たなくてよい。このスペックの変更は、まだ `main` に入れないので、利用者がインストールする版には混ざらないからである。

始めたあとに守ること:

- `main` に入れるのは、kiro-plugin-repo-split のタスク 7 と、web の試験の直し(web の `main` に入ること)の、両方が済んだあとにする。それまでは、ブランチ `agent/real-time-test-removal` の上で進める。
- `main` に入れるまでの間に、`origin/main` の kiro に変更が入ったら、取り込み直す。増えた試験を、上と同じやり方で確かめる。kiro の本体が変わっていれば、2.1 の一覧を作り直し、タスク 4 のミューテーションテストを走らせ直す。試験を消したあとの作り直し方は、設計の「実装を始める時期と、`main` に入れる時期」にある。
- ミューテーションテストは、kiro-plugin-repo-split のタスク 5.2 と 7.2 の時間が決まったら、重ならないようにずらす。
- 今の仕様(`.kiro/baseline/`)への反映は、`split_baseline.py finish` が済むまで行わない。

このスペックで変えるのは、試験のコードと、決まりやスキルの文章だけである。kiro の本体は変えないので、タスク 2.2・2.3・4・5 は、今ある動きの試験だけを書くタスク(tests only)、タスク 1・2.1・3 は、動きを変えないタスク(non-behavioral)である。時々落ちる試験を探すために、試験を繰り返し走らせることはしない。

- [x] 1. 決まりとスキルの文から、実時間を待ってよい場合をなくす
  - 試験の決まりの、終わりの合図を待つ項と、固まったプロセスの例外の項を、設計の「例外は、別の確かめ方に置き換える」にある文に替える。マーカーの文も、同じ所にある文に替える
  - タスクのレビュー(5.6)、最終の検証(G.7)、実装者への指示のひな形の文を、設計の表のとおりに替える。ほかの節は変えない
  - 文面を確かめる試験は書かない(試験の決まりが禁じている)
  - 今の仕様 `spec-workflow` の R-35 の 2 と 3 が、どの要件に引き継がれるか(または消えるか)は、スペックの `behavior.md` にもう書いてある。替えた文のために足す物があるときだけ、書き足す
  - このタスクでできなくなることは、要件の Behavior Removals の D-1 と D-2 だけである
  - 完了の条件: `plugins/kiro/` を `stuck-process`・`stuck process`・`real timeout`・`is allowed`・`is fine` で検索し、見つかった所を読むと、時間について「〜してよい」と書いた文が 1 つも残っていない。`scripts/host test` の backend・trials・lint が通る
  - _Boundary: plugins/kiro/rules/test-rules.md, plugins/kiro/skills/review/SKILL.md, plugins/kiro/skills/validate-impl/SKILL.md, plugins/kiro/skills/impl/templates/implementer-prompt.md, .kiro/specs/real-time-test-removal/behavior.md_
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2_
  - _Reviewed: 9270975_

- [x] 2. サーバーの試験を、時間切れを試験の側から起こす形にする
- [x] 2.1 消す試験が実行していた本体の関数の一覧を作る
  - 試験を 1 つも消さないうちに行う。`origin/main` を取り込んだあとの版で作る
  - 消す試験 4 個(`test_hung_tool_is_stopped_at_the_timeout`・`test_command_that_takes_too_long`・`test_git_that_takes_too_long`・`test_time_limit_of_the_real_clock`)だけを走らせてカバレッジを取り、中身が実行された本体の関数を全部、一覧にする。作り方は、設計の「変えていない本体の関数でも、ミューテーションテストの生き残りが無いことを確かめる」に従う
  - 一覧を、ファイル、関数の名前、mutmut に渡す名前の表で、スペックの `mutation-targets.md` に書く
  - 完了の条件: `mutation-targets.md` に、一覧と、作ったときのコミットと、走らせたコマンドが書いてある。一覧には、少なくとも `spawn_tool`・`behavior_tests.run`・`behavior_check.git`・`Runner.left`・`time_limit` が入っている
  - _Boundary: .kiro/specs/real-time-test-removal/mutation-targets.md_
  - _Requirements: 4.2_
  - _Reviewed: d8285bf_
- [x] 2.2 時間切れを起こす補助を作り、品質検査の道具の試験を書き直す
  - 決めたコマンドのときだけ、プロセスの終わりを待つ処理を時間切れにする補助を作る。最初の出力を合図として待つこと、渡された上限を記録すること、上限が無ければすぐに失敗すること、本体がプロセスを止めなかったときに、試験が待ち続けないようにする 60 秒の上限、試験の終わりの後始末は、設計の「時間切れは、`communicate` だけを替えて起こす」に従う
  - 終わらない道具の役をするスクリプトに、待ちに入る前に合図の 1 行を出させる。動きの説明のコメントも合わせる
  - `test_hung_tool_is_stopped_at_the_timeout` を消し、`test_tool_that_times_out_is_stopped` を書く。偽の道具が時間切れのときに返すのと同じ結果が返ること、渡した上限が設定の秒数であること、道具のプロセスが強制終了されていることを確かめる。マーカー `boundary` を付ける
  - 試験のファイルの初めの説明にある、本物の時間切れに触れた文を直す
  - 消した試験が確かめていた動きを、どの試験で確かめるかを、スペックの `behavior.md` に書く
  - 完了の条件: `test_kiro_boundary_quality_tools.py` の全部が通り、上限の秒数を短い値に替える試験が、このファイルに残っていない
  - _Boundary: plugins/kiro/backend/tests/expired_process.py, plugins/kiro/backend/tests/quality_boundary.py, plugins/kiro/backend/tests/test_kiro_boundary_quality_tools.py, .kiro/specs/real-time-test-removal/behavior.md_
  - _Interfaces: base.spawn_tool_
  - _Requirements: 1.3, 3.1, 3.2_
  - _Reviewed: d8285bf_
- [x] 2.3 既存の動きの検査の試験を書き直す
  - `test_command_that_takes_too_long` を消し、`test_command_that_times_out_is_stopped_with_its_children` を書く。`kiro-behavior tests` が呼び出す関数(`behavior_check.main`)を使って、子プロセスを起動し、自分も終わらずに待ち続けるコマンドを走らせる。そのうえで、2.2 の補助で時間切れを起こす。終了コードとエラーの文、渡した上限、シェルと子プロセスの両方が止まったことを確かめる
  - 両方が止まったことは、設計のとおり、名前付きパイプの読む側に EOF(書き込む側がすべて閉じた知らせ)が届くことで確かめる。合図の 1 行は、両方がパイプを開いたあとに出させ、EOF を待つ所には 60 秒の上限を付ける
  - 設定の上限は 1 秒をやめ、ふだんの長さ(60 秒)にする。試験の中で動く git は、本物のまま動かす
  - `test_git_that_takes_too_long` を消し、`test_git_that_times_out_cannot_be_checked` を書く。合図が要るので、出力のある git のコマンド(`git version`)を使う。渡した秒数がそのまま上限になることと、時間切れの理由の文を確かめる
  - `test_time_limit_of_the_real_clock` を消す。同じ動きは `test_kiro_behavior.py` の `test_time_limit` が確かめているので、代わりは足さない
  - 消した 3 個が確かめていた動きを、どの試験で確かめるかを、スペックの `behavior.md` に書く
  - 完了の条件: `test_kiro_boundary_behavior.py` と `test_kiro_behavior.py` の全部が通る。本物の時間切れを起こすための短い上限(0 秒、1 秒など)を使う試験が、`test_kiro_boundary_behavior.py` に残っていない
  - _Boundary: plugins/kiro/backend/tests/test_kiro_boundary_behavior.py, plugins/kiro/backend/tests/expired_process.py, .kiro/specs/real-time-test-removal/behavior.md_
  - _Interfaces: behavior_check.main, behavior_check.git_
  - _Depends: 2.2_
  - _Requirements: 1.2, 1.3, 3.1, 3.2_
  - _Reviewed: d8285bf_

- [x] 3. (P) 画面の試験の待ち時間の上限を、1 か所で決める
  - 上限(20 秒)の定数と、それを付けて `vi.waitFor` を呼ぶ関数を作る。画面の試験の準備のファイルを作り、`findBy` と `waitFor` の上限を同じ定数にする
  - 画面の試験の設定に、web の準備のファイルに続けて、kiro の準備のファイルも読み込むようにする。また、各試験の前後に走る処理(`afterEach` など)の上限を 30 秒にする。設定のファイルの初めの説明も合わせる
  - `vi.waitFor` を直に呼ぶ 28 か所を、作った関数に替える。5 秒を書いた 2 か所の値は消す
  - 完了の条件: `scripts/host test` の frontend・scripts・lint が通る。`plugins/kiro/frontend` の試験を検索すると、`vi.waitFor` を呼ぶのは、作った関数だけである
  - _Boundary: plugins/kiro/frontend/test/, scripts/vitest.config.ts, plugins/kiro/frontend/pages/qa.test.tsx, plugins/kiro/frontend/pages/spec-actions.test.tsx, plugins/kiro/frontend/components/qa-answers.test.tsx_
  - _Interfaces: kiro の画面の部品_
  - _Requirements: 1.4, 3.1, 3.3_
  - _Reviewed: 35418d7_

- [x] 4. 試験を消しても、品質が下がっていないことを確かめる
  - 本体を変えていないので、ふだんの品質検査では、消した試験が実行していた関数が試されない。2.1 の一覧(`mutation-targets.md`)の関数を全部、名前で指定して、ミューテーションテストを走らせる。走らせ方は `plugins/kiro/backend/setup.cfg` の初めのコメントと `.kiro/settings/quality.yaml` に、関数を名前で指定する書き方(`<モジュール>.<鍵>__mutmut_*`。`<鍵>` は、mutmut が関数ごとに付ける名前)は `plugins/kiro/backend/kiro_spec/quality/adapters/mutmut.py` にある。前の写し `plugins/kiro/backend-mutants/` があれば、先に消す
  - 生き残り(ミューテーションテストが本体をわざと書き換えたのに、どの試験も気づかなかった箇所)が出たら、設計の「Test Interfaces」の表にある関数を呼び出して、その書き換えに気づく試験を足す。除外のコメントと、対象から外す設定は使わない。どんな試験でも気づけない書き換えなら、スペック管理者に報告する。品質検査の設定も変えない
  - 設計の「実時間を待たずには確かめられない動き」の表が、実装した試験と合っていることを読んで確かめる。合わなければ、直さずにスペック管理者に報告する
  - 完了の条件: 一覧の全部の関数で、生き残りが 0 で、試験で試されなかった書き換えも無い。数え方は、設計のとおり、品質検査に合わせる。関数ごとの書き換えの数と生き残りの数が、`mutation-targets.md` に書いてある。書き換えの対象が 1 つも無い関数は、そのことが書いてある。`scripts/host test` の全部と、`kiro-quality check --phase final`(起点は `CLAUDE.md` にある値)が合格する
  - _Boundary: plugins/kiro/backend/tests/test_kiro_boundary_quality_tools.py, plugins/kiro/backend/tests/test_kiro_boundary_behavior.py, plugins/kiro/backend/tests/test_kiro_behavior.py, .kiro/specs/real-time-test-removal/mutation-targets.md, .kiro/specs/real-time-test-removal/behavior.md_
  - _Interfaces: base.spawn_tool, behavior_tests.run, behavior_check.git, behavior_check.main_
  - _Depends: 1, 2.3, 3_
  - _Requirements: 3.4, 4.1, 4.2, 4.3_
  - _Reviewed: a38df2e_

- [ ] 5. インストールの試験 2 個を、通信の遅さと機械の遅さに左右されない形にする
  - `test_qa_check_installs_the_packages_and_checks` で、試験が作る仮想環境に `.pth` のファイルと小さなモジュールを置き、本体のインストールの上限を、その環境の Python の中だけで 600 秒に替える。`test_a_child_left_by_a_killed_install_keeps_the_lock` では、`python -c` に渡すコードの中で、`ensure` を呼ぶ前に替える。値は、試験のファイルの 1 つの定数にする。決まりは、設計の「本体の短い上限の中で本物のコマンドを走らせる試験は、試験の中だけ上限を長くする」に従う
  - 1 個目の試験は、終わりに、YAML をどの読み取り方(C の部品を使うかどうか)で読んでいるかを調べるために、Python を起動する。その Python に、本体の上限の値も出力させ、600 秒に替わっていることを確かめる。2 個とも、替える前に今の値を読み、本体が定数の名前を変えたときにエラーになるようにする
  - 2 個目の試験にある、上限の無い待ち(合図を書く所と、ロックを取る所)を、設計の「直すときの決まり」のとおりになくす。今ある確認は、1 つも減らさない
  - 本体のコードと、本体の上限の 15 秒は変えない。本体が 15 秒を渡すことは、`test_kiro_yaml_packages.py` の今ある試験が確かめている。その試験も変えない
  - 試験の書き直しを確かめるときは、このファイルの試験だけを走らせる。ミューテーションテストと `scripts/host test` の全部は、機械に負荷をかける。走らせる前に、毎回スペック管理者に報告し、始めてよいという合図を待つ
  - `mutation-targets.md` の「インストールの試験 2 個が実行する関数」の 68 個だけを、名前で指定してミューテーションテストを走らせる。走らせ方と、生き残りが出たときの扱いは、タスク 4 と同じである。生き残りに気づく試験は、下の `_Interfaces:_` にある関数を同じプロセスの中で呼び出し、その関数を確かめている今ある試験のファイルに書く。`qa-check` を起動する試験は、書き換える前の本体を動かすので、生き残りに気づけない。関数ごとの書き換えの数と生き残りの数を、同じ表に書く。書き換えの対象が無い関数は「なし」と書く
  - `mutation-targets.md` の 2 つの一覧にある全部の関数のミューテーションテストの走らせ直しと、`kiro-quality check` は、このタスクでは行わない。最終の検証で 1 回行う
  - 完了の条件: `test_kiro_boundary_yaml_packages.py` の全部が通る。68 個の関数で、生き残りが 0 で、試験で試されなかった書き換えも無い。関数ごとの書き換えの数と生き残りの数が、`mutation-targets.md` に書いてある。`scripts/host test` の全部が通る。差分に、本体のコード、品質検査の設定、除外のコメントの変更が無い
  - _Boundary: plugins/kiro/backend/tests/test_kiro_boundary_yaml_packages.py, plugins/kiro/backend/tests/(生き残りが出たときに、試験を足すファイル), .kiro/specs/real-time-test-removal/mutation-targets.md_
  - _Interfaces: qa-check, qa_check.main, qa_yaml.load, qa_yaml.reader_in_use, yaml_packages.ensure_
  - _Depends: 4_
  - _Requirements: 3.1, 3.3, 3.4, 4.1, 4.2, 4.3_

## Implementation Notes

- 2.3: GNU の `tail -f` は、出力先のパイプの読む側が閉じると、本体が止めなくても自分で終わる。本体が止めたことを確かめる試験では、子の出力先を、本体が読むパイプから外す。
- 3: vitest は準備のファイル(setupFiles)を、シンボリックリンクの先の場所で読む。`plugins/kiro` の下に置く物は、`scripts/vitest.config.ts` の `server.fs.allow` に入っていないと「Cannot find module」になる。この設定が要ることは設計に書かれていなかったが、必要なので `server.fs.allow` に足した。
- 4: 消した試験だけが使っていた設定の値(上限 1 秒)が 1 つあり、試験を消したことで、その値を使う試験が無くなり、書き換えの生き残りが出た。試験を消すときは、確かめていた動きだけでなく、使っていた値も見る。
