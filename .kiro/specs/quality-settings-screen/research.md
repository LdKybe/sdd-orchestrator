# Research & Design Decisions

2026-12-24 に、web(agent-web-developer。kiro を移す前のリポジトリ)から引き継いだ書類を、sdd(sdd-orchestrator。このリポジトリ)の kiro 1.18.4 と突き合わせた記録である。ファイルのパスは、断りが無ければ sdd の物で、`plugins/kiro/` より下は `backend/…`・`frontend/…` と略す。

## Summary

- **要件で変わったのは、カバレッジのタスクの検証の既定だけである**(要件 1.6。「差分」から「なし」)。作る範囲は変わっていない。
- **利用者の回答を待つ質問が 1 つある**(Q-15)。保存した値を、いつから検査に使うか。答えで要件 2.2 が変わるので、要件はまだ承認を求める段階ではない。
- **設計とタスクは直していない**。設計は、要件が承認されてから書く決まりである(`plugins/kiro/skills/spec-design/SKILL.md` の「Requirements are approved first」)。直す所は、下の「設計で直す所」と「タスクで直す所」に並べた。
- **web での「済み」は、sdd での結果として使わない**。実装の変更を適用し直し、テストと点検を最初からやり直す。

## 書類の置き場

- `brief.md`・`requirements.md`・`qa/`・この文書が、sdd での書類である。
- `web-copy/` には、web の設計・タスク・調査の記録・画面のスクリーンショットを、中身を変えずに置いた。設計を書くときの材料で、sdd の設計やタスクではない。スペックの直下に置いたままだと、全部にチェックの付いた `tasks.md` が、画面で「済み」と数えられる。
- web の実装の変更は、パッチとして web の引き継ぎ書にある。次のコマンドで取り出せる。

  ```sh
  git -C .host show a20ca95f:.kiro/specs/kiro-plugin-repo-split/handover-to-sdd/quality-settings-screen/app-plugins-kiro.patch
  ```

## 要件の承認の経緯

web では、要件を 2 回、利用者が承認している。web の会話の記録に、利用者の発言が残っていた。

| 承認した要件(web のコミット) | 利用者の発言(時刻は UTC) | 会話 | 承認を記録したコミット |
|---|---|---|---|
| はじめの要件(`b5e6ec51`) | 「許可します。」(2026-12-17 16:04:12)。直前に、設計者が「要件を承認していただけますか。」と尋ねている | 設計者 `caa25a86-de95-4709-8efe-9cbf5450beec` | `cfec38fc`(16:04:16) |
| 同上 | 「承認済み」(2026-12-17 16:05:16)。直前に、統括者が、この要件の承認を待っていると伝えている | 統括者 `8a7fab8b-8dfe-46f9-95f9-484bf43dec26` | 同上 |
| 既定の値を直した要件(`b1fa5b25`) | 「承認する」(2026-12-18 00:36:18)。直前に、統括者が、この要件の承認を頼んでいる | 統括者(同じ会話) | `154858ca`(00:36:31) |

- **出どころ**: web の統括者が、こちらの質問に返した調査の結果である。web のコミット `f6d18a08` の `.kiro/specs/kiro-plugin-repo-split/cutover.md` の「引き継いだスペックからの依頼への返事」の 5 にある。返事によると、どの発言も、エージェントのメッセージではなく、利用者の入力として記録されている。
- **sdd で確かめた範囲**: 会話の記録は web の環境の中にだけあり、GitHub には無い。そのため、発言そのものは sdd では見ていない。4 つのコミットがあることと、引き継いだ `requirements.md` が、2 回目に承認された版(`b1fa5b25`)と同じ中身であることは、git で確かめた。
- **承認の範囲**: 承認されたのは、上の 2 つの版だけである。sdd では、そのあとで要件の文を直した。そこで sdd の要件は未承認とし、あらためて利用者の承認を求める。

## 突き合わせた結果

### 利用者の決定が変わった所

| 項目 | web の書類 | 今 | 根拠 |
|---|---|---|---|
| カバレッジのタスクの検証の既定 | 差分 | なし | 利用者の回答(Q-14。web の mutation-scope-review の Q-03 を写した)、`.kiro/baseline/spec-workflow/requirements.md` の R-26 の 3、`backend/kiro_spec/quality/model.py` の `_DEFAULTS` |

ほかの既定(ミューテーションテスト、合格の基準、関数の大きさの上限)は、今のコードと同じだった。

### 要件 2.2 が、今の仕組みでは満たせない場合がある

