# 実装の変更を移す案

> **Q-15 の回答待ち。A を仮に置いた下書き。承認されていない。**
> このファイルの中身は、Q-15 の答えで変わらない。

web の実装の変更(パッチ)を、sdd の `4d5529f` のコードに移す方法である。パッチの取り出し方は `../research.md` の「書類の置き場」にある。パスは、`plugins/kiro/` より下を書く。

## 当たらない 7 つのファイル

| ファイル | 何がぶつかるか | どこに、どう入れるか |
|---|---|---|
| `README.md` | パッチが目印にした「今までのスペック」の行が、別の説明に変わった | 「画面と API」の節の終わりに、「品質の基準」の項目を足す。パッチの文から、`available`、`no_skill`、`source` と、実装のスキルが無いときの説明を除く。欄が出る場所の説明を、「Lean による証明」のすぐ後ろに直す。「タスクのレビューのとき」「最後の検証のとき」は、「タスクの検証」「最終の検証」に直す |
| `backend/kiro_spec/qa_yaml.py` | `ruamel.yaml` を読み込む所が `yaml_engine.py` に移り、直す説明の文が無くなった | パッチの変更は捨てる。代わりに、値だけを書き換える関数 `with_values` を足す(下の「YAML の書き換え」) |
| `backend/routes.py` | ファイルの先頭の import が書き換わった。終わりに足す部分はそのまま当たるが、今のコードでは動かない | 終わりに、`GET` と `PUT` の 2 つの関数だけを足す。パッチにあった組み立てと検査は、新しい `backend/kiro_spec/quality/screen.py` に移す(下の「API の応答」)。移すとき、誤りの文に使う項目の名前(`QUALITY_LABELS`)も「タスクの検証」「最終の検証」に直す |
| `backend/tests/test_kiro_plugin.py` | 欄の一覧に「統括を開始」が加わった | `lean` の行のすぐ後ろに、`("quality", "project-settings.sections")` を足す |
| `frontend/gate.test.tsx` | 同じテストの名前と、期待する一覧が変わった | 2 つの一覧の `lean` のすぐ後ろに `quality` を足し、テストの名前を「実装の進め方・Lean・品質の基準の 3 つ」に直す |
| `frontend/index.tsx` | import、説明のコメント、`sections` の行の周りが変わった | `QualitySection` の import を足し、`sections` の `lean` の後ろに `quality: QualitySection` を足す。コメントにも欄の名前を足す |
| `plugin.json` | 版と、`slots` の周りの行が変わった | `slots` の `lean` のすぐ後ろに `{ "id": "quality", "slot": "project-settings.sections" }` を足す。版は変えない |

そのまま当たる 8 つも、次の直しが要る。

| ファイル | 直すこと |
|---|---|
| `backend/kiro_spec/quality/writer.py` | `ruamel.yaml` を直接使う所を `qa_yaml.with_values` に、ファイルの読み書きを `kiro_spec.files` の関数に替える。一時ファイルを自分で作る処理を除き、`files.write_text_atomic` で置き換える。改行を変えないため、読むときは `files.read_bytes` を使う |
| `frontend/api.ts` | 型から `source` と `available` を除く |
| `frontend/components/quality-settings.tsx` | `available` を見る行を除く。「タスクのレビューのとき」「最後の検証のとき」を、要件と同じ「タスクの検証」「最終の検証」にする |
| `frontend/slots/quality-section.tsx` | 実装のスキルの説明を、コメントから除く |
| 新しいテスト 4 つ | 下の「テストの直し」のとおり。`test_kiro_quality_writer.py` は、API の関数を通す形にするので、`test_kiro_quality_saving.py` に名前を変える |

### YAML の書き換え

- `yaml_engine.py` に `with_values(text, key, values)` を足す。最上位の `key` のブロックに値を入れ、コメントと引用符を保った文字列を返す。値がブロックでなければ `None` を返す。読めなければ `YamlProblem` を出す。
- `qa_yaml.py` には同じ名前の関数を置き、パッケージを用意してから `yaml_engine` を呼ぶ。今ある `load`・`dump` と同じ形である。
- これで、`ruamel.yaml` を読み込むのは `yaml_engine.py` だけ、という今の決まりを保てる。パッケージを用意できないときも、ほかの API と同じ 503 になる。

## API の応答

`GET` と `PUT` は、どちらも次の形を返す。

```json
{
  "coverage": {
    "task": { "value": "none", "default": "none" },
    "final": { "value": "all", "default": "all" },
    "threshold": { "value": 85, "default": 90 }
  },
  "mutation": {
    "task": { "value": "none", "default": "none" },
    "final": { "value": "diff", "default": "diff" }
  },
  "function_size": {
    "complexity": { "value": 10, "default": 10 },
    "statements": { "value": 50, "default": 50 },
    "arguments": { "value": 5, "default": 5 },
    "nesting": { "value": 5, "default": 5 }
  },
  "problems": [{ "key": "coverage.threshold", "reason": "…" }]
}
```

