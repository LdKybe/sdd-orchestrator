# 切り替えの記録: kiro-plugin-repo-split

web(agent-web-developer)の会話と sdd(sdd-orchestrator)の会話が、コミットの SHA と確認の結果を受け渡すための記録である。原本は web にある。sdd の会話は写しに結果を書いて sdd の `main` に push し、web の会話がそれを原本に写す。

## sdd の側の今の状態

2026-12-24 の時点。sdd の会話が途中で終わったときは、ここから続ける。

**済んだこと**

- タスク 2〜4 は全部済み、点検にも合格した。
- インストールに使う版は 1.18.2 と 1.18.4 で、SHA は「インストールする版(タスク 4)」にある。どちらも push 済みで、変えない。
- 説明に残っていた、移す前の場所(`app/plugins/kiro/…`)を直した(「直さずに残した物」の 1)。
- 最後の全体テストに合格した(「最後の全体テスト」)。
- web のタスク 5.1(プレビューでの確認)は、全項目合格で済んだ。kiro の直しは無い(「プレビューの確認(タスク 5.1)」)。

**並行して進めていること**

- web から引き継いだ 5 つのスペック(pending-approval-notice、quality-check-speed、verification-record、real-time-test-removal、quality-settings-screen)を、それぞれのブランチ `agent/<名前>` で進めている。進み具合は、ブランチの `.kiro/specs/<名前>/spec.json` を見る(無ければ、まだ作っていない)。web への依頼は「引き継いだスペックから、Web 側への依頼」にある。

**次にすること**

1. Web 側のタスク 5.2・6・7 が済むのを待つ。このスペックのために sdd ですることは無い。ただし、5.2 と 7.2 の時間が決まったら、sdd の重い検査を止めて時間をずらす。Web 側で要る物は、「Web チャットの側の会話への依頼」と「タスク 5 で気を付けること」にある。
2. 最後の検証が `GO` になり、web でこのスペックを今の仕様に反映したら、`design.md` の「Migration Strategy」の手順 2 を行う。web の会話が手順 3 を終えたら、手順 4 を行う。それまで、sdd の今の仕様を変えるスペックを反映しない。

## 取り込みに使うコミット

| 項目 | 値 |
|---|---|
| 元の SHA | `25906d6073dfbd54afdafd1bbaba478ef00df285` |
| 2 回目の SHA | `12f7e001a27d9510a6a0141374cef476b6ee54ea` |

- **元の SHA**: kiro のプログラムを取るコミット(タスク 2.1)。web の `main` にあり、タスク 1.1〜1.4 の変更を含む。この時点の kiro の版は 1.16.0 である。
- 書類(この `cutover.md` を含む)は、元の SHA ではなく、依頼文に書いてあるコミットから取る。元の SHA のコミットに、このファイルは無い。
- **2 回目の SHA**: 2 回目の取り込み(タスク 3.5)で使うコミット。web の `main` にあり、`keep-existing-behavior` の変更と、その今の仕様への反映とアーカイブを含む。この時点の kiro の版は 1.17.0 である。このコミットの `cutover.md` には、2 回目の SHA は書かれていない。web の `main` の新しい方を読む。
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

- サーバー(`app/backend` で `uv run ruff check . ../plugins`): 誤りは次の 2 件だけである。どちらも行の長さの誤り(E501)で、`keep-existing-behavior` のブランチの `8734cac6` で直った。2 回目の SHA には無い。2 回目の取り込みまでは、sdd では直さず、検査からも外さない(タスク 2.7)。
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

- 2 回目の SHA のあとは、web の移す範囲(`design.md` の「web と sdd の置き場所の対応」の表にある物)を、どの仕事も変えない。例外は、`lean/lakefile.toml` と `lean/README.md` にある、web のモデルについての行だけである。ほかの変更を見つけたら、作業を止めて報告する。
- `keep-existing-behavior` の変更は、元の SHA より後に web に入った。2 回目の SHA に全部入っているので、2 回目の取り込み(タスク 3.5)で、必ず sdd に写す。
- kiro を急いで直す必要が出たら、web ではなく sdd で直す。

## 2 回目の取り込みの記録

### 2 回目の SHA の時点の数

どれも、2 回目の SHA のコミットで計測した。

| 種類 | 合計 | kiro | web | imozuru | 結果 |
|---|---|---|---|---|---|
| サーバー(`app/backend` で `uv run pytest`) | 7599 | 3286 | 4195 | 118 | 全部合格、終了コード 0 |
| 画面(`app/frontend` で `npx vitest run`) | 2093 | 528 | 1544 | 21 | 全部合格、終了コード 0 |
| スキルを試す道具(`.kiro/trials/tests`) | 74 | 74 | — | — | 全部合格 |
| Lean の道具(`lean/tests`) | 52 | 52 | — | — | 全部合格 |

サーバーの kiro の 3286 件のうち、規則のモデルと比べる差分テストは、次の 8 ファイルの 106 件である。ファイルは `app/plugins/kiro/backend/tests/` にある。

| ファイル | 件数 |
|---|---|
| `test_kiro_attention_lean.py` | 7 |
| `test_kiro_baseline_lean.py` | 3 |
| `test_kiro_behavior_lean.py` | 2 |
| `test_kiro_guard_lean.py` | 3 |
| `test_kiro_mutation_scope_lean.py` | 4 |
| `test_kiro_qa_lean.py` | 20 |
| `test_kiro_quality_lean.py` | 5 |
| `test_kiro_spec_holders_lean.py` | 62 |

