# 引き継ぎ: kiro-plugin-repo-split

実装を引き継ぐ会話は、ここから始める。ブランチは `agent/kiro-plugin-repo-split-2`。

この書類では、Web チャットのリポジトリ(agent-web-developer)を **web**、sdd-orchestrator を **sdd** と略すことがある。

## 今どこか(2026-12-24)

- 要件・設計・タスクは承認済みで、決着していない質問は無い。
- タスク 1.1〜1.4 は済み、main に入っている(`096a4cfb`)。1.5 は今始めてよい。実装で分かったことは、`tasks.md` の終わりの「Implementation Notes」にある。
- `composer-draft-fixes` と `baseline-source-sync` は、main に入り、アーカイブも済んだ。
- `keep-existing-behavior` は待たない。その分は、タスク 4 の前に 1 回だけ写す(2 回目の取り込み。タスク 1.6 と 3.5)。
- 1.4 の確認が 1 つ、1.5 に残っている。今の仕様の写しを分けた結果が、`kiro-baseline check` に通ることである。
- 書類は、main の `825c86e1` に合わせて見直した。要件の中身と設計の判断は変えていない。
- `role-unit-removal` と `plugin-git-install` は、main にも本番にも入っている。`plugin-git-install` は `1836263b` を本番に反映し、今の仕様への反映とアーカイブまで済んだ。
- `sdd-orchestrator` は GitHub にあり、本番の PAT で読める。まだコミットの無い空のリポジトリである。
- プレビューの PAT も有効になった。

## 実装を始める条件

条件ごとに、いつまでに要るかが違う。

| 条件 | いつまでに要るか | 今の状態 |
|---|---|---|
| 1. 移す 5 つの機能の今の仕様が今のソースに合っていて、web に残る 3 つの機能にも、すでに消したモデルの式の写しが残っていない | 1.5 の前 | 済み。`096a4cfb` で、`kiro-baseline check` が全部の機能で終了コード 0 になる |
| 2. `plugin-git-install` が本番に入り、今の仕様への反映も済んでいる | 1.1 の前 | 済み |
| 3. GitHub に空の非公開リポジトリ `sdd-orchestrator` があり、PAT で読み書きできる | 2 の前 | リポジトリはあり、読める。書き込みは、2.1 の push で初めて確かめることになる |
| 4. Web チャットに `sdd-orchestrator` のプロジェクトがあり、そこで kiro のプラグインが有効になっている | 2 の前 | 済み。利用者が画面で確かめた |

`quality-check-speed` は、kiro を移したあとに sdd-orchestrator で行う。それまで web に入れない。

## 次にすること

1. web の会話が、1.5 を行う。設計は `825c86e1` に合わせてあるので、そのあとの変更で設計と食い違う所が無いかを見る。とくに、テストの件数、`_READ_ONLY_MOUNTS`、`lean_oracle.py`、`Dockerfile`、`healthcheck.sh` を確かめる。
2. sdd-orchestrator のプロジェクトで会話を始め、下の依頼文を渡す。その会話が、タスクの 2〜4 を行う。2 回目の SHA がまだ無ければ、3.4 で止まる。
3. `keep-existing-behavior` が main に入り、今の仕様への反映とアーカイブも済んだら、web の会話が 1.6 を行う。sdd の会話が止まっていれば、下の「続きを頼む依頼文」を渡す。
4. web の会話が、GitHub の `LdKybe/sdd-orchestrator` の main から、`.kiro/specs/kiro-plugin-repo-split/` の `cutover.md` と `tasks.md` を読む。タスク 2〜4 に全部チェックが付き、2 つの版の SHA が書いてあれば、5〜7 を行う。5 と 7 には、利用者に頼むことがある(`tasks.md` の初めの表)。
5. 最後の検証(`/kiro:validate-impl`)が `GO` になったら、設計の「Migration Strategy」の終わりにある 4 つの手順で、今の仕様を移す。

### sdd-orchestrator の会話に渡す依頼文

前提: sdd-orchestrator のプロジェクトで、kiro のプラグインが有効になっている。この会話を始める時点では、sdd-orchestrator に kiro のスキルも `CLAUDE.md` も無い。スキルは、Web チャットに組み込まれている物を使う。

