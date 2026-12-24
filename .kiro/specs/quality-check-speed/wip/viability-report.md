# 実現性の確認の報告(サブエージェントの報告のまま)

2026-12-24 に、選んだ案の部品が、インストール済みのソースと文書のとおりに動くかを、案を書いた会話とは別のサブエージェントに確かめさせた。下は、その報告の全文である。重いコマンドは走らせていない(ソースを読む、小さく実行する、まで)。頼んだ 6 つの部品の全部に結果が付いている。

この報告を受けて直す所は、`../research.md` の「Viability Check」と、`STATUS.md` にある。

---

# 品質の計測を速くする案の部品の確かめ(問題だけ)

案の前提のうち 4 つが、ソースと合いません。

- **mutmut**: 名前を渡すと、済んだ書き換えも毎回試し直す(2-1)。
- **StrykerJS**: SIGKILL では、incremental を使っても途中の結果が残らない(4-c1)。
- **スペックの書類**: `.kiro/specs/*/qa/*.yaml` を読むテストがあり、「書類だけなら結果は変わらない」と言えない(6-1)。
- **テストだけの規則**: テストがテストを import する例が 42 ファイルあり、ファイル単位の規則は成り立たない(3-1)。

略記(どれも絶対の道筋の頭):
- `R` = /workspace/.worktrees/agent-web-developer/quality-check-speed
- `M` = R/app/backend/.venv/lib/python3.12/site-packages/mutmut
- `C` = R/app/backend/.venv/lib/python3.12/site-packages/coverage
- `Q` = R/app/plugins/kiro/backend/kiro_spec/quality
- `S` = R/app/frontend/node_modules/@stryker-mutator
- 「残り物」 = 前の実験が残した R/app/backend-mutants(読んだだけ)

## 1. カバレッジ(COVERAGE_CORE=sysmon)
数字が変わる問題は見つかりませんでした。設定ファイルは無く、プラグイン・dynamic contexts・分岐・greenlet 系の指定もありません(Python 3.12.16。ソースと grep)。注意は 3 つです。

- **1-1 黙って元に戻る**: 使えない条件(分岐、dynamic contexts、greenlet 系)に当たると、警告だけ出して既定の測り方に戻る。数字は変わらないが、速さが黙って失われ、結果の JSON からはどちらで測ったか分からない。根拠: `C/core.py`:71-95。ソースを読んだ。
- **1-2 2 つの対象に同じ env が要る**: 同じ起動を 1 度にまとめる鍵は、env を含む設定の全体。backend と kiro-spec の片方だけに付けると、テストの全件が 2 回走る。根拠: `Q/runner.py`:107-112。ソースを読んだ。
- **1-3 子プロセスに引き継がれる**: 環境変数は、テストが起動する子プロセスにも渡る。本物のカバレッジを子で走らせる試験(R/app/plugins/kiro/backend/tests/test_kiro_boundary_quality_tools.py:28)も sysmon になる。行だけなので害は無いと見るが、実行していない(推測)。
- mutmut は困らない。カバレッジを使うのは `mutate_only_covered_lines` のときだけで(`M/__main__.py`:223-227)、既定は False、どちらの設定にも無い。

## 2. mutmut の結果のフォルダを残す
- **2-1 (a)(e) 名前を渡すと、済んだ書き換えも全部試し直す**。
  - 結果を残すのは、名前が無いときだけ(`if not mutant_names and result is not None: continue`、`M/__main__.py`:1278-1280)。ソースを読んだ。
  - 173 秒が 10 秒になったのは、準備(生成と対応の記録)を飛ばした分で、31 個は試し直している。
  - 途切れたあとに省けるのは準備の約 160 秒だけ。58 分の計測が 50 分で止まれば、50 分をやり直す。
  - 続きから走らせるなら、`.meta` で結果が null の名前だけを渡すか、名前を小分けにして起動する必要がある。ただし 2-5 に注意。
  - 名前に入らない書き換えの結果は保たれる(`.meta` を丸ごと読んで書き戻す。同 1128-1141)。
- **2-2 (a) 準備の途中で止まると、いまのコードでも詰まる**。
  - mutmut はフォルダを先に作り(同 1204)、`mutmut-stats.json` は対応の記録が終わってから初めて書く(同 439)。
  - その間(約 2〜3 分)に止まると、`_cleared` が「mutmut のフォルダではない」と見て、消さずに「確かめられなかった」を返し続ける(`Q/adapters/mutmut.py`:109-119)。手で消すまで直らない。ソースを読んだ。