- lint: サーバー(`app/backend` で `uv run ruff check . ../plugins`)は誤り 0 件。画面(`app/frontend` で `npm run lint`)は終了コード 0。
- kiro の規則のモデル: 8 個。元の SHA の 7 個と、`BehaviorKeep` である。モデルの検査(`lean/check`)は、今回は走らせていない。

### `test_kiro_behavior_lean.py` の確認

`from kiro_places import LEAN_DIR`(22 行目)で `lean/` の場所を読み込み、27 行目で渡している。タスク 3.5 で直す物は無い。

### 2 回目の SHA の時点の、今の仕様の要件の番号

| 機能 | 件数 | 番号 | 欠番 |
|---|---|---|---|
| `kiro-orchestration` | 11 | R-1、R-2、R-3、R-4、R-5、R-6、R-7、R-8、R-9、R-10、R-11 | なし |
| `spec-workflow` | 56 | R-1、R-3、R-5、R-6、R-7、R-8、R-9、R-10、R-11、R-12、R-13、R-14、R-15、R-16、R-17、R-18、R-19、R-20、R-21、R-22、R-23、R-24、R-25、R-26、R-27、R-28、R-29、R-30、R-31、R-32、R-33、R-34、R-35、R-36、R-37、R-38、R-39、R-40、R-41、R-42、R-43、R-44、R-45、R-47、R-48、R-49、R-50、R-51、R-52、R-53、R-54、R-55、R-56、R-57、R-58、R-59 | R-2、R-4、R-46 |
| `spec-viewer` | 62 | R-1、R-2、R-3、R-4、R-5、R-6、R-7、R-8、R-9、R-10、R-11、R-12、R-13、R-14、R-15、R-16、R-17、R-18、R-19、R-20、R-21、R-22、R-24、R-25、R-26、R-28、R-29、R-30、R-31、R-33、R-34、R-35、R-36、R-37、R-38、R-39、R-40、R-41、R-42、R-43、R-44、R-45、R-46、R-47、R-48、R-49、R-50、R-51、R-52、R-53、R-54、R-55、R-56、R-57、R-58、R-59、R-60、R-61、R-62、R-63、R-64、R-65 | R-23、R-27、R-32 |
| `project-settings` | 4 | R-1、R-2、R-3、R-4 | なし |
| `lean-model` | 8 | R-1、R-2、R-3、R-4、R-5、R-6、R-7、R-8 | なし |

- 元の SHA から増えたのは、`spec-workflow` の R-54〜R-59 の 6 件である。ほかの 4 つの機能の番号は、元の SHA と同じである。
- 今の仕様を変えたスペックは、`keep-existing-behavior` だけである(`39047c96`)。
- 5 つの機能とも、`kiro-baseline check` は終了コード 0 である。

### 元の SHA から 2 回目の SHA までに、移す範囲を変えたコミット

`git log 25906d60..12f7e001` で確かめた。設計の「web で変えてよい物」に当てはまらない変更は無い。

- `app/plugins/kiro/` と kiro のモデル: `keep-existing-behavior` のブランチの変更だけである。次の 2 つは、コミットの題にスペックの名前が無いが、同じブランチで行った、テストと書式の直しである。kiro の動きは変えていない。
  - `450c017c`: `test_kiro_attention_lean.py` が、乱数の入力によって時々落ちるのを直した。
  - `8734cac6`: 行の長さの誤り 2 件を直した。
- `lean/lakefile.toml` と `lean/README.md`: `keep-existing-behavior` のほかに、`notification-history` が、web のモデル `NotificationHistory` の行を足した(`59548d54`)。kiro のモデルの行は変えていない。足した行は、sdd の `main` では要らない。
- `lean/` の道具とそのテスト、`.kiro/trials/`: 変更は無い。

### 移す範囲の外で `keep-existing-behavior` が変えた物

タスク 3.5 で読み、sdd に要る分を手で合わせる。

- `CLAUDE.md`
- `.kiro/settings/behavior.yaml`
- `.kiro/settings/wording.yaml`(`notification-history` と `pending-approval-notice` の変更も入っている)
- `.kiro/steering/structure.md`(`notification-history` の変更も入っている)

### 取り込みの結果(タスク 3.5)

| 項目 | 値 |
|---|---|
| 写した web のコミット | `12f7e001a27d9510a6a0141374cef476b6ee54ea` |
| `web-import` のコミット(品質検査の新しい起点) | `cce8ae66f99a7504806342c4441932ea9ef4732a` |
| `main` に取り込んだマージコミット | `44fcdfd` |

- 対応の表で両方向に比べた結果: web 517 個、sdd 517 個、ファイルの有無・中身・実行権限の差は 0 個。
- 鍵・トークン・メールアドレス・IP アドレスを探した。見つかったのは、テストの見本の値(`t@example.com`)だけである。
- 衝突は 4 ファイル: `lean/lakefile.toml`・`lean/README.md`(kiro のモデルだけを残し、`BehaviorKeep` を加えた)、`plugins/kiro/README.md`(sdd の説明を残し、コマンドの一覧に `kiro-behavior` を加えた)、`test_kiro_claude_plugin.py`(両方の import を残した)。
- `host.json` を 2 回目の SHA に変え、`scripts/host setup` を走らせ直した。

`scripts/host test`(部分を指定しない)は、終了コード 0 である。

| 部分 | 件数 | 元の数(kiro の列)との比べ |
|---|---|---|
| `backend` | 3369 件合格 | 3286 件から、消した 2 ファイルの 4 件を引き、sdd で加えた 87 件(3.1〜3.4 と点検の直しの 86 件、3.5 の 1 件)を足した数と同じ |
| `frontend` | 528 件合格 | 同じ |
| `lean` | モデル 8 個(`BehaviorKeep` を含む)の検査が全部通過、道具のテスト 55 件合格 | 52 件に、3.4 で加えた 3 件を足した数と同じ |
| `trials` | 74 件合格 | 同じ |
| `scripts` | 24 件合格 | sdd で加えた `scripts/host` のテスト |
| `lint` | 誤り 0 件 | 同じ |

