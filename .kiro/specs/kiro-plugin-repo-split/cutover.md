# 切り替えの記録: kiro-plugin-repo-split

web(agent-web-developer)の会話と sdd(sdd-orchestrator)の会話が、コミットの SHA と確認の結果を受け渡すための記録である。原本は web にある。sdd の会話は写しに結果を書いて sdd の `main` に push し、web の会話がそれを原本に写す。

## 取り込みに使うコミット

| 項目 | 値 |
|---|---|
| 元の SHA | `25906d6073dfbd54afdafd1bbaba478ef00df285` |
| 2 回目の SHA | **まだ無い。** タスク 1.6 で、web の会話がここに書く |

- **元の SHA**: kiro のプログラムを取るコミット(タスク 2.1)。web の `main` にあり、タスク 1.1〜1.4 の変更を含む。この時点の kiro の版は 1.16.0 である。
- 書類(この `cutover.md` を含む)は、元の SHA ではなく、依頼文に書いてあるコミットから取る。元の SHA のコミットに、このファイルは無い。
- **2 回目の SHA**: タスク 3.5 で使う。上の表に 40 桁の SHA が書かれるまでは、3.5 に進まない。
- 写す物と写す先は、`design.md` の「web と sdd の置き場所の対応」にある。

## 元の SHA の時点の数

### テスト

| 種類 | 合計 | kiro | web | imozuru | 結果 |
|---|---|---|---|---|---|
| サーバー(`app/backend` で `uv run pytest`) | 7140 | 2930 | 4092 | 118 | 全部合格、終了コード 0 |
| 画面(`app/frontend` で `npx vitest run`) | 2059 | 528 | 1510 | 21 | 全部合格、終了コード 0 |
| スキルを試す道具(`.kiro/trials/tests`) | 74 | 74 | — | — | 全部合格 |
| Lean の道具(`lean/tests`) | 52 | 52 | — | — | 全部合格 |

- sdd で走らせたテストの数は、kiro の列の数と比べる(タスク 2.4 と 2.5)。
- サーバーの kiro の 2930 件のうち、規則のモデルと比べる差分テストは、次の 7 ファイルの 104 件である。ファイルは `app/plugins/kiro/backend/tests/` にある。
  - `test_kiro_attention_lean.py`
  - `test_kiro_baseline_lean.py`
  - `test_kiro_guard_lean.py`
  - `test_kiro_mutation_scope_lean.py`
  - `test_kiro_qa_lean.py`
  - `test_kiro_quality_lean.py`
  - `test_kiro_spec_holders_lean.py`
- サーバーと画面は、web の `816fae58` で走らせた。元の SHA との違いは、このスペックの書類だけである。
- スキルを試す道具と Lean の道具は、web の `efb746ae` で走らせた。`.kiro/trials`・`lean/tests`・`app/plugins/kiro` は、`efb746ae` と元の SHA で同じである。
- 今の仕様を分けるスクリプト(`move/split_baseline.py`)のテストは、7 件とも合格した。上の表には含めていない。

### lint

- サーバー(`app/backend` で `uv run ruff check . ../plugins`): 誤りは次の 2 件だけである。どちらも行の長さの誤り(E501)で、`keep-existing-behavior` が直す。sdd では直さず、検査からも外さない(タスク 2.7)。
  - `app/plugins/kiro/backend/kiro_spec/attention.py` の 1 行目
  - `app/plugins/kiro/backend/tests/test_kiro_conversation.py` の 235 行目
- 画面(`app/frontend` で `npm run lint`): 終了コード 0。`efb746ae` で走らせた。

### kiro の規則のモデル

7 個ある。`lean/Models/` の、`BaselineReflect`・`MutationScope`・`OrchestrationGuard`・`QaAnswer`・`QualityGate`・`SpecAttention`・`SpecHolders` である。モデルの検査(`lean/check`)は、この記録のためには走らせていない。

### 今の仕様の要件の番号

`.kiro/baseline/<機能>/requirements.md` にある番号の全部である。欠番は、前のスペックで削除された番号で、写し漏れではない。