- 要件 2.2 は「画面で保存したあとの検証は、保存された値ではかる」である。
- 画面が書くのは、プロジェクトのフォルダのファイルである。品質検査のコマンドは、起動したフォルダのファイルを読む(`backend/kiro_spec/quality/runner.py` の `check`)。
- エージェントが作業用フォルダ(git のワークツリー)で仕事をすると、画面で保存した `quality.yaml` の変更をコミットするまで、保存した値は使われない。
- 実装の流れの設定と Lean の設定では、同じ問題を「スキルがプロジェクトのフォルダから読む」ことで解いた。`quality.yaml` はその対象から外れている(`rules/project-settings.md` の「Not covered」)。web のスペック skill-wording-fixes の設計は、`quality.yaml` の読み方を、quality-gate とこのスペックが決めることとして残していた。
- brief は、合否を出すコマンドを範囲の外に置いている。そのため、保存した値がすぐ使われるようにコマンドを直すかどうかは、設計では決められない。Q-15 で尋ねる。

| 答え | 要件とほかの仕事への影響 |
|---|---|
| A(コミットしたあとに始めた仕事から) | 要件 2.2 に「保存した値を含む作業フォルダでの検証は」と限定を付け、「そのことを画面で案内する」という受け入れ条件を 1 つ足す。コマンドは変えない |
| B(保存した直後から) | コマンドを直すことが範囲に入る。変更の大きさを決め直す。quality-check-speed と verification-record は、作業フォルダの中身から「入力が同じか」を決めるので、プロジェクトのフォルダの設定も入力に数えないと、古い結果を使ってしまう。2 つの仕事と、設定の扱い方を先に調整する必要がある |

### コードが変わった所

- **`sources` が無い**: `settings.read` は、値の出どころを返さない(web の `e02e0bf3` が除いた。どこからも読まれないため)。
- **欄を出す条件が違う**: `impl_flow.available`(実装のスキルがあるか)は無くなった。いまは、kiro が無効のプロジェクトに、API が 404 を返す(`backend/routes.py` の `_settings_directory`)。
- **YAML のパッケージの読み込み方が違う**: `ruamel.yaml` は、初めて読み書きするときに用意する。読み込むのは `yaml_engine.py` だけで、ほかは `qa_yaml.py` を通す。用意できないとき、API は 503 を返す。
- **ファイルの読み書きが 1 か所に集まった**: `kiro_spec/files.py` を通す。`impl_flow.py` もこれを使う。
- **テストの決まりが変わった**: API のリクエストを処理する関数を直接呼ぶ。HTTP を通すのは、`boundary` を付けた少数のテストだけである。画面のテストは、通信を `@/test/msw` で置き換える(`rules/test-rules.md`、`backend/tests/test_kiro_lean_setting.py`、`frontend/components/lean-settings.test.tsx`)。
- **設定の画面の並び**: 今の仕様の設計は、Lean の欄を「実装の進め方の欄のすぐ後ろ」と決めている(`.kiro/baseline/project-settings/design.md`)。web の設計は、その間に品質の欄を入れる形だった。

## パッチを当ててみた結果

kiro のフォルダの写しを一時フォルダに作り、パスを `plugins/kiro/` に読み替えて当てた。

- **当たらない物は 7 つ**: `README.md`、`backend/kiro_spec/qa_yaml.py`、`backend/routes.py`(2 か所のうち頭の 1 か所)、`backend/tests/test_kiro_plugin.py`、`frontend/gate.test.tsx`、`frontend/index.tsx`、`plugin.json`。
- **そのまま当たる物は 8 つ**: `writer.py`、`api.ts`、`quality-settings.tsx`、`quality-section.tsx` と、新しいテスト 4 つ。ただし、当たることと動くことは別である。
- **書く処理は、今の設定のファイルで動く**: sdd の `.kiro/settings/quality.yaml` の写しで、合格の基準だけを 85 に変えて保存すると、変わったのは `threshold` の 1 行だけだった。手書きの部分は 1 文字も変わらない。
- **書く処理のテストは、30 件のうち 17 件が通り、13 件が落ちた**。落ちた理由は、どれも `sources` が無いこと(`KeyError`)である。
- API と画面のテストは走らせていない。

## 設計で直す所

要件が承認されたら、`web-copy/design.md` を材料にして `design.md` を書く。考え方(ファイルを最上位のキーごとに区切り、画面が扱う 3 つのブロック(最上位のキーとその中身)だけを書き直す。9 つの値を全部書く。壊れたファイルには保存しない。誤りに項目のキーを添える)は、そのまま使える。直すのは次の所である。