- `kiro-quality check --phase final`(起点は `web-import` の新しいコミット): 終了コード 0。カバレッジ 8818/8858、ミューテーションテストの残り 0、緩めた基準なし。
- 今の仕様: 5 つの機能の `kiro-baseline check` は、すべて終了コード 0。要件の件数は 11・56・62・4・8 で、上の表と同じである。
- `kiro-behavior` コマンドと、フック `hooks/behavior-check` がある。YAML のパッケージを用意できないとき、`kiro-behavior` が「確かめられませんでした」と終了コード 2 を返すように、`behavior_check.py` を直した。
- `test_kiro_boundary_behavior.py` の、本物の vitest を使う 2 件は、web の画面のフォルダの場所を `.host/` に直した。
- 移す範囲の外の物: `.kiro/settings/behavior.yaml` は、sdd のテストの走らせ方で新しく書いた。まっさらな複製で、サーバー・Lean のモデルと比べるテスト・Lean の道具・画面のテストを 1 件ずつ書き換えて `kiro-behavior tests` を走らせ、4 件とも走って通った。`.kiro/settings/wording.yaml` は、2 回目の SHA の物に置き換えた。`CLAUDE.md`・`.kiro/steering/` には、sdd に要る分だけを足した。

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

### Claude Code へのインストールの確認(4.1・4.2)

`main` を push したあと、HOME と `CLAUDE_CONFIG_DIR` を試し用の空のフォルダに替え、GitHub の sdd からインストールした。`~/.claude` の実物には入れていない。

| 確認 | 結果 |
|---|---|
| マーケットプレイスの追加とインストール | 成功。kiro 1.18.0、スキル 20 個、エージェント 5 個、フックは PreToolUse と PostToolUse |
| インストールされたファイル | `cc2dc49` の `plugins/kiro` と同じ(Claude Code が作る `.in_use` だけが多い) |
| フックを、インストールした場所から直接走らせる | `hooks/qa-check` は壊れた質問のファイルを終了コード 2 で知らせた。`kiro-guard` は実装者の QA の書き込みを終了コード 2 で断った |
| `claude -p` で使う | スキル 20 個とエージェント 5 個が見え、`/kiro:spec-status` が動いた |
| 1.18.0 から 1.18.1 への更新(`claude plugin marketplace update` と `claude plugin update`) | 成功。1.18.1 のファイルは `0d6f37b` と同じ。1.18.0 のフォルダも保存先に残る |

- 上の表は 1.18.0 と 1.18.1 の結果である。点検の直しのあと、1.18.2 のインストールと 1.18.3 への更新も同じやり方で確かめ、どちらも成功した。ファイルは `a9dcb15`・`cebb7db` と同じで、スキル 20 個、エージェント 5 個、フック 2 種類である。フックの直接の実行と `claude -p` は、走らせ直していない(1.18.0 からの違いは、説明の文、テストのコメント、版の番号だけ)。
- 1.18.3(`cebb7db`。走らせた `d3d325d` との違いは書類だけ)での `scripts/host test` は終了コード 0(`backend` 3370、`frontend` 528、`lean` の道具 55、`trials` 74、`scripts` 24、`lint` 0 件。6 つの部分がすべて成功)。1.18.2 でも終了コード 0 で、`backend` と `frontend` の数は同じだった。`kiro-quality check --phase final`(起点は `cce8ae6`)は、1.18.1 の時点(`5c70a0e`)で終了コード 0。カバレッジ 8818/8858、ミューテーション 1328 件で残り 0、緩めた基準なし。
- `claude -p` の確認は、試し用のフォルダではログインしていないので動かない。いつものログインのまま、`--plugin-dir` でインストール済みのフォルダを渡して確かめた。会話の中でフックが実際に働くことは、ここでは見ていない。
- コマンドの名前だけで呼ぶと、`PATH` で先に見つかる物が動く。このコンテナでは `kiro-root` が組み込みの `/opt/app/plugins/kiro` を返し、組み込みに無い `kiro-behavior` はインストールした版の物になった。組み込みの kiro がある間は、5.1 の確認でも、どちらのコマンドが動いたかを `command -v` で見る必要がある。
- イメージの `/usr/local/bin/kiro-lean` は、`run` の無い古い版である。
- 1.18.0 での `scripts/host test` は終了コード 0(`backend` 3370、`frontend` 528、`lean` のモデル 8 と道具 55、`trials` 74、`scripts` 24、`lint` 0 件)。`backend` と `lint` だけは、テストを 1 件加えたあとに走らせ直した数である。3.5 より 1 件多いのは、このテストである。
- `.kiro/settings/wording.yaml` は、2 回目の SHA の物に置き換えたうえで、先頭のコメントの場所だけを sdd に直した。

## インストールする版(タスク 4)

| 版 | コミットの SHA | 使い方 |
|---|---|---|
| 最初の版(4.1) | `a9dcb156baeffad19fb643c16050d341b9dd8b31`(kiro 1.18.2) | 先にインストールする |
| 次の版(4.2) | `ad5513feab2afdee759fa944e97e67bc3bc18fca`(kiro 1.18.4) | 更新先。最後はこの版にする |
| 使わない版 | `cebb7db065501133bb0fbba1b75d78e2f512d289`(kiro 1.18.3) | インストールしない |

