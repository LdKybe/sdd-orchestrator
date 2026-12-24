# Baseline: the Current Requirements and Design of Each Feature

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

A feature's current requirements and current design (its **baseline**) live in one place, `.kiro/baseline/<feature>/`. A spec is a **change** to the baselines of the features it touches: it is written, designed, implemented, and validated as before, and once its final validation passes, its differences are **reflected** into those baselines. A reader learns what a feature is now from its baseline, without reading every spec that ever changed it in order.

The `kiro:*` skills that write a spec's requirements, design, or status, and `kiro:reflect`, which reflects it, point here. The tool is `kiro-baseline` (`plan`, `apply`, `check`, `archive`).

## Which specs take part

A spec takes part when its `spec.json` has `"baseline": true`. The init template writes it, so every spec initialized with this rule takes part. A spec without it (made before this rule) is never reflected, and its documents stay as they are. Completed specs are never rewritten.

`spec.json` of a taking-part spec also holds:

| Key | Written by | Meaning |
|---|---|---|
| `baseline` | the init template | `true`: the spec takes part |
| `baseline_start` | `/kiro:spec-init` | the commit (`git rev-parse HEAD`) when the spec started |
| `baseline_acknowledged` | the agent reflecting, after reading an overlap (see "When another change got there first") | `{"<feature>": <revision>}`: the revision the spec's differences were checked against |
| `baseline_reflected` | `kiro-baseline apply` | `{"<feature>": <revision after reflecting>}` for each feature the spec changed |
| `archived_at` | `kiro-baseline archive`, or the user on the spec screen | when the spec was archived (UTC). A spec that does not take part gets it too. The user can archive a spec that was not reflected, so it does not mean that the spec was reflected (`baseline_reflected` does). The user can undo the archiving on the same screen, which removes the key |

## The baseline folder

`.kiro/baseline/<feature>/` holds three files. `<feature>` is kebab-case. A feature is named for what it is to the user or to the project (for example `agent-roles`, `unit-runtime`), not for the spec that first touched it; do not decide a list of features in advance.

| File | Written by | Content |
|---|---|---|
| `requirements.md` | `kiro-baseline apply` only. Never edit it by hand | The feature's current requirements: blocks `## R-<number>: <title>` in document order, then the table `## 変えたスペック` made from `baseline.json` |
| `baseline.json` | `kiro-baseline apply` only | `feature`, `revision` (how many times the feature has been reflected), `next_id` (the number the next added requirement gets), and `changes` (one record per reflection: `revision`, `spec`, `seeded_from`, `added`, `replaced`, `removed`) |
| `design.md` | the agent reflecting, by the procedure below, from the plugin's `templates/baseline/design.md` | The feature's current design: title, overview, boundary, structure, decisions with their source specs, and, only for a feature with a Lean model, `## Lean Model` |

### Requirement blocks and numbers

- A block runs from its heading `## R-<number>: <title>` to the next `## ` heading. Its first line under the heading is `_From: <spec> 要件 <N>_`, the spec and requirement that last wrote it. The acceptance criteria keep the source marks they had in that spec, so they point at that spec's brief and QA.
- A requirement's number never changes and is never reused. Added requirements are numbered from `next_id` in the order they appear in the spec. A removed number stays unused. Acceptance criteria are referred to by their number inside the block (`R-3.2`).
- The baseline holds only what is in force now: a replaced requirement's old text and a removed requirement are gone from `requirements.md`; the history is in `baseline.json` and git.

## Marking a spec's requirements

In a taking-part spec, every requirement of `requirements.md` carries exactly one mark, on the line right after its `### Requirement N:` heading:

- `_Baseline: <feature> new_`: the requirement is added to the feature's baseline.
- `_Baseline: <feature> R-<number>_`: the requirement replaces that baseline requirement as a whole. Write the whole new requirement, not only what differs.

A baseline requirement the spec removes goes into a section after `## Requirements`:

```markdown
## Baseline Removals
- <feature> R-<number>: <reason>
```

- A requirement that changes two features is split into two requirements, one per feature.
- A spec may not touch one baseline requirement twice (two replacements of the same number, or a replacement and a removal of it). Merge them into one requirement.
- The marks are written with the requirements, so the user approves which current requirements the spec changes. The requirements check (hook) checks their form and that every `R-<number>` exists in the project's baseline.
- The marks are not source marks: they say where a requirement goes, not where it came from, and the source review does not look at them.

## Reflecting a spec

`/kiro:reflect` reflects a spec, after `/kiro:validate-impl` recorded `GO` (`phase: implementation-complete`). The user can archive a spec on the spec screen before it is reflected, so `archived_at` alone never means that the reflection is done, and reflecting does not undo the user's archiving:

- A taking-part spec without `baseline_reflected`: all the steps, archived or not.
- `baseline_reflected` without `archived_at`: an earlier run stopped halfway, or the user undid the archiving. It goes on from step 4, checks what is already done, and does what is missing.
- Both `baseline_reflected` and `archived_at`: done when the commit of step 8 (`docs(baseline): <spec> を反映`) exists. Without it, an earlier run stopped halfway and the user archived the spec afterwards: it goes on from step 4 as above.
- A spec without `"baseline": true`: only step 9; nothing when it is already archived.