- `source`(値がファイルの物か既定か)は返さない。要件は「いま効いている値」と「既定の値」しか求めていない。web の画面も `source` を使っていなかった。
- `available` は返さない。kiro が無効のプロジェクトには、ほかの設定の API と同じ 404 を返す。
- 要件との対応: `value` は 1.2・1.4・1.5・2.5、`default` は 1.6、`problems` は 3.1 である。
- 組み立てと検査は `quality/screen.py` に置く。`routes.py` は、誤りを HTTP の状態に読み替えるだけの薄い層だと、ファイルの先頭に書いてあるためである。`kiro_spec/` に置けば、品質検査の対象にも入る。

## テストの直し

| 今のテストの決まりに合わない所 | 直し方 |
|---|---|
| API のテストが HTTP で呼び出す | `test_kiro_api.py` の `call` を使い、`routes.get_quality_settings` と `routes.put_quality_settings` を直接呼ぶ。HTTP を通すテストは、`test_kiro_boundary_http_routes.py` に 1 つだけ足す |
| 書く処理のテストが、内側の `writer.write` を直接呼ぶ | `PUT` の関数を通す。例外を確かめていた所は、409 と 500 で確かめる |
| 実際のフォルダにファイルを書く | `kiro_spec.files` の関数を使う。テストの間は、メモリの中のファイルになる |
| `sources` と `available`、実装のスキルが無い場合を確かめる | その部分を除く。代わりに、kiro が無効のプロジェクトで 404 になることを確かめる |
| 画面のテストが、`saveQualitySettings` を偽の関数に置き換える | `@/test/msw` で通信に答え、送られた本文を確かめる |
| 画面のテストが、`fetch` を置き換える | `server.use(fetchRoutes(...))` を使う |
| カバレッジのタスクの検証の既定が「差分」 | 「なし」にする |
| 画面のテストの言葉が「タスクのレビューのとき」「最後の検証のとき」 | 「タスクの検証」「最終の検証」にする |

- 実時間を待つテストは無い。固まったプロセスを止めるテストだけは実時間を待ってよい、という例外も使わない。画面の表示を待つ `findBy…` に、上限を個別に書かない。
- 入力をいろいろに作るテスト(Hypothesis)は、そのまま使える。`deadline=None` は実行時間の期限を外す指定で、実時間は待たない。
- 新しく足すテスト: 画面で扱わない未知の項目が消えないこと(最上位のブロックと、3 つのブロックの中のキー。キーのほうは、複数行と 1 行の両方の書き方)、書いたファイルの権限、kiro が無効のとき、パッケージを用意できないとき。
- `backend/setup.cfg`(ミューテーションテストに使わないテストの一覧)は、変えなくて済む見込みである。同じ形で API の関数を呼ぶ `test_kiro_lean_setting.py` が、一覧に入っていないためである。実際に走らせては確かめていない。

## 確かめた事

リポジトリの外の一時フォルダに写しを作り、上の案のとおりに直して走らせた。直したコードは残していない。

| 走らせた物 | 結果 |
|---|---|
| 書く処理と API のテスト(未知の項目のテストを含む) | 82 件が合格 |
| 周りの今あるテスト(`test_kiro_plugin`、`lean_setting`、`impl_flow`、`qa_yaml`、`boundary_http_routes`、`claude_plugin`、`yaml_packages`) | 343 件が合格 |
| HTTP を通す、足した 1 つのテスト | 合格 |
| 画面のテスト(品質の基準の部品とスロット、`gate`、実装の進め方、Lean) | 6 ファイル、43 件が合格 |
| `ruff`、`oxlint`、`tsc -b`、画面の文の検査 | どれも誤りなし |
| 新しいコードのカバレッジ | `screen.py` は 100%、`writer.py` は 93% |
| sdd の `quality.yaml` の写しへの保存 | 合格の基準だけを変えると、変わったのは 1 行だけ。未知の項目を 3 か所(最上位、`coverage` の中、`targets` の中)に足した写しでも同じ |
| 3 つのブロックの中の書式 | キー、値、引用符、コメントは残る。字下げの幅と、行の中の余分な空白は、そろえ直される |

## まだ試していない事

- ミューテーションテスト。`writer.py` には、テストが通らない行が 8 行ある。大きすぎるファイル、保存の途中で行き先がリンクに替わった場合などである。
- `kiro-quality check` と、全体テスト。
- パッケージを用意できないときの 503。足した API では確かめていない。
- 実際の画面。スマホの幅での表示と操作も見ていない。
- ほかの仕事(verification-record、quality-check-speed など)が `main` に入ったあとのコードへの適用。