5.1 と 5.2 では、1.18.2 を SHA を指定してインストールし、1.18.4 に更新する。1.18.3 は使わない。インストールが何も表示せずに待ち続けることがあり、1.18.4 で直したためである。1.18.0(`cc2dc49`)と 1.18.1(`0d6f37b`)も使わない。`lean-tools/README.md` に、web だけにある場所への案内が残っていたためである。

1.18.4 は、`main` の先頭の kiro の版である。`main` には書類のコミットも続くので、版は上の SHA で示す。

### 1.18.4 の確認

| 確認 | だれが | コミット | 結果 |
|---|---|---|---|
| `scripts/host test` | 実装者 | `59bdcab` | 終了コード 0。`backend` 3379、`frontend` 528、`lean` のモデル 8 と道具 55、`trials` 74、`scripts` 24、`lint` 0 件。`backend` は、加えたテストの 9 件だけ増えた |
| `kiro-quality check --phase final`(起点は `cce8ae6`) | 実装者 | `59bdcab` | 終了コード 0。カバレッジ 8865/8905、ミューテーション 1372 件で残り 0、緩めた基準なし |
| 点検(`kiro:review`) | 別の点検者 | `1aafeac`、`59bdcab` | 1 回目(`1aafeac`)は不合格。理由は、`design.md` に新しい動きとテストの境界が書かれていないこと。中身を下の「依頼 2」に加え、2 回目(`59bdcab`)は合格。原本への追記が、最後の検証の前に済むことが条件である |
| 本物のプロセス | 実装者 | `1aafeac` の、表示の文に空白を入れる前のコード | ロックを持つ子を残し、上限を 3 秒にして走らせた。YAML と Lean のどちらも、待つことを 1 回表示し、理由を返して止まった。残った子は動き続けた |
| Claude Code で 1.18.2 から 1.18.4 に更新 | 実装者 | `a9dcb15` から `ad5513f` | 成功。試し用の空の設定で、GitHub から SHA を指定してインストールし、更新した。ファイルは各コミットの `plugins/kiro` と同じ。スキル 20 個、エージェント 5 個、フック 2 種類。更新後の `hooks/qa-check` は、壊れた質問のファイルを終了コード 2 で知らせた |

`59bdcab` と `ad5513f` の違いは、この `cutover.md` だけである。

Claude Code では、SHA を指定した登録は、`claude plugin update` だけでは新しい版に進まない。登録の `ref` を 1.18.4 の SHA に変えてから登録し直し、更新する。違う SHA で `claude plugin marketplace add` をするだけでは、設定の `extraKnownMarketplaces` と合わないというエラーになる。Web チャットの画面では、登録し直さずに、SHA を指定して 1.18.2 から 1.18.4 に更新できた(5.1)。

### 最後の全体テスト

スペック管理者が走らせ、2026-12-24 16:58 UTC に終わった。`b47791595451d0f97100a5daed37dbe767fa26fc` で始め、途中で HEAD が `45b0d3f` に進んだが、差はこの `cutover.md` だけである。

| 確認 | 結果 |
|---|---|
| `scripts/host test` | 終了コード 0。`backend` 3379、`frontend` 528(31 ファイル)、`lean` のモデル 8 と道具 55、`trials` 74、`scripts` 24、`lint` 0 件 |
| `kiro-baseline check` | 5 つの機能とも終了コード 0 |
| `plugins/` を 1.18.4(`ad5513feab2afdee759fa944e97e67bc3bc18fca`)と比べる | 差分なし |

このときに走らせていない物は、次の 3 つである。

- `kiro-quality check --phase final`(前に実装者が `59bdcab` で走らせ、合格した)
- ブラウザのテスト(`plugins/kiro/frontend/e2e/`)
- 最後の検証

## Web チャットの側の会話への依頼

sdd の実装者とスペック管理者から、web(agent-web-developer)でこのスペックを進める会話への頼みは、下の「依頼 2: 設計の追記」だけである(依頼 1 は済んだ)。ほかのスペックについての依頼は、「引き継いだスペックから、Web 側への依頼」にある。

依頼 1(`/tmp/kprs`)は確認済み。sdd の実装者が誤って使った一時フォルダで、失われた物は無い(web の `cd54951b` の返事)。

### 依頼 2: 設計の追記

最後の検証の前に、web にある原本の `design.md` への次の追記を、設計者に頼んでほしい。sdd の実装で、設計に書いていない変更が要ったためである。web の `main` の `809cb866` の時点で、まだ追記が無いことを確かめた。

**1. 「kiro のフォルダの中で変えるのは、次の物だけである。」の一覧に、次のファイルを加える。** 何をなぜ変えたかも、1 行ずつ書く。どれも `plugins/kiro/` の中にある。

| ファイル | 変えたこと | 理由 |
|---|---|---|
| `backend/conversation.py` | YAML のパッケージを用意できないとき、API が 503 と理由を返す | `routes.py` と同じ扱いにするため |
| `backend/kiro_spec/behavior_check.py` | 同じとき、`kiro-behavior` が「確かめられませんでした」と終了コード 2 を返す | 検査できなかったことを、合格や不合格と区別するため |
| `backend/kiro_spec/qa_check.py` | 同じとき、「検査できませんでした」と終了コード 2 を返す。フックも、検査が抜けたことを知らせる | 同上 |
| `backend/kiro_spec/quality/cli.py` | 同じとき、`kiro-quality` が「検査できませんでした」という理由の結果を返す | 同上 |
| `backend/kiro_spec/wording/cli.py` | 同じとき、`kiro-wording` とそのフックが、検査できなかったことを知らせる | 同上 |
| `backend/kiro_spec/files.py` | `lock` が、開いたファイルの番号を渡す | ロックをインストールの子プロセスに引き継ぎ、途中で止められたインストールの残りと、次のインストールが同時に書かないようにするため |
| `frontend/api.ts` | コメントの場所を sdd の物に直した。動きは変わらない | web の古い場所を指していたため |

