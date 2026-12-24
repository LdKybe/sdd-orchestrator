---
name: spec-batch
description: Create complete specs (requirements, design, tasks) for all features in roadmap.md using parallel subagent dispatch by dependency wave.
allowed-tools: Read, Write, Edit, Glob, Grep, Agent
---

# kiro:spec-batch Skill

Create the complete spec (`spec.json`, `requirements.md`, `design.md`, `tasks.md`; `spec.json` and `requirements.md` for a `small` spec, see `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`) of every pending feature in `roadmap.md`: features are grouped into waves by dependency, each wave runs as parallel subagents, and one reviewer then checks the specs against each other.

Use this skill only when the conversation's instructions name it. By default, specs split by `/kiro:discovery` are written one per conversation, each starting with `/kiro:spec-init <feature>`, so that each spec's design is written in its own main conversation; this skill hands the design to subagents instead.

## Rules that always hold

- **Judgment questions go into a QA record**, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md`: a feature's question into `.kiro/specs/<feature>/qa/`, a cross-spec question into the roadmap's interview record (the `## QA` line of `roadmap.md`). The record is what the QA screen shows and what later phases read, so a question asked only in the chat or on a question card never reaches either.
- **You write the questions; the spec subagents do not.** They neither write questions nor ask the user: they report `NEEDS_USER_DECISION`, and you, the agent talking with the user, write each point as a question (see "Who writes the questions" in `qa-record.md`).
- **The user approves each feature's requirements.** Without `-y`, a feature stops after its requirements, and you ask the user in the chat to approve them before its design starts (Step 3). `/kiro:spec-batch -y` is the user's approval of every feature's requirements in advance: design then gets `-y`. Design and tasks never wait for the user. A `small` feature is the exception either way: its pipeline ends with its requirements, and the user approves them afterwards (Step 5 and the final summary).
- **`-y` skips approval prompts only.** A feature with an unsettled question stays where it stopped, and neither it nor any feature that depends on it is dispatched in a later wave until the questions are settled.
- **Existing behavior stays unless the user asked to remove it** (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`). `-y` does not approve a removal without a ground. The spec subagents cannot launch the second AI that reads the requirements for it, so you launch it for each feature after its requirements are written, and the design of a feature whose `spec.json` has `"behavior_check": true` does not start before that reading has left nothing open (Step 3).
- **A wave starts only when every feature of the earlier waves is complete**; a downstream spec is written against its upstream specs.
- **Within a wave, dispatch all features in parallel** in one message. They are independent by construction, so running them one after another only costs time. If one fails, the others in the wave still finish before you report. The exception is every feature that is not recorded as a non-target (`lean_target: false` in its `spec.json`; without that key, `- **Target**: no` under its brief's `## Lean`; `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`), since its design may write a model: models are built in the one shared `lean/` folder, so dispatch these one at a time, each after the previous one returns and with a line in its prompt saying that it runs alone, alongside the parallel dispatch of the rest.
- **Stay light yourself**: read `roadmap.md` and check that briefs exist. Spec generation happens in the subagents, which keeps a whole project's specs out of your context.
- **`## Specs (dependency order)` is the work list.** Other roadmap sections are context, not wave inputs. Features marked `[x]` there, or that already have `tasks.md`, are skipped, and so is a `small` feature whose requirements are already written (`approvals.requirements.generated: true` in its `spec.json`; initialization alone writes a `requirements.md` that holds only the project description).

## Steps

### Step 1: Read the roadmap and validate

1. Read `.kiro/steering/roadmap.md`. If it does not exist, stop and point to `/kiro:discovery`.
2. From `## Specs (dependency order)` take, per feature: name, one-line description, dependencies, and completion (`[x]` done, `[ ]` pending).
3. If present, read `## Direct Implementation Candidates` for context. It is not part of the waves; it informs sequencing and the consistency review. A change to an existing feature is a new spec in `## Specs` (there is no path that extends an existing spec).
4. For each pending feature, check that `.kiro/specs/<feature>/brief.md` exists. If any is missing, stop and report: "Missing brief.md for: [list]. Run `/kiro:discovery` to generate briefs first."

### Step 2: Build dependency waves

- **Wave 1**: features with no dependencies, or whose dependencies are all completed (`[x]`)
- **Wave N**: features whose dependencies are all in earlier waves or completed

If the dependency graph has a cycle, report the cycle and stop; the ordering in `roadmap.md` has to be fixed first.

Show the plan, for example:
```
Spec Batch Plan:
  Wave 1 (parallel): app-foundation
  Wave 2 (parallel): block-editor, page-management
  Total: 3 specs across 2 waves
```
Mention `## Direct Implementation Candidates` separately as non-batch items, so the user sees the whole decomposition.

### Step 3: Execute the waves

For each wave, dispatch one subagent per feature via the Agent tool, all in parallel except the features the rule above runs one at a time, each with this prompt:

```
Create a complete specification for feature "{feature-name}".
Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints; `${CLAUDE_PLUGIN_ROOT}` in the files you read there stands for the same folder.
Bind the feature argument in each phase to "{feature-name}" (including `$1` or `{feature}` references). {approval-line} Design and tasks do not wait for the user's approval; the tasks skill records both. Required phase review gates still apply.

1. Read the brief at .kiro/specs/{feature-name}/brief.md for feature context
2. Read the roadmap at .kiro/steering/roadmap.md for project context
3. Execute the full spec pipeline. For each phase, read the corresponding skill's SKILL.md for complete instructions (templates, rules, review gates):
   a. Initialize: If spec.json already exists, reuse that spec without reinitializing or renaming it. Otherwise read the plugin's `skills/spec-init/SKILL.md`; use the brief as the project description and initialize spec.json and requirements.md in the existing brief directory. Later phases may update their own artifacts.
   b. Generate requirements: If spec.json already has approvals.requirements.approved true, skip this step. Otherwise read the plugin's `skills/spec-requirements/SKILL.md` and execute for feature "{feature-name}". If change_size in spec.json is "small", the pipeline ends here: a small spec has requirements only and goes to implementation once the user approves them (the plugin's `rules/change-size.md`). Leave its requirements approval as it is. If spec.json has "behavior_check": true: of the skill's item "Existing behavior", write behavior.md and run `kiro-behavior requirements {feature-name}` until it exits 0; the reading by a second AI is not yours: report that it is still to be done, do not update spec.json (the skill's last step records what is finished, and this is not), and stop here for every size (the conversation that dispatched you has it done and dispatches the feature again from step c)
   c. Generate design: Read the plugin's `skills/spec-design/SKILL.md` and execute with arguments "{design-args}", including required design review. If the spec becomes a Lean target during design, write lean_target true and its reason to spec.json, stop before writing anything under lean/, and report that, so that it can be dispatched again on its own (unless this prompt says you run alone)
   d. Generate tasks: Read the plugin's `skills/spec-tasks/SKILL.md` and execute with arguments "{feature-name}", including required task review
4. Let each successful phase record its approvals through its documented fast-track flow. If a phase review fails or needs human input, stop this feature and report the blocker; do not force its approvals to true. Do not write questions into the QA record and do not ask the user yourself: for each point that needs the user's decision, report it under "NEEDS_USER_DECISION" with the facts, the options, and your recommendation
5. Report completion with file list and task count, and whether spec.json has lean_target true. For a target, also report the number of conditions, how many could not be proved, and the lean/check result
6. The wording review of the plugin's `rules/wording-review.md` is not yours: you cannot launch its reviewer, so the conversation that dispatched you runs it after you return. Fix the listed words the wording-check hook reports. When the hook says that a document is not reviewed yet, or reports a write to spec.json for that reason, go on (the write is kept), and list those files in your report
```

Fill in the two placeholders:
- `/kiro:spec-batch -y` (the user approved the requirements in advance): `{approval-line}` = "The user approved the requirements in advance. In step c, supply `-y` to design, which records the requirements approval." and `{design-args}` = `{feature-name} -y`.
- Otherwise: `{approval-line}` = "The user approves the requirements: after step b, unless change_size is `small`, if spec.json does not have approvals.requirements.approved true, stop and report that the requirements wait for the user's approval." and `{design-args}` = `{feature-name}`. A feature dispatched again after the approval starts from step c.

A dispatch without `-y` of a feature whose requirements are not yet approved stops before design and writes nothing under `lean/`, so it needs no one-at-a-time dispatch. A feature whose `spec.json` already has `approvals.requirements.approved: true` goes on to design, so the rule on Lean targets applies to it, as to a dispatch again from step c.

After all subagents of the wave return, first write the wave's `NEEDS_USER_DECISION` points as questions (step 4 below), then have the existing behavior read, then run the wording review, then handle the requirements approval.

**Existing behavior** (only for a feature whose `spec.json` has `"behavior_check": true`; for any other the subagent has already recorded the requirements and gone on, so skip this paragraph): for each such feature of the wave whose requirements were written in this wave, run `kiro-behavior requirements <feature>` (it exits 0), then launch the second AI as "The second AI" → "While the requirements are written" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` says: one fresh subagent per feature, given only what is listed there. For every `INFERRED`, `WEAKER`, and `UNLISTED` it returns, edit the requirements so that the behavior stays, or write the point as a question; have the corrected items read again by a fresh subagent. A feature with something left is held, with its dependents. Once nothing is left and the wording review below has passed, you write what the subagent left out of `spec.json`: `phase: "requirements-generated"`, `approvals.requirements.generated: true`, and `updated_at` (the hook runs the check once more). With `/kiro:spec-batch -y`, for a feature that is not `small`, then record the approval too, commit it as "Commit the approval" in that rule says, dispatch the feature again from step c without asking the user, and apply steps 1–4 to its result; a `small` one is finished here, and its requirements approval is left as it is, because the user approves it afterwards. A feature that is not recorded as a non-target is dispatched one at a time then, as the rule above says.

**Wording review**: the spec subagents cannot launch a reviewer, so you run the review of `${CLAUDE_PLUGIN_ROOT}/rules/wording-review.md` for each feature of the wave: launch the reviewer with that feature's documents written in this wave, fix what it finds with Edit yourself (the rule's rounds and `settle` apply to you as the writer), and add the words it returns to the list. Before asking the user to approve a feature's requirements, and before the final summary, `kiro-wording status <feature>` exits 0 for it. If features stopped with their requirements waiting for approval, stop and ask the user in the chat to approve them (leaving out features held by a question): per feature, its requirement areas in a few bullets, what the user will no longer be able to do (every item of `## Behavior Removals`, in full, or that nothing is removed), and the path of its `requirements.md`. For each feature the user approves, record `approvals.requirements.approved: true` and `updated_at` in its `spec.json`, commit it when the spec has `"behavior_check": true` ("Commit the approval" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`), and dispatch it again from step c (a feature that is not recorded as a non-target one at a time, with the line that it runs alone); then apply steps 1–4 to its result. A feature the user wants changed stays where it is: the user revises it with `/kiro:spec-requirements <feature>`, and it and its dependents are held; once its requirements are approved, running `/kiro:spec-batch` again continues it from design.

Then:
1. Leave out, in steps 1 and 2, a feature whose subagent stopped because its spec became a Lean target (step 3 handles it), and a feature held for its requirements (waiting for approval, asked to change, or held by a question): it is not a failure, and `--auto` would approve requirements the user has not. Verify each other feature has `spec.json`, `requirements.md`, `design.md`, and `tasks.md`; for a `small` feature (`change_size` in its `spec.json`), instead of `design.md` and `tasks.md`, that its `spec.json` has `approvals.requirements.generated: true`.
2. If a feature failed, report the error and continue with the features that succeeded; name the failed ones in the final summary and suggest `/kiro:spec-quick <feature> --auto` for them.
3. If a subagent stopped because its spec became a Lean target during design, dispatch it again, alone, once the rest of the wave has returned, adding to its prompt that it runs alone and may write its model, and that it starts from step c since its requirements are already generated; then apply steps 1, 2, and 4 to its result.
4. If a subagent reported `NEEDS_USER_DECISION`, write each point as a judgment question into that feature's QA record, and hold that feature and its dependents (the rule on `-y` above).
5. Say "Wave N complete: [features]. Files verified." and go on to the next wave.

### Step 4: Cross-spec review

After all waves, dispatch a single subagent to review consistency across the specs. Each spec's own review gates see one spec; mismatches between specs are visible only to a reader of all of them, and that reader should not be you, who planned the waves and would carry a whole project's specs in context. Prompt:

```
You are a cross-spec reviewer. Read ALL generated specs and check for consistency across the entire project.

Read these files for every feature in the roadmap:
- .kiro/specs/*/design.md (primary: contains interfaces, data models, architecture)
- .kiro/specs/*/requirements.md (for scope and acceptance criteria)
- .kiro/specs/*/tasks.md (for boundary annotations only -- read _Boundary:_ lines, skip task descriptions)
- .kiro/steering/roadmap.md

A spec whose spec.json has change_size "small" has requirements.md only (no design.md or tasks.md); read its requirements for its scope and interfaces.

Reading priority: Focus on design.md files (they contain interfaces, data models, architecture). For requirements.md, focus on section headings and acceptance criteria. For tasks.md, focus on _Boundary:_ annotations.

Check the following:

1. **Data model consistency**: Do all specs that reference the same entities (tables, types, interfaces) define them consistently? Are field names, types, and relationships aligned?

2. **Interface alignment**: Where spec A produces output that spec B consumes (APIs, events, shared state), do the contracts match exactly? Are request/response shapes, event payloads, and error codes consistent?

3. **No duplicate functionality**: Is any capability specified in more than one spec? Flag overlaps.

4. **Dependency completeness**: Does every spec's design.md reference the correct upstream specs? Are there implicit dependencies not declared in roadmap.md?

5. **Naming conventions**: Are component names, file paths, API routes, and database table names consistent across all specs?

6. **Shared infrastructure**: Are shared concerns (authentication, error handling, logging, configuration) handled in one spec and correctly referenced by others?

7. **Task boundary alignment**: Do task _Boundary:_ annotations across specs partition the codebase cleanly? Are there files claimed by multiple specs?
8. **Roadmap boundary continuity**: If roadmap includes `Direct Implementation Candidates`, do the generated new specs avoid absorbing that work by accident?
9. **Architecture boundary integrity**: Do the specs preserve clean responsibility seams, avoid shared ownership, keep dependency direction coherent, and include enough revalidation triggers to catch downstream impact?
10. **Change-friendly decomposition**: Has any spec absorbed multiple independent seams that should probably be split instead of kept together?

Output format:
- CONSISTENT: [list areas that are well-aligned]
- ISSUES: [list each issue with: which specs, what's inconsistent, suggested fix]
- If no issues found: "All specs are consistent. Ready for implementation."
```

After the reviewer returns:
- **Critical or important issues**: dispatch a fix subagent per affected spec to apply the suggested fixes, then run the cross-spec review again (at most 3 remediation rounds). If the issue is really a decomposition problem (boundary overlap, one spec carrying several independent seams), stop and return to the roadmap and `/kiro:discovery`; a local patch would hide it.
- **A cross-spec issue that needs the user's decision** (for example a decomposition choice): write it as a judgment question into the roadmap's interview record and stop there.
- **Minor issues only**: report them and go on to Step 5.
- **No issues**: go on to Step 5.

### Step 5: Finalize

1. Run `kiro-wording status <feature>` for each completed spec; when it does not exit 0, run the wording review (Step 3) for the files it lists first. Glob `.kiro/specs/*/tasks.md` to verify all specs exist; for a `small` spec, which has no `tasks.md`, check `approvals.requirements.generated: true` in its `spec.json` instead.
2. For each completed spec, read `spec.json` to confirm phase and approvals (a `small` spec: `requirements-generated`, with its requirements waiting for the user's approval).
3. Mark the completed specs `[x]` in `roadmap.md`.
4. Leave `## Direct Implementation Candidates` untouched and mention them as remaining follow-up items, unless they were explicitly completed elsewhere.

Final summary: per spec, what the user will no longer be able to do (the items of `## Behavior Removals`; with `-y` the user has not seen them before), its change size and the number of requirements, design components, and tasks; whether it is a Lean target and, for a target, the number of conditions, how many could not be proved, and the `lean/check` result, as its subagent reported them; totals; the cross-spec review result (passed, or issues found and fixed); failed or held features with the reason (including requirements the user asked to change); pending direct-implementation candidates; and the next step: review the generated specs, then `/kiro:impl <feature>`. For a `small` spec, the user approves its requirements first; `/kiro:impl <feature> -y` approves them and implements in one go.