1. **Plan**: `kiro-baseline plan <spec>`. It shows, per feature, how many requirements are added, which numbers are replaced and removed, the revision when the spec started and the current one, and which features need a seed. It writes nothing. Exit 0: the reflection is expected to pass; 1: it would be refused (reason on standard error); 2: something cannot be read.
2. **Seed** (only for a feature with no baseline yet): write `.kiro/specs/<spec>/baseline-seed/<feature>.md` from the earlier specs that built the feature (see "A feature with no baseline yet").
3. **Apply**: `kiro-baseline apply <spec>`. It checks every feature first, in name order, and writes nothing if any is refused (exit 1). When all pass, it rewrites each feature's `requirements.md` and `baseline.json` and writes `baseline_reflected` into `spec.json`. Running it again on a reflected spec does nothing (exit 0). Exit 2 means a document could not be read, the `baseline_start` commit cannot be read with git, or a seed is missing; the message names the file or the commit.
4. **Rewrite the design**: for each reflected feature, edit `.kiro/baseline/<feature>/design.md` (from the template when it does not exist). Take from the spec's `design.md` (for a `small` spec: its requirements, `implementation.md`, and the code it changed) only what the spec changed in the boundary, the structure, and the decisions, and mark each decision `_From: <spec>_`. Leave everything else as it was.
5. **Copy the formulas** (only for a feature with a Lean model): keep one frame per model in `## Lean Model` (`<!-- lean-formulas:begin model=<name> -->` … `<!-- lean-formulas:end -->`) and run `lean/formulas sync .kiro/baseline/<feature>/design.md`.
6. **Check the difference**: read `git diff -- .kiro/baseline/`. The design's changes must be exactly what this spec changed; a sentence the spec did not touch must not change. Undo anything else.
7. **Check**: `kiro-baseline check <feature> …` for the reflected features exits 0. It checks that the three files exist and agree, that `design.md` starts with a `# ` title, and that a design with a formula frame matches the model (`lean/formulas check`).
8. **Commit** the baselines, the seeds, and `spec.json` together: `docs(baseline): <spec> を反映`.
9. **Archive**: `kiro-baseline archive <spec>` writes `archived_at` into `spec.json`. It refuses (exit 1, nothing written) a spec that is not complete, or a taking-part spec with a feature that is not reflected yet. On an archived spec it changes nothing. Commit `spec.json` when it has changes left: `docs(<spec>): アーカイブ`.
10. **Report**: `- BASELINE: <feature>@<revision>, …`, or that the spec does not take part, or why the reflection was refused; and whether the spec was archived.

## When another change got there first

`apply` refuses a feature when its revision now differs from its revision when the spec started (`stale`). The start revision is `baseline_acknowledged` for that feature if present; otherwise the feature's `revision` in `baseline.json` at the `baseline_start` commit; otherwise 0. The message names the feature, both revisions, and the specs reflected in between. Do not override it blindly:

1. Read what the specs in between changed (their `baseline.json` records and the git history of `.kiro/baseline/<feature>/`).
2. If this spec's differences still apply as written (they do not replace or remove a requirement those specs changed, and do not depend on one they removed), write the current revision into `baseline_acknowledged` (`{"<feature>": <current revision>}`) and run `apply` again.
3. If they do not (both changed the same requirement, or the spec replaces a requirement that is gone), do not edit the marks on your own: write a judgment question into the spec's QA record (the plugin's `rules/qa-record.md`) with the facts and a recommendation, and stop the reflection until it is answered. The agent `kiro:reflector` does not write it: it returns the point, with the facts and a recommendation, to its caller.

The other refusals:

- `duplicate` (one requirement touched twice): the requirements are wrong. Report it; fixing them needs the requirements approved again.
- `unknown` (a number that is not in the baseline): normally a change in between removed it; handle it as an overlap above.

## A feature with no baseline yet

There is no one-time migration. A feature's baseline is made by the first taking-part spec that changes it, inside that spec's reflection:

- Write the seed `.kiro/specs/<spec>/baseline-seed/<feature>.md`: the feature's requirements as they are in force before this spec, gathered from the earlier specs' requirements. Use blocks `### Requirement N: <title>`, each with the line `_From: <earlier spec> 要件 <N>_` under its heading. Leave out requirements that a later spec replaced and are no longer in force, and the requirements this spec replaces (this spec's own requirements say what they become; mark them `new`).
- `apply` treats the seed as part of the change to an empty baseline: the seed's blocks first, then this spec's `new` requirements. The seed's sources are recorded as `seeded_from`.
- Write `design.md` the same way, from the earlier specs' designs and this spec's design.
- The seed stays in the spec's folder as the record of what was gathered from where. Earlier specs are not edited.

## The baseline design

the plugin's `templates/baseline/design.md` is the template. The first line is `# <the feature's title>` (screens and `check` read it as the title). The sections are `## 概要`, `## 境界`, `## 構成`, `## 決めたこと` (each decision with `_From: <spec>_`), and `## Lean Model` only for a feature with a Lean model. A feature with no rule that can be stated as formulas has no `## Lean Model` and no model.

The formulas in a baseline design are copies made by `lean/formulas`; the model folder (`lean/Models/<name>/`) stays the source. A spec's own `design.md` keeps the copy it had when it was written; the baseline design is where the current copy lives (the plugin's `rules/lean-model.md`).
