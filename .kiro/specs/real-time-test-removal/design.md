# Design: real-time-test-removal

## Overview

試験の決まりと、それを写したスキルの文から、実時間を待ってよい場合をなくす。実際に上限の秒数が過ぎないと合格しない、kiro の試験 4 個を消す(うち 2 個は、上限が 0 秒である)。確かめている動きは残し、時間切れを試験の側から起こす形で確かめ直す。画面の試験の待ち時間の上限は、1 か所で決めた長い値にそろえる。

このほかに、本体が持つ 15 秒の上限の中で本物のコマンドを終わらせる必要がある試験 2 個を、試験の中だけ上限を長くする形に直す。最終の検証で 1 個が見つかり、同じ形の試験を洗い出して、もう 1 個を見つけた。

kiro の本体(`plugins/kiro/backend/kiro_spec/` と画面の部品)は、1 行も変えない。

この設計は、要件が承認される前に下書きした。2026-12-24 に利用者が画面で要件を承認したあと、承認された要件と照らし合わせて確定した。`requirements.md` の「要件の承認について」にあるのは、承認される前の経緯である。

## Boundary Commitments

### This Spec Owns
- 試験の決まり(`plugins/kiro/rules/test-rules.md`)の、時間についての節と、マーカーについての文
- その決まりを写した 3 か所の文(レビューの 5.6、最終の検証の G.7、実装者への指示のひな形)
- 実際に上限の秒数が過ぎないと合格しない、kiro のサーバーの試験 4 個と、その代わりの試験
- 本体の 15 秒の上限の中で本物のコマンドを走らせる、`test_kiro_boundary_yaml_packages.py` の試験 2 個
- kiro の画面の試験の、待ち時間の上限

### Out of Boundary
- 本体の動き、上限の秒数、待つ処理の作り
- web(agent-web-developer)の試験、本体、現行仕様 `project-tests`
- `.kiro/baseline/` の書き換え(このスペックが済んだあとの、今の仕様への反映で行う。時期は「実装を始める時期と、`main` に入れる時期」にある)
- 実時間を待つ書き方を、道具で機械的に止める検査
- `plugins/kiro/frontend/e2e/` の上限
- レビューと最終の検証のスキルの、5.6 と G.7 のほかの節(verification-record が変える)

### Allowed Dependencies
- Python の標準ライブラリ、pytest、Vitest、Testing Library。どれも今ある版を使い、新しいパッケージは足さない。
- 試験の補助は、本体を読み込んでよい。本体は、試験の補助を読み込まない。
- `.host/` の web のファイルは読むだけで、変えない。画面の試験の準備は、web の準備のファイル(`src/test/setup.ts`)のあとに、kiro の準備のファイルを足す。

### Revalidation Triggers
- 本体が、プロセスを待つ所を `subprocess.Popen` の `communicate` 以外に変えたとき。時間切れを起こす補助が効かなくなる。
- 本体の `yaml_packages` が、インストールの上限を `INSTALL_SECONDS` から読むのをやめたとき。または、コマンドを起動するたびに読むのをやめたとき。試験の中で上限を長くしても、効かなくなる。
- `host.json` のコミットを変えて、web の画面の試験の設定(準備のファイル、試験 1 つの上限)が変わったとき。
- 試験の決まりの文が変わったとき。web の試験の作り直しが、この決まりに従う。

## Design Decisions

### 例外は、別の確かめ方に置き換える
- **Decision**: 「The one exception: a stuck process」の項を消し、固まったプロセスを止める動きの確かめ方を、手順として書く。「〜してよい」(may、is allowed、is fine)の形は、時間についての文に残さない(1.1、1.2、1.3、1.4、2.1)。
- **Why**: 例外の文があると、新しい試験がそれを根拠に足される。文を消すだけでは、固まったプロセスをどう確かめるかが分からず、同じ形の試験がまた書かれる。
- **Not chosen**: 例外の数を限る文にする。前に 3 個に限ったが、守られなかった。

`test-rules.md` の「Waiting and time」の 2 つ目の項(Wait for a signal)と 4 つ目の項(例外)を、次の文に替える。ほかの 2 つの項は変えない。

```markdown
- **Wait for a signal.** When a test must wait for background work to finish, it waits for a signal the code gives when the work is done (an event, a condition, a completed future or promise, a message on a subscription). A limit on that wait has one purpose: the test stops when the code fails. Correct code never reaches it, however busy the machine is, so the limit is far longer than the work takes (for example 10 seconds or more for work that ends at once). No test passes because a real limit was reached.
- **Time out a stuck process from the test.** A test that checks that the code stops a child process that does not finish starts the process, waits for the signal that the process is running, and then makes the code's wait time out itself: it advances the fake clock when the code waits through a clock, and otherwise replaces the wait at the process boundary with one that reports a timeout. It then checks the limit the code gave, that the process and its children have ended, and what the code returns. Such a test runs a real process, so it is a real check of the process boundary and carries the mark (see **Marks**).
```