| # | web の設計 | 直すこと |
|---|---|---|
| 1 | パスが `app/plugins/kiro/` | `plugins/kiro/` にする |
| 2 | カバレッジの既定が、タスクの検証は「差分」、最終の検証は「全体」(テストの項目) | タスクの検証を「なし」にする。最終の検証は「全体」のまま |
| 3 | `Loaded` が出どころを持つ前提。応答の各項目に `source` がある | 応答から `source` を除く案を勧める。画面は `source` を使っていない。要件にも無い |
| 4 | `impl_flow.available`、応答の `available`、409 `no_skill` | `_settings_directory` と同じ 404 に替え、`available` と `no_skill` を除く。実装のスキルが無いときの画面とテストも除く |
| 5 | `writer.py` が `ruamel.yaml` を直接読み込む。`qa_yaml.py` の説明を直す | コメントや書式を保ったまま読み書きする処理を `yaml_engine.py` に置き、`qa_yaml.py` のように、パッケージを用意してから処理を始める関数を通して呼ぶ案を勧める。`qa_yaml.py` の説明の直しは要らない |
| 6 | 「`GET` は例外を出さない」 | YAML のパッケージを用意できないときは、ほかの API と同じ 503 になることを書く |
| 7 | 一時ファイルを自分で作って置き換える | `files.write_atomic` を使う。`files.read_text` は改行をそろえるので、改行を変えずに読むには `files.read_bytes` を使う |
| 8 | 欄は「実装の進め方」のすぐ後ろ | 今の仕様の決定(Lean の欄が実装の進め方のすぐ後ろ)を変えないように、Lean の欄の後ろに置く案を勧める |
| 9 | テストが API を HTTP で呼び出す形 | 今のひな形の `### Test Interfaces` と `### Test Boundaries` を書く。HTTP のテストは `backend/tests/test_kiro_boundary_http_routes.py` に少数を足す |
| 10 | 直すファイルの一覧 | `rules/project-settings.md`(画面が書くファイルを 2 つと書いている)を、一覧に加える。`plugin.json` は、欄の宣言(`slots`)だけを足し、版は上げない。ミューテーションテストに使わないテストの一覧(`backend/setup.cfg`)も直す必要があるかを確かめ、結果を書く |
| 11 | プレビューでの確認の説明 | sdd の手順(`.host/` の web の上で動かす。画面を変えたときのブラウザのテストは手で走らせる)に替える |
| 12 | 要件 2.2 | Q-15 の答えに合わせる |
| 13 | 未知のキーが残ることを、書く処理が満たす条件の中に書いている | 独立した決定として書く。画面で扱わない未知の項目は、最上位のブロックでも、画面が扱う 3 つのブロック(`coverage`・`mutation`・`function_size`)の中のキーでも、保存で消えず、値も変わらない。書く直前の読み直しで、9 つの値のほかが元と同じことを確かめ、違えば保存しない(要件 2.4) |

## タスクで直す所

`web-copy/tasks.md` のチェックと Reviewed は使わない。どのタスクも、済んでいない状態から始める。並びの案は次のとおりである。

1. **書く処理を移す**: `writer.py` とそのテストの変更を適用し、「設計で直す所」の表の 5 と 7 に合わせる。テストが頼っている `sources` を除く。web のタスク 1.1〜1.3 に当たる。終わりの条件に、次の 2 つのテストが通ることを入れる。
   - 最上位に未知のブロックがあるファイルに保存しても、そのブロックが 1 文字も変わらない。
   - 3 つのブロックのそれぞれに未知のキーがあるファイルに保存しても、そのキーと値が残る。`mutation: {task: none, extra: 1}` のように、ブロックを 1 行で書いたファイルでも確かめる。
2. **読み書きの API を移す**: `routes.py` には手で変更を入れ、「設計で直す所」の表の 2・3・4・6 に合わせる。テストは、API のリクエストを処理する関数を直接呼ぶ形に書き直す。web のタスク 2.1・2.2 に当たる。web では、この部分の点検の結果が出ていない。
3. **画面の欄を移す**: 部品とスロットの変更を適用し、「設計で直す所」の表の 3・4・8 に合わせる。テストは `@/test/msw` を使う形に直す。`plugin.json`、`index.tsx`、並びを確かめる 2 つのテスト(`test_kiro_plugin.py`、`gate.test.tsx`)は手で直す。web のタスク 3.1〜3.3 に当たる。
4. **説明と決まりを直し、全体を確かめる**: `README.md` と `rules/project-settings.md`。`plugin.json` の版は、このブランチでは上げない。`scripts/host test` の全部を走らせる。
5. **実物で確かめる**: スマホの幅(390x844)で、表示・保存・ファイル・品質検査の結果を確かめ直す。web で撮った画面のスクリーンショットは、sdd の証拠にしない。

気を付ける点:

