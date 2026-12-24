# grilling の出どころ

- 元の URL: https://github.com/mattpocock/skills/tree/fe3b143d813e0d9f0b22531e4e4c5f239745d643/skills/productivity/grilling
- リポジトリ: `mattpocock/skills`(ブランチ `main`)
- コミットのハッシュ: `fe3b143d813e0d9f0b22531e4e4c5f239745d643`
- 写した日: 2026-12-02
- ライセンス: MIT License。上流のリポジトリ直下の `LICENSE` を、同じコミットからこのディレクトリの `LICENSE` に写した。

## 写したファイル

上流の `skills/productivity/grilling/` にあるファイルをすべて、原文のまま写した。

| このディレクトリ | 上流 |
|---|---|
| `SKILL.md` | `skills/productivity/grilling/SKILL.md` |
| `agents/openai.yaml` | `skills/productivity/grilling/agents/openai.yaml` |
| `LICENSE` | `LICENSE`(リポジトリ直下) |

このファイル(`UPSTREAM.md`)だけは、このリポジトリで足したもの。

## 決まり

- 本文を変えない。このプラグイン向けの決まりは `skills/discovery/rules/discovery-qa.md` に書く。
- `SKILL.md` の frontmatter に `disable-model-invocation` を足さない(足すと、動いている `kiro:discovery` から呼べない)。
- 上流から取り込み直すときは、設計(`.kiro/specs/discovery-grilling-qa/design.md`)の Revalidation Triggers に従い、
  規則との食い違い(出力の形、サブエージェント、終わりの確認)を見直す。取り込み直したら、上のコミットのハッシュ、
  写した日、ファイルの一覧を更新する。
