---
name: validate-gap
description: Analyze implementation gap between requirements and existing codebase. Use when planning integration with existing systems.
allowed-tools: Read, Write, Grep, Glob, WebSearch, WebFetch
argument-hint: <feature-name>
metadata:
  shared-rules: "gap-analysis.md"
---

# kiro:validate-gap Skill

Compare the requirements of a spec with the existing codebase and write what you find to `.kiro/specs/{feature}/research.md`, so the design phase starts from what is actually there. This is optional, and most useful when the feature lands in existing code.

## Rules that always hold

- If `.kiro/specs/{feature}/requirements.md` does not exist, stop and point to `/kiro:spec-requirements {feature}`.
- If the requirements are not approved yet, say so and proceed; a gap analysis can also inform a revision of the requirements.
- This skill informs and does not decide: present findings and the viable options with their trade-offs, and leave the choice to the design phase. Where the investigation did not reach, say so as "Research Needed" instead of guessing.
- An existing `research.md` is appended to, after a horizontal rule `---`. Earlier research (from discovery, for example) stays as it is, because the design phase reads all of it.
- Write the analysis in the language set in `spec.json`.

## Steps

### 1. Gather context

Reuse what the conversation already holds and load only what is missing:
- `.kiro/specs/{feature}/spec.json` and `.kiro/specs/{feature}/requirements.md`
- Steering: `product.md`, `tech.md`, `structure.md`; other steering files only when they bear on the feature's domain rules, integrations, runtime prerequisites, compliance or security constraints, or existing product boundaries
- Skills the user asked for, and local skills or playbooks relevant to the feature's domain (design, accessibility, UX); read only the guidance you need
- `rules/gap-analysis.md` from this skill's directory (what to investigate and what the analysis contains)

### 2. Investigate

Following `rules/gap-analysis.md`:
- **The codebase**: existing implementations, architecture patterns, integration points, and where it can be extended.
- **External dependencies**, when the feature has any: compatibility, version constraints, known integration problems. Search the web when recall may be stale or uncertain.
- **Approaches**: compare extending existing components, creating new ones, and a hybrid.

A complex integration that stays unclear is flagged for research in the design phase; it does not block the analysis.

### 3. Write the analysis

Write the analysis, with the contents listed in the rule file's Output Checklist, to `.kiro/specs/{feature}/research.md`.

### 4. Wording review

Have `research.md` reviewed for natural Japanese and fix what the review finds, as `${CLAUDE_PLUGIN_ROOT}/rules/wording-review.md` says. Report only after `kiro-wording status {feature}` exits 0.

## Output

In the language of `spec.json`, under 300 words: a summary of 3-5 bullets (scope, main challenges, recommendations for the design phase), where the analysis was written, and the next step: `/kiro:spec-design {feature}`, or `/kiro:spec-design {feature} -y` to approve the requirements and go straight on.
