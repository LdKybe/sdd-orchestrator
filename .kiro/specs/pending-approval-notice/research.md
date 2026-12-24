# Research & Design Decisions

## Summary
- **Feature**: `pending-approval-notice`
- **Discovery Scope**: Discovery (pre-requirements)
- **Key Findings**:
  - GitLab は、自分の対応が要る物だけの件数を、左のサイドバーに常に出している。
  - よくある不満は、件数が今の値か分からないことと、件数と一覧が食い違うことである。
  - Web チャット本体には、プラグインから受け取った件数をサイドバーやプロジェクトの一覧に出す仕組みが無い。kiro だけの変更では作れない。
  - 今の本体は、プラグインの宣言ファイル(`plugin.json`)に知らない種類の宣言が 1 つでもあると、そのプラグイン全体の取り込みをやめる。件数の渡し方は、これを避けて決める。
- 技術の候補の調査と、技術的に実現できるかの検証は行っていない。出す場所と示し方は利用者が決めており、新しいライブラリを必要としないためである。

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
- **Context**: 変更が kiro と本体のどちらに入るかを確かめる。2026-12-23 に web で調べ、2026-12-24 に、kiro が移った sdd で確かめ直した。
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
- **測定**: 94 件のスペックがあるプロジェクトで、一覧の API に 0.25 秒ほどかかった(2026-12-23 に web で 1 回測った。sdd では測り直していない)。
- **Implications**:
  - 本体に、プラグインから件数を受け取って出す仕組みを 1 つ加える必要がある。
  - 件数の宣言を `contributes` や `sidebar` に加えると、仕組みの無い本体では kiro が使えなくなる。設計では、そのような本体でも取り込まれる形を選ぶ。

## Architecture Pattern Evaluation

設計のときに書く。

## Design Decisions

設計のときに書く。

## Risks & Mitigations
- 件数を渡す形を、web のスペックと別々に決めると、合わなくなる。kiro の設計は、web のスペックの設計と突き合わせてから確定する。
- 件数を何度も取り直すと、サーバーの負荷が増える。件数だけを返す軽い API を、設計で検討する。
- 実装を始めるまでに、kiro と本体のコードが変わる。始めるときに、「今のコード」の項目を確かめ直す。

## References
- 利用者の依頼と回答: `.kiro/specs/pending-approval-notice/qa/`
