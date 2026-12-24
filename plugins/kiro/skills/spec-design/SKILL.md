---
name: spec-design
description: Generate comprehensive technical design translating requirements (WHAT) into architecture (HOW) with discovery process. Use when creating architecture from requirements.
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, Agent
argument-hint: <feature-name> [-y]
metadata:
  shared-rules: "design-principles.md, design-discovery-full.md, design-discovery-light.md, design-synthesis.md, design-review-gate.md"
---

# kiro:spec-design Skill

Write `.kiro/specs/{feature}/design.md`: how the approved requirements are realized, with the responsibility boundary settled first and, built on it, the sections the spec's change size calls for. Decisions are stated in `design.md` with their reasons; the investigation behind them goes to `research.md` in the same folder.

## Rules that always hold

- **A `small` spec gets no design.** When `change_size` in `spec.json` is `small` (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`), stop with `design.md` and `spec.json` left as they are, whether or not its requirements are approved. Tell the user that a `small` spec gets no design or tasks, that its implementation runs with `/kiro:impl {feature}`, and that naming `standard` or `large` gives it a design (for a `small` spec whose implementation is complete, say instead that its size can no longer change and that further change goes into a new spec). The one exception is a call in which the user names `standard` or `large` before the spec's implementation is complete: step 1 records that size, even when the next rule then stops the run for unapproved requirements, and otherwise the run designs.
- **Requirements are approved first.** If `requirements.md` is missing, stop and point to `/kiro:spec-requirements {feature}`. Without `-y`, if `spec.json` does not have `approvals.requirements.approved: true`, stop and say so; `/kiro:spec-design {feature} -y` approves them and continues. `-y` approves the requirements and skips nothing else: record that approval in `spec.json` before the design starts and, when `spec.json` has `"behavior_check": true`, commit it at once with the requirements, as "Commit the approval" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` says. An approval already recorded but not committed is committed the same way. The requirements are the only approval this skill waits for.
- **Existing behavior is not removed here.** The design removes only what the approved requirements list under `## Behavior Removals` (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, "What may remove existing behavior"). It does not decide a removal the requirements do not have, and does not drop existing behavior to make the design simpler. When something cannot be kept, ask before designing its removal. For a spec with `"behavior_check": true`, run `kiro-behavior requirements {feature}` before designing: unless it exits 0, stop, say what it printed, and point to `/kiro:spec-requirements {feature}`.
- **A judgment question goes into the spec's QA record** `.kiro/specs/{feature}/qa/`, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md` (read it before writing the first question): a requirements gap or ambiguity found during discovery or the checks, or a build-vs-adopt or trade-off decision only the user can make. Then tell the user and stop. The record is what the QA screen shows and what later phases read, so a question asked only in the chat or on a question card never reaches either.
- **While a question of this phase is unsettled, do not write `design.md` or record this phase in `spec.json`** (`phase`, `approvals`), with or without `-y`. A design that papers over a requirements gap gets approved as if the gap had been decided. When the gap is in the requirements, they are fixed first (`requirements.md`), then this skill runs again.
- **The design does not wait for the user's approval.** Once it is written, report it and give the next command, `/kiro:spec-tasks {feature}`, without asking. `/kiro:spec-tasks` records the design as approved when it starts. Until then the user can still ask for changes, name a size, or say whether the spec is a Lean target.
- Refer to requirements by the numeric IDs of `requirements.md` exactly (`1.1`, `3.2`); tasks and validation trace by them. If `requirements.md` has headings without numeric IDs, stop and ask for that to be fixed first.
- Write `design.md` and `research.md` in the language set in `spec.json`.

## Steps

### 1. Gather context

Reuse what the conversation already holds and load only what is missing:
- `.kiro/specs/{feature}/spec.json`, `requirements.md`, an existing `design.md` (then this run revises it and uses it as reference), and `research.md` if it exists (discovery research or a gap analysis)
- Steering: `product.md`, `tech.md`, `structure.md`; other steering files only when they bear on requirement coverage, architecture boundaries, integrations, runtime prerequisites, security or performance constraints, or team conventions
- Skills the user asked for, and local skills or playbooks relevant to the feature's domain (design, accessibility, UX), also when you build by hand without a new library; read only the guidance you need
- `${CLAUDE_PLUGIN_ROOT}/templates/specs/design.md` (document structure), `rules/design-principles.md` from this skill's directory, and `${CLAUDE_PLUGIN_ROOT}/templates/specs/research.md` (structure of the research log)
- `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md` (the three change sizes, their criteria, and the sections each size gets)
- `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md` (which specs are Lean targets, and what design does for one) and `lean/README.md`
- When `spec.json` has `"baseline": true`: the current design `.kiro/baseline/<feature>/design.md` of each feature the requirements' `_Baseline:_` marks name, when it exists (`${CLAUDE_PLUGIN_ROOT}/rules/baseline.md`). It says how the feature is built now: design the change against it, and do not restate what does not change. It is context, not a part of this spec's design; the baseline design is rewritten when the spec is reflected after final validation

Then settle the change size, as `change-size.md` describes. Take the first case that applies:
- **The user named a size** for this spec while that size can still be named (`change-size.md`, "The user's word": `small` until the requirements are approved, `standard` or `large` until the design is approved or, for a `small` spec, until its implementation is complete): write it to `spec.json` now (`change_size`, and `change_size_reason` giving the user's instruction) and use it. A size the user named earlier (its `change_size_reason` says so) holds in the same way. If the spec already has a design written before it had a size, the sections that design has stay unless the user asks to drop them. When the spec was `small` and the user names `standard` or `large`, also set `ready_for_implementation` in `spec.json` to `false` and, if the spec has `implementation.md` (or this feature has commits that carry `Task: small`: then create the record first, as `change-size.md` says), add `_Switched: <size>: <the user's instruction>_` under its item (`change-size.md`, "Raising and lowering"); the approved requirements carry over.
- **`spec.json` has `change_size`**: use it. If it does not but the brief has a `## Change Size` section, that is the recorded size: use it and write it to `spec.json` in step 6.
- **No recorded size and no `design.md`**: decide the size, `standard` or `large`, from the criteria and from what the brief, the requirements, and the research establish. Deciding is part of this step, not a question to the user; the size and its reason are written in step 6 and reported in the Output.
- **No recorded size and a `design.md` already exists**: the design was written before the spec had a size. Revise it in the form it has: every section it contains stays, nothing is added for a size's sake (no `Design Decisions` section, no requirement IDs on entries; its decisions and their reasons stay where it has them, in its sections and in `research.md`), `spec.json` gets no size, and step 6 checks it as the gate says for such a design.

When the size settled here is `small` (the user named `small` in this call), stop after recording it, as the first rule says.

Then settle whether the spec is a Lean target, as `lean-model.md` describes, in the same order:
- **The user said** it is or is not a target, before the design is approved: write `lean_target`, and `lean_target_reason` giving the user's instruction, to `spec.json` now and use it. A decision the user made earlier (its reason says so) holds.
- **`spec.json` has `lean_target`**: use it. If it does not but the brief has a `## Lean` section, use that and write it to `spec.json` in step 6.
- **No record and no `design.md`**: first read the project's setting `.kiro/settings/lean.yaml` ("Whether the project uses Lean" in `lean-model.md`) from the project folder, not from the worktree you work in (`${CLAUDE_PLUGIN_ROOT}/rules/project-settings.md`). With `enabled: false`, the spec is not a target, and the reason names the setting. Otherwise decide it by the rule's criterion from the brief, the requirements, and the research; when it cannot be settled, the spec is a target, whether or not the project has the Lean tools. It is written in step 6 and stated in the Output, not asked.
- **No record and a `design.md` already exists**: the spec is not a target, as before.

While designing, a spec that is not a target becomes one when a rule that meets the criterion turns up (not when the setting says `enabled: false`, unless the user said it is a target), and a target stops being one when writing the model shows that no condition beyond a restatement of the definition can be written; then delete the model files and the `lean/lakefile.toml` entries this run wrote. Record the change in `lean_target` and `lean_target_reason` and state it in the Output, unless the user made the decision: then keep it and state what you found. When the implementation language has no helper that runs a model from its tests, the Output says so and that building it is part of the spec.

A switched spec, one that has `implementation.md` and a `change_size` of `standard` or `large` (`change-size.md`), was started as `small`. Read `implementation.md` and this feature's commits that carry `Task: small` as part of the context, and design on top of what those commits already changed.

### 2. Discovery

Choose the depth by what the feature is, and read the matching rule file from this skill's directory:
- New feature or complex integration → `rules/design-discovery-full.md`
- Extension of an existing system → `rules/design-discovery-light.md`
- Simple addition (CRUD, a UI element) → no formal discovery; check the existing pattern and move on

If light discovery finds what its "Switch to full discovery when" section lists, read `rules/design-discovery-full.md` and continue there.

Do not repeat an investigation that `research.md` already answers; discovery writes its similar-systems, technology, and viability research there for this purpose.

When the code to read is known (from `research.md`, steering, or the requirements), read it yourself: the design needs the detail, and a subagent would return only a summary. Delegate to a subagent in two cases only, because both would otherwise flood the context you need for synthesis:
- Locating the relevant code means sweeping many directories. Ask for the architecture patterns, integration points, and conventions found, as a summary rather than file contents.
- External research will pull in several pages (dependency and API documentation, version compatibility, known issues). Ask for the findings with their sources.

When both apply, launch them together. Whoever does the research, keep for the next steps: external contracts and constraints, technology decisions with their rationale, existing patterns to follow, integration points, risks, boundary candidates, what is out of boundary, and likely revalidation triggers.

Record the investigations, sources, and implications in `research.md`, using the research template. If the file exists, add to it, and note which skills you consulted.

### 3. Synthesis

Apply `rules/design-synthesis.md` from this skill's directory to the findings yourself; it needs the whole picture at once. Record the outcomes (generalizations, build-vs-adopt decisions, simplifications) in `research.md`.

### 4. Lean model (a Lean target only)

For a spec that is a Lean target, write and check the model before drafting, following "Design" in `lean-model.md` and "モデルを足す手順" in `lean/README.md`:
- When the project has no `lean/check`, run `kiro-lean init` from the project root first ("Installing the tools" in `lean-model.md`). It copies the Lean tools into `lean/`; they go into the same commit as the model. When it exits 1, write neither `design.md` nor the phase in `spec.json`: report the reason it gave, and stop.
- Write the model folder `lean/Models/<name>/` (`Defs.lean`, `Statements.lean` with a Japanese explanation above each condition, `Proofs.lean`, `Oracle.lean` as the entry the differential tests call, and `README.md` with `## 仮定`) in the shape `lean/formulas` can copy, and add its libraries and the oracle's executable to `lean/lakefile.toml`. Record the name in `lean_models`.
- Prove each condition within the rule's limit (10 `kiro-lean run lake build` runs, from `lean/`, counted from its first failure). The first run installs Lean when it is missing, which takes several minutes ("Running Lean" in `lean-model.md`). A condition still unproved keeps its statement, stays out of `Proofs.lean`, goes into `unproved.txt`, and gets an alternative test in the model's `README.md`. Note any statement you weakened to get a proof.
- Run `lean/check` (from `lean/`, `./check`) until it exits 0. Exit 1 is a failed check; exit 2 means the sandboxed comparison did not run and is not a pass. If it does not reach 0, write neither `design.md` nor the phase in `spec.json`: report the failed checks, or the checks that could not run and why, and stop.
- Check each condition yourself against the acceptance criteria it covers, as step 4 of "Design" in `lean-model.md` says, and record the result in `research.md`. This replaces the user's approval of the conditions: do not wait for it.
- Commit the model folder and `lean/lakefile.toml`, with the tools `kiro-lean init` copied in this run, so that implementation starts from them.

### 5. Draft

Follow the structure of the design template and write the sections the change size calls for. A `standard` design has the four sections every design has (Boundary Commitments, File Structure Plan, Design Decisions, Testing Strategy) plus any other section without which an implementer would build the wrong thing; `rules/design-principles.md` (Level of detail) says when that is. A `large` design has every section, written as designs were before specs had a size. Keep the draft in the conversation until step 6 passes.
- **Boundary first**: fill `Boundary Commitments` (what this spec owns), `Out of Boundary`, `Allowed Dependencies`, and `Revalidation Triggers` before the supporting sections. Everything after builds on them, and tasks and reviews are checked against them.
- **File Structure Plan**: concrete file paths, which are created and which modified, one responsibility per file, each entry with the requirement IDs it serves. Task `_Boundary:_` annotations and task briefs are derived from this section, so a vague plan produces vague tasks.
- **Design Decisions**: each decision a reader cannot recover from the code, with what was decided, why, and what was not chosen. A `large` design includes the decision that made the change large.
  - **What git cannot bring back**: look for work in this change that destroys or converts something git does not hold: stored data (a database, saved files, settings of users), or anything outside the repository. When there is some, write an entry that names what cannot be brought back, what is lost with it, and the work that does it, so that the check of existing behavior can run before that work (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, "In the middle of the implementation"). The tasks put that work after the others. When there is none, no entry is needed.
- **Testing Strategy**: start with `### Test Interfaces`, the table of the interfaces this spec's tests are written against, as the template shows. Choose them by `rules/design-principles.md` (Test interfaces), give each a `Status`, and decide the `Fixed value` of every `New` and `Extended` one. Settling the list is part of the design, not a question to the user. A spec that adds or changes no code interface writes `No test interface: <reason>` in place of the table. Next write `### Test Boundaries`, the table of the places where the feature's code leaves its process, with the few real checks and the fake of each, chosen by `rules/design-principles.md` (Test boundaries); a spec whose code crosses none writes `No test boundary: <reason>`. Then derive the items from the acceptance criteria and name the behavior each one verifies and the interface of the table it is verified through (and the component, when the design defines components), with the requirement IDs it covers. For a Lean target, include a differential test for each operation of the model and the alternative test for each condition in `unproved.txt`, with their requirement IDs.
- **Lean Model** (a Lean target only): a `## Lean Model` section as the template shows. By hand, outside the copy frame, map each condition to the requirement IDs it covers, and list each acceptance criterion that states a formula-like rule but has no condition, with the reason. Leave the inside of each frame (`model=<name>`) to `lean/formulas sync`. A spec that is not a target gets no such section.
- Carry the discovery findings and synthesis decisions into the design: the decisions into Design Decisions, and the rest into the components, contracts, and integration points where the design has those sections. `design.md` has to stand on its own for a reviewer; `research.md` is background.

### 6. Check, then write

Run the checks in `rules/design-review-gate.md` from this skill's directory on the draft and repair what they find. If a check exposes a real gap or contradiction in the requirements, that is a judgment question: write it and stop.

If drafting or checking a `standard` design shows that one of the criteria of `change-size.md` holds (a hard-to-reverse decision, or a seam with another spec's feature that this change defines or changes), the change is `large`. Raise the size, write every section, and run the checks again. Raising the size is part of this step: the run continues, and the Output says why it was raised. The exception is a `standard` the user named: keep it, write the `standard` design, and say in the Output which criterion you found and in what, so the user can change the size before the tasks are started.

Then write `design.md` (and `research.md` if not yet written). For a Lean target, run `lean/formulas sync <design.md>` right after writing it, then the gate's Lean checks on the written file (`lean/formulas check <design.md>` exits 0), and repair before going on. Then have `design.md` and `research.md` reviewed for natural Japanese and fix what the review finds, as `${CLAUDE_PLUGIN_ROOT}/rules/wording-review.md` says (for a Lean target, run `lean/formulas sync <design.md>` again after a fix). Update `spec.json` only after `kiro-wording status {feature}` exits 0:
- `phase: "design-generated"`
- `approvals.design.generated: true`, `approvals.design.approved: false`
- `approvals.requirements.approved: true`
- `change_size` and `change_size_reason`: written when this run decided the size, raised it, or took it from the user or from the brief; otherwise they stay as they are
- `lean_target` and `lean_target_reason`: written when this run decided or changed them, or took them from the user or from the brief; `lean_models`: the model names, for a target
- `updated_at`: the current timestamp

## Output

In the language of `spec.json`, under 200 words: that `design.md` was written, the change size used and its reason (why, if this run raised it; what it found, if a criterion holds for a `standard` the user named), for a `standard` design which sections beyond the four were written and why each was needed, which discovery depth was used, the 2-3 findings that shaped the design, that the checks passed and `research.md` is updated, who did the wording review (another AI, or you: 「点検は本人」), and the next command. The user can still name a different size before `/kiro:spec-tasks` starts. Whether the spec is a Lean target and why, and whether this run made it one or removed it; where `.kiro/settings/lean.yaml` was read and the value read, or that the project folder has no such file (`${CLAUDE_PLUGIN_ROOT}/rules/project-settings.md`), when this run decided the target from it; when it had another value or could not be read, one sentence saying so and why; when this run installed the Lean tools with `kiro-lean init`, that it did. For a target, also: the number of conditions, how many were proved and not proved (`lean/formulas count <name>`), each weakened statement, the assumptions, the `lean/check` result, that each condition was checked against the requirements (the result is in `research.md`), and that the conditions and their explanations are in the `## Lean Model` section for the user to read; for a target whose language has no helper that runs a model from its tests, that building it is part of the spec. The user can say whether the spec is a target until the design is approved, which happens when `/kiro:spec-tasks` starts.

Next step: `/kiro:spec-tasks {feature}`. `/kiro:validate-design {feature}` is an optional review before that.