- 上の表は、sdd のリポジトリで `git diff cce8ae6 origin/main -- plugins/kiro` を見て作った。テストは表に入れていない。加えた動きのテスト(`test_kiro_yaml_packages.py`・`test_kiro_lean_install.py` など)と、それに合わせた既存のテストの直しも、一覧には無い。追記するときに、同じコマンドでもう一度確かめる。
- `bin/` などの、場所の説明だけの変更は、一覧にすでにあるので要らない。

**2. `yaml_packages.ensure` と `lean_install.ensure` の、既定の `run` を直す。** 設計では `subprocess.run` だが、実装は `yaml_packages.run_to_end` である。`subprocess.run` は、時間切れのときに、起動した子がさらに起動したプロセスを止めない。`run_to_end` は、それも一緒に止める。

**3. 1.18.4 で変えた動きを加える。** 対象は「lean_install」「yaml_packages」「Error Handling」の節である。設計の一覧にすでにあるファイルも、動きが設計の文と変わるので書く。

| ファイル | 変えたこと | 理由 |
|---|---|---|
| `backend/kiro_spec/yaml_packages.py` | ロックをすぐに取れなければ、何のために待っているかと上限を、標準エラー出力に 1 回だけ出す。上限を過ぎたら、ロックの場所と次にすることを理由にして `PackagesUnavailable` にする。上限は 30 秒 | ほかのインストールや、残った子プロセスが終わらないと、何も表示せずに待ち続けたため |
| `backend/kiro_spec/lean_install.py` | 同じ待ち方で、上限を過ぎたら `InstallError` にする。上限は 2820 秒。Lean は終了コード 1、bubblewrap は警告を出して続ける | 同上 |
| `backend/kiro_spec/lean_install.py` | `PATH` に `bwrap` が無くても、前にインストールした物があれば、ロックを取る前に見つけて使う。無ければ、ロックを取ったあとにもう一度探す | 使える物があるのに、ほかのインストールを待っていたため |
| `backend/kiro_spec/files.py` | 口 `lock_polling` を加えた。ロックを取れない間、渡された関数を呼んでは取り直す。今の `lock` の動きは変えない | 表示と上限を、同じプロセスの別のスレッドを待つときにも効かせるため |
| `lean-tools/README.md` | 待つときの表示と上限の説明を加えた | 利用者に伝えるため |

- 上限は、各段階の打ち切りの時間の定数から求める。正しく進んでいるインストールを、待つ側が先に諦めないためである。YAML は、15 秒のコマンド 2 つで 30 秒。Lean は 2340 秒、bubblewrap は 480 秒で、同じロックで続けてインストールすることがあるので、合計の 2820 秒にする。
- 残ったプロセスを、自動で止めることはしない。

**4. 「Test Boundaries」の表を、1.18.4 のテストに合わせる。**

- 時計の行を加える。境界は `yaml_packages.clock` と `sleep`、`Real check` は「なし」、偽物は「待たずに時刻だけを進める時計と、合図まで止まる休み」、要件は 7.1。
- 「ファイルとロック(`<tools>`)」の行を直す。`Real check` は、`test_kiro_boundary_yaml_packages.py` の `test_a_child_left_by_a_killed_install_keeps_the_lock`・`test_a_lock_held_elsewhere_is_waited_for_until_the_limit`・`test_an_install_of_another_thread_is_waited_for_until_the_limit` である。偽物は、インメモリのファイルと、インメモリの `lock_polling` である。

## 引き継いだスペックから、Web 側への依頼

web の引き継ぎ書(web の `.kiro/specs/kiro-plugin-repo-split/handover-to-sdd/README.md`)から sdd が始めた、5 つのスペックについての依頼である。2026-12-24 の時点の内容で、決まったことが増えたら、この節に書き足す。

web の返事は、原本の「引き継いだスペックからの依頼への返事(2026-12-24)」(web の `f6d18a08bfcd0b8b17468c18118ca1ae2aef83fa`)にあり、下に反映した。1〜4 の返事は web の統括者の判断で、利用者の決定ではない。

- **タスク 5〜7 を止める物は無い。** どれも sdd の `main` に入れておらず、入れるのはタスク 7 のあとである。
- **sdd の `main` に入れる順**(sdd の統括者が 2026-12-24 に決めた):
  1. pending-approval-notice
  2. verification-record
  3. quality-check-speed
  4. quality-settings-screen
  5. real-time-test-removal。web の試験の直しが web の `main` に入った時点で入れる。早ければ、順を繰り上げる。
- 書類は、sdd のブランチ `agent/<名前>` の `.kiro/specs/<名前>/` にある。`git show origin/agent/<名前>:.kiro/specs/<名前>/<ファイル>` で読める。

| スペック | web に頼むこと | 始められる時期 | 読む書類 |
|---|---|---|---|
| 1. pending-approval-notice | 件数を受け取って画面に出す、小さなスペックを 1 つ作る | 今から始められる | `design.md` の「本体との取り決め」(コミットは、この節の 1)、`requirements.md` の「本体に求めること」と、そのあとの「利用者が決めたことと、受け持ちの対応」の表 |
| 2. quality-check-speed | web の品質の設定を変える | この変更の入った kiro を、web にインストールしたあと | `brief.md` の「Out of Boundary」 |
| 3. verification-record | web の `.kiro/settings/checks.yaml` を作り、検査ごとの入力の範囲を書く | `kiro-check` の入った kiro を、web にインストールしたあと | `design.md` の「web に渡す設定の書き方」(コミットは、この節の 3) |
| 4. real-time-test-removal | 例外に当たる web の試験を直すスペックを始め、web の `main` に入ったら知らせる | 今から始められる | `design.md`、`brief.md` の「このスペックの範囲(sdd の分)」 |
| 5. quality-settings-screen | 無い(質問に答えが出た) | — | この節の 5 |

