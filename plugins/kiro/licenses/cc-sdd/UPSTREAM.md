# cc-sdd の出どころ

kiro の多くのスキル・決まり・ひな形は、cc-sdd を元にしている。ライセンスは MIT License で、著作権の表示と許諾の全文は、このフォルダの `LICENSE` にある。

この表示の対象は、下の「元にしたファイル」の表にある物だけである。kiro 全体のライセンスを示す物ではない。

- 元の URL: https://github.com/gotalab/cc-sdd/tree/v3.1.0
- リポジトリ: `gotalab/cc-sdd`
- タグ: `v3.1.0`
- コミットのハッシュ: `240740031f857b04322a29e0927c517ce3f71ea1`
- 取り込んだ方法: `npx cc-sdd@3.1.0 --claude-skills --lang ja`
- 取り込んだ日: 2026-12-02(kiro の移転元のリポジトリ agent-web-developer のコミット `0e48e87b15a0beb011d9e5da7bba54aa9d31df9e`)
- 著作権の表示: `Copyright (c) 2025 gotalab`
- `LICENSE`: 上流のリポジトリ直下の `LICENSE` を、同じタグから変えずに写した。SHA-256 は `b63b38d2dd9673c2321c1d7cab50d2b970b264e7a3aa23ecf2dc26baad21ab07`

## 元にしたファイル

全部で 49 個ある。取り込んだあとに変えていない物が 11 個、変えた物が 38 個である。

| 種類 | 個数 | 変えていない | 変えた |
|---|---|---|---|
| スキルの本文(`skills/*/SKILL.md`) | 17 | 0 | 17 |
| スキルの決まり(`skills/*/rules/`) | 13 | 1 | 12 |
| `impl` のスキルが使う依頼文(`skills/impl/templates/`) | 3 | 0 | 3 |
| 書類のひな形(`templates/`) | 16 | 10 | 6 |

「このプラグイン」は `plugins/kiro/` から、「上流」は `tools/cc-sdd/templates/` からの場所である。「そのまま」は、取り込んだときの中身から変えていない物である。

| このプラグイン | 上流 | 今の中身 |
|---|---|---|
| `skills/debug/SKILL.md` | `agents/claude-code-skills/skills/kiro-debug/SKILL.md` | 変えた |
| `skills/discovery/SKILL.md` | `agents/claude-code-skills/skills/kiro-discovery/SKILL.md` | 変えた |
| `skills/impl/SKILL.md` | `agents/claude-code-skills/skills/kiro-impl/SKILL.md` | 変えた |
| `skills/impl/templates/debugger-prompt.md` | `agents/claude-code-skills/skills/kiro-impl/templates/debugger-prompt.md` | 変えた |
| `skills/impl/templates/implementer-prompt.md` | `agents/claude-code-skills/skills/kiro-impl/templates/implementer-prompt.md` | 変えた |
| `skills/impl/templates/reviewer-prompt.md` | `agents/claude-code-skills/skills/kiro-impl/templates/reviewer-prompt.md` | 変えた |
| `skills/review/SKILL.md` | `agents/claude-code-skills/skills/kiro-review/SKILL.md` | 変えた |
| `skills/spec-batch/SKILL.md` | `agents/claude-code-skills/skills/kiro-spec-batch/SKILL.md` | 変えた |
| `skills/spec-design/SKILL.md` | `agents/claude-code-skills/skills/kiro-spec-design/SKILL.md` | 変えた |
| `skills/spec-design/rules/design-discovery-full.md` | `shared/settings/rules/design-discovery-full.md` | 変えた |
| `skills/spec-design/rules/design-discovery-light.md` | `shared/settings/rules/design-discovery-light.md` | 変えた |
| `skills/spec-design/rules/design-principles.md` | `shared/settings/rules/design-principles.md` | 変えた |
| `skills/spec-design/rules/design-review-gate.md` | `shared/settings/rules/design-review-gate.md` | 変えた |
| `skills/spec-design/rules/design-synthesis.md` | `shared/settings/rules/design-synthesis.md` | 変えた |
| `skills/spec-init/SKILL.md` | `agents/claude-code-skills/skills/kiro-spec-init/SKILL.md` | 変えた |
| `skills/spec-quick/SKILL.md` | `agents/claude-code-skills/skills/kiro-spec-quick/SKILL.md` | 変えた |
| `skills/spec-requirements/SKILL.md` | `agents/claude-code-skills/skills/kiro-spec-requirements/SKILL.md` | 変えた |
| `skills/spec-requirements/rules/ears-format.md` | `shared/settings/rules/ears-format.md` | そのまま |
| `skills/spec-requirements/rules/requirements-review-gate.md` | `shared/settings/rules/requirements-review-gate.md` | 変えた |
| `skills/spec-status/SKILL.md` | `agents/claude-code-skills/skills/kiro-spec-status/SKILL.md` | 変えた |
| `skills/spec-tasks/SKILL.md` | `agents/claude-code-skills/skills/kiro-spec-tasks/SKILL.md` | 変えた |
| `skills/spec-tasks/rules/tasks-generation.md` | `shared/settings/rules/tasks-generation.md` | 変えた |
| `skills/spec-tasks/rules/tasks-parallel-analysis.md` | `shared/settings/rules/tasks-parallel-analysis.md` | 変えた |
| `skills/steering-custom/SKILL.md` | `agents/claude-code-skills/skills/kiro-steering-custom/SKILL.md` | 変えた |
| `skills/steering-custom/rules/steering-principles.md` | `shared/settings/rules/steering-principles.md` | 変えた |
| `skills/steering/SKILL.md` | `agents/claude-code-skills/skills/kiro-steering/SKILL.md` | 変えた |
| `skills/steering/rules/steering-principles.md` | `shared/settings/rules/steering-principles.md` | 変えた |
| `skills/validate-design/SKILL.md` | `agents/claude-code-skills/skills/kiro-validate-design/SKILL.md` | 変えた |
| `skills/validate-design/rules/design-review.md` | `shared/settings/rules/design-review.md` | 変えた |
| `skills/validate-gap/SKILL.md` | `agents/claude-code-skills/skills/kiro-validate-gap/SKILL.md` | 変えた |
| `skills/validate-gap/rules/gap-analysis.md` | `shared/settings/rules/gap-analysis.md` | 変えた |
| `skills/validate-impl/SKILL.md` | `agents/claude-code-skills/skills/kiro-validate-impl/SKILL.md` | 変えた |
| `skills/verify-completion/SKILL.md` | `agents/claude-code-skills/skills/kiro-verify-completion/SKILL.md` | 変えた |
| `templates/specs/design.md` | `shared/settings/templates/specs/design.md` | 変えた |
| `templates/specs/init.json` | `shared/settings/templates/specs/init.json` | 変えた |
| `templates/specs/requirements-init.md` | `shared/settings/templates/specs/requirements-init.md` | 変えた |
| `templates/specs/requirements.md` | `shared/settings/templates/specs/requirements.md` | 変えた |
| `templates/specs/research.md` | `shared/settings/templates/specs/research.md` | そのまま |
| `templates/specs/tasks.md` | `shared/settings/templates/specs/tasks.md` | 変えた |
| `templates/steering-custom/api-standards.md` | `shared/settings/templates/steering-custom/api-standards.md` | そのまま |
| `templates/steering-custom/authentication.md` | `shared/settings/templates/steering-custom/authentication.md` | そのまま |
| `templates/steering-custom/database.md` | `shared/settings/templates/steering-custom/database.md` | そのまま |
| `templates/steering-custom/deployment.md` | `shared/settings/templates/steering-custom/deployment.md` | そのまま |
| `templates/steering-custom/error-handling.md` | `shared/settings/templates/steering-custom/error-handling.md` | そのまま |
| `templates/steering-custom/security.md` | `shared/settings/templates/steering-custom/security.md` | そのまま |
| `templates/steering-custom/testing.md` | `shared/settings/templates/steering-custom/testing.md` | 変えた |
| `templates/steering/product.md` | `shared/settings/templates/steering/product.md` | そのまま |
| `templates/steering/structure.md` | `shared/settings/templates/steering/structure.md` | そのまま |
| `templates/steering/tech.md` | `shared/settings/templates/steering/tech.md` | そのまま |

