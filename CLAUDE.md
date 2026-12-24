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

## テストの走らせ方

```sh
scripts/host setup               # 初めと、host.json のコミットを変えたとき
scripts/host test                # 全部
scripts/host test backend lint   # 部分だけ(backend・frontend・lean・trials・scripts・lint)
```

- 1 つのファイルだけを走らせるときは、`.host/app/backend` で `uv run pytest -c pyproject.toml ../plugins/kiro/backend/tests/<ファイル>` を使う。
- ruff も `.host/app/backend` から走らせる。別のフォルダから走らせると、import の並びの検査の結果が変わる。
- ブラウザのテスト(`plugins/kiro/frontend/e2e/`)は `scripts/host test` に入っていない。画面を変えたときに手で走らせる。

## 品質検査

```sh
kiro-quality check --phase final --base <起点>
```

- 起点は `web-import` の最新のコミットか、それより後にする。今は `cce8ae66f99a7504806342c4441932ea9ef4732a` である(`README.md` の表と同じ値にする)。
- それより前を起点にすると、kiro の全部の関数が「変えた関数」になり、前からある大きな関数で不合格になる。
- リポジトリの kiro のコードで検査するときは、環境変数 `KIRO_QUALITY_BACKEND` に `plugins/kiro/backend` の絶対パスを、`KIRO_QUALITY_PYTHON` に `.host/app/backend/.venv/bin/python` の絶対パスを渡す。
- 合格は終了コード 0 だけである。基準を下げたり、対象を狭めたりして合格にしない。
- 途中で止めたあとや、テストのファイルを消したあとは、`plugins/kiro/backend-mutants/` を消してから走らせる。古い写しが残っていると、ミューテーションテストが走らない。
