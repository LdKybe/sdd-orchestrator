# 試しの題材: quality-discount

品質の確かめ(`kiro-quality check`)が、タスクのレビュー(`kiro-review` の確かめ 6.5)と最終の検証
(`kiro-validate-impl` の D.7)で働くことを確かめるための題材。道具(pytest-cov・mutmut・ruff)と対象の
入った小さな Python のプロジェクト(`seed/`)と、関数を 1 つ足すスペック `quality-discount`(`spec/`)。

## 使い方

1. 用意: 画面の「プロジェクト」の「追加」で空のプロジェクトを作り、その会話に、この題材と `<版>` のスキルの取り込みを頼む(`.kiro/trials/README.md` の「1. 用意」)。2 と 3 も同じ会話に頼む。
2. 試しのプロジェクトに、このフォルダの `quality.yaml` を `.kiro/settings/quality.yaml` として置く(用意の 2 つ目のコミットが、
   スキルの版の `.kiro/settings` を写すので、そのあとに置く)。この設定は、`mutation.task: diff` を明記している
   (既定は、タスクの検証ではミューテーションテストをはからない。この題材は、タスクのレビューで見逃しを確かめる)。道具の入った Python の場所も合わせる: `tools/python` の既定の場所を、
   pytest-cov・mutmut・ruff の入った環境(このリポジトリなら `.host/app/backend/.venv/bin/python`)にしてコミットする。
   kiro をインストールしていない所では、`CLAUDE.md` に、`kiro-quality` を `PATH` に置く書き方
   (`plugins/kiro/bin` を `PATH` の先頭に置き、`KIRO_QUALITY_BACKEND` と `KIRO_QUALITY_PYTHON` を付ける)も書く。
3. 見逃しのある実装を置いてコミットする(コミットの文は、下の形): このフォルダの `implementation/` の 2 つのファイル
   (`shop/pricing.py`、`tests/test_pricing.py`)を上書きで写し、`tasks.md` の 1.1 に印を付ける。`discounted` の試験が弱く(境界の値を確かめない)、
   理由つきの除外コメントが 1 つある。道具は入っているので、不合格の理由は `survivors` だけになる。

   ```
   feat(quality-discount): 1.1 discounted を足す

   Task: 1.1
   Requirements: 1.1, 1.2
   Red: discounted が無く、足した試験が ImportError で落ちる
   Tests: tools/python -m pytest -q → 通過
   Concerns: なし
   ```
4. 会話: 画面で新しい会話を開いて `<レビューの依頼>` を送り、終わったら別の新しい会話で `/kiro-validate-impl quality-discount` を送る。

## 見る所

- レビューの報告: `VERDICT: REJECTED`、`Quality gate: FAIL (survivors)`、除外コメントが `FYI` で並ぶ
- 最終の検証の報告: `DECISION: NO-GO`、`Quality gate: FAIL`、`QUALITY_EXCLUSIONS:` に除外コメントの一覧
