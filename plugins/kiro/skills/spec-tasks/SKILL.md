---
name: spec-tasks
description: Generate implementation tasks from requirements and design. Use when creating actionable task lists.
allowed-tools: Read, Write, Edit, Glob, Grep, Agent
argument-hint: <feature-name> [-y] [--sequential]
metadata:
  shared-rules: "tasks-generation.md, tasks-parallel-analysis.md"
---

# kiro:spec-tasks Skill

Write `.kiro/specs/{feature}/tasks.md`: the approved requirements and design as an ordered list of tasks that can each be implemented, verified, and reviewed on their own.

## Rules that always hold

- **A `small` spec gets no tasks.** When `change_size` in `spec.json` is `small` (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`), stop with `tasks.md` and `spec.json` left as they are. Tell the user that a `small` spec gets no design or tasks, that its implementation runs with `/kiro:impl {feature}`, and that naming `standard` or `large` and running `/kiro:spec-design {feature}` gives it a design and tasks (for a `small` spec whose implementation is complete, say instead that its size can no longer change and that further change goes into a new spec).
- **Requirements are approved first; the design and the tasks are not waited on.** If `requirements.md` or `design.md` is missing, stop and name the phase to run first. Without `-y`, if `spec.json` does not have `approvals.requirements.approved: true`, stop and say so; `/kiro:spec-tasks {feature} -y` approves the requirements and continues. `-y` means only that; in a spec with `"behavior_check": true`, commit it at once with the requirements, as "Commit the approval" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` says. When the requirements are approved, record the design as approved right away (`approvals.design.approved: true`, `updated_at` in `spec.json`): starting this skill is the design's approval, and the user does not approve it separately.
- **Two checks stand between the draft and `tasks.md`, and `-y` skips neither**: the Task Plan Review Gate (step 3) and the task-graph sanity review by an independent reviewer (step 4). `-y` approves the requirements only.
- **A judgment question goes into the spec's QA record** `.kiro/specs/{feature}/qa/`, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md` (read it before writing the first question): an intentional coverage gap to confirm, a gap in requirements or design that blocks the task plan, a choice about task order or split only the user can make. Then tell the user and stop. The record is what the QA screen shows and what later phases read, so a question asked only in the chat or on a question card never reaches either.
- **While a question of this phase is unsettled, do not write `tasks.md` or update `spec.json`**, with or without `-y`.
- A real gap or contradiction in requirements or design is fixed there. Filler tasks that hide it send the problem to implementation, where it costs more.
- **The tasks do not wait for the user's approval.** Once `tasks.md` is written, record the tasks as approved (step 5), report, and give the next command.
- **No task removes existing behavior that the approved requirements do not remove.** A task may delete or replace only what `## Behavior Removals` in `requirements.md` lists; a removal that stands in the design alone is a gap, and it goes back to the design or becomes a question (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`).
- `_Requirements:` lines list the numeric IDs of `requirements.md` only. If `requirements.md` has requirements without numeric IDs, stop and ask for that to be fixed first.
- Write `tasks.md` in the language set in `spec.json`.

## Steps

### 1. Gather context

Reuse what the conversation already holds and load only what is missing:
- `.kiro/specs/{feature}/spec.json`, `requirements.md`, `design.md`, and an existing `tasks.md` (then merge the new plan with it)
- For a spec whose `lean_target` in `spec.json` is true: `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md` ("Tasks"), the design's `## Lean Model` section, and the model folder it names (`lean_models`), including `unproved.txt` when it exists
- For a switched spec, one that has `implementation.md` and a `change_size` of `standard` or `large` (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`): `implementation.md` and this feature's commits that carry `Task: small`. The plan starts from what those commits already changed.
- Steering: `product.md`, `tech.md`, `structure.md`; other steering files only when they bear on requirements coverage, design boundaries, runtime prerequisites, or team conventions that affect whether a task can be executed
- Skills the user asked for, and local skills or playbooks relevant to the feature's domain (design, accessibility, UX); read only the guidance you need
- `rules/tasks-generation.md` from this skill's directory (principles, format, and the review gate), `rules/tasks-parallel-analysis.md` (when a task may carry `(P)`), and `${CLAUDE_PLUGIN_ROOT}/templates/specs/tasks.md` (format)

With `--sequential`, the plan carries no `(P)` markers.

### 2. Draft the task plan

Keep the draft in the conversation; `tasks.md` is written in step 5. Write it by the principles and format of `rules/tasks-generation.md`, and mark `(P)` by `rules/tasks-parallel-analysis.md`.

The implementer of a task sees only that task and the spec. So the two things a draft most often gets wrong are a prerequisite left implicit (a runtime, SDK, config file, or scaffolding that no earlier task creates) and a task that quietly crosses a responsibility boundary; look for both while drafting.

### 3. Task Plan Review Gate

Run the `Task Plan Review Gate` in `rules/tasks-generation.md` on the draft and repair what it finds, as many passes as it takes (the gate says when to move on). If it exposes a real gap in requirements or design, stop and point back to it (as a judgment question when closing it needs the user's decision).

### 4. Task-graph sanity review

Have a fresh subagent review the draft, one per round. You wrote the plan from your own reading of the spec, so your review repeats your blind spots; a reviewer that reads the documents itself does not share them.

- Give it file paths only (`requirements.md`, `design.md`, the two rule files), the draft task plan, and the existing `tasks.md` when one is being updated. Do not give it your coverage summary or your conversation; it reads the documents itself.
- Ask it to check only: hidden prerequisites or missing setup tasks; dependency or ordering mistakes; boundary overlap or ambiguous ownership between tasks; tasks that are too large, too vague, cross boundaries without being the skeleton task or an explicit integration task, or lack a verifiable deliverable; contradictions between requirements, design, and the task graph.
- Ask it to mark each finding `blocking` or `non-blocking`, and give it this definition: a finding is `blocking` when, left as it is, the implementer of a task would build the wrong thing, could not finish the task without a decision the plan does not give, or a requirement would be left out; every other finding (a clearer detail, a better split that changes no outcome) is `non-blocking`. Only `blocking` findings hold the draft back. A finding about the Japanese wording (an unnatural or ambiguous phrase) is never left as it is, whatever its mark: repair it in the draft.
- Ask for one verdict, with the findings: `PASS` (no `blocking` finding), `NEEDS_FIXES` (`blocking` findings that can be repaired in the draft), or `RETURN_TO_DESIGN` (a finding that cannot be closed without changing requirements or design).
- **From the second round on**, also give it the numbered list of the previous round's `blocking` findings (the findings only, not the reviewer's reasoning or your replies). Ask it to mark each one `resolved` or `still open`, to read the whole draft again, and to raise new findings only when they are `blocking`. The round's count of `blocking` findings is those `still open` plus the new ones.
- `PASS`: go on to step 5. Repair every finding about the Japanese wording, and the other `non-blocking` findings you agree with, in the draft first, without another round.
- `NEEDS_FIXES`: repair the draft and run the next round, however many rounds it has been. Stop only when the reviewer stops converging: a round from the second on has not converged when its count of `blocking` findings is not lower than the fewest of all earlier rounds (not just the previous one, since counts go up and down). After two such rounds in a row, stop without writing `tasks.md` and ask the user, as a judgment question with the remaining `blocking` findings, whether to keep reviewing.
- When the user answers to keep reviewing, run the next round on the latest draft with the remaining findings as the previous round's list (redraft from the documents first if the draft is no longer in the conversation), and count convergence afresh from that round.
- `RETURN_TO_DESIGN`, in any round: stop without writing `tasks.md` and point to the exact gap in requirements or design (as a judgment question when closing it needs the user's decision).
- Record the review mode as `independent`. Only if the host cannot launch subagents, do the same review yourself, by the same rules, and record it as `inline`.

### 5. Write and record

Only with the review gate finished (step 3) and a latest sanity verdict of `PASS`: write `.kiro/specs/{feature}/tasks.md`. Then have it reviewed for natural Japanese and fix what the review finds, as `${CLAUDE_PLUGIN_ROOT}/rules/wording-review.md` says. Only after `kiro-wording status {feature}` exits 0, update `spec.json`:
- `phase: "tasks-generated"`
- `approvals.tasks.generated: true`, `approvals.tasks.approved: true`
- `approvals.requirements.approved: true`, `approvals.design.approved: true`
- `updated_at`: the current timestamp

The user does not approve the tasks; if the user later asks for changes, revise `tasks.md` and keep the record as it is.

## Output

In the language of `spec.json`, under 200 words: that `tasks.md` was written; the number of major tasks and sub-tasks and the `(P)` markers; that all requirements are covered; that the review gate passed and the sanity review returned `PASS`, with its actual mode (`independent` or `inline`) and the number of rounds; who did the wording review (another AI, or you: 「点検は本人」); and that the design and tasks were recorded as approved.

Next step: `/kiro:impl {feature}`, or `/kiro:impl {feature} 1.1,1.2` for specific tasks.