| 機能 | 件数 | 番号 | 欠番 |
|---|---|---|---|
| `kiro-orchestration` | 11 | R-1、R-2、R-3、R-4、R-5、R-6、R-7、R-8、R-9、R-10、R-11 | なし |
| `spec-workflow` | 50 | R-1、R-3、R-5、R-6、R-7、R-8、R-9、R-10、R-11、R-12、R-13、R-14、R-15、R-16、R-17、R-18、R-19、R-20、R-21、R-22、R-23、R-24、R-25、R-26、R-27、R-28、R-29、R-30、R-31、R-32、R-33、R-34、R-35、R-36、R-37、R-38、R-39、R-40、R-41、R-42、R-43、R-44、R-45、R-47、R-48、R-49、R-50、R-51、R-52、R-53 | R-2、R-4、R-46 |
| `spec-viewer` | 62 | R-1、R-2、R-3、R-4、R-5、R-6、R-7、R-8、R-9、R-10、R-11、R-12、R-13、R-14、R-15、R-16、R-17、R-18、R-19、R-20、R-21、R-22、R-24、R-25、R-26、R-28、R-29、R-30、R-31、R-33、R-34、R-35、R-36、R-37、R-38、R-39、R-40、R-41、R-42、R-43、R-44、R-45、R-46、R-47、R-48、R-49、R-50、R-51、R-52、R-53、R-54、R-55、R-56、R-57、R-58、R-59、R-60、R-61、R-62、R-63、R-64、R-65 | R-23、R-27、R-32 |
| `project-settings` | 4 | R-1、R-2、R-3、R-4 | なし |
| `lean-model` | 8 | R-1、R-2、R-3、R-4、R-5、R-6、R-7、R-8 | なし |

5 つの機能とも、`kiro-baseline check` は終了コード 0 である。

## 今の仕様を分けるスクリプトの確認(タスク 1.4 で残した分)

- `efb746ae` の写しを一時フォルダに作り、このスペックの反映、`finish`、`remove` の順に走らせた。どれも終了コード 0 だった。反映では、写しの `spec.json` に `baseline_acknowledged` を書いた。
- そのあとの `kiro-baseline check` は、sdd の側の 5 つの機能も、web の側に残る 12 の機能も、終了コード 0 だった。
- リポジトリの `.kiro/baseline/` は変えていない。

## 元の SHA より後の決まり

- web では、移す範囲(`design.md` の「web と sdd の置き場所の対応」の表にある物)を変えない。例外は、同じ所の「web で変えてよい物」の表にある物だけである。表に当てはまらない変更を見つけたら、作業を止めて報告する。
- `keep-existing-behavior` の変更は、元の SHA より後に web に入る。2 回目の取り込み(タスク 3.5)で、必ず sdd に写す。
- kiro を急いで直す必要が出たら、web ではなく sdd で直す。

## 2 回目の取り込みの記録

未記入。タスク 1.6 で web の会話が、2 回目の SHA の時点の数、モデル、要件の番号、今の仕様を変えたスペックの名前、`test_kiro_behavior_lean.py` の確認の結果を書く。タスク 3.5 で sdd の会話が、取り込みの結果を書く。

## sdd の側の結果(タスク 2〜4)

### 最初の取り込み(2.1)

| 項目 | 値 |
|---|---|
| 写した web のコミット | `25906d6073dfbd54afdafd1bbaba478ef00df285` |
| `web-import` のコミット | `7597dc0379729129cf6f0328fd9f8d4071634e58` |

- 対応の表で両方向に比べた結果: web 499 個、sdd 499 個、ファイルの有無・中身・実行権限の差は 0 個。比べたスクリプトは `move/import_web.py`(`compare`)。
- push の前に、鍵・トークン・メールアドレス・IP アドレスを探した。見つかったのは、テストの見本の値だけである。
- `main` を先に push し、既定のブランチが `main` であることを確かめてから、`web-import` を push した。PAT で書き込めることも確かめられた。

### sdd で走らせたテスト(2.4〜2.7)

`scripts/host test`(部分を指定しない)の結果。`lint` の既知の 2 件のために、終了コードは 1 である。

| 部分 | 件数 | 元の数(kiro の列)との比べ |
|---|---|---|
| `backend` | 2926 件合格 | 2930 件から、消した 2 ファイルの 4 件(`test_kiro_boundary_sync_installed.py` の 3 件と `test_kiro_boundary_image_step.py` の 1 件)を引いた数と同じ |
| `frontend` | 528 件合格 | 同じ |
| `lean` | モデル 7 個の検査が全部通過、道具のテスト 52 件合格 | 同じ |
| `trials` | 74 件合格 | 同じ |
| `scripts` | 24 件合格 | sdd で加えた `scripts/host` のテスト |
| `lint` | 誤り 2 件(下の既知の誤り) | 同じ |

