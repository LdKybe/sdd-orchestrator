---
name: spec-status
description: Show specification status and progress
allowed-tools: Read, Glob, Grep
argument-hint: <feature-name>
---

# kiro:spec-status Skill

Report where a spec stands: its phase, how complete each phase is, what comes next, and what blocks it. This skill only reads; it changes no spec file.

Without an argument, list every spec in `.kiro/specs/` with its status. If no spec exists for `$ARGUMENTS`, say so and list the specs that do.

## Steps

### 1. Read

From `.kiro/specs/$ARGUMENTS/`, whichever of these exist: `spec.json` (metadata and phase), `brief.md`, `requirements.md`, `design.md`, `tasks.md`, `implementation.md` (the implementation record of a `small` spec). Also `.kiro/steering/roadmap.md` if it exists and this spec appears in it.

### 2. Analyze

- **Requirements**: the number of requirements and acceptance criteria
- **Design**: the change size, and what the design has: architecture, components, diagrams, and whether the boundary sections are present. The size is `change_size` in `spec.json`, with `change_size_reason` (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`). When `spec.json` does not have it, or does not exist yet, take the first case that applies: the brief has a `## Change Size` section, and that is the size and reason, decided by discovery and not yet written to `spec.json`; `design.md` exists, and it was written before specs had a size; neither, and the size is not decided yet (the design skill decides it when design starts). For a design with a size, check also that the four sections every such design has are present (Boundary Commitments, File Structure Plan, Design Decisions, Testing Strategy), and report no other section as missing. A design written before specs had a size is read as before: the sections it has, with none reported as missing for a size's sake.
- **Tasks**: completed vs total (`- [x]` vs `- [ ]`)
- **A `small` spec** (`change_size` is `small`): it has requirements and an implementation record, and no design or tasks (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`). Read its progress from `spec.json` and the item of `implementation.md`, taking the first that applies:
  - `phase` is `implementation-complete`: complete
  - no `implementation.md`: not started
  - `_Switched:_` under the item: switched (the size in `spec.json` is then `standard` or `large`; see the switched spec below)
  - `_Blocked:_` under the item: held, with the reason (`_Blocked: size:` waits for the user's answer in the QA record)
  - `- [x] small:` with `_Reviewed:_`: reviewed; with `_Review skipped:_`: implemented without review; with neither: implemented, review pending
  - `- [ ] small:`: implementing
- **A switched spec** (`implementation.md` exists and `change_size` is `standard` or `large`): it was started as `small`. Report it as a `standard` or `large` spec, and add the `_Switched:_` reason and that its `Task: small` commits come before the design.
- **Lean model**: when `lean_target` in `spec.json` is true (`${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`): that it is a target, with `lean_target_reason`; for each name in `lean_models`, the number of conditions (lines in `lean/Models/<name>/Statements.lean` that start with `theorem`) and how many could not be proved (lines in its `unproved.txt`; none when the file does not exist); and any `_Conditions pending:_` in `tasks.md` or `implementation.md`, which waits for `kiro:designer` to make the change, not for the user. A spec that is not a target has no `## Lean Model` section or model folder, and neither is reported as missing.
- **Baseline**: when `spec.json` has `"baseline": true` (`${CLAUDE_PLUGIN_ROOT}/rules/baseline.md`): with `baseline_reflected`, the features reflected and their revision after reflecting (`<feature>@<revision>`); without it, `未反映` (not yet reflected; `/kiro:reflect {feature}` reflects a complete spec), and the features the requirements' `_Baseline:_` marks name. With `archived_at`, say also that the spec is archived. A spec without `"baseline": true` is reported as not taking part, and nothing about it is missing.
- **Approvals**: the approval status in `spec.json`. Only the requirements wait for the user; the design and tasks approvals are recorded by `/kiro:spec-tasks` (the design when it starts, the tasks when `tasks.md` is written)
- **Boundary context**, when present:
  - `brief.md`: `Boundary Candidates`, `Upstream / Downstream`, `Existing Spec Touchpoints`
  - `design.md`: `Boundary Commitments`, `Out of Boundary`, `Allowed Dependencies`, `Revalidation Triggers`
  - `roadmap.md`: upstream dependencies
- **Revalidation watchlist**: downstream specs, other unreflected specs that change the same features (the features its `_Baseline:_` marks name), or rollout-sensitive design notes that may need revalidation if this spec changes. If the spec's shape looks too broad, say that splitting at the roadmap or design level may serve better than more local repair.

### 3. Report

In the language of `spec.json`, in a form that can be scanned quickly:

1. **Current phase and progress**, with the change size (`small`, `standard`, or `large`) and its reason, for a Lean target the items of "Lean model" above, and the "Baseline" item above. When the size is not in `spec.json`, say which case holds: the size and reason in the brief, a design written before specs had a size, or a size not decided yet
2. **Completion status** of each phase, as a percentage. For a `small` spec: the requirements approval and the implementation progress, read as above
3. **Task breakdown**: completed and remaining, if tasks exist
4. **Boundary context**: upstream/downstream, out-of-boundary, and allowed-dependency notes when available
5. **Revalidation watchlist**
6. **Next actions**: when files are missing, name them and give the next phase's command. For a `small` spec, its files are `requirements.md` and, from implementation on, `implementation.md`; the next action is approving the requirements (a reply to the requirements skill's request, or `/kiro:impl {feature} -y`), then `/kiro:impl {feature}`, or for a held item, answering its question in the QA record
7. **Blockers**