- **2-3 (a) 壊れた `.meta` は直らない**。
  - `.meta` は、書き換え 1 個の結果ごとに、ファイル全体を直に書き直す(`M/mutation/data.py`:151-152、`M/__main__.py`:1141)。conversations.py の `.meta` は 791 KB で 3,433 個分ある(残り物を測った)ので、SIGKILL が書き込みに当たるのは珍しくない。
  - 壊れた `.meta` は「前の状態なし」として読む(data.py:132-140)。生成は、更新時刻の比べ(`M/__main__.py`:233-246)で「変わっていない」として飛ばすので、作り直されない。
  - つなぎは読めずに「確かめられなかった」を返す。済んだ結果として読むことは無いが、フォルダを消すまで続く。
  - 同じ回に、そのモジュールの対応の記録を `mutmut-stats.json` から消して保存する(同 442-457, 886-889)。対応の記録を部品 3 に使うなら、漏れになる。ソースを読んだ。
- **2-4 (a) 生成の途中で止まった写しも、作り直されない**。書きかけのソースの写し(同 253-255)も、同じ更新時刻の比べで「変わっていない」になる。準備の試験が落ちて止まるはず(推測)。残したフォルダで失敗したら、消して 1 度やり直す手当てが要る。
- **2-5 (a) 止められる間際の結果が「気づいた」になりうる**。
  - ワーカーが外から SIGKILL されると、親は終了コード -9 を結果に書く(`M/workers/isolation.py`:961-966)。つなぎは -9 を killed に読む(`Q/adapters/mutmut.py`:41-42)。
  - 名前を渡して全部を試し直す間は上書きされる。null だけを続きから走らせる形にすると、これが残る。OOM でワーカーだけが殺される場合は確実に起きる。コンテナの停止で親より先に子が死ぬかどうかは推測。
  - つなぎは終了コードを見ない(同 69-79)。残したフォルダで mutmut が準備の段で止まる(素の試験が落ちると exit 1。`M/__main__.py`:1241-1245)と、前の回の `.meta` を今回の結果として読む。「走らなかったときに古い結果を読まない」(同 110-111 のコメント)が無くなる。ソースを読んだ。
- **2-6 (b) 入力が同じでも古い物が残る場合が 1 つある**。
  - mutmut の写しは、消えたファイルを消さない(`M/utils/file_utils.py`:57 は在れば飛ばす、80 は上書きだけ)。
  - 手で `mutmut run` を走らせると、同じフォルダ(pyproject の mutants_dir)に別の中身のテストが写る。そのあと元に戻して「入力が同じ」と判断すると、もう無いテストのファイルが写しに残り、集められて、書き換えに気づく。research.md では、手での実行が 9 件で 208 分ある。ソースを読んだ。
  - 入力が同じなのに全部やり直す条件は、`mutmut-stats.json` が壊れたとき(対応の記録を取り直す。結果は残る)だけだった。
- **2-7 (c) テストだけを変えたときの mutmut の動き**(ソースを読んだ。残り物の `test_file_hashes` は 128 件で、補助のファイルは 0 件)。
  - ハッシュを取るのは、テストのあるファイルと、その上の conftest.py だけ(`M/__main__.py`:561-570)。
  - 変えたテストのファイル: その試験が前に動かしていた関数の、全部の結果を消す(同 583-603)。
  - 足したファイル: 新しい試験が動かす関数の、見逃しと「試験なし」だけを消す(同 606-627)。
  - conftest.py: 警告だけで、結果は残す(同 751, 812-825)。
  - 補助の .py と、テストが import する別のテストのファイル: 何も見ない(git での検出も .py を外す。同 664-674)。
- **2-8 (d) 対応の記録が取る物と取らない物**(ソースを読んだ。残り物は 1,058 関数で、書き換えのある関数の全部)。
  - 取る物: 書き換えのある関数に、同じプロセスの中で入ったこと。試験 1 件の準備と本体の間の分を、その試験に付ける(`M/runners/harness.py`:179-183)。
  - 取らない物:
    - 子プロセスで動いた分(`M/stats.py`:163-175)。
    - import と収集のときの呼び出し(harness.py:167-172)。
    - 関数の外の文と、デコレータ付きの関数(staticmethod・classmethod のほか。`M/mutation/file_mutation.py`:425-431)。
  - fixture の後片付けで呼んだ分は、次の試験に付く(一時フォルダで小さく実行した)。
  - 書き換えごとに走るのは、対応にある試験だけ(`M/__main__.py`:1273, 1303)。