## 変えたこと

- スキルをプラグインの物にした。名前の頭の `kiro-` を取り、呼び名を `/kiro:<名前>` に、決まりとひな形の場所をプラグインの中に直した。
- 手順と決まりを、このプラグインの進め方(QA の記録、変更の大きさ、Lean のモデル、品質検査、既存の動きの扱いなど)に合わせて書き直した。元の文がほとんど残っていない物もあるが、書き直しの元なので表に入れている。
- `skills/spec-batch/` の変えた所と理由は、[`skills/spec-batch/UPSTREAM.md`](../../skills/spec-batch/UPSTREAM.md) にある。ほかのファイルの 1 つずつの変更は、記録していない。

## 調べ方

2026-12-25 に、次の 2 つで調べた。

1. **取り込みの記録**: 取り込んだコミットで足された `.claude/skills/` と `.kiro/settings/templates/` の 49 個を、タグ `v3.1.0` のひな形と比べた。インストールのときに値が入る記号(`{{KIRO_DIR}}` など)の所を除いて、49 個とも全文が一致した。49 個とも、今も同じ名前で残っている(スキルのフォルダ名の頭の `kiro-` を除く)。
2. **中身の比較**: このリポジトリの文書とコードを、上流の全部のファイル(英語と日本語の文書、ほかのエージェント向けの版を含む)と、同じ行と、続く 6 語(日本語は 6 文字)の一致で比べた。表に無いファイルに、上流からまとまって写した文は見つからなかった。一致したのは、書類の名前の並び、短い見出し、日本語のふつうの言い回しなどである。

上流に、さらに別の人の物を写したことを示す表示(NOTICE など)は見つからなかった。

## 分からない所

- 表に無いファイル(`agents/`、`hooks/`、`rules/`、`skills/orchestration/`、`skills/reflect/`、`skills/discovery/rules/` など)は、取り込みのあとに足した物である。これらが、上流の考え方を別の言葉で書き直した部分を含むかどうかは、この比較では分からない。
- 調べたのは 3.1.0 だけである。ほかの版の中身を取り込んだ記録は、見つからなかった。

## 上流から取り込み直すとき

上のタグ、コミットのハッシュ、取り込んだ日、`LICENSE`、表を更新する。根の `THIRD_PARTY_NOTICES.md` と `skills/spec-batch/UPSTREAM.md` も合わせる。
