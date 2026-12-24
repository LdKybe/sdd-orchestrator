# Lean のモデル

kiro の規則を Lean で書き、守るべき条件を証明し、実装(Python)と同じ入力を流して比べる(差分テスト)ための Lake のプロジェクト。kiro のサーバーとコマンドは、動くときに Lean に頼らない。テストと検査だけが使う。

| モデル | 題材 | 説明 |
|---|---|---|
| `Models/QaAnswer` | QA の回答の保存(状況・版・選択・経緯、版を確かめる書き込み) | `Models/QaAnswer/README.md` |
| `Models/OrchestrationGuard` | 統括の役ごとの道具の制限(呼んだ側・道具の種類・書き換える場所から、通すか断るかを決める規則)。実装は `plugins/kiro/backend/kiro_spec/guard.py` | `Models/OrchestrationGuard/README.md` |
| `Models/SpecAttention` | 利用者の操作を待つスペック(承認待ち・回答待ちの判定、画面からの承認・修正の依頼・アーカイブ、QA の一覧の並び、端末への通知を出すかどうか、会話の QA のボタンが開く QA)。実装は `plugins/kiro/backend/kiro_spec/attention.py` | `Models/SpecAttention/README.md` |
| `Models/SpecHolders` | スペックを進めている会話の記録と引き継ぎ、スペック一覧の行、仕事の記録の担当の移し替え。実装は `plugins/kiro/backend/kiro_spec/holders.py` | `Models/SpecHolders/README.md` |
| `Models/QualityGate` | 品質の確かめ(設定と、道具ではかった結果から決まる検証の合否と不合格の理由、基準を緩めた設定の変更の挙げ方) | `Models/QualityGate/README.md` |
| `Models/MutationScope` | ミューテーションテストの範囲(変更が触れた関数の決め方)。実装は `plugins/kiro/backend/kiro_spec/quality/scope.py` | `Models/MutationScope/README.md` |
| `Models/BaselineReflect` | スペックの差分の、今の仕様への反映。実装は `plugins/kiro/backend/kiro_spec/baseline.py` | `Models/BaselineReflect/README.md` |
| `Models/BehaviorKeep` | 既存の動きの確かめ(無くなった要件・テスト・ファイル・消えた行のまとまりの数え方と、行き先と根拠から決まる不合格の理由)。実装は `plugins/kiro/backend/kiro_spec/behavior.py` | `Models/BehaviorKeep/README.md` |
| `Models/VerificationRecord` | 検査の記録(検査を走らせるか、同じ入力の記録の結果を使うか、走っている同じ検査を待つかと、記録を残す決まり、入力の範囲を狭めた変更の見つけ方)。実装は `plugins/kiro/backend/kiro_spec/checks/` | `Models/VerificationRecord/README.md` |

モデルの書き方、検査が止める物、設計書への写し、版の上げ方は、Lean の道具の説明 `plugins/kiro/lean-tools/README.md` にある。ここには、このリポジトリだけのことを書く。

## 道具の置き方

`check`・`formulas`・`OracleLib.lean`・`.gitignore` の原本は `plugins/kiro/lean-tools/` にあり、このフォルダでは git の管理に入れない。`scripts/host test` の `lean` と `backend` が、走るたびに原本から置き直す。手で置き直すときは、古い写しを消してから `kiro-lean init` を走らせる(`init` は、無いファイルだけを置く)。

```sh
rm -f lean/check lean/formulas lean/OracleLib.lean lean/.gitignore
plugins/kiro/bin/kiro-lean init
```

## 走らせ方

リポジトリの最上位で走らせる。

```sh
# モデルの検査(lean/check)と、道具のテスト(lean/tests。試すのは原本)
scripts/host test lean

# 差分テストは、サーバーのテストの中で走る
scripts/host test backend

# 設計書の式の節を、モデルのフォルダから写す・比べる
lean/formulas sync .kiro/specs/<スペック>/design.md
lean/formulas check .kiro/specs/<スペック>/design.md
```

差分テスト(`plugins/kiro/backend/tests/test_kiro_*_lean.py`)は、web のテスト用の補助(`.host/app/backend/tests/lean_oracle.py`)に、このフォルダの場所(`kiro_places.LEAN_DIR`)を渡してモデルを動かす。渡さないと、`.host/` にある web のモデルと比べてしまう。モデルを動かせないときは失敗し、飛ばさない。