「Marks」の「Which tests」の終わりの文は、次の文に替える。

```markdown
These are the tests named in `Real check`.
```

### レビューと検証の文は、決まりと同じ中身に短く書き直す
- **Decision**: 3 か所の文を、次のとおりに替える(2.2)。前後の文は変えない。

  | 場所 | 今の文 | 替えたあとの文 |
  |---|---|---|
  | 5.6 と G.7 | `no sleep and no polling loop that sleeps (a wait for a completion signal with a limit is fine)` | `no sleep and no polling loop that sleeps; a wait for a completion signal has a limit that correct code never reaches, however busy the machine is` |
  | 5.6 と G.7 | `time checked with a fake clock, with a short real timeout only in the test that stops a stuck process` | `time checked with a fake clock, and a stuck process timed out by the test, with no test that passes because a real limit was reached` |
  | 5.6 と G.7 | ``one the list's `Real check` names (or the stuck-process test) and carries the mark`` | ``one the list's `Real check` names and carries the mark`` |
  | 実装者への指示のひな形 | `a fake clock for timeouts and delays (a short real timeout only for the test that stops a stuck process)` | `a fake clock for timeouts and delays, a stuck process timed out by the test and not by a real limit` |

- **Why**: 点検する側は、この文を見て合否を決める。決まりだけを直すと、点検で例外が残る。
- **Not chosen**: 3 か所から決まりの要約を消し、決まりを指すだけにする。5.6 と G.7 のほかの項目の書き方まで変わり、verification-record との競合が増える。

### 時間切れは、`communicate` だけを替えて起こす
- **Decision**: 試験の補助が、決めたコマンドのときだけ、`subprocess.Popen` の待つ処理を替える。替えた処理は、プロセスの最初の出力を合図として待ち、本体が渡した上限の秒数を記録し、`subprocess.TimeoutExpired` を起こす。プロセスの起動と、止める処理は、本物のまま動く(1.3、3.1、3.2)。
- **Why**: 時間切れを確かめる 3 つの関数(`base.spawn_tool`、`behavior_tests.run`、`behavior_check.git`)は、`subprocess.run` を使う物も含めて、同じ所で待つ。そこを替えれば、本体を変えずに、止めたあとの動きを本物のプロセスで確かめられる。試作で、3 つとも成り立つことを確かめた。
- **Not chosen**: 本体に、待つ処理を渡す引数を足す。試験のためだけに本体の形が変わる。プロセスの全部を偽物にする案は、子プロセスまで止まることを確かめられないので採らない。

補助の決まり:
- 替えるのは、試験が指定したコマンドのときだけである。同じ試験の中で動く git などは、本物のまま動かす。
- 上限が渡されなかったときは、すぐに失敗させる。上限を渡さなくする書き換えに、気づくためである。
- 本体がプロセスを止めなかったときのために、補助の待つ処理と `wait` には、60 秒の上限を付ける。正しい本体は、この上限に達しない。
- 試験の終わりに、残ったプロセスグループを止める。

### 子プロセスまで止まったことは、パイプの読む側に EOF が届くことで確かめる
- **Decision**: テストのコマンドを止める試験では、起動したシェルとその子プロセスの両方に、名前付きパイプの書き込みの側を開かせる。両方が開いたあとに、合図の 1 行を出させる。止めたあと、読む側に EOF(書き込む側がすべて閉じた知らせ)が届くことを確かめる(3.2)。EOF を待つ所には、60 秒の上限を付ける。
- **Why**: 全部のプロセスが終わったときにだけ届く合図なので、sleep で待っては調べる、という繰り返しが要らない。
- **Not chosen**: プロセス番号を見て、消えるまで繰り返し調べる。sleep を挟む書き方になる。

### 上限を 0 秒にする試験も消す
- **Decision**: 待ちが無く、負荷でも落ちない 2 個も、実時間の上限を使わない形にする。`test_git_that_takes_too_long` は、上の補助で確かめ直す。`test_time_limit_of_the_real_clock` は、代わりを足さずに消す(3.1、3.2)。
- **Why**: 残すと、実時間の上限を使う試験の手本になる。後者の動きは、`test_kiro_behavior.py` の `test_time_limit` が、上限の直前(539.9 秒)とちょうど(540 秒)の両方で、すでに確かめている。
- **Not chosen**: 2 個を残し、決まりに「0 秒の上限はよい」と書く。例外がまた 1 つできる。

