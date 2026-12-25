# Project Structure

| 場所 | 中身 |
|---|---|
| `.claude-plugin/marketplace.json` | プラグインの一覧。kiro の場所を指す |
| `plugins/kiro/` | kiro の全部。インストールされるのはここだけ(説明は `plugins/kiro/README.md`) |
| `plugins/kiro/backend/kiro_spec/` | 本体を読み込まない純粋なパッケージ。規則、書類の読み書き、コマンドの中身 |
| `plugins/kiro/backend/`(直下) | 本体の `app.*` を使うサーバーの部品 |
| `plugins/kiro/frontend/` | 画面 |
| `plugins/kiro/lean-tools/` | Lean の道具の原本。`kiro-lean init` がプロジェクトの `lean/` に置く |
| `plugins/conftest.py` | `.host/` の web のテスト用の共通コードを、kiro のテストに使わせる |
| `lean/` | kiro の規則のモデルと、その Lake の設定。道具(`check`・`formulas`・`OracleLib.lean`)は git の管理に入れない |
| `lean/tests/` | Lean の道具のテスト |
| `docs/web-requests.md` | web への依頼と、kiro の小さな直しの候補 |
| `scripts/` | 開発の道具 `host` と、そのテスト、画面のテストと lint の設定 |
| `host.json` | 使う web のリポジトリとコミット |
| `.host/` | 取得した web。使い捨てで、git の管理に入れない。中を直さない |
| `.kiro/baseline/` | kiro の今の仕様(機能ごと) |
| `.kiro/specs/` | sdd で作るスペック |
| `.kiro/settings/` | 品質検査(`quality.yaml`)、文章の検査の言葉(`wording.yaml`)、前の版のテストの走らせ方(`behavior.yaml`)の設定。テストの置き場を足したら、`behavior.yaml` にも足す |
| `.kiro/trials/` | スキルの動きを試すための道具 |

## 依存の向き

`kiro_spec` → (無し)、`backend/` 直下 → `kiro_spec` と本体の `app.*`。逆向きには読み込まない。

## ブランチ

- `main`: ふだんの開発とインストール元
- `web-import`: web の中身を、変えずに写したコミットだけを置く。直しを入れない