### 1. pending-approval-notice: 件数を出す仕組み

承認待ちや回答待ちがあることに、どの画面でも気づけるようにする仕事である。sdd の kiro が件数を数えて渡し、web の本体が受け取って画面に出す。web のスペックで作る物は、次のとおりである。

- **受け取る物**: プロジェクトごとの、「スペック」の件数(承認待ちのスペックの数)と「QA」の件数(未回答の質問の数)。どちらも 0 以上の整数で、本体は受け取った数をそのまま出す。
- **出す場所**
  - サイドバーの「スペック」と「QA」の項目: 今のプロジェクトの件数
  - スマホの左上のボタン: 今のプロジェクトに、承認待ちや回答待ちがあることを示す印
  - プロジェクトの一覧の各カード: そのプロジェクトの 2 つの件数。どちらの件数か分かる形にする
- **出さないとき**: 0 件の件数と、kiro が無効のプロジェクトの件数は出さない。
- **更新**: 画面を読み込み直さなくても、新しい値に変える。
- **作り**: kiro だけを特別に扱わず、どのプラグインから受け取った件数も出せる形にする。

**受け渡しの取り決めの場所**: sdd のブランチ `agent/pending-approval-notice` の `.kiro/specs/pending-approval-notice/design.md` の「## 本体との取り決め」。コミットは `fafddd79c54d8beb76979ff5b4a15bba777bf2fd` で、これで確定した。細かい決まりは、ここに写さない。必ずその節を読む。

要点は次のとおりである。

- **関数**: プラグインが `backend/__init__.py` で `sidebar_counts(project: str) -> dict[str, int] | None` を公開し、本体が呼ぶ。キーは、サイドバーの項目の `id` である。kiro は `specs` と `qa` を渡す。
- **関数が無いプラグイン**: 件数を渡さないプラグインとして扱い、エラーにしない。`plugin.json` には何も書かない。そのため、kiro と本体のどちらを先に更新してもよい。
- **更新**: 本体が取り直す。今のプロジェクトの件数は、変わってから画面に出るまで、ふつう 15 秒以内を目安とする。失敗したときは、前の値を残す。
- **web のスペックが決める物**: 左上のボタンに出す物を数字にするか丸い点にするか、色や大きさ、画面とサーバーの間の API。

**必ず守ってほしい物**

- **サーバーの時刻と、待つ時間の上限は、本体の `app.clock` を通す。** sdd の側のタスク 6.2 が、サーバーの時計を進めて、kiro と本体の組み合わせを確かめるためである。通さない所があると、この確認ができない。
- **既定の秒数は、名前を付けた定数にして 1 か所に置く。** テストは、その定数を使って時計を進める。

**確かめ方**

- web のテストで、「本体がすること」の表と、「web のテストで確かめる項目」のとおりに動くことを確かめる。
- kiro と本体を合わせたブラウザでの確認は、sdd の側で、このスペックのタスク 6 として行う。始めるのは、web のスペック(仕事 `pending-approval-notice-web`)が web の `main` に入ったあとである。入ったら、原本の「sdd の側への返事」に書いてほしい。sdd の側の実装(タスク 1〜5)は、始まっている。

**取り決めは確定した。**

- 設計の全体の点検は済み、重大な指摘は残っていない。
- このあと変えるのは、実装か web の設計で不都合が見つかったときだけである。変える前に、この節で知らせる。
- web の側で変えたい点が出たら、原本の「sdd の側への返事」に書いてほしい。

前にここに書いていた `84159eb` を読んでいたら、次の点が変わっている。中身は、取り決めの節を見る。

- **変えた決まり**: ログ。原因が変わっても、問題が続く間は 1 回だけ出す。
- **足した決まり**: 画面を開いたときと、プロジェクトを替えたときの問い合わせ。問い合わせの失敗。計算の途中で無効になったとき。一覧の分を先に回すとき。
- **はっきりさせた決まり**: 間隔の数え方、実行中の計算と返らない計算の扱い、値の一部だけが決まりに合わないとき、など。
- **足した小見出し**: 「web のテストで確かめる項目」。
- **変わっていない物**: 関数の名前、引数、返す値、例外の意味、秒数、出す場所。

取り決めがここに書かれる前の web の返事には、「通知の履歴(ベルと通知の一覧)と同じ場所に載せる形が合いそう」という材料も添えてある。決まったことではない、と断ってある。この材料については、次の点に気を付けてほしい。

- 件数を出す場所は、上の 3 か所と、利用者が Q-01 で決めている(QA の記録の Q-01。確定)。ベルや通知の一覧に載せる形では、その代わりにならない。

利用者は Q-04 に「2つのリポジトリには別れない認識です。両方ともsddオーケストレータの範囲です。」と答えている。しかし、サイドバーとプロジェクトの一覧のコードは web にあるので、web にも変更が要る。この食い違いは `requirements.md` の「承認のときに確かめてほしい点」に書き、利用者がその要件を承認した。

### 2. quality-check-speed: web の品質の設定

web の `.kiro/settings/quality.yaml` で、次の 2 つを行う。

- バックエンドのカバレッジのはかり方を、速い方法に替える。
- 対象ごとに、計測の入力の範囲の名前を書く。