### 画面の試験の待ち時間の上限は、20 秒にして 1 か所で決める
- **Decision**: 上限の値を 1 つの定数にし、`findBy`・`waitFor` には準備のファイルから、`vi.waitFor` には補助の関数から渡す。`afterEach` などの前後の処理の上限(`hookTimeout`)は、試験 1 つの上限と同じ 30 秒にする(1.4、3.1、3.3)。
- **Why**: 負荷が高いとき、はじめの描画だけで 5 秒を超えた例がある。20 秒は、その 4 倍である。試験 1 つの上限の 30 秒より短いので、失敗したときは、何を待っていたかが分かるエラーになる。`qa-answers.test.tsx` は `afterEach` の中でも待つので、既定の 10 秒のままだと、そちらが先に切れる。
- **Not chosen**: `vi.waitFor` を `waitFor` に置き換える。フェイクタイマーを使う試験で、時計の進み方が変わるおそれがある。

表示を待つ関数(`findBy`・`waitFor`・`vi.waitFor`)は、終わりの合図を待つ処理として扱う。試験のライブラリが画面の変化などを見ていて、条件が成り立つとすぐに戻るからである。決まりが禁じるのは、sleep を挟む繰り返しを試験に書くことである。

### 本体の短い上限の中で本物のコマンドを走らせる試験は、試験の中だけ上限を長くする
- **Decision**: `test_kiro_boundary_yaml_packages.py` の次の 2 個は、本体の `yaml_packages.INSTALL_SECONDS`(15 秒)を、試験が起動した Python の中だけで 600 秒に替える。本体のファイルは変えない(3.1、3.3)。

  | 試験 | 今の形で、正しい本体でも落ちるとき | 替え方 |
  |---|---|---|
  | `test_qa_check_installs_the_packages_and_checks` | 本物の uv のインストールか、そのあとの読み込みの確認が、通信か機械の遅さで 15 秒を超えたとき | 試験が作る仮想環境の `site-packages` に、`.pth` のファイルと小さなモジュールを置く。Python は起動のたびに `.pth` を読み、そこに書いたモジュールを読み込む。そのモジュールが上限を替える |
  | `test_a_child_left_by_a_killed_install_keeps_the_lock` | 偽の uv を起動してから試験が親を止めるまでに、15 秒を超えたとき。本体が時間切れで偽の uv を止めるので、ロックが外れる。試験は不合格になるか、終わらなくなる | 試験が `python -c` に渡すコードの中で、`ensure` を呼ぶ前に替える |

- **Why**: 15 秒が過ぎると本体がコマンドを止めるので、合否が通信と機械の速さで変わる。上限を長くすると、通信の遅さにも、機械の遅さにも左右されなくなる。通信が切れていて、パッケージが uv のキャッシュにも無いときは、uv が失敗して試験も不合格になる。これは今と同じで、時間の長さとは関係しない。空の環境で、本物の `qa-check` が本物の uv を使ってインストールすることは、そのまま確かめる。本体が 15 秒を渡すことは、`test_kiro_yaml_packages.py` が、偽の uv が受け取った上限(`[15, 15]`)で確かめている。対象の試験だけを走らせた試作で、2 個とも通ることと、替えた値が本体に届くことを確かめた。上限を 0.001 秒にすると、1 個目は不合格になった。
- **Not chosen**:
  - 準備で、同じパッケージを上限なしで uv のキャッシュに入れておく。通信は無くなるが、機械が遅いときに 15 秒を超えうる形は残る。上限を長くすれば、キャッシュを準備する必要は無い。
  - 本体の上限を、環境変数か引数で替えられるようにする。試験のためだけに、本体の形が変わる。
  - 偽の uv に替える。本物の uv でインストールできることを、確かめられなくなる。

直すときの決まり:
- 600 秒は、試験のファイルの 1 つの定数にして、2 個で使う。パッケージは小さいので、正しい本体はこの長さに達しない。通信がつながらないときは、uv が先に失敗を返すので、600 秒を待つことにはならない。
- `.pth` から読み込むモジュールは、`kiro_spec` を読み込める Python でだけ上限を替え、読み込めない Python では何もしない。本体が、パッケージを読み込めるかの確認に使う Python は、`-I` で起動するので、`kiro_spec` を読み込めないためである。読み込めるかは、上限の値を読む前に、`kiro_spec` があるかだけを調べて決める。値を読むときのエラーは、そのまま出す。
- 替える仕組みが壊れて上限が 15 秒に戻ったときは、試験が不合格になるようにする。
  - 1 個目の試験は、終わりに、YAML をどの読み取り方(C の部品を使うかどうか)で読んでいるかを調べるために、Python を起動する。その Python に `INSTALL_SECONDS` の値も出力させて、確かめる。
  - 2 個とも、替える前に、今の `INSTALL_SECONDS` の値を読む。本体がこの定数の名前を変えると、読む所でエラーになる。エラーは、1 個目では標準エラーに出るので、2 回目の `qa-check` の標準エラーが空であることの確認で不合格になる。2 個目では、偽の uv が始まらないので不合格になる。
