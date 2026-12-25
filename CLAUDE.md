# sdd-orchestrator の開発の決まり

スペック駆動の開発の進め方をまとめたプラグイン kiro のリポジトリ。返事と、書く文書は日本語にする。

## 初めに読む物

- `.kiro/steering/` の `product.md`・`tech.md`・`structure.md`(何を作るか、道具、フォルダの構成)
- `.kiro/steering/workflow.md`(作業の手順と、してはいけないこと)
- kiro の進め方(スペックの書き方、変更の大きさ、品質検査、Lean のモデル)は、`plugins/kiro/skills/` と `plugins/kiro/rules/` にある。ここには写さない。

## 開発の決まり

- kiro を直す場所は `plugins/kiro/` だけである。`.host/` は `host.json` のコミットの web(agent-web-developer)を取得した使い捨てのフォルダで、中を直しても次の `scripts/host setup` で消える。
- テストを先に書く。テストの決まりは `plugins/kiro/rules/test-rules.md` にある。
- `web-import` ブランチには、web の中身をそのまま写したコミットだけを置く。直しは `main` に入れる。
- コミットは、ファイルを指定してステージする。鍵や個人の情報をコミットしない。
- スペックは `.kiro/specs/`、機能ごとの今の仕様は `.kiro/baseline/` にある。今の仕様の `requirements.md` と `baseline.json` は手で書き換えない(`kiro-baseline apply` が書く)。
- `lean/check`・`lean/formulas`・`lean/OracleLib.lean`・`lean/.gitignore` は `kiro-lean init` が置く写しで、git に入れない。直すのは原本の `plugins/kiro/lean-tools/` である。

## 検査

初めと、`host.json` のコミットを変えたときに、`scripts/host setup` を走らせる。

完了や合格の根拠にする検査は、`kiro-check` で走らせる。入力が前と同じなら、走らせずに記録の結果が返る。いつ `--fresh` を付けるかは `plugins/kiro/rules/check-records.md`、検査のコマンドと入力の範囲は `.kiro/settings/checks.yaml` にある。

```sh
kiro-check run --role <役> --spec <スペック> server-tests
kiro-check run --role <役> --spec <スペック> quality -- --phase final --base <起点>
kiro-check list --spec <スペック>      # 走らせた回数と、記録で省いた時間
```

| 検査 | 中身 | テストの全件 |
|---|---|---|
| `server-tests` | `scripts/host test backend` | 入る |
| `screen-tests` | `scripts/host test frontend` | 入る |
| `lean-tests` | `scripts/host test lean` | 入る |
| `trials-tests` | `scripts/host test trials` | 入る |
| `scripts-tests` | `scripts/host test scripts` | 入る |
| `lint` | `scripts/host test lint` | 入らない |
| `lean-check` | `lean/check`。終了コード 2 は、比べる検査を走らせられなかったことを表す | 入らない |
| `quality` | 品質検査。下の「品質検査」 | 入らない |
| `e2e` | 画面のビルドと、`plugins/kiro/frontend/e2e/` のブラウザのテスト。記録を使わず、毎回走る。画面を変えたときに走らせる | 入らない |

- **リポジトリの kiro で走らせる**: インストール済みの kiro に `kiro-check` が無いときや、kiro を直しているときは、次の用意をしてから走らせる。`lean-check` は `PATH` にある `kiro-lean` を使うので、`PATH` の先頭にリポジトリの物を置く。

  ```sh
  export PATH="$PWD/plugins/kiro/bin:$PATH"
  export KIRO_CHECK_BACKEND="$PWD/plugins/kiro/backend"
  export KIRO_CHECK_PYTHON="$PWD/.host/app/backend/.venv/bin/python"
  ```

- `lean-check` と `quality` の前に、`lean/check`・`lean/formulas`・`lean/OracleLib.lean` のどれかが無ければ、`kiro-lean init` で置く。
  - `lean/check` が無いまま `lean-check` を起動すると、「検査を起動できません」と出て終了コード 2 になる。
  - `lean/formulas` か `lean/OracleLib.lean` が無いまま `quality` を起動すると、検査は走るが、その回の記録が残らない。

- 作業の途中で試すときは、`scripts/host test backend lint` のように直接走らせてよい(部分の名前は、省くと全部)。
- 検査が新しい場所のファイルを読むようになったら、`checks.yaml` の範囲に足す。足し忘れると、そのファイルを変えても古い結果が返る。
- 1 つのファイルだけを走らせるときは、`.host/app/backend` で `uv run pytest -c pyproject.toml ../plugins/kiro/backend/tests/<ファイル>` を使う。
- ruff も `.host/app/backend` から走らせる。別のフォルダから走らせると、import の並びの検査の結果が変わる。

## 品質検査

```sh
kiro-check run --role <役> --spec <スペック> quality -- --phase final --base <起点>
```

- 起点は `web-import` の最新のコミットか、それより後にする。今は `cce8ae66f99a7504806342c4441932ea9ef4732a` である(`README.md` の表と同じ値にする)。
- それより前を起点にすると、kiro の全部の関数が「変えた関数」になり、前からある大きな関数で不合格になる。
- `checks.yaml` が、リポジトリの kiro のコードで検査するように、環境変数 `KIRO_QUALITY_BACKEND` と `KIRO_QUALITY_PYTHON` を渡す。`kiro-quality` を直接走らせるときは、`plugins/kiro/backend` と `.host/app/backend/.venv/bin/python` の絶対パスを自分で渡す。
- 合格は終了コード 0 だけである。基準を下げたり、対象を狭めたりして合格にしない。
- 途中で止めたあとや、テストのファイルを消したあとは、`plugins/kiro/backend-mutants/` を消してから走らせる。古い写しが残っていると、ミューテーションテストが走らない。
