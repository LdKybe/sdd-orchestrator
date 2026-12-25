# Research & Design Decisions

## Summary
- **Feature**: `pending-approval-notice`
- **Discovery Scope**: Discovery (pre-requirements)
- **Key Findings**:
  - GitLab は、自分の対応が要る物だけの件数を、左のサイドバーに常に出している。
  - よくある不満は、件数が今の値か分からないことと、件数と一覧が食い違うことである。
  - Web チャット本体には、プラグインから受け取った件数をサイドバーやプロジェクトの一覧に出す仕組みが無い。kiro だけの変更では作れない。
  - 今の本体は、プラグインの宣言ファイル(`plugin.json`)に知らない種類の宣言が 1 つでもあると、そのプラグイン全体の取り込みをやめる。件数の渡し方は、これを避けて決める。
- 新しい技術の候補の調査は行っていない。出す場所と示し方は利用者が決めており、新しいライブラリを必要としないためである。

## Research Log

### Similar Systems
- **Context**: 自分の承認や回答が要る物があることを、ほかの Web アプリがどう知らせているかを確かめる。
- **Sources Consulted**(2026-12-23):
  - GitLab のマージリクエストの画面(official): https://docs.gitlab.com/user/project/merge_requests/homepage/
  - Carbon のデザインの指針(official): https://carbondesignsystem.com/patterns/status-indicator-pattern/
  - Atlassian のバッジの指針(official): https://atlassian.design/components/badge/usage
  - Apple のタブバーの指針(official): https://developer.apple.com/design/human-interface-guidelines/tab-bars
  - GitLab の課題(first-hand): https://gitlab.com/gitlab-org/gitlab/-/issues/526362 、https://gitlab.com/gitlab-org/gitlab/-/issues/429678
  - Bitbucket の不具合の説明(official): https://support.atlassian.com/bitbucket-data-center/kb/unapproved-pull-requests-notification-shows-an-incorrect-count/
- **Findings**:
  - GitLab は、ほかの人を待っている物を件数に入れない("GitLab excludes these merge requests from the active count, because no action is required from you right now")。
  - 数を知ることが大事なら件数を、数が要らなければ、数字の無い小さな丸い点を使う(Carbon)。
  - 件数は名前と並べて出し、何の数かが分かるようにする(Atlassian)。
  - バッジは大事な知らせだけに使う(Apple)。
  - 不満: 読み込み直すまで、件数が今の値か分からない(GitLab 526362)。画面によって、更新される件数とされない件数がある(GitLab 429678)。件数があるのに、一覧を開くと何も無い(Bitbucket)。
- **Implications**: 件数と一覧は、同じ判定から求める。件数は、見終わったときではなく、承認や回答が済んだときに減らす。
- **見つからなかったこと**: 閉じたメニューのボタンに件数を出すことについての公式の指針。
- **調べていないこと**: 画面の読み上げで件数をどう伝えるか、複数のプロジェクトの件数のまとめ方。

### 今のコード
- **Context**: 変更が kiro と本体のどちらに入るかを確かめる。2026-12-23 に web のリポジトリ(agent-web-developer)で調べ、2026-12-24 に、kiro が移った sdd のリポジトリ(sdd-orchestrator)で確かめ直した。
- **Sources Consulted**(2026-12-24):
  - sdd の `plugins/kiro/`(版 1.18.4): `backend/kiro_spec/` の `attention.py`・`screens.py`・`specs.py`・`holders.py`・`qa_store.py`、`backend/spec_holders.py`、`frontend/pages/specs.tsx`、`frontend/slots/project-summary.tsx`、`plugin.json`
  - sdd の `lean/Models/SpecAttention/`
  - web の本体。`.host/` にあるコミット `12f7e001` で読んだ。web の `main`(`a20ca95f`)との間に、`app/` の変更は無い。`app/plugins/README.md`、`app/backend/app/plugin_manifest.py`、`app/frontend/src/plugin-host/` の `registry.ts`・`types.ts`、`app/frontend/src/components/plugin-sidebar-items.tsx`、`app/frontend/src/routes/` の `root.tsx`・`projects.tsx`
- **Findings**(kiro):
  - 承認待ち・回答待ちの判定は `attention.py` の `waits` にあり、Lean のモデル `SpecAttention` がある。一覧のラベル、QA の一覧の並び、端末への通知が、同じ判定を使う。
  - スペックの一覧の API は、スペックごとに判定の結果を返している。会話の作業用フォルダで進んでいるスペックは、そのフォルダから読む。アーカイブ済みのスペックも返すが、承認待ちにも回答待ちにもならない。
  - 未回答の質問の数は、状況が「未回答」の質問だけを数える。利用者が回答を保存すると、エージェントが受け取る前でも減る。
  - スペックの一覧の並びは、`holders.py` の `list_rows` が、更新の新しい順(同じ日時なら名前の順)に決める。画面は受け取った順に出す。
  - プロジェクトの画面に出すスペックの件数も、同じ API から求めている。並び順が変わっても、件数は変わらない。