- 2 個目の試験の、上限の無い待ちを 2 つともなくす。偽の uv に終わりの合図を送る名前付きパイプは、試験の初めに、読み書きの両方ができる形で開いておく。こうすると、偽の uv が先に止まっていても、合図を書く所で止まらない。子が終わってロックを取れるまでの待ちには、60 秒の上限を付ける。別のスレッドで `flock` を呼び、そのスレッドの終わりを 60 秒まで待つ。スレッドは `daemon=True` で作り、不合格になったときに pytest の終了を妨げないようにする。対象の試験だけを走らせた試作で、通ることと、偽の uv が先に止められたときに、止まらずに不合格になることを確かめた。
- 今ある確認は、1 つも減らさない。2 個目の、偽の uv が始まる合図を待つ上限(30 秒)は、終わりの合図を待つ上限なので変えない。
- 本体の定数を替えるのは、この値が、外部のプロセス(uv)の起動に渡す上限だからである。試験の決まりは、替えてよい所を、Test Boundaries の表にある境界に限っている。上限はその境界に渡す値なので、替えるのは境界の一部である。

同じ形の試験を、kiro のサーバーの試験、`.kiro/trials/tests`、`lean/tests`、`scripts/tests` のコードを読んで洗い出した。調べた所の一覧は、`research.md` の「本体の上限の中で本物のコマンドを走らせる試験」にある。次の試験は、本物のコマンドを本体の上限の中で走らせるが、直さない。どれも、負荷が高くても正しい本体が上限を超えないためである。

| 試験 | 本体の上限 | 超えない理由 |
|---|---|---|
| `test_kiro_boundary_behavior.py`(本物の git・pytest・Vitest) | 検査の全体で 9 分、テストのコマンドは 60 秒か 1800 秒 | 通信は無い。小さい一時のプロジェクトで、試験を数個走らせるだけで、ふだんは数秒で終わる |
| `test_kiro_boundary_quality_tools.py`・`test_kiro_boundary_quality_diff.py`・`test_kiro_boundary_bin_quality.py`(本物の ruff・oxlint・git と、道具の役をするスクリプト) | 60 秒か 3600 秒。git には無い | 通信は無い。小さいファイルを数個調べるだけで、ふだんは 1 秒もかからない |
| Lean のモデルと比べる試験(`test_kiro_*_lean.py`) | Lean のインストールに 60〜1800 秒 | 試験を走らせるコンテナのイメージに Lean が入っていて、試験はイメージの `lake` を直に使う。本体のインストールの処理は通らない。web の `lean_oracle.py` が付ける上限は、モデルのビルドに 1800 秒、返事 1 回に 60 秒である。ビルドはふだん数分までで、返事は小さい入力を 1 つ計算するだけである |
| フックとコマンドを、Python を指定せずに起動する試験(`test_kiro_boundary_claude_hooks.py` など) | インストールに 15 秒(試験の側の上限は 60 秒) | 試験を走らせるコンテナでは、イメージの Python が使われる。YAML のパッケージが入っているので、インストールも通信も起きない |
| `.kiro/trials/tests/test_check_spec.py`(偽の `lean/formulas`) | 120 秒 | 通信は無い。偽のコマンドは、引数を書いて終わるだけである |
| `.kiro/trials/tests/test_collect.py`(試験 1 個だけのプロジェクトの unittest) | 600 秒(試験の側の上限は 120 秒) | 依存のパッケージが無いので、通信は無い。ふだんは数秒で終わる |

### 実時間を待たずには確かめられない動き
- **Decision**: 次の動きは、確かめられなくなることを許す(3.4)。

  | 動き | 壊れる頻度 | 壊れたときの重要度 | 許す理由 |
  |---|---|---|---|
  | 標準ライブラリの `communicate` が、渡した秒数で実際に時間切れになること | ごく低い。標準ライブラリの動きである | 低。壊れると、終わらない道具を待ち続ける。そのときは、利用者が自分で止めることができる | 渡した秒数と、時間切れのあとの動きは、確かめる |
  | 既存の動きの検査(`kiro-behavior`)が、本物の時計で 9 分を超えたときに止まること | ごく低い。本物の時計は `time.monotonic` をそのまま使う | 低。同じく、待ち時間が延びるだけである | 上限の前後の判定は、試験の決めた時刻で確かめる |
  | YAML のパッケージのインストールが、本体の上限の 15 秒以内に実際に終わること | 低い。パッケージは 2 つで小さい。通信か機械がとても遅いときだけ超える | 低。インストールできなかった理由が利用者に出て、次に使うときにやり直す | 終わるかどうかは、通信と機械の速さで決まる。渡す上限が 15 秒であることと、時間切れのあとの動きは、偽の uv を使う試験で確かめる |