書き方は、sdd の設計で決まったら、ここに書く。設計とタスクは、書き始めたところである。書く中身は、web に求められた次の 3 つである。

- どのファイルに何を書くか
- 設定の既定の値
- 確かめ方

範囲の名前と、その範囲に入るファイルは、3 の `checks.yaml` の `inputs` で決める。`quality.yaml` には、その名前だけを書く(3 の設計の「共有の部品(quality-check-speed との境)」)。

範囲の名前を書かなければ、リポジトリの全部のファイルが入力に数えられる。結果を誤って使い回すことは無いが、使い回しで省ける計測は減る。

受け持つ人の決め方は、3 と同じである。

### 3. verification-record: web の検査の入力の範囲

書き方が決まった。

- **読む場所**: sdd のブランチ `agent/verification-record` の `.kiro/specs/verification-record/design.md` の「web に渡す設定の書き方」。コミットは `1f087dfb1d542a8bec89c0147ceca363892db077` である。その節だけを読めば作業できる。細かい決まりと手順は、ここに写さない。
- **始められる時期**: `kiro-check` の入った kiro を web にインストールしたあと。`command -v kiro-check` が場所を出せば、入っている。

要点は次のとおりである。

- **どのファイルに何を書くか**: web の `.kiro/settings/checks.yaml` を新しく作る。検査(テストの全件、lint など)ごとに、コマンドと、結果を変えうるファイルの範囲を書く。見本は、インストールした kiro の `templates/settings/checks.yaml` にある。
- **既定の値**: ファイルが無くても `kiro-check` は使える。範囲を書かない検査は、git が無視しない全部のファイルを数える。古い結果を誤って使うことは無いが、やり直しが増える。キーごとの既定の値は、節の表にある。
- **確かめ方**: 節の「正しいかの確かめ方」の 5 つを行う。
- **注意**: 書いた範囲に漏れがあると、古い結果を使うおそれがある。web のテストは、ほかのフォルダも読むので、テストのコードを読んで調べる。迷うファイルは、範囲に入れる。

2 も同じ範囲を使うので、2 と 3 を 1 つの仕事にまとめる案がある。これは sdd の側の案で、決めるのは web である。

web の返事は、2 と 3 のどちらも、その変更の入った kiro を web にインストールしたあとに、web の統括者がスペック管理者を割り振る、というものである。それまで web では始めない。

### 4. real-time-test-removal: 決まりが変わることの知らせ

試験の決まりから、「固まったプロセスを止める試験は、実際に時間切れになるまで待ってよい」という例外をなくす。

- **sdd で変える物**: kiro の本体のコードは変えない。
  - 決まりとスキルの文 4 ファイル: `rules/test-rules.md`、`skills/review/SKILL.md`、`skills/validate-impl/SKILL.md`、`skills/impl/templates/implementer-prompt.md`
  - kiro のサーバーの試験: 実際の時間切れに頼る 4 個を消し、そのうち 3 個は、実時間を待たない代わりの試験を書く。残る 1 個の動きは、今ある別の試験が確かめている。
  - kiro の画面の試験: 待ち時間の上限を 20 秒にそろえる。
- **順番**: web の試験の直しを先にする。そのあとで、例外を消した kiro を web にインストールする。web の希望で、sdd の統括者もこの順に決めた。逆にすると、web の最終の検証が不合格になるおそれがあるためである。
  - sdd では、ブランチの上で進める。`main` に入れるのは、タスク 7 と、web の試験の直しの両方が済んだあとである。
- **web に頼むこと**: 例外に当たる試験 10 個を直すスペックを始める(web の統括者が立てると返事があった)。web の `main` に入ったら、原本の「sdd の側への返事」に書いてほしい。
- **web の試験の合否**: 決まりの変更では変わらない見込みである。web の `test_kiro_claude_plugin.py` は決まりの文を読むが、読むのは web に組み込まれた写しなので、sdd の変更は届かない。real-time-test-removal のスペック管理者が、web の `f6d18a08` を読んで確かめた。試験は走らせていない。
- **例外を消した kiro をインストールしたあとの影響**: 直していない試験が 10 個の中に残っていて、それを変えると、そのスペックのレビューと最終の検証で不合格になる。変えるときは、実時間を待たない形に直す。触らなければ、指摘されない。

web に残る仕事の材料は、次の 2 つである。

- 材料 1: 引き継ぎ書の「3. real-time-test-removal」と、同じフォルダの `real-time-test-removal/`
- 材料 2: web のブランチ `agent/backend-test-isolation-2`(`722aeb97`)の、`.kiro/specs/backend-test-isolation/research.md` の「制限時間の短い試験と、並列の負荷」。並列で落ちやすいかを見るための表で、10 個の一覧とは同じでない。

web に残る仕事:

- 例外に当たる試験 10 個を消し、同じ動きを、実時間を待たない試験で確かめ直す。
- 本体の待つ所(プロセスグループの終わりを待つ部品、git の呼び出し、見張り)を、試験から差し替えられるようにする。
- 画面の試験の、アニメーションフレームを実際に待つ所(1 件)と、短い上限を直す。
- 乱数で入力を作る試験のうち、入力 1 つごとに実時間の期限が付いた 2 つと、2 秒の上限を直す。
- 今の仕様 `project-tests` の R-1 の 3 をなくす。それまでは決まりと食い違うが、決まりの方に従う。

### 5. quality-settings-screen: 要件の承認についての質問(答えが出た)

**尋ねたこと**: 要件を、利用者本人が承認した記録はあるか。承認を記録した web のコミット `cfec38fc` と `154858ca` は、末尾の Co-Authored-By が Claude で、git だけでは分からなかった。