- **Findings**(本体):
  - サイドバーの項目は、本体が、プラグインの宣言にある名前だけを出している。件数を渡す方法は無い。
  - スマホの左上のボタンと、プロジェクトの一覧のカードに、プラグインが何かを出す方法も無い。
  - 宣言ファイル `plugin.json` の `contributes` に知らない種類があるか、`sidebar` の項目に知らない欄があると、本体は、そのプラグイン全体の取り込みをやめる。画面も API も使えなくなる。一方、宣言ファイルのいちばん上の階層に知らない欄があっても、エラーにはならず、プラグインは取り込まれる。
  - プラグインの画面のコードは、画面の部品を種類ごとにまとめた一覧を本体に渡す。その一覧に本体の知らない種類があっても、本体はそのプラグインを取り込む。
  - `notification-history` は済み、上のバーの右端にベルがある。左上のボタンとは離れている。
- **測定**: 94 件のスペックがあるプロジェクトで、一覧の API に 0.25 秒ほどかかった(2026-12-23 に web のリポジトリで 1 回測った。sdd では測り直していない)。
- **Implications**:
  - 本体に、プラグインから件数を受け取って出す仕組みを 1 つ加える必要がある。
  - 件数の宣言を `contributes` や `sidebar` に加えると、仕組みの無い本体では kiro が使えなくなる。設計では、そのような本体でも取り込まれる形を選ぶ。

### 件数を渡す方法と、画面を読み込み直さない更新(設計のときの調査)
- **Context**: 要件 1.6 と要件 3 を満たす渡し方を決めるために、2026-12-24 に、今の `plugins/kiro/` と `.host/`(web のコミット `12f7e001`)を読んだ。
- **Findings**(更新):
  - kiro には、スペックの書類が変わったことを、開いている画面に伝える仕組みが無い。`notices.py` は、会話の書き込みを受けて端末へ通知するだけで、確かめるのは書き込みが 60 秒止まったあとか、会話の作業が終わったあとである。
  - 本体の `write_watch` が知らせるのは、会話の中の `Write`・`Edit`・`MultiEdit` だけである。Bash での書き換え、git の操作、会話の作業用フォルダの片付けは知らせない。
  - 本体のサイドバーの会話の状態とベルは、画面が 5 秒ごとにサーバーに問い合わせて更新する。失敗したら前の値を残す。
- **Findings**(渡し方):
  - 本体は、プラグインの `backend/__init__.py` を起動のときに読み込み、`getattr(module, "router", None)` で `router` だけを取り出す。そのモジュールにほかの関数があっても、何も起きない。
  - サーバーのコードは、本体と同じプロセスで動く。
  - プラグインがそのプロジェクトで有効かどうかは、本体の `plugin_host.is_enabled` で分かる。
- **測定**: `.host/`(web のリポジトリ。スペック 103 件、うちアーカイブ済み 95 件)を `FolderHost` で読み、`ScreenService.spec_rows` を 4 回呼んだ。1 回目は 1.34 秒、2〜4 回目は 0.46〜0.47 秒だった。2〜4 回目の内訳は、一覧の行を作る所が約 0.35 秒、承認待ち・回答待ちの状態を読む所が約 0.09 秒である。どちらも、処理の大半はパスの確認とファイルの読み出しである。前に測った 0.25 秒とは、スペックの数も測った場所も違う。
- **Implications**:
  - 変化を漏れなく知らせることはできないので、本体が取り直す形にする。
  - 1 回に 0.5 秒ほどかかるので、開いている画面ごとに計算すると重い。計算の結果を画面どうしで使い回し、同時に走る計算を 1 つにする必要がある。

### web からの依頼と、web から kiro が消えたことの影響(2026-12-25)
- **Context**: web が、確定した取り決めに 2 つの直しを求めた(`docs/web-requests.md` の「再開するときに直す点」)。web からは kiro が消えた。取り決めと、組み合わせの確認の手順が、今も合うかを確かめるために、`.host/`(web のコミット `30ff0590`)を読んだ。
- **Findings**:
  - 本体は、プロジェクトを消すとき(`app/backend/app/main.py` の `delete_project`)、仕事の記録やプラグインの有効・無効の値を先に消し、最後にフォルダを消す。同じ名前で作り直したプロジェクトに、前の記録を出さないためである。件数も、同じ扱いにするのがよい。
  - 画面で変えられるプロジェクトの名前は、表示名だけである。フォルダの名前は変わらないので、名前を変えたときの決まりは要らない。
  - 組み込みのプラグインも、インストールしたプラグインも、サーバーのコードは `plugin_host.load_one` が読み込む。
  - `scripts/host setup` は、`.host/app/plugins/kiro` に、sdd の `plugins/kiro/` へのリンクを作り、サーバーの仮想環境に YAML のパッケージを入れる。
  - 件数を受け取る仕組みは、このコミットにもまだ無い。