- **Why**: どれも、本体のコードの分岐は、実時間を待たない試験で全部実行される。残るのは、標準ライブラリの時間の機能と、利用者の環境の速さだけである。
- **Not chosen**: 本物の時間切れの試験を 1 つだけ残す。利用者が、例外なしと決めた。

### 変えていない本体の関数でも、ミューテーションテストの生き残りが無いことを確かめる
- **Decision**: ふだんの最終の検証は、変えた関数だけにミューテーションテストを行う。このスペックは本体を変えないので、そのままでは 1 つも試されない。消す試験 4 個が実行していた本体の関数を全部、名前で指定してミューテーションテストを走らせ、生き残り(試験が気づけなかった書き換え)が 0 であることを確かめる(4.2)。
- **Why**: 要件 4.2 は、消した試験が実行していた関数を、すべて対象にしている。代わりの試験が同じ所を実行するかどうかは、走らせて確かめる。
- **Not chosen**: 時間切れに関わる 5 つの関数だけに絞る。ほかの関数に生き残りが出ないという、確かめていない見込みに頼ることになる。品質検査の範囲の設定を「全体」に変える案も、設定が変わるので採らない。

関数の一覧は、試験を消す前に、次のとおりに作る。
1. `origin/main` を取り込んだあと、消す試験 4 個だけを、1 回走らせてカバレッジを取る。`.host/app/backend` で、ふだんカバレッジを取るコマンド(`.kiro/settings/quality.yaml`)の、試験を指定する部分を、`<ファイル>::<試験の名前>` の 4 つに替え、カバレッジのレポートの出力先を一時フォルダにする。
2. レポートの `executed_lines` を、`kiro_spec.quality.functions` の `python_units` が返す関数の表と照らし合わせる。中身の行が 1 行でも実行された関数を、一覧に入れる。`def` の行と飾り(デコレータ)の行は、読み込むだけで実行されるので数えない。試験の準備の処理が実行した関数も、除かずに入れる。
3. 一覧を、スペックの `mutation-targets.md` に、ファイル、関数の名前、mutmut に渡す名前(`python_units` の `key` から作る)の表で残す。

試験を書き直したあと、一覧の全部の関数を、1 回の `mutmut run` に `<モジュール>.<key>__mutmut_*` の形で並べて渡す。結果は、関数ごとの書き換えの数と生き残りの数を、同じファイルに書き足す。書き換えの対象が 1 つも無い関数は、そのことを書く。数え方は、品質検査(`kiro_spec/quality/runner.py`)に合わせる。どの試験も実行しない書き換えも生き残りに数え、時間切れになった書き換えは、試験が気づいたものとして数える。試験で試されなかった書き換えが残っていれば、終わったことにしない。

試しに、`origin/main` を取り込む前の今の版で、同じ手順を行った。関数は 137 個、書き換えは 2169 個で、生き残りは 0 だった。書き換えの対象が無い関数は 9 個だった。かかった時間は、16 個を並列に走らせて 10 分ほどである。これは `origin/main` を取り込む前の版の結果なので、合否には、書き直したあとの結果を使う。

インストールの試験 2 個を直すときも、同じように確かめる。この 2 個が実行する本体の関数は、ほとんどが子プロセスの中で動くので、カバレッジには出ない。代わりに、子プロセスの Python に、呼び出された関数を記録させて、一覧を作った。関数は 68 個で、`mutation-targets.md` の「インストールの試験 2 個が実行する関数」にある。このうち 41 個は、消した試験 4 個の一覧に無い。直したあと、この 68 個だけを名前で指定して、ミューテーションテストを走らせる。`mutation-targets.md` の 2 つの一覧にある全部の関数のミューテーションテストの走らせ直しと、`kiro-quality check` は、最終の検証で 1 回行う。どちらの場合も、生き残りの基準は 0 のままである。

生き残りが出たら、試験を足して気づけるようにする。動きが同じになるなど、どんな試験でも気づけない書き換えのときは、スペック管理者に報告する。除外のコメントと、対象から外す設定は使わない。基準の設定(`.kiro/settings/quality.yaml`、`plugins/kiro/backend/setup.cfg`)も変えない(4.1、4.3)。