- **既知の lint の誤り**: `plugins/kiro/backend/kiro_spec/attention.py` の 1 行目と、`plugins/kiro/backend/tests/test_kiro_conversation.py` の 235 行目。どちらも行の長さ(E501)で、`keep-existing-behavior` が直す。sdd では直さず、検査からも外していない。
- わざと誤りを入れたファイルを、ruff・oxlint・画面の文の検査・型の検査の 4 つがそれぞれ見つけた。
- ブラウザのテスト 4 本を、`.host/` でビルドした画面で走らせ、どれも終了コード 0 だった。

### 本物のインストールの確認(3.2)

`ELAN_HOME` を消し、ホームと保存先(`CLAUDE_CONFIG_DIR`)を空の一時フォルダにして、`kiro-lean run` を走らせた。

| 回 | 結果 | かかった時間 |
|---|---|---|
| 1 回目 | elan 4.5.0 と Lean 4.36.0 を取得した。`lean` は `<保存先>/kiro/tools/elan/bin/lean` で、`lean --version` は指定どおりの 4.36.0。走らせたコマンドの終了コード(3)がそのまま返った | 30 秒 |
| 2 回目 | 取得せずに、同じ版を返した | 0.1 秒 |

保存先は 3.1 GB になり、ホームには何も置かれなかった。

### 本物のインストールの確認(3.3)

`bwrap`・`lean`・`lake` を外した `PATH` と、3.2 と同じ保存先で、`kiro-lean run` を 2 回走らせた。1 回目に bubblewrap 0.8.0-2+deb12u1 を snapshot.debian.org から取得し、2 回目は取得しなかった。どちらも `<保存先>/kiro/tools/bwrap-0.8.0-2+deb12u1/bwrap` で、隔離した環境(`--unshare-all`)を作れた。取り出した `bwrap` は、イメージの `/usr/bin/bwrap` と中身が同じである。

### 無ければインストールする動きでの検査(3.4)

`8fcb290`(書類だけを加えて書き直す前の 3.4 のコミット。コードは 3.4 のコミットと同じ)で走らせた。

| 確認 | 結果 |
|---|---|
| `lean`・`lake`・`bwrap` を `PATH` から外し、`ELAN_HOME` を消した `lean/check` | 終了コード 0。モデル 7 個 |
| 同じ状態でネットワークも切った `lean/check` | 終了コード 1。理由が出る。残るのは `install.lock` だけ |
| `kiro-quality check --phase final`(起点は `7597dc0379729129cf6f0328fd9f8d4071634e58`) | 終了コード 0。カバレッジ 6122/6154、ミューテーション 1233 件で残り 0、関数の大きさの違反 0、緩めた基準なし。対象外にするコメント 9 件(すべて理由あり) |
| `scripts/host test` | 終了コード 1。原因は、既知の lint の誤り 2 件(E501)だけ。backend 3008、frontend 528、lean のモデル 7 と 55、trials 74、scripts 24 はすべて合格 |

### 途中で止めたインストールの確認(3 の点検の直し)

本物の Lean のインストールを `kill -TERM` で止め、すぐに `kiro-lean run lean --version` を 2 つ同時に走らせた。

| 止めた時 | 残った子 | 次の 2 つ |
|---|---|---|
| 取得の途中 | `elan` が動き続けた | どちらも終了コード 0(82 秒)。インストールしたのは 1 つだけ |
| 展開の途中(18,249 ファイルを書いた後) | `elan` が動き続けた | どちらも終了コード 0(55 秒)。インストールしたのは 1 つだけ |

次の 2 つは、残った `elan` が終わるまで待ってから始めた。終わった後の保存先は `elan`・`bwrap-0.8.0-2+deb12u1`・`install.lock` だけで、`elan` のプロセスは残っていない。直す前は、展開の途中で止めると、次のインストールが終了コード 1 になった(点検の再現)。

点検の直しのあと、`8d394db` で `kiro-quality check --phase final`(起点は `7597dc0379729129cf6f0328fd9f8d4071634e58`)を走らせ直した。終了コード 0、カバレッジ 6127/6159、ミューテーション 1254 件で残り 0、緩めた基準なし、対象外にするコメント 6 件(すべて理由あり)。

## インストールする版(タスク 4)

| 版 | コミットの SHA |
|---|---|
| 最初の版(4.1) | **まだ無い** |
| 次の版(4.2) | **まだ無い** |

## プレビューの確認(タスク 5.1)

未記入。

## 本番の確認(タスク 5.2)

未記入。

## kiro を消した web の確認(タスク 7)

### プレビュー(7.1)

未記入。

### 本番(7.2)

未記入。