- **2-9 残したフォルダと新しいフォルダで、結果が変わりうる**(推測)。ワーカーは親から fork する。新しいフォルダでは、親がテストの全件を自分の中で走らせたあと(`M/workers/isolation.py`:991-993, 925)。残したフォルダでは、収集と一部の試験だけのあと。親に残る状態が違う。仕組みはソースで確かめたが、実際に結果が変わる例は見ていない。

## 3. テストだけを直したあとの持ち越しの規則
「気づいた」のまま持ち越してしまう場合を挙げます。

- **3-1 テストがテストを import している**。
  - backend と plugins で 42 ファイル。`tests.test_conversations` を 19、`tests.test_chats` を 9、`test_kiro_api` を 7 ファイルが import する(grep)。fixture の import もある(R/app/backend/tests/test_runs.py:34)。
  - test_conversations.py を弱めると、変わっていない test_runs.py などの試験の動きが変わる。ファイル単位の規則でも、mutmut のハッシュでも見えない。
  - test_conversations.py は、12-18 以降に tests を触った 268 コミットのうち 40 で変わっている(git log)。
  - 機械的に見分けるには、テストの置き場の全部に対する import の走査が要る。`importlib`、`pytest_plugins`、道筋で読むデータは、走査では拾えない。
- **3-2 共通の部品が、対象のフォルダの外にある**。
  - kiro-spec の mutmut は、`--confcutdir=../..` と PYTHONPATH で、実物の R/app/plugins/conftest.py、R/app/backend/tests/**、R/app/backend/app/** を読む(R/app/plugins/kiro/backend/setup.cfg、R/.kiro/settings/quality.yaml)。
  - kiro のテスト 2 本は、`tests.test_conversations` を import する(test_kiro_boundary_previous_start.py:20、test_kiro_prompt.py:13)。backend のテストだけの変更が、kiro-spec の結果を変える。
- **3-3 データのファイルは対応に載らない**。`tests/golden/*.json`、`plugin_fixtures/**`、`.kiro/specs/*/qa/*.yaml` を読む試験がある。変わったら、全部を試し直す側に入れる必要がある。
- **3-4 (ii) は、変える前の対応で取る必要がある**。変えたあとの対応だけで決めると、削った・skip にした・名前を変えた試験が動かしていた関数を拾えない。消したファイルも「変わったファイル」に数える。mutmut は、名前を先に渡すので、新しい対応を見てから範囲を決めることを 1 回の起動ではできない。残り物の対応の記録は、backend で 27.6 MB ある。
- **3-5 時間切れと乱数の結果が、合格の側に固まる**。
  - mutmut の時間切れは、壁時計の(見積もり + 1 秒)× 15 で SIGXCPU を送る(`M/workers/isolation.py`:950-951)。つなぎは「気づいた」に数える(`Q/runner.py`:51-52)。
  - derandomize の無い hypothesis の試験もある(R/app/plugins/kiro/backend/tests/test_kiro_baseline_lean.py:282)。
  - 規則は見逃しだけを試し直すので、回ごとに変わる結果は、1 度「気づいた」になると戻らない。負荷(7〜33)の下の時間切れが当たる。StrykerJS の Timeout も同じ(4-b2)。
- **3-6 fork で、変えたテストの残した状態が全部のワーカーに渡る**(推測)。2-9 と同じ仕組みで、(ii) の外の関数にも届く。brief の「ほかのテストの動きを変える」より道筋が広い。頻度は見積もれなかった。
- **3-7 試験が落ちていても合格になりうる**。全部を走らせれば、落ちる試験は道具の素の走らせで止まる。試し直す関数が無いと、道具を起動しない。カバレッジの側は終了コードを見ない(`Q/adapters/base.py`:206-223)。
- **3-8 (ii) は広い**(問題ではなく見込み)。残り物の対応では、主なテストのファイル 1 つが、1,058 関数のうち 425〜524 に結び付く。1 つのファイルだけに結び付く関数は 67。
- **StrykerJS の側**(ソースと、前の実験の報告を読んだ):
  - **3-9 静的な書き換え**: 気づいた試験が `coveredBy` に入らない。実物では、`sidebar-width.ts` 16 行目が `coveredBy` は images.test.tsx、`killedBy` は sidebar.test.tsx。気づいた試験を弱めても試し直されない。`static: true` は、テストが 1 つでも変わったら試し直す側がよい。根拠: `S/core/dist/src/mutants/mutant-test-planner.js`:56, 91-99。
  - **3-10 Timeout**: `killedBy` が無い。上限は、その回の素の走らせの時間から決まる。
  - **3-11 RuntimeError・CompileError**: 規則に扱いが無い(`Q/runner.py`:54-62)。テストを直すと Survived になりうる。
  - **3-12 補助のファイル**: テストがテストを import する例は 0 件。79 個のうち 56 個が `@/test/*` を import する。R/app/frontend/src/sw.test.ts は `../public/sw.js` を readFileSync で読むので、import の走査で拾えない。

## 4. StrykerJS 10.1.1
- **a1 テストの ID は回ごとの通し番号**: `coveredBy`・`killedBy` はファイル名ではない(`S/core/dist/src/reporters/mutation-test-report-helper.js`:155-160。実物は `"252"`)。保存の前に、`testFiles` でファイル名に直す必要がある。`testFiles` にファイル名は入る。
- **a2 静的な書き換え**: 3-9 のとおり。走るのは、そのファイルに related な全部の試験。
- **a3 `killedBy` は最初に落ちた 1 件だけ**(bail)。載っていない試験でも気づける。
- **a4 載るのは、その回に走った試験だけ**: `--mutate` のファイルに vitest の related で関わる試験に限る。`vitest.stryker.config.ts` の exclude の 5 本と、プラグインの試験は載らない。
- **b1 行だけではつなげない**: ID は、範囲に入った書き換えだけに 0 から振る(全体の 12 番が、範囲では 0 番。Instrumenter を小さく実行)。範囲の外は報告に載らない。同じ行に、同じ mutatorName・同じ replacement の物が複数ある。いまのつなぎは行しか持たない(`Q/adapters/stryker.py`:124-131)。書き換えの単位でつなぐなら列が要る。関数の単位なら行で足りる。
- **b2 Timeout は回によって変わる**: research.md 298 行の「時間切れの疑いは見逃しに数える」は、StrykerJS の Timeout には当たらない(`Q/adapters/stryker.py`:38)。
- **c1 SIGKILL では何も残らない**: JSON の報告は終わりに 1 度だけ書く。incremental ファイルは、終わりと SIGABRT・SIGINT・SIGHUP・SIGTERM のときだけ書く(`S/core/dist/src/unexpected-exit-handler.js`:2, 12-31、helper:40-48, 117-126)。「済んだ分を残す」の最小の単位は、起動 1 回になる。ソースを読んだ。
- **c2 incremental ファイルは直に書く**(helper:127-132)。途中で殺されると壊れた JSON が残り、次の回は例外で止まる(`S/core/dist/src/fs/project-reader.js`:263-306)。
- **c3 incremental が比べる物は狭い**: 書き換えのあるファイルの本文、テストのファイルの本文と位置、書き換えごとのカバレッジだけ(`S/core/dist/src/mutants/incremental-differ.js`:181-238, 265-296)。設定、依存、setupFiles、補助は見ない。どの入力の物かも記録しない。入力のハッシュとの対応は呼ぶ側が持ち、走らせる前に書く必要がある。
- **c4 範囲の外の前の結果が、今回の報告に載る**: `--mutate` の範囲が前回と違うと、前の状態のまま載る(同 130-158。`--force` でも)。つなぎの「報告は今回走らせた物」の前提と、`_made_none` の数合わせ(`Q/adapters/stryker.py`:141-152)が崩れる。
- **不具合 6119**: 生き残った静的な書き換えが使い回される件は、10.1.1 に当たる(incremental-differ.js:288-323。issue は open。 https://github.com/stryker-mutator/stryker-js/issues/6119 )。見逃しを自分で試し直す形なら踏まない。6210 は直っている。

## 5. 結果の保存の場所
git の操作で消えることは無い。一時のリポジトリで小さく実行し、gc --prune=now、worktree の追加・削除・prune、pack-refs のあとも残ることを確かめた。clone には写らない。共有の場所は /workspace/agent-web-developer/.git で、ext4。worktree ごとの場所(`.git/worktrees/<名前>`)に置くと、worktree の削除で消える。

- **5-1 いまのコマンドは、作業フォルダの変更を見ない**。範囲と関数の表は、コミット済みの base..head から作る(`Q/diff.py`:3)。道具は作業フォルダに対して走る。`--head` に、いまの HEAD と違うコミットも渡せる(`Q/cli.py`:40)。
  - 鍵を HEAD の木のハッシュで取ると、はかった中身と違う物に結び付く。鍵は、入力の範囲の作業フォルダの実物から取る(追跡済みと、無視されていない未追跡。バイト列と実行ビット)。
  - カバレッジは 5〜8 分、作業フォルダを直に読む。はかる前とあとでハッシュを取り、同じときだけ保存する必要がある。
- **5-2 .gitignore された物は、worktree ごとに別**。`.venv` と `node_modules` は実体のフォルダ(ls)。
  - `uv run` は uv.lock に合わせ直すが、`npx` は合わせない。node_modules の中身は、`node_modules/.package-lock.json`(在る)で代える。
  - ほかに `lean/.lake`(試験がビルドする)、`.hypothesis`(前に落ちた例を先に試す)、リポジトリの外の道具(uv、node、lake、Python の小さい版)がある。
- **5-3 コマンド自身のコードも入力**。backend と frontend の結果は、`Q/` のコード(状態の表、範囲の規則)で変わる。このスペック自身が `Q/` を直す。ミューテーションテストと関数の大きさの結果は base にも依る。鍵に範囲を入れるか、関数の単位で持つ必要がある。
- **5-4 同時の書き込み**。
  - 一時ファイルと rename で書く。結果は回ごとに変わりうるので、同じ鍵に別の結果が書かれる。先に書いた方を残すかどうかを決める必要がある。
  - 「走っている間は待つ」の錠は、pid のファイルにすると、SIGKILL のあとに残って待ち続ける。flock のように、プロセスが死ぬと外れる物が要る。
- **5-5 たまり続ける**。git は掃除しない。対応の記録をそのまま置くと、1 件で 27.6 MB(backend)と 10.5 MB(kiro-spec)。
- **5-6 エージェントが書ける**。`.git` は、合否を受ける側のエージェントも書ける場所。「書くのはコマンドだけ」は、仕組みでは守れない。使い回した計測を結果に載せる案は、この点で要る。

## 6. 入力の範囲
- **6-1 「スペックの書類だけなら変わらない」とは言えない**。
  - R/app/plugins/kiro/backend/tests/test_kiro_qa_yaml_reader.py:14-15 が、実物の `.kiro/specs/*/qa/*.yaml`(いま 688 個)を glob で読む。
  - 91-94 行は、100 個以上あることを確かめて、全部を通す。218-222 行は、種を固定した乱数で選んで崩す。
  - 数と中身で、kiro-spec の `qa_yaml.py` のカバレッジと書き換えの入力が変わる。mutmut の選択にも入っている。結果が実際にどれだけ動くかは、測っていない。
  - `qa/*.yaml` を除けば、`.kiro/` の実物(specs、baseline、steering、settings)を読むテストは見つからなかった(grep と読み)。
- **6-2 対象どうしが読み合っている**。
  - backend → `lean/`、`app/plugins/**`(本体の import で実物のプラグインを読む)、`healthcheck.sh`、`image/bin/image-build`。
  - kiro-spec → `app/backend/tests/**` と `app/backend/app/**`、`lean/`、`Dockerfile`、`.claude-plugin/marketplace.json`、`app/frontend/node_modules/.bin/oxlint`。
  - frontend → `lean/`、`app/backend/tests/golden/{summary,replay}.json`、`app/plugins/*/plugin.json`。
  - frontend のカバレッジは、`app/plugins/*/frontend/**` のテスト(36 本)が動かす分に左右される。
- **6-3 git と環境に依る試験**。R/app/backend/tests/boundary/test_git_previous_roles.py:26 は、実物のリポジトリで `git archive 979c088c` を呼ぶ。浅い clone では落ちる。`SUMMARY_GOLDEN_UPDATE`・`REPLAY_GOLDEN_UPDATE` を設定すると、試験が golden を書き換える。skip の類は 0 件。

## 確かめられなかった点
- テストを走らせた読み取りの追跡はしていない。動的に組んだ道筋や、子プロセス(uv、lake、bin/*)が中で読むファイルは、漏れているかもしれない。
- つなぎの時間切れは、直接の子(uv、npx)だけを殺す(`Q/adapters/base.py`:167-177)。その下の mutmut や stryker が生き残って、残したフォルダや報告に書き続けるかは、実行していない。
- 2-5 の、コンテナの停止で子が先に死ぬ順番。2-9 と 3-6 で、実際に結果が変わる頻度。
- vitest の isolate の既定(ファイルごとに作り直す)。StrykerJS の「非静的な Killed は `coveredBy` で結び付く」は、これが前提。
- 重いコマンドは走らせていない。mutmut と stryker の動きは、ソース、残り物、小さな実行からの判断である。