### 実装を始める時期と、`main` に入れる時期
- **Decision**: 実装は、kiro-plugin-repo-split のタスク 5.2(本番でインストールした kiro の確認)の結果を待たずに、ブランチ `agent/real-time-test-removal` の上で始める。`main` に入れるのは、kiro-plugin-repo-split のタスク 7(kiro を消した web の確認)と、web の試験の直しの、両方が済んだあとにする。web の試験の直しは、web の `main` に入った時点で済んだとする。
- **Why**:
  - 始める時期: `main` に入れるまでは、利用者がインストールする版(1.18.2 と 1.18.4)に、このスペックの変更は混ざらない。
  - `main` に入れる時期: 直していない web の試験が残ったまま、例外を消した kiro を web に入れると、web の最終の検証が不合格になるおそれがある。統括者が、この順に決めた(sdd の `cutover.md` の「real-time-test-removal: 決まりが変わることの知らせ」)。
- **Not chosen**: 5.2 の結果を待って始める。混ざらないので、待つ理由が無い。決まりを、web の試験の直しより先に `main` に入れる案は、上の理由で採らない。

決まりの変更そのものでは、web の試験の合否は変わらない。web には、kiro の決まり・ひな形・スキル・エージェントの文を読んで、移す前の場所の名前が残っていないか、無いファイルを指していないか、などを確かめる試験(`test_kiro_claude_plugin.py`)がある。ただし、その試験が読むのは、web に組み込まれた kiro の写しである。sdd の変更では、その写しは変わらない。

始めるときは、`origin/main` を取り込む。`main` に増えた kiro の試験も、要件 3 の対象になるためである。始めたあとは、次の 3 つを守る。
- **`origin/main` の取り込み直し**: `main` に入れるまでの間に、`origin/main` の kiro に変更が入ったら、取り込み直す。kiro-plugin-repo-split のタスク 5.1 から 7 までの直しと、先に `main` に入るほかのスペックの変更が、これに当たる。取り込み直したら、増えた試験を確かめる。kiro の本体が変わっていれば、消す前の試験 4 個を、取り込んだあとの版の写しに戻して一覧を作り直し、一覧の全部の関数のミューテーションテストを走らせ直す。写しは、ブランチの外の一時フォルダに作って `scripts/host setup` で用意し、コミットしない。
- **機械に負荷をかける検査の時間**: ミューテーションテストは、kiro-plugin-repo-split のタスク 5.2 と 7.2 の時間が決まったら、重ならないようにずらす。
- **今の仕様に反映する時期**: `.kiro/baseline/` への反映は、`split_baseline.py finish` が済むまで行わない。`finish` は、`.kiro/baseline/` にある kiro の要件の文書を書き換える。先に反映すると、反映した中身が失われるおそれがある。

気をつける点が 2 つある。
- 例外を消した kiro を web に入れたあと、直していない試験が残っていて、web のスペックがそれを変えると、そのレビューと最終の検証で不合格になる。そのときは、その試験を新しい形に直す。レビューと最終の検証が読むのは、検証を受けるスペックが足した試験と変えた試験だけなので、触らない試験は指摘されない。
- web の現行仕様 `project-tests` の R-1 の 3 は、web の分のスペックが反映されるまで、新しい決まりと食い違う。決まりの方に従う。

## File Structure Plan

### New Files
```
plugins/kiro/
├── backend/tests/
│   └── expired_process.py   # 試験の補助。決めたコマンドの終わりを待つ処理だけを時間切れにする (1.3, 3.1, 3.2)
└── frontend/test/
    ├── waits.ts             # 待ち時間の上限の定数と、それを付けて vi.waitFor を呼ぶ関数 (3.3)
    └── setup.ts             # 画面の試験の準備。findBy と waitFor の上限を定数にする (3.3)
```