> kiro を、Web チャットのリポジトリからこのリポジトリに移します。このプロジェクトで kiro のプラグインが有効なことが前提です。
>
> 1. **書類**: GitHub の `LdKybe/agent-web-developer` を、コミット `<タスク 1.5 で cutover.md を入れて push したコミットの SHA>` で、このプロジェクトの中の `.host/` に取得してください(`.host/` は git の管理から外します)。その中の `.kiro/specs/kiro-plugin-repo-split/` を、このリポジトリの `.kiro/specs/` に写し、`HANDOFF.md`・`requirements.md`・`design.md`・`tasks.md`・`cutover.md` を読んでください。
> 2. **kiro のプログラム**: `cutover.md` に「元の SHA」と書いてあるコミットに `.host/` を切り替え、そこから取ってください。書類のコミットとは別のコミットです。
> 3. 【sdd】の付いたタスク 2〜4 を行ってください。web の中身をそのまま写したコミットは `web-import` ブランチに置き、ほかの作業は `main` ブランチで行います。push 先は、このリポジトリのこの 2 つのブランチです。Web チャットのリポジトリには push しないでください。
> 4. タスク 3.4 まで済んだら、GitHub の `LdKybe/agent-web-developer` の `main` にある `cutover.md` を読み、「2 回目の SHA」があれば 3.5 に進んでください。まだ無ければ、そこまでの結果を push し、待っていることを写した `cutover.md` に書いて push し、止まってください。
> 5. 終わったら、結果と push したコミットの SHA を、写した `cutover.md` に書き、`main` に push して終わってください。Web チャットの側の会話が、GitHub の `main` からそれを読みます。途中で進められなくなったときも、理由を `cutover.md` に書いて push してください。利用者に、SHA や結果を伝えるよう頼む必要はありません。

### 続きを頼む依頼文(sdd の会話が 3.4 で止まったあとに渡す)

> GitHub の `LdKybe/agent-web-developer` の `main` にある `.kiro/specs/kiro-plugin-repo-split/cutover.md` に「2 回目の SHA」が書かれたので、それを読んで、タスク 3.5 から 4 の終わりまでを続けてください。

## 今の仕様への反映で、一度エラーになる見込み

最後の検証のあとに `/kiro:reflect` を走らせると、「スペックが始まったあとに、別の変更がこの機能を反映しています」というエラーになる見込みである。`096a4cfb` の時点で `kiro-baseline plan kiro-plugin-repo-split` を走らせると、次の 5 つの機能でエラーになる。

| 機能 | 反映の回数(始まったとき → 今) | 間に反映したスペック |
|---|---|---|
| `plugins` | 0 → 2 | `plugin-git-install`・`baseline-source-sync` |
| `kiro-orchestration` | 1 → 3 | `restore-subsession-nesting`・`baseline-source-sync` |
| `lean-model` | 1 → 2 | `baseline-source-sync` |
| `spec-viewer` | 5 → 8 | `qa-panel-removal`・`composer-draft-fixes`・`baseline-source-sync` |
| `spec-workflow` | 11 → 12 | `baseline-source-sync` |

`keep-existing-behavior` が入ると、回数はさらに変わる。反映のときに `plan` を走らせ直し、間の変更を読む。このスペックの差分をそのまま当てられるときに限り、`spec.json` の `baseline_acknowledged` に今の回数を書いて、やり直す。当てられないときは、書かずに統括者に報告する。

## まだ確かめていないこと

- kiro の Lean のテストを、`.host/` にリンクした形で走らせること(タスク 2.4)
- 画面のテストの設定を `scripts/` に置いて走らせること(タスク 2.5)
- Lean などを外したイメージのビルドと、その中でのインストール(タスク 6.4 と 7.1)。今のコンテナの中では、インストールした Lean と bubblewrap だけで、`lean/check` が全部通ることを確かめた

## 守ること

- 元の SHA より後は、web の移す範囲(設計の「web と sdd の置き場所の対応」の表)を、同じ所の「web で変えてよい物」を除いて変えない。`keep-existing-behavior` の変更は、2 回目の取り込みで必ず sdd に写す。
- 本番でインストールした kiro を確かめた記録がそろうまで、kiro を外すコミットを main に入れない(要件 6.2)。
- Web チャットのリポジトリに kiro のプログラムを残さない。過去のスペックの書類は残す(Q-03)。
- 利用者への質問は、1 回に 1 問、1 問に 1 つの機能だけにする(Q-05)。
- 会話どうしの受け渡しを、利用者に頼まない。`cutover.md` に書いて push する。