- **Implications**:
  - web が求めた 2 つの直しは、どちらも本体の動きについての決まりを変える物である。`sidebar_counts` の名前、引数、返す値、例外の意味は変わらないので、kiro のコードとモデル `SpecAttention` は変えなくてよい。
  - 組み合わせの確認は、web に kiro が無くても、今の手順で行える。

## Architecture Pattern Evaluation

件数を本体に渡す形の比較。

| 形 | 良い所 | 悪い所 | 結果 |
|---|---|---|---|
| サーバーのコードの関数。`backend/__init__.py` に、決まった名前の関数を置く | 仕組みの無い本体は、その関数を見ないだけで済む。宣言を変えない。結果の使い回しと、呼ぶ間隔の調整を、本体が 1 か所でできる。`router` と同じ見つけ方で済む | 関数の処理が終わらないと、本体のスレッドを 1 つ使い続ける | 選んだ |
| HTTP の API と、`plugin.json` のいちばん上の階層の宣言 | 仕組みの無い本体でも取り込まれる。HTTP として単独で試せる | 画面が直接呼ぶと、開いている画面の数だけ計算が走る。サーバーで使い回すには、本体が自分のプロセスの API を HTTP で呼ぶことになる | 選ばない |
| `plugin.json` の `contributes` か `sidebar` に欄を足す | 宣言だけを見れば分かる | 仕組みの無い本体では、kiro の全体が取り込まれない(要件 3 に反する) | 選ばない |
| kiro が、本体のモジュールに関数を登録する(`write_watch.register` と同じ形) | 今ある形に近い | 登録先のモジュールが無い本体では、読み込みの失敗を kiro が受け止める必要がある | 選ばない |
| 件数が変わったときに、kiro が本体に知らせる | 変化がすぐ届く | git の操作や Bash での書き換えを知る方法が無く、漏れる | 選ばない |

## Design Decisions

決めたことと理由は、`design.md` の「Design Decisions」にある。ここには、その元になった整理だけを書く。

- **一般化**: 件数は、スペックの一覧と同じ読み出し(`ScreenService` の中で、一覧の行と承認待ち・回答待ちの状態を一緒に読む所)から求める。画面と、会話の仕組みが無い環境(`FolderHost`)と、本体へ渡す関数の 3 つが、同じ計算を使う。
- **既存の物を使うか、作るか**: 新しいライブラリは要らない。件数の計算と並べ替えは `attention.py` に純粋な関数として足す。
- **簡単にした所**: kiro では件数をキャッシュしない。計算の結果の使い回しは本体だけが行う。

### Lean の条件と受け入れ条件の照合

2026-12-24 に、モデル `SpecAttention` に足した条件を、要件と 1 つずつ比べた。`lean/check` は終了コード 0 で、条件 21 個(もとの 15 個と、足した 6 個)が全部通った。弱めた条件は無い。

| 条件 | 受け入れ条件 | 照合の結果 |
|---|---|---|
| `approvalCount_matches_list` | 1.2、1.4 | 合う。一覧の「承認待ち」の表示は同じ判定(`awaitingApproval`)で出る |
| `answerCount_matches_list` | 1.3、1.5 | 合う。「回答待ち」と出るスペックの、未回答の質問の数の合計になる |
| `count_zero_iff_none_waits` | 1.2、1.3 | 合う。0 件なのに承認待ちや回答待ちのスペックがあることも、その逆も無い |
| `approve_lowers_count` | 1.2、1.3、1.6 | 合う。承認したあとに数え直せば、承認待ちの件数だけが 1 減る。取り直すこと自体はモデルの外 |
| `specList_keeps_rows` | 2.1 | 合う。並べ替えで行が増えも減りもしない。アーカイブ済みを除くのは画面で、モデルの外 |
| `specList_order` | 2.4、2.5、3.2 | 合う。承認待ちか回答待ちのスペックが上に来て、どちらの組の中も更新の新しい順になる |

## Risks & Mitigations
- 件数を渡す形を、web のスペックと別々に決めると、合わなくなる。形は `design.md` の「本体との取り決め」に決めた。web のスペックは、これを受け取って設計する。変えたいときは、両方のスペックを一緒に直す。
- 件数を何度も取り直すと、サーバーの負荷が増える。取り決めで、同時に走る計算を 1 つにし、結果を画面どうしで使い回すことを本体に求める。
- 実装を始めるまでに、kiro と本体のコードが変わる。始めるときに、「今のコード」の項目を確かめ直す。

## References
- 利用者の依頼と回答: `.kiro/specs/pending-approval-notice/qa/`