### Modified Files
- `plugins/kiro/rules/test-rules.md` — 例外の項と、上限の項、マーカーの文を書き直す (1.1, 1.2, 1.3, 1.4, 2.1)
- `plugins/kiro/skills/review/SKILL.md` — 5.6 の文を書き直す (2.2)
- `plugins/kiro/skills/validate-impl/SKILL.md` — G.7 の文を書き直す (2.2)
- `plugins/kiro/skills/impl/templates/implementer-prompt.md` — 試験の決まりの要約を書き直す (2.2)
- `plugins/kiro/backend/tests/quality_boundary.py` — 終わらない道具の役をするスクリプトが、待ちに入る前に合図の 1 行を出すようにする。スクリプトの動きの説明のコメントも合わせる (3.2)
- `plugins/kiro/backend/tests/test_kiro_boundary_quality_tools.py` — `test_hung_tool_is_stopped_at_the_timeout` を消し、代わりの試験を書く。ファイルの初めの説明にある、本物の時間切れに触れた文も直す (3.1, 3.2)
- `plugins/kiro/backend/tests/test_kiro_boundary_behavior.py` — `test_command_that_takes_too_long`・`test_git_that_takes_too_long`・`test_time_limit_of_the_real_clock` を消し、初めの 2 つの代わりの試験を書く (3.1, 3.2)
- `plugins/kiro/backend/tests/test_kiro_boundary_yaml_packages.py` — `test_qa_check_installs_the_packages_and_checks` と `test_a_child_left_by_a_killed_install_keeps_the_lock` の中だけ、インストールの上限を 600 秒にする。2 個目の、上限の無い待ちをなくす (3.1, 3.3)
- `scripts/vitest.config.ts` — kiro の準備のファイルを足し、`hookTimeout` を 30 秒にする。初めのコメントの「次の 3 つを加える」も合わせる (3.3)
- `plugins/kiro/frontend/pages/qa.test.tsx`(6 か所)、`plugins/kiro/frontend/pages/spec-actions.test.tsx`(1 か所)、`plugins/kiro/frontend/components/qa-answers.test.tsx`(21 か所) — `vi.waitFor` を、上限の付いた補助の関数に替える (3.3)
- `.kiro/specs/real-time-test-removal/mutation-targets.md`(新しいファイル) — 消す試験と、直すインストールの試験 2 個が実行する関数の一覧と、ミューテーションテストの結果 (4.2)
- `.kiro/specs/real-time-test-removal/behavior.md` — 消した試験 4 個が確かめていた動きを、どの試験で確かめるかを書く (4.2)

**届けるときに変える物**: 利用者に届けるときは、`plugins/kiro/plugin.json` と `plugins/kiro/.claude-plugin/plugin.json` の `version` を上げる。ほかの仕事と同じ版になりうるので、このスペックのタスクには入れず、`main` に入れるときに決める。

**verification-record と重なる物**: `skills/review/SKILL.md` と `skills/validate-impl/SKILL.md` は、verification-record も変えるファイルである。このスペックが変えるのは 5.6 と G.7 の文だけなので、変える節は重ならない見込みである。実装のスキルのフォルダでは、このスペックが変えるのは `templates/implementer-prompt.md` だけである。verification-record の設計はまだ無いので、このファイルが重なるかは決まっていない。あとから `main` に入る側が、競合を解消する。

## Testing Strategy

### Test Interfaces

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|-----------|----------|--------|-------------|-------|--------------|
| `behavior_check.main` | `main(argv) -> int`。`kiro-behavior` が引数を渡す関数 | Existing | — | `behavior_tests.run`、`behavior_check.git` | 3.1, 3.2 |
| `behavior_check.git` | git を起動する関数。上限を超えたら `Unreadable` を起こす。外部のプロセスを呼び出す所 | Existing | — | — | 3.1, 3.2 |
| `behavior_tests.run` | テストのコマンドを起動する関数。外部のプロセスを呼び出す所 | Existing | — | — | 3.2 |
| `base.spawn_tool` | 品質検査の道具を起動する関数。上限を超えたら `Unreadable` を返す。外部のプロセスを呼び出す所 | Existing | — | — | 3.1, 3.2 |
| `qa-check` | `qa-check <面談の名前>`。QA の記録を検査するコマンド。YAML のパッケージが無ければ、先にインストールする | Existing | — | `yaml_packages.ensure` | 3.1, 3.3 |
| `yaml_packages.ensure` | YAML のパッケージを、無ければインストールする関数 | Existing | — | uv | 3.1, 3.3 |
| `qa_check.main` | `main(argv) -> int`。`qa-check` が引数を渡す関数。同じプロセスの中で呼べる | Existing | — | `qa_yaml.load`、`yaml_packages.ensure` | 4.2 |
| `qa_yaml.load` | `load(text)`。YAML を読む関数。読めなければ `YamlProblem` を起こす | Existing | — | `yaml_packages.ensure` | 3.1, 4.2 |
| `qa_yaml.reader_in_use` | `reader_in_use() -> str`。C の部品で読んでいれば `C`、Python だけで読んでいれば `pure` を返す関数 | Existing | — | `qa_yaml.load` | 3.1, 4.2 |
| kiro の画面の部品 | 今ある画面の試験が描く部品 | Existing | — | — | 3.1, 3.3 |

`git`・`run`・`spawn_tool` は、外部のプロセスを呼び出す所で、ほかの試験は偽物に替える。本物で確かめる試験だけが、直に呼ぶ。

### Test Boundaries

