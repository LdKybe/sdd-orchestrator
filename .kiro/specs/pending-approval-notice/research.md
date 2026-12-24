# Research & Design Decisions

## Summary
- **Feature**: `pending-approval-notice`
- **Discovery Scope**: Discovery (pre-requirements)
- **Key Findings**:
  - GitLab は、自分の対応が要る物だけの件数を、左のサイドバーに常に出している。
  - よくある不満は、件数が今の値か分からないことと、件数と一覧が食い違うことである。
  - Web チャット本体には、プラグインから受け取った件数をサイドバーやプロジェクトの一覧に出す仕組みが無い。kiro だけの変更では作れない。
- 技術の候補の調査と、技術的に実現できるかの検証は行っていない。出す場所と示し方は利用者が決めており、新しいライブラリを必要としないためである。

## Research Log

### Similar Systems
- **Context**: 自分の承認や回答を待つ物があることを、ほかの Web アプリがどう知らせているかを確かめる。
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
- **Context**: 変更が kiro と本体のどちらに入るかを確かめる。
- **Sources Consulted**: `app/plugins/kiro/backend/kiro_spec/attention.py`、`app/plugins/kiro/frontend/pages/specs.tsx`、`app/frontend/src/components/plugin-sidebar-items.tsx`、`app/frontend/src/plugin-host/types.ts`、`app/frontend/src/routes/root.tsx`、`app/frontend/src/routes/projects.tsx`、ブランチ `agent/plugin-git-install`
- **Findings**:
  - 承認待ち・回答待ちの判定は `attention.py` の `waits` にあり、Lean のモデル `SpecAttention` がある。
  - スペックの一覧の API は、スペックごとに判定の結果を返している。会話の作業用フォルダにあるスペックも含む。
  - サイドバーの項目は、本体が、プラグインの宣言にある名前だけを出している。件数を渡す方法は無い。
  - プロジェクトの一覧のカードに、プラグインが何かを出す方法も無い。
  - 実装中の `agent/plugin-git-install` にも、件数を渡す仕組みは無い(2026-12-23)。
  - 94 件のスペックがあるプロジェクトで、一覧の API に 0.25 秒ほどかかった(1 回の測定)。
- **Implications**: 本体に、プラグインから件数を受け取って出す仕組みを 1 つ加える必要がある。

## Architecture Pattern Evaluation

設計のときに書く。

## Design Decisions

設計のときに書く。

## Risks & Mitigations
- 始めるまでに、kiro と本体のコードが変わる。始めるときに、「今のコード」の項目を確かめ直す。
- 件数を何度も取り直すと、サーバーの負荷が増える。件数だけを返す軽い API を、設計で検討する。

## References
- 利用者の依頼と回答: `.kiro/specs/pending-approval-notice/qa/`