- 品質検査の対象は `backend/kiro_spec/` で、新しい `writer.py`(272 行)は全体がミューテーションテストの範囲に入る。web では、最終の検証まで進んでいない。`routes.py` と画面は対象の外である。
- 今あるテスト 2 つ(`test_kiro_plugin.py`、`gate.test.tsx`)の期待する並びが変わる。最終の検証の `kiro-behavior` は、前の版のテストが落ちることを知らせるので、`behavior.md` に、並びを変えた理由になる要件(1.1)を書く。
- 実時間を待つテストを足さない。今のテストの決まりには、固まったプロセスを止めるテストだけは、短く決めた制限時間が過ぎるのを待ってよい、という例外がある。real-time-test-removal がこの例外をなくすので、使わない。
- パッチのテストを調べた結果、この例外に当たる物は無かった(時間の待ち、短い制限時間、別のプロセスの起動のどれも無い)。ただし、画面のテストの 4 か所が、`findByText` と `findByRole` で表示を待つ。待つ時間の上限は、道具の既定の 1 秒である。real-time-test-removal は、この 1 秒を、機械の負荷が高いときには足りない長さとみなし、すべての画面のテストが共通で使う準備用のファイルで、上限を 20 秒に変える。そこで、このスペックのテストには、上限を個別に書かない。共通の設定がそのまま効く。

## ほかの仕事と重なる所

調べた時点の先頭のコミットは、quality-check-speed が `76c329f`、verification-record が `28af197` である。

| 仕事 | 変える設定のファイル | このスペックと重なる所 |
|---|---|---|
| quality-check-speed(要件まで。承認済み) | `quality.yaml` の `targets` に、対象ごとの「入力の範囲の名前」を足す。sdd の `quality.yaml` の `kiro-spec` のカバレッジのはかり方を替える | `quality/settings.py`・`model.py`(向こうが変え、こちらは読むだけ)、`rules/quality-gate.md`、`README.md` |
| verification-record(設計まで) | 新しいファイル `.kiro/settings/checks.yaml` を作る。`quality.yaml` は変えない(その設計の「Out of Boundary」) | `README.md` の別の行 |
| frontend-mutation-scope の kiro の分(sdd では始まっていない) | `quality.yaml` に、対象ごとに「測らない」と指定できる設定を足す見込み | `quality/settings.py`・`model.py` |

- `quality.yaml` に項目を足す 2 つの仕事(quality-check-speed と frontend-mutation-scope)の設定は、どちらも画面が扱う 9 つの値に含まれない。このスペックは `targets` を書かれているとおりに残すので、2 つの仕事とこのスペックのうち、どれが先に `main` に入っても、画面で保存したときに、その設定が消えることは無い。
- 新しい設定は、画面に出さない。brief と Q-11 が決めた、画面で選べる項目に入っていないためである。出したくなったら、別の依頼として扱う。
- quality-check-speed の要件では、品質の設定も計測の入力に数える。入力の範囲によっては、画面で保存したあと、使い回せるはずの結果が使われず、はかり直しになる。誤った結果が使われるわけではない。
- verification-record の設計は、`quality.yaml` を最終の検証で読む入力として数えている。Q-15 が A なら、今の設計のまま正しく働く。B なら、「要件 2.2 が、今の仕組みでは満たせない場合がある」の表に書いたとおり、調整が要る。
- `main` に入れる順は、pending-approval-notice、verification-record、quality-check-speed、quality-settings-screen(このスペック)、real-time-test-removal である(sdd の統括者の決定。`origin/main` の `.kiro/specs/kiro-plugin-repo-split/cutover.md`)。real-time-test-removal は、web のテストの直しが早く済めば、繰り上がることがある。先に入った仕事との `README.md` と `.kiro/settings/wording.yaml` の衝突は、このスペックが直す。
- このスペックを入れるとき、`quality.yaml` には、画面で扱わない未知の項目が実際に入っている。実物での確認では、その sdd の `quality.yaml` の写しに保存し、足された項目が残ることも見る。
- `.kiro/steering/roadmap.md` は、このブランチでは変えない。

## 変更の大きさと Lean の対象

- **大きさは standard のままでよい**。テストを除いて変えるファイルは 5 つを超えるので `small` ではない。設定のファイルの形も、ほかの機能との取り決めも変えないので `large` でもない。Q-15 が B なら決め直す。
- **Lean の対象は no のままでよい**。値の検査は今ある物を使い、新しい規則を足さない。Lean を使うかの設定(`.kiro/settings/lean.yaml`)はプロジェクトのフォルダに無く、既定の「使う」なので、この判断は設定によるものではない。

## References

- web の引き継ぎ書: `git -C .host show a20ca95f:.kiro/specs/kiro-plugin-repo-split/handover-to-sdd/README.md`
- web での調査と実測: `web-copy/research.md`
- 品質検査の決まり: `plugins/kiro/rules/quality-gate.md`