| Boundary | Real check | Fake | Requirements |
|----------|------------|------|--------------|
| プロセスの起動(`base.spawn_tool`) | `test_kiro_boundary_quality_tools.py` の試験。時間切れは `test_tool_that_times_out_is_stopped` | 今ある偽の道具(`quality_project.Fake`) | 3.1, 3.2 |
| プロセスの起動(`behavior_tests.run`) | `test_kiro_boundary_behavior.py` の試験。時間切れは `test_command_that_times_out_is_stopped_with_its_children` | 今ある偽の起動(`behavior_project.FakeTests`) | 3.1, 3.2 |
| プロセスの起動(`behavior_check.git`) | 同じファイルの試験。時間切れは `test_git_that_times_out_cannot_be_checked` | 今ある偽の git(`behavior_project.FakeGit`) | 3.1, 3.2 |
| YAML のパッケージのインストール(uv) | `test_kiro_boundary_yaml_packages.py` の `test_qa_check_installs_the_packages_and_checks`。上限は、試験の中だけ 600 秒にする | 今ある偽の uv(`test_kiro_yaml_packages.py`)。渡した上限と、時間切れのあとの動きは、こちらで確かめる | 3.1, 3.3, 3.4 |
| インストールのプロセスと、それが引き継ぐ本物のロック(`yaml_packages.run_to_end`、`flock`) | 同じファイルの `test_a_child_left_by_a_killed_install_keeps_the_lock`。上限は、試験の中だけ 600 秒にする。ロックを待つ間の表示と上限は、同じファイルのほかの試験が確かめる | 今ある偽のロック(`yaml_environment.MemoryLocks`)と、偽の uv | 3.1, 3.3 |
| 時計(`behavior_check.clock`) | none(本物の時計は、同じファイルのほかの試験がそのまま使う) | 試験の決めた時刻を返す関数 | 1.2, 3.1 |
| プロセスの終わりを待つ処理(`subprocess.Popen.communicate`) | none(上の「実時間を待たずには確かめられない動き」) | `expired_process.py`。プロセスは本物のまま、時間切れだけを起こす | 1.3, 3.1, 3.2 |

### Items

- **道具の時間切れ**(3.1、3.2): `base.spawn_tool` で、終わらない道具を起動する。合図のあとに時間切れを起こすと、偽の道具が時間切れのときに返すのと同じ `Unreadable` が返る。渡した上限は設定の秒数で、道具のプロセスは強制終了されている。
- **テストのコマンドの時間切れ**(3.1、3.2): `behavior_check.main` の `tests` で、子プロセスを起動し、自分も終わらずに待ち続けるコマンドを走らせる。時間切れを起こすと、終了コード 2 と、秒数の入ったエラーの文が出る。シェルも子プロセスも止まっている。
- **git の時間切れ**(3.1、3.2): `behavior_check.git` で時間切れを起こすと、「時間の上限(9 分)を超えました。」の `Unreadable` になる。渡した秒数が、そのまま上限になる。
- **検査の全体の上限**(1.2、3.1): 今ある `test_time_limit` を、変えずに走らせる。
- **YAML のパッケージのインストール**(3.1、3.3): 空の環境で `qa-check` を 2 回走らせる。1 回目はインストールしてから検査し、2 回目はインストールせずに同じ結果を返す。本体が使う上限が 600 秒になっている。
- **止められたインストールのロック**(3.1、3.3): インストールの途中で親だけを強制終了しても、残った子が終わるまで、ロックは外れない。上限は 600 秒なので、子は試験の合図まで動き続ける。
- **画面の試験の上限**(1.4、3.1、3.3): kiro の画面の試験の全件が通る。`plugins/kiro/frontend` の試験に、上限を直に書いた `vi.waitFor` が残っていないことを、検索で確かめる。
- **決まりとスキルの文**(1.1、1.2、1.3、1.4、2.1、2.2): 文面を確かめる試験は書かない(決まりが禁じている)。sdd の `test_kiro_claude_plugin.py` は、変える文も読み、移す前の場所の名前が残っていないか、無いファイルを指していないかを確かめる。この試験が通ることを、`scripts/host test` の backend で確かめる。`plugins/kiro/` を `stuck-process`・`real timeout`・`is allowed`・`is fine` で検索し、時間についての文に残っていないことを、読んで確かめる。
- **確かめられなくなることを許す動きの一覧**(3.4): 上の「実時間を待たずには確かめられない動き」の表を、最終の検証で、実装と照らし合わせる。
- **品質の基準**(4.1、4.2、4.3): `scripts/host test` の全部と、`kiro-quality check --phase final` が合格する。消した試験 4 個が実行していた全部の関数(`mutation-targets.md` の一覧)のミューテーションテストで、生き残りが 0 である。直したインストールの試験 2 個が実行する 68 個の関数(同じファイルの 2 つ目の一覧)でも、生き残りが 0 である。除外のコメントと、対象から外す設定が増えていないことを、差分で確かめる。
- 時々落ちる試験を探すために、繰り返し走らせることはしない。