**答え**: ある。はじめの要件と、既定の値を直した要件のどちらにも、利用者の発言が残っている。発言 3 つと、会話、時刻、コミットの表は、原本の「引き継いだスペックからの依頼への返事(2026-12-24)」の 5 にある(web の `f6d18a08`)。

記録を調べたのは web の側である。会話の記録は web の環境の中にあり、sdd では見ていない。

web のブランチ `agent/quality-settings-screen` は、引き継ぎ書には「GitHub に無い」とあるが、今はある。先頭は `6bdf54246d50ddd80e3e29a36df0e7adceca34a4` で、引き継ぎ書に書かれた元のコミットと同じである(2026-12-24 に確かめた)。

## タスク 5 で気を付けること

1. **1.18.2 は、SHA を指定してインストールする。** `main` の先頭は 1.18.4 だからである。Web チャットの画面で SHA を指定してインストールできることは、5.1 で確かめた。
2. **どちらの kiro のコマンドが動いたかを、`command -v` で確かめる。** 組み込みの kiro がある間は、コマンドを名前だけで呼ぶと、組み込みの物が動くことがある。イメージの `/usr/local/bin/kiro-lean` は、`run` の無い古い版である。
3. **会話の中でフックが働くこと**は、5.1 で確かめた(`hooks/qa-check`)。
4. **`claude` のログインの期限が近い。** 2026-12-24 に、2026-12-27〜12-30 の間に切れるという警告が出ていた。
5. **5.2 と 7.2 の時間を、始める前に知らせてほしい。** sdd では、ミューテーションテストなど、機械に負荷をかける検査を走らせている。時間が決まったら、原本の「反映の予告」に書いてほしい。sdd の側で、重い検査を止めて時間をずらす。

## 直さずに残した物

1. **移す前の場所 `app/plugins/kiro/…` を指す説明(直した)**: `lean/Models` と、今の仕様 5 つの `design.md` を、sdd の場所に直した。

   | 直した物 | コミット |
   |---|---|
   | `lean/Models` の 8 個の `Defs.lean`・`Oracle.lean`・`README.md`(24 ファイル) | `c3f2bddbbddbc5cd3cb60083bc84381e5b1468fc` |
   | 今の仕様 5 つの `design.md` | `b47791595451d0f97100a5daed37dbe767fa26fc` |

   - 確かめたのは設計者で、2 つのコミットを合わせた中身で走らせた。`git grep 'app/plugins/kiro' -- lean .kiro/baseline` は 0 件、`lean/check` は終了コード 0(モデル 8 個)、`kiro-baseline check` は 5 つの機能とも終了コード 0。Lean のファイルは、コメントを除くと、直す前と同じである。
   - `QaAnswer` は、web にも sdd にも無いファイル(`app/backend/app/qa.py` など)を指していたので、一緒に直した。
   - web に残ったファイルの場所は、`design.md` の初めに、web のリポジトリの物だと書いた。
   - 残る点: `lean-model` の `design.md` の「モデルを動かせなければ、テストは失敗する」に、「今の `kiro-lean` には `init` しか無い」とある。sdd の `kiro-lean` には `install` と `run` もある。場所ではなく動きの記述なので、ここでは変えていない。
2. **インストールが、何も表示せずに待つことがある(1.18.3 まで。1.18.4 で直した)**
   - 1.18.3 まで: ほかのインストールか、途中で止められたインストールの子プロセスが終わらないと、次のインストールは何も表示せずに待ち続けた。Lean があっても、`PATH` に `bwrap` が無ければ、前にインストールした `bwrap` を使うときにも待った。
   - 1.18.4 から: 待つことと上限を表示し、上限(Lean と bubblewrap は 2820 秒、YAML のパッケージは 30 秒)を過ぎたら、理由を返して止まる。前にインストールした `bwrap` は、待たずに使う。残った子プロセスは自動で止めないので、理由に出る場所を見て、手で終わらせる。
   - 残る点: 前にインストールした YAML のパッケージを読み込むときは、今もロックを取る。そのときにほかのインストールが動いていれば、最長 30 秒待つ。
3. **CRLF のファイルで、誤りの位置がずれる**: 値に `"\r"` のエスケープがあると、誤りの位置が、その値ではなく、ファイルの最初の改行を指す。移す前からある不具合で、テストで今の動きを固定してある。

## プレビューの確認(タスク 5.1)

2026-12-24 17:19〜17:30 UTC に、web の会話がプレビューで確かめた。**全項目が合格で、kiro の直しは無い。**

- **原本**: web の `.kiro/specs/kiro-plugin-repo-split/cutover.md` の「プレビューの確認(タスク 5.1)」(web の `9d24d6f65912dc6e3e3d4a5cb83ea83967ae5b83`)。結果の表と、5.2 で使う手順は、そちらを見る。
- **使った版**: 1.18.2 をインストールし、1.18.4 に更新した。確認のあと、プレビューは 1.18.4 で動いている。
- **中断を 2 回に減らす形**: `preview` での反映で成り立った。イメージの反映が、1.18.2 のインストールのあとの再起動を兼ねる。
- **5.2 で見る物**: `promote` での反映、作業中の会話がある時の再起動、切り替えの前から進めているスペックの会話の表示。
- **ほかに確かめられなかった物**: プラグインをインストールしたまま、前の版のイメージに戻す動き。アンインストールして、組み込みの kiro に戻す動き。

## 本番の確認(タスク 5.2)

未記入。

## kiro を消した web の確認(タスク 7)

### プレビュー(7.1)

未記入。

### 本番(7.2)

未記入。
