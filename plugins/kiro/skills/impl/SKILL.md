---
name: impl
description: Implement approved tasks test-first in one flow. By default the agent that runs it implements each sub-task itself, and a reviewer subagent checks each finished major task; who implements and when to review are set in .kiro/settings/impl-flow.yaml or per run.
allowed-tools: Read, Write, Edit, MultiEdit, Bash, Glob, Grep, Agent, WebSearch, WebFetch
argument-hint: <feature> [task-numbers] [--implementer main|subagent] [--review task|major|none]
---

# kiro:impl Skill

## Role
You implement the sub-tasks of an approved spec one at a time, test-first, and commit each one. Two flow settings decide who writes the code (you, by default, or an implementer subagent per sub-task) and when an independent reviewer looks at it. Task numbers only choose which tasks to work on; the procedure is the same with or without them.

## Core Mission
- **Success Criteria**:
  - The tests of a behavior are written, and seen to fail, before the code that implements it (a skeleton task writes no tests; a tests-only task tests behavior that already exists)
  - Code passes all tests with no regressions
  - Each finished sub-task is committed on its own and marked `[x]` in tasks.md
  - Implementation aligns with design and requirements
  - Reviews happen at the configured `review` boundary

## Flow

Two keys decide how a run proceeds. The spelling of keys and values is shared with the settings file and the Web chat settings screen.

| Key | Values | Default | Meaning |
|-----|--------|---------|---------|
| `implementer` | `main` / `subagent` | `main` | Who implements each sub-task: you, or a fresh implementer subagent per sub-task |
| `review` | `task` / `major` / `none` | `major` | When a reviewer subagent is launched: after each sub-task, after each major task, or not during the run |

Any combination of the two values is valid.

**Resolve each key in this order; a later source replaces an earlier one:**
1. **Default** from the table.
2. **Settings file** `.kiro/settings/impl-flow.yaml`, read from the project folder, not from the worktree you work in, as `${CLAUDE_PLUGIN_ROOT}/rules/project-settings.md` says, so the value saved on the settings screen applies at once and the same file applies whether you run from the Web chat or from Claude Code over SSH. Use each key it sets to a valid value.
   - File missing: use the defaults. This is the normal state; for the settings file, the message before starting says only that the project folder has none.
   - A key missing: that key keeps its default.
   - File unreadable or not valid YAML, or a key with a value outside the table: that key (every key, if the file cannot be read) keeps its default. Remember which key fell back and why, to show it before starting.
   - Unknown keys: skip them.
3. **Invocation**: `--implementer <value>` and `--review <value>`, or a phrase that clearly means one value (for example "let a subagent implement" → `implementer = subagent`; "skip review" or "without review" → `review = none`; "review every task" → `review = task`). A key given only one way keeps the value from step 1–2.
   - If an invocation value is not in the table (this includes the retired `required`, `inline`, and `off`), or a phrase cannot be mapped to exactly one value, do not start. Show that key's valid values with their meaning and stop. A guess could run a flow with less review or more cost than the user meant, and the user can simply re-invoke.

**Before starting**, send the resolved flow to the user as a short chat message as soon as it is resolved, before Preflight and before reading the spec or any code. This holds for every run, with or without task numbers. Stating it only in the final report is too late: the user may want to stop a run with a flow they did not intend. Write it once, in the user's language: both values, where each came from (invocation / settings file / default), where you read the settings file (or that the project folder has none), and the reason for any fallback from step 2. For a Japanese-speaking user:

```
進め方: 実装 = 本体(既定) / 点検 = 大きなタスクごと(設定のファイル /workspace/<project>/.kiro/settings/impl-flow.yaml)
```

The settings file is read-only for this skill. An invocation value applies to this run only and leaves the file as it is; the user changes the file directly or from the Web chat settings screen.

## Preflight

**Parse arguments**: feature name first; optional task numbers (`1.1`, `1.1,1.2`, or a major number such as `2`, meaning every sub-task under it); optional `-y`, which approves the requirements of a `small` spec (see **Validate approvals**); flow values from flags or phrases, resolved and shown as in **Flow**.

**Gather context**: reuse steering/spec context already in the conversation and load what is missing:
- `.kiro/specs/{feature}/spec.json` and `tasks.md` for approvals, task selection, and dependencies. A spec whose `change_size` is `small` (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`) has no `tasks.md`: read its implementation record `implementation.md` instead. Wherever this skill reads or writes `tasks.md`, a `small` spec uses that record, whose item `small` is the spec's one sub-task and takes the same annotations and `## Implementation Notes`. If task numbers were given for a `small` spec, the run covers the whole change: say so in a short message of its own as soon as you have read the size. A switched spec (it has `implementation.md` and a `change_size` of `standard` or `large`) runs from its `tasks.md`; read its `implementation.md` too, for the earlier change and its notes.
- Referenced sections of `requirements.md` and `design.md`, expanding to related contracts as needed for the selected task. A `small` spec has no `design.md`: read all of `requirements.md`, and the `Scope` and `Out of Boundary` of `brief.md` (the requirements' `Boundary Context` when there is no brief)
- For a spec whose `lean_target` in `spec.json` is true: `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md` ("Implementation", "Reading `lean/check`", "Changing conditions"), the design's `## Lean Model` section when there is a `design.md`, and the model folders named in `lean_models`. Follow **A Lean target** below
- Core steering context: `product.md`, `tech.md`, `structure.md`; other steering only when it bears on the task's boundary, runtime prerequisites, integrations, domain rules, security/performance constraints, or team conventions
- Explicitly requested skills and task-relevant local skills/playbooks, including design, accessibility, and UX. Select by description and read only needed guidance, even for small tasks; preserve required checks and host/project rules.

**Validate approvals**: if a spec file is missing or tasks are not approved in spec.json, stop and suggest completing the earlier phases (`/kiro:spec-requirements`, `/kiro:spec-design`, `/kiro:spec-tasks`). A `small` spec has no tasks to approve and is checked this way instead: it needs `spec.json` and generated requirements (`requirements.md`, `approvals.requirements.generated: true`); without them, stop and suggest `/kiro:spec-requirements {feature}`. Its requirements must also be approved. With `-y`, record the approval first: `approvals.requirements.approved: true`, `ready_for_implementation: true`, and `updated_at`. Without `-y`, if `approvals.requirements.approved` is not `true`, do not start: say that the requirements are not approved yet and how to approve them (an approval reply to `/kiro:spec-requirements {feature}`, or `/kiro:impl {feature} -y`).

**The approval is committed**: when `spec.json` has `"behavior_check": true` and the approval of the requirements is not in a commit yet (you just recorded it with `-y`, or `spec.json` shows it as an uncommitted change), commit it at once with the requirements, as "Commit the approval" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` says, before the first change. It is a commit of its own, not part of a task's.

**Existing behavior of a `small` spec**: when `spec.json` has `"behavior_check": true`, run `kiro-behavior requirements {feature}` before the first change. Unless it exits 0, do not start: say what it printed, and point to `/kiro:spec-requirements {feature}` (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`). A `standard` or `large` spec was checked before its design.

**Discover validation commands**:
- Read `.kiro/settings/checks.yaml` first when the project has one: its checks are the project's validation commands, and `kiro-check` runs them by name (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`)
- For what it does not name, inspect repository-local sources of truth in this order: project scripts/manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, app manifests), task runners (`Makefile`, `justfile`), CI/workflow files, existing e2e/integration configs, then `README*`
- Derive `TEST_COMMANDS`, `BUILD_COMMANDS`, and `SMOKE_COMMANDS`, preferring commands repo automation already uses. For smoke, choose the lightest trustworthy liveness check for the app shape (root URL load, Electron launch, CLI `--help`, health endpoint, existing simulator/e2e harness).
- Keep the full set yourself and pass subagents only the task-relevant subset.

**Repo baseline**: run `git status --porcelain` and note pre-existing uncommitted changes, so they stay out of task commits.

## Resume Scan

On every invocation, and again before each sub-task, read the state from `tasks.md` and `git log` rather than from conversation memory, which may be summarized during a long run:
- **Done**: sub-tasks marked `[x]`. **Blocked**: `[ ]` sub-tasks with `_Blocked:_`; see **Blocked sub-tasks** below for which of them go back into the queue.
- **Awaiting conditions**: `[ ]` sub-tasks with `_Conditions pending:_` (a Lean target; see **A Lean target**). Their work is already committed: do not implement them again. On a new invocation, look for the designer's answer in what the caller gave you (the names and the commit, or that the approved form is kept), and return the request again if there is none. On an answer, take step 4 or 5 of its condition changes.
- **Pending review**: `[x]` sub-tasks without a `_Reviewed:_` line, counted by the current `review` value:
  - `task`: every such sub-task.
  - `major`: such sub-tasks only under a major task whose sub-tasks are all `[x]` or `_Blocked:_`. A major task still in progress keeps its sub-tasks waiting.
  - `none`: nothing is pending.
  - A sub-task with `_Behavior check:_` is pending as soon as it is `[x]`, with every value of `review`, `none` included (see **Existing behavior**).
  - The item of a `small` spec is a sub-task that is its own major task, so with `task` or `major` it is pending once it is `[x]`.
  - Exception: a range with a sub-task blocked by its review (`_Blocked: review <major or task-id>: ..._`, see **Blocked range**) is not pending until that block is cleared.
- If a review is pending, run **Review** for it before starting the next sub-task.
- **A `small` spec**: its commits are this feature's commits that carry `Task: small`, found as in **Find the range** with `<id>` = `small` (every `small` spec uses the same `Task: small`). If `implementation.md` does not exist, create it from `${CLAUDE_PLUGIN_ROOT}/templates/specs/implementation.md`: the title, the unchecked item with a one-line summary of the change, the headings `## Test Interfaces` and `## Test Boundaries` with nothing under them yet (step 1 of the loop fills them), and an empty `## Implementation Notes`. If such commits already exist then, write back what history shows: a note in `## Implementation Notes` listing those commits (short SHA and subject). The item stays `[ ]` until the change is verified as in step 3, and the run continues from the code those commits left.

**Blocked sub-tasks**: at the start of every invocation, check for each `_Blocked:_` whether its reason still holds. The run that wrote it has ended, so the answer is in the documents or in what the caller gave you, not in your memory.
- **Released**: the question about that reason is `確定` in the QA record, the caller gave you the answer, or the documents now settle it (a revised requirement, design, or task). Remove the annotation, add the reason and the answer to `## Implementation Notes` as one line, commit `tasks.md` alone as `docs(<feature>): <task-id> unblocked`, and put the sub-task back into the queue; it is implemented with the answer as part of its brief. A sub-task blocked by its review (`_Blocked: review …:_`) goes back the same way: repair what the block named, commit it as a `fix(...)`, mark it `[x]`, and its range is pending review again. `_Blocked: lean/check exit 2: …_` is released when `lean/check` runs and exits 0 or 1.
- **Still blocked**: there is no answer yet. Skip the sub-task, go on with the others, and report it with its reason (a question that is not in the QA record yet is returned again as a 【質問】).
- The item of a `small` spec held with `_Blocked: size:_` is resumed as **Leaving `small`** says.

**Build the queue**: the selected sub-tasks (X.Y numbering) that are not done, blocked, or awaiting conditions, in tasks.md order; without task numbers, every such sub-task. Major tasks (1., 2.) are grouping headers, not execution units. For each, check `_Depends:_` (referenced tasks must be `[x]`; run missing prerequisites first or warn the user; a task that depends on one awaiting conditions waits and leaves the queue) and read `_Boundary:_` for the component scope. `(P)` marks a task with no inter-dependencies; tasks still run one at a time, which avoids git conflicts and keeps each commit and review range clean. For a `small` spec the queue is its item, unless it is done, blocked, or awaiting conditions, with or without task numbers.

When a numbered run ends before its major task is finished, that major task's review carries over: the next run picks it up here once the major task is complete.

## Per-Task Loop

Work on one sub-task at a time, in queue order. Carry forward only what the next sub-task needs (commit references, open constraints, relevant `## Implementation Notes`).

**1. Build Task Brief**: read the requirement and design sections referenced by the task and settle:
- What observable behaviors must be true when done (acceptance criteria). For a skeleton task this is its completion condition, the fixed value visible from the outermost interface, not the behavior of the requirements it lists
- What files/functions/tests must exist (completion definition)
- What technical decisions to follow from design.md (design constraints)
- How to confirm the task works (verification method)
- Which kind of task it is: skeleton, behavioral, tests only, or non-behavioral (see **Skeleton and RED**)
- Which interfaces its tests go through: the task's `_Interfaces:_`, with their rows in the design's `### Test Interfaces` table (contract, fixed value, what they call)
- Which boundaries its tests may replace, and which of its tests are real checks: the rows of the design's `### Test Boundaries` its code crosses (`${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`)

For a `small` spec, the task is the whole change: build the brief from every acceptance criterion of `requirements.md`, the brief's `Scope` and `Out of Boundary` (or the requirements' `Boundary Context`), and the existing code; the design constraints are the patterns of the code it changes. A `small` spec has no design, so settle the list of test interfaces here, before any test or code is written, and write it to `## Test Interfaces` of `implementation.md`, as a table with the columns of the design's `### Test Interfaces` (or the one line `No test interface: <reason>` when the change adds or changes no code interface):
- List, for each behavior, the outermost function of the feature: the function an HTTP route, a command launch, or a screen event hands the request to (for a feature whose behavior is the screen, the screen's component). Tests call it in their own process. No inner function is listed, for any reason; a module several features share may list its own outermost function, but not as a way into a feature that uses it. Helper functions stay off the list (`${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`, "Entry points").
- Give each a `Status`: `New`, `Extended` (an existing entry point that gets a new input, option, or path), or `Existing`. Give every `New` and `Extended` one a `Fixed value` of the right type that no test of this change will expect and that is not an empty value.
- Then write `## Test Boundaries` in the same way, as a table with the columns of the design's `### Test Boundaries`: every place where the change's code leaves its process (starting another process, writing a file, the network and HTTP ports, the clock), the few marked tests that cross it for real, and what the other tests put in its place; or the one line `No test boundary: <reason>` when it crosses none (`${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`, "Boundaries and fakes").
- You write these sections yourself, also with `implementer = subagent`: the implementer receives the lists and does not edit `implementation.md`.

If the spec does not settle one of these, treat it as a judgment question (see **Questions to the user**) rather than filling the gap with a guess. If a requirement or design conflicts with reality (an API that does not exist, a platform limitation), add `_Blocked: <reason>_` to the task instead of silently working around it.

**2. Implement by the task's kind**, as **Skeleton and RED** below describes:
- **Skeleton task**: build the listed interfaces so that they return their fixed values, wire them end to end, and run the outermost one to see the fixed value. No implementation behind them, and no tests.
- **Behavioral task**: RED → GREEN → REFACTOR, with tests that call the listed interfaces only.
  - **RED**: write the task's tests from the acceptance criteria, run them before changing product code, and keep the output of their assertions failing against what the interface returns before this task's behavior is implemented: the skeleton's fixed value, or the behavior that earlier tasks, or the code that existed before the spec, left behind it. It becomes the commit's `Red:` line.
  - **GREEN**: replace the fixed value, or extend the behavior already there, with the simplest code that passes, following the design constraints.
  - **REFACTOR**: improve structure; all tests still pass, unchanged.
- **Tests-only task**: write the tests through the listed interfaces; the behavior already exists, so they may pass at once.
- **Non-behavioral task** (refactoring, configuration, documentation): make the change; all tests still pass.
- **A `small` spec** goes through the same kinds in order, inside its one item: when its `## Test Interfaces` has a `New` or `Extended` interface, first build those to return their fixed values, wire them, and run the outermost one to see the fixed value, before any test is written. Then write the tests against the listed interfaces only, see them fail as **Skeleton and RED** says (RED), and implement. The skeleton may be a commit of its own (`Task: small`, `Red: n/a (skeleton)`) or part of the change's commit; either way the `Red:` output of the change shows the tests failing at their assertions before the behavior was implemented.

With `implementer = main`, you do this yourself.

With `implementer = subagent`, dispatch a fresh implementer for this sub-task via the Agent tool (a subagent, in every environment):
- Build the prompt from `templates/implementer-prompt.md` in this skill's directory plus:
  - Task text and `_Boundary:_` scope (for a `small` spec: the item's summary, the brief's scope as in step 1, and the `## Test Interfaces` and `## Test Boundaries` lists you wrote)
  - Paths to requirements.md, design.md, tasks.md, and the exact section numbers to satisfy (source numbering, no invented `REQ-*` aliases). For a `small` spec: that the spec is `small`, the paths of `requirements.md`, `brief.md`, and `implementation.md`, and the number of every acceptance criterion
  - Task-relevant steering and the task-relevant subset of the validation commands, in the form `kiro-check run --role 実装者 --spec <feature> …`
  - Selected skill/playbook paths and the task-relevant guidance, including required checks; inline it when the implementer cannot read those paths
  - The task's kind (skeleton, behavioral, tests only, or non-behavioral) and the interfaces its tests go through: the task's `_Interfaces:_` and their rows of the design's `### Test Interfaces` table (for a tests-only task without the annotation, the whole table)
  - The design's `### Test Boundaries` table (or the line that replaces it; for a design without the section, that the four kinds of boundary apply) and the path of `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`, which the tests follow
  - Relevant `## Implementation Notes` entries, so earlier mistakes are not repeated
  - What it may remove (see **Existing behavior**): the path of `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, the items of `## Behavior Removals`, and these instructions: remove no existing behavior and no test of it that the items do not cover; when the task cannot be done without it, return `BLOCKED` with what the user would no longer be able to do in `BLOCKER`; in `CONCERNS`, list each thing removed or moved, with where it went and why. The one who removes it knows why; you check the list against the diff and write the accounts in `behavior.md`
- The implementer builds its own Task Brief, implements, and returns a `## Status Report`. It leaves tasks.md and commits to you, because you decide completion after your own verification.
- Read the status only from the exact `- STATUS:` field. If the block is missing or the value is not one of the three, ask once more for the block alone (continue the same implementer if the host allows it, otherwise dispatch a fresh one with the same context); if it is still unreadable, stop with a report. Until you have a readable value, the task does not move on.
- `READY_FOR_REVIEW` → go to step 3.
- `NEEDS_CONTEXT` or `BLOCKED` → re-dispatch once with the full original context plus what was missing (the `MISSING` item, or what `BLOCKER_REMEDIATION` asks for). If that does not resolve it, continue in **Debug**. The exception is a `NEEDS_CONTEXT` whose `MISSING` names a behavior that no listed interface reaches: the design is missing an interface, so handle it as a point the spec does not settle (step 1), without re-dispatching with an interface of your own and without debugging. A `BLOCKED` whose `BLOCKER` is existing behavior that would have to go is handled as **Existing behavior** says, also without re-dispatching and without debugging. For a `small` spec, a `BLOCKED` whose `BLOCKER` is a decision that meets a `large` criterion is a signal of **Leaving `small`**, not a reason to re-dispatch or debug.

**3. Verify yourself**: start the verification method and the relevant test commands now through `kiro-check` (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`; role `実装者`, `--spec <feature>`), read what it returns, and apply `kiro:verify-completion` before marking the task done. A recorded result that `kiro-check` returns for the same input is evidence; a summary, including your own memory of an earlier run, is not. The runs you make while working (RED, GREEN, trying a fix) may start the commands directly.
- For a skeleton task, run the outermost interface and see the fixed value.
- With `implementer = subagent`, start the commands listed in `TESTS_RUN` through `kiro-check` yourself; when the implementer ran them on the same input, the record comes back. For a behavioral task, confirm that the tests named in `RED_PHASE_OUTPUT` exist in the diff, call only the listed interfaces, and assert the new behavior, and that the output shows an assertion failing. For a skeleton task, its diff holds no tests and nothing behind the interfaces. For a tests-only task, confirm that the tests exist in the diff and pass. Subagent reports sometimes claim results the tools did not produce, so the commit carries only what you confirmed.
- If verification fails, fix it (or re-dispatch the implementer with the failing output). When you are stuck, continue in **Debug**.
- For a Lean target, a task that changed a model folder or code the model describes also needs the checks of **A Lean target**.

**4. Commit and mark**: once verification passes, in a single commit:
- Mark the sub-task `[x]` in tasks.md (for a `small` spec, in the last commit of the change; see **Commits**). The exception is a task held for a condition change (**A Lean target**): it is committed `[ ]` and marked in its `conditions approved` or `conditions restored` commit.
- If this task revealed something later tasks need (a runtime quirk, a pattern to follow), append a one-line note to `## Implementation Notes` at the bottom of tasks.md.
- Stage only the files changed for this task plus tasks.md, by explicit path (`git add <path> ...`).
- For a `small` spec, check the signals of **Leaving `small`** before each commit.
- Use the message format in **Commits** below.

**5. Review at the boundary**: after the commit, if the configured `review` boundary is reached, or the sub-task carries `_Behavior check:_`, have the finished range reviewed before starting the next sub-task (see **Review**).

### Existing behavior

What the spec does not mention stays (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`). This holds for every task, whether or not the spec takes part in the check.
- **Remove only what the requirements remove.** Existing behavior, and a test of it, is removed only when an item of `## Behavior Removals` in `requirements.md` (`D-1`) covers it. That a task or the design names a file to replace does not cover the other things the file does: find them, and carry them over. Before deleting or rewriting code, read what it does today and who calls it.
- **Do not change a test to fit a loss.** When an existing test fails, the first question is whether the behavior it checks was asked to change. If not, repair the code, not the test.
- **Write the account when you remove something.** For a spec with `"behavior_check": true`, write where it went in `behavior.md` of the spec's folder, in the form the check prints, in the same commit. If no account is true, the behavior goes back in.
- **When you cannot go on without removing something the requirements keep**, do not remove it. Handle it as a judgment question (see **Questions to the user**), saying what the user would no longer be able to do, and leave the task `_Blocked:_` until the answer.
- **After the last task** of a spec with `"behavior_check": true`, before **Final Validation** (and before returning to the caller, as the agent `kiro:implementer`): do the procedure "`tests`, commit, `final`: one procedure" of `behavior.md` once. For an old test that fails, bring the behavior back or write its account, as "An old test that fails" there says. Go on until `final` exits 0; commit a change to the source as a `fix(...)` of the task it belongs to and accounts as `docs(<feature>): behavior accounts`. Exit 2 is not a pass: report it with its reason.
- **A sub-task with `_Behavior check: <what the next task cannot undo>_`** stands right before a task that git cannot undo. When it is done, before asking for its review, do the procedure "`tests`, commit, `final`: one procedure" of `behavior.md` until `final` exits 0 (with no rewritten test there is no record to commit). Then have it reviewed at once, with every value of `review`: with `none`, that sub-task alone; with `major`, together with the unreviewed sub-tasks of its major task so far. Do not start the next task unless that review is `APPROVED`: the next one destroys what a later check could no longer bring back. If the review is rejected and the source changes, do the procedure again before the next review.
- **Deploying before the final validation**, when you are asked to: do the same procedure right before, and do not deploy unless `final` exits 0.

### Commits

One commit per sub-task:

```
feat(<feature>): <task-id> <task summary>

Task: <task-id>
Requirements: <requirement numbers>
Red: <test command that failed first, and the gist of the failing output>
Tests: <final passing commands and results>
Concerns: <points the reviewer should look at, or none>
```

- For tasks without a RED phase the line is `Red: n/a (skeleton)`, `Red: n/a (tests only)`, or `Red: n/a (non-behavioral)`, by the task's kind. A skeleton task's `Tests:` line says how the outermost interface was run and the fixed value that was seen.
- These lines are the evidence a reviewer reads later, so write what actually ran.
- A fix for review findings is a separate commit, so the original task commit stays as reviewed: `fix(<feature>): <task-id> review: <summary>`, with `Task:` and `Tests:` lines in the body.
- For a `small` spec, `<task-id>` is `small`: the subject is `feat(<feature>): small <summary of the change>` and the body has `Task: small`. The change may take several commits, each with `Task: small` (fix commits included), so that review and validation find all of it; the last one marks the item `[x]`.

### Leaving `small`

A `small` spec leaves `small` as soon as the change turns out not to fit ("Raising and lowering" in `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`).

**Signals**: check both before each commit and whenever you settle an approach:
- The files changed go over the rule's limit. Count them from the parent of the first of this feature's `Task: small` commits (from `HEAD` before there is one) together with the uncommitted and untracked changes, leaving out the changes noted in **Repo baseline**, test files, and the spec's folder.
- The change needs a decision that meets a `large` criterion, or a seam with another feature appears.
- For a Lean target, the change needs a new model rather than a change to an existing one.

**When a signal holds**, stop implementing, then:
- In `spec.json`, raise `change_size` to `standard` or `large` by the rule's criteria, write `change_size_reason` (what was found), and set `ready_for_implementation: false` and `updated_at`. When the spec has `implementation.md`, add `_Switched: <size>: <what was found>_` under its item.
- Commit the verified changes as usual, with `spec.json` and `implementation.md`; when there are none, commit those records alone as `docs(<feature>): small switched`. Leave unverified changes uncommitted where they are and list them in the report. Nothing already committed is reverted.
- Tell the user what was found, the new size, and to continue with `/kiro:spec-design {feature}`.

**A `small` the user named** (its `change_size_reason` gives the user's instruction): keep the size. Add `_Blocked: size: <what was found>_` under the item, commit the verified changes as usual with `implementation.md` (when there are none, `implementation.md` alone as `docs(<feature>): small held`), handle the judgment question whether to continue as `small` or switch as **Questions to the user** says (written into the QA record, or returned to the caller when you are the agent `kiro:implementer`), and stop.

**Resuming a held item**: read the answer from the QA record and receive it as `qa-record.md` describes.
- Continue: remove the annotation, add the answer and the finding to `## Implementation Notes`, and go on implementing. The same finding no longer stops the run; a new signal does.
- Switch: remove the annotation and take the steps of **When a signal holds**, with the answer as the reason.
- No answer yet: stay stopped and tell the user the question is waiting for an answer.

**The user says whether a `small` spec is a Lean target** before its implementation is complete: record it in `spec.json` (`lean_target`, and the user's instruction as `lean_target_reason`) and work by it (`${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`).

**The user names `standard` or `large`** for a `small` spec before its implementation is complete, in the invocation or during the run: stop (when named in the invocation, before creating `implementation.md`, unless this feature already has `Task: small` commits: then create it first as in **Resume Scan**, so that the spec is recognized as switched) and take the steps of **When a signal holds**, with the named size and the user's instruction as the reason.

**After the switch**, the spec gets a design and tasks and runs from its `tasks.md`. Its `Task: small` commits stay in history, and the first review of that run includes them (see **Review**).

### A Lean target

For a spec whose `lean_target` is true, follow `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`.

- **Baseline**: before this run's first commit, if no task has `_Lean baseline:_` yet, note the short SHA of `HEAD`: the model was committed during design, so this commit holds it. When the task that takes in the model is marked done, write that SHA under it as `_Lean baseline: <SHA>_` in the same commit.
- **Before marking a task done** that changed a model folder or code the model describes: run `lean/check` and the feature's differential tests through `kiro-check`, and both pass. Only exit code 0 of `lean/check` counts. Exit 2 is not a pass: leave the task unmarked, write `_Blocked: lean/check exit 2: <checks not run and why>_` under it, commit only verified changes, tell the user, and stop.
- **When a differential test fails**, decide whether the model or the implementation differs from the requirements. Fix the implementation, or change the model as a condition change. Never get the test to pass by narrowing the inputs it generates or dropping what it compares.
- **Condition changes**: before marking a task done that changed a model folder, or that needs a condition change it cannot make, find the names with an unapproved change ("Changing conditions" in `lean-model.md`: the names listed by `lean/formulas diff` from the `_Lean baseline:_` and the names in `_Conditions approved:_`, each compared with the commit of its approved form), other than names under another task's `_Conditions pending:_` that this task did not change again. The user is not asked to approve them. When there are any, and you may write the model folder (you are not the agent `kiro:implementer`):
  - Run `lean/check` until it exits 0 (the last run through `kiro-check`), check each changed condition against the acceptance criteria it covers and add the result to `research.md` ("Design", step 4, in `lean-model.md`), and commit as the task's usual commit, leaving the task `[ ]`. Then write `_Conditions approved: <name, …> @ <SHA>_` with the short SHA of that commit, run `lean/formulas sync <design.md>` when the spec has a `design.md`, mark the task `[x]`, and commit as `fix(<feature>): <task-id> conditions approved` with `Task:` and `Tests:` lines.

  The agent `kiro:implementer` may not write the model folder (its writes there are refused) and does not change the model:
  1. Write `_Conditions pending: <name, …>_` under the task with the names to change, and commit the verified changes with tasks.md as the task's usual commit, leaving the task `[ ]`.
  2. Go on with tasks that do not depend on it (a task whose `_Depends:_` names it waits too), and do not start **Final Validation**.
  3. When no other task is left, return to the caller with the request: the names, why each must change, and the meaning proposed. The caller has `kiro:designer` make the change and calls you again with the answer. This is not a question in the QA record and does not go to the user. When a later call brings no answer for a task with `_Conditions pending:_`, return the request again.
  4. When the answer gives the names and the commit that holds their new form, replace the annotation with `_Conditions approved: <name, …> @ <SHA>_` from it, run `lean/check` (exit 0) and the differential tests through `kiro-check` (the designer has already synced `design.md`; you do not edit it), mark the task `[x]`, and commit as `fix(<feature>): <task-id> conditions approved` with `Task:` and `Tests:` lines.
  5. When the answer keeps the approved form instead, remove the annotation, run `lean/check` (exit 0) and the differential tests through `kiro-check`, mark the task `[x]`, and commit as `fix(<feature>): <task-id> conditions restored` with `Task:` and `Tests:` lines. If the implementation cannot go on with that form, write `_Blocked: <reason>_` in place of the annotation, leave the task `[ ]`, report it, and stop.
  A change of explanation only needs no approval: re-sync the design when there is one, and show the new explanation in the final report. Neither does a change to a proof, an operation's body, or the test entry.
- **A `small` target**: when the item of `implementation.md` has no `_Lean baseline:_` yet, write `HEAD` at the start of implementation (or when the spec becomes a target) under it as `_Lean baseline: <SHA>_`. Change the model that already exists, and record its name in `lean_models` in `spec.json`; when the project has no `lean/check`, run `kiro-lean init` from the project root before changing it, and commit the copied tools with the change ("Installing the tools" in `lean-model.md`; when it exits 1, write `_Blocked: kiro-lean init: <reason>_` under the item, report it, and stop). Needing a new model is a signal of **Leaving `small`**.

### Skeleton and RED

Tests are written against the interfaces the design lists, and each is seen to fail, at first against the skeleton's fixed values, before the behavior it covers is implemented. That keeps the tests valid when the code behind an interface is restructured, and shows that each test can detect a wrong result.

**The list** is the design's `### Test Interfaces` table; for a `small` spec, `## Test Interfaces` of `implementation.md`, written in step 1 of the loop. A design with `No test interface: <reason>` adds no code interface: its tasks have no `_Interfaces:_` and are verified as their completion conditions say. A design written before designs had this section has no list either: write a behavioral task's tests through the outermost function of the feature that reaches the behavior (`${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`, "Entry points"); when that entry point does not exist yet, add it returning a value no test expects, then take RED as below.

**Task kinds**:
- **Skeleton**: the task that builds the `New` and `Extended` interfaces with fixed values. It comes before the tasks that implement behavior, and its `_Interfaces:_` lists what it builds.
- **Behavioral**: adds or changes behavior.
- **Tests only**: writes tests for behavior that already exists: Lean differential tests and alternative tests, tests that cross finished behaviors, optional test tasks (`- [ ]*`).
- **Non-behavioral**: refactoring, configuration, documentation.

**A skeleton task**:
1. Build every interface the task lists, in the shape of its `Contract`, returning its `Fixed value`. An `Extended` interface accepts the added input, option, or path and returns the fixed value only when it is used; otherwise it behaves as before. An interface with `passes on <interface>` returns what the inner interface gives it.
2. Wire the interfaces as `Calls` says, from the outermost one (the screen, when the feature has one) to the innermost.
3. Implement nothing behind them: no rule, calculation, persistence, or validation. If the real behavior is already there, the later tests pass at once and prove nothing.
4. Run the outermost interface once for real (run the command, send the request, render the screen) and see the fixed value. Write what you ran and what you saw in the commit's `Tests:` line. Commit no test for this check: a test that expects the fixed value breaks as soon as the behavior is implemented.
5. The existing tests still pass.

**Tests call the listed interfaces only**: a test added or changed in this spec triggers the behavior it checks through the interfaces in the task's `_Interfaces:_` (for a task without the annotation, such as a tests-only task, through any interface of the list), may read a side effect back through any interface of the list, and calls nothing behind them.
- It does not import or call internal functions, and does not read or write internal state.
- It may replace only the boundaries in the design's `### Test Boundaries` (for a `small` spec, `## Test Boundaries` of `implementation.md`; for a design or record without the section, the four kinds of boundary: starting another process, writing a file, the network and HTTP ports, the clock). Nothing that runs inside the process is replaced, and a Lean oracle is called for real.
- A result that shows as a side effect (a file, a database row, a message sent out) is read back through a listed interface, or observed on the fake of its boundary.
- It follows `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`: no sleeps or sleeping polls, a fake clock for time, the mark `boundary` on the few real checks of a boundary, and none of the tests that file says not to write.
- When a behavior cannot be reached through any listed interface, the design is missing an interface. Do not test the internal function instead: handle it as a point the spec does not settle (Per-Task Loop, step 1).
- When REFACTOR forces a test to change, that test touches internals: rewrite it to go through the interface.

**RED, for a behavioral task**:
1. Before changing product code, write the task's tests and run them.
2. RED counts only when a test fails at an assertion, on the difference between the value it expects and what the interface returns before this task's behavior is implemented: the skeleton's fixed value, or the behavior that earlier tasks, or the code that existed before the spec, left behind it.
3. A failure to import, a missing name, or an exception raised before the assertion is not RED: it does not show that the assertion is right. If a listed interface is missing from the skeleton, add it returning its fixed value, then run again.
4. A test that passes at once is not testing the new behavior. If the value it expects equals the fixed value, change the skeleton's fixed value to another one and run again; otherwise rewrite the test. Note a changed fixed value in `## Implementation Notes` (an implementer reports it in `CONCERNS`), and for a `small` spec correct the table in `implementation.md`.
5. Keep the failing output for the commit's `Red:` line. Until a test has been seen to fail this way, do not implement the behavior it covers.

**A tests-only task** has no RED: the behavior exists, so its tests may pass at once, and they are not rewritten for passing. They still call the listed interfaces only; a Lean differential test drives the implementation as **A Lean target** says.

## Subagents

Launch a subagent only where a separate context pays for its cost:
- **Review**, at the configured `review` boundary (`task` or `major`). An independent reader without your reasoning catches what the author talked themselves into. You never review and approve your own work.
- **Debugging**, when a sub-task is stuck (conditions in **Debug**). A fresh context looks for the root cause without being anchored by the failed attempts.
- **Implementation**, only with `implementer = subagent`: one fresh implementer per sub-task. This keeps your context short on long specs, at the price of each implementer re-reading the spec and code.

Do everything else yourself: reading the spec and code, building the Task Brief, implementing with `implementer = main`, running tests, verifying reports, committing, and updating tasks.md. These steps are sequential and build on what you just learned; a subagent would re-read the same files and return a summary you would have to check anyway.

When you launch one, pass focused inputs (task text, spec paths and section numbers, the change range or failure evidence) rather than the conversation. Subagents leave tasks.md, commits, and questions to the user to you. Independent feature/PR chats and their worktrees are managed through the host; a standalone chat per implementation or review step is unnecessary.

## Review

**Boundary**: `task` → after each finished sub-task. `major` → when every sub-task of that major task is `[x]` or `_Blocked:_`; the review covers all its unreviewed `[x]` sub-tasks. `none` → no reviewer during the run, and the final report says mid-run review was skipped. A sub-task with `_Behavior check:_` is reviewed right after it is done with every value (see **Existing behavior**). For a `small` spec, the boundary of `task` and `major` is reached once, when the item is `[x]`, and the whole change is one range; with `none`, write `_Review skipped: review = none_` under the item in the commit that marks it `[x]`.

**Find the range**: task ids such as `1.1` repeat across specs, so match this feature's commits only. For each sub-task under review run `git log --format=%H -E --all-match --grep '^Task: <id>$' --grep '^(feat|fix)\(<feature>\): '` with the dots in `<id>` escaped (`1\.1`); each pattern matches any line of the message, and both must match. This lists the task and fix commits and leaves out other specs and `docs(...)` commits. When commits of other sub-tasks fall inside the range (a `conditions approved` commit that lands after later tasks), pass the listed commits to the reviewer as the review target. `<base>` is the parent (`<oldest>^`) of the oldest commit listed across all sub-tasks under review; the range is `<base>..HEAD`. For a `small` spec, `<id>` is `small`, so the range covers every commit of the change. For a switched spec whose item has no `_Reviewed:_`, the first review of the run also lists its `Task: small` commits (the same search with `<id>` = `small`), so the range starts before them.

**Dispatch** a fresh reviewer via the Agent tool, with the prompt from `templates/reviewer-prompt.md` in this skill's directory and these inputs:
- `REVIEW_PROTOCOL_PATH`: the absolute path of `../review/SKILL.md`, resolved from this skill's directory
- Target tasks: ids and exact text from tasks.md (for `major`, every sub-task under review) and their `_Boundary:_`
- The list of test interfaces: where the design's `### Test Interfaces` section is, and each target task's `_Interfaces:_`
- The list of test boundaries: where the design's `### Test Boundaries` section is (for a `small` spec, the `## Test Boundaries` section of `implementation.md`; for a design or record without the section, that the four kinds of boundary apply), and the path of `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`, which check 5.6 of `kiro:review` reads the range's tests against
- Spec file paths and the exact requirement/design section numbers to check
- Change range: the commit list and `<base>..HEAD`. `<base>` is also the commit the reviewer gives the quality gate (`kiro-quality check --phase task --base <base>`, check 6.5 of `kiro:review`), so always name it
- Evidence location: the commit messages (`Red:`, `Tests:`, `Concerns:`)
- Task-relevant validation commands in the form `kiro-check run --role 点検者 --spec <feature> …` (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`), and relevant `## Implementation Notes` entries
- For a sub-task with `_Behavior check:_`: that it carries the mark, the text of the next task, and the Design Decision that says what cannot be brought back (check 6.7 of `kiro:review`)
- For a `small` spec, the inputs that `templates/reviewer-prompt.md` lists for it, in place of the target tasks, `_Boundary:_`, and the design sections
- For a switched spec whose range includes its `Task: small` commits: the path of `implementation.md`, and that those commits are the earlier `small` change on which the design and tasks build. The reviewer checks them against `requirements.md` and `design.md`, not against the `_Boundary:_` of the target tasks. The design's table is the list of test interfaces for the range; the tests of the `Task: small` commits are checked against `## Test Interfaces` and `## Test Boundaries` of `implementation.md`

**Read the verdict** only from the exact `## Review Verdict` block and its `- VERDICT:` field. If it is missing, ambiguous, or replaced with prose, ask the reviewer once for the block alone; if it is still unreadable, stop and report. An unreadable verdict never counts as approval.

**REJECTED**: fix the findings (a test named on the report's `Test interfaces:` line is rewritten to go through the listed interfaces; a test named on its `Test rules:` line is rewritten to follow `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`) as separate `fix(...)` commits (yourself, or with `implementer = subagent` a fresh implementer given the findings), verify as in step 3, and have the same range reviewed again. A range gets at most two fix rounds; a third rejection goes to **Debug** instead of a third fix, for the sub-task(s) the findings point at (the whole range if they cannot be narrowed).

**Blocked range**: if that debug ends in `BLOCK_TASK` or `STOP_FOR_HUMAN`, or its two rounds run out, set each affected sub-task back to `[ ]` with `_Blocked: review <major or task-id>: <ROOT_CAUSE>_`; the prefix tells a later **Resume Scan** that the range is held. The rest of the range stays unreviewed: do not send it for review again while the block remains, and the final report lists it as "review pending: blocked by <task-id>".

**APPROVED**: apply `kiro:verify-completion` with evidence about the current content, as `kiro-check` returns it (the records the reviewer left stand when the input is the same). Then add `_Reviewed: <short SHA of HEAD>_` as the last annotation line of each reviewed sub-task, and commit tasks.md alone as `docs(<feature>): <major or task-id> reviewed` (for a `small` spec, `implementation.md` alone as `docs(<feature>): small reviewed`). When the range included the `Task: small` commits of a switched spec, add the same line under the item of `implementation.md` and commit it with tasks.md.

## Debug

Launch a fresh debugger when a sub-task is stuck:
- verification (step 3) still shows the same failure after two fix attempts, or no hypothesis is left, whether you or an implementer (`implementer = subagent`) made the attempts;
- with `implementer = subagent`, an implementer still reports `BLOCKED` or `NEEDS_CONTEXT` after one re-dispatch with the missing context;
- the reviewer rejects the same range a third time (debug the sub-task(s) the findings point at; see **Blocked range**).

**Dispatch** via the Agent tool with the prompt from `templates/debugger-prompt.md` in this skill's directory and:
- `DEBUG_PROTOCOL_PATH`: the absolute path of `../debug/SKILL.md`, resolved from this skill's directory
- Task brief, `_Boundary:_`, spec paths and exact section numbers
- The failure output (or blocker, or reviewer findings), the fixes attempted and their observed results, and the current diff. These are stated the same way whether you or an implementer did the work; do not pass conversation history.
- Relevant Implementation Notes and runtime constraints

**Read the report** only from the exact `## Debug Report` block and its `- NEXT_ACTION:` field. If the protocol or a valid report is missing, stop and report the missing input rather than guessing a next action.
- `RETRY_TASK` → keep the worktree as it is and repair with explicit edits following `FIX_PLAN` and `NOTES` (yourself, or a fresh implementer given the original context, the report, and the current diff). Then verify, commit (a `fix(...)` commit if the task was already committed), and review as usual.
- `BLOCK_TASK` → set the sub-task back to `[ ]` if it was checked, add `_Blocked: <ROOT_CAUSE>_` (for a review range, as in **Blocked range**), and move to the next sub-task.
- `STOP_FOR_HUMAN` → set the sub-task back to `[ ]` if it was checked, add `_Blocked: <ROOT_CAUSE>_` (for a review range, as in **Blocked range**), and handle the decision as **Questions to the user** says: when you are in no role, write it as a judgment question into the QA record, stop the feature run, and tell the user a decision is needed; when you are the agent `kiro:implementer`, hold only the tasks the answer affects, go on with the others, and return the point to the caller. This includes a task plan invalidated by ordering, boundary, or decomposition problems; the plan in tasks.md is revised by the user, not worked around in code.

At most two debug rounds per sub-task. A round is the debugger plus one repair attempt and its verification (and review, when the boundary is reached); if that attempt fails verification or is rejected again, the round has failed and the next round starts. After two failed rounds, block it as for `BLOCK_TASK` with `_Blocked: debug attempted twice, still failing — <ROOT_CAUSE>_` (for a review range, `_Blocked: review <major or task-id>: debug attempted twice, still failing — <ROOT_CAUSE>_`, as in **Blocked range**) and move on. Record debug findings in `## Implementation Notes` so later tasks avoid the same issue. If every remaining sub-task is blocked, stop and report the blocked tasks with their reasons.

## Final Validation

When the queue is empty, run the **Resume Scan** once more so any pending review happens first. When every sub-task is `[x]`, do the check after the last task (see **Existing behavior**). Then:
- **You are the agent `kiro:implementer`**: do not run `/kiro:validate-impl`; the agent `kiro:validator` does. When every sub-task is `[x]` and no `_Conditions pending:_` remains, return the tasks done, the commits, the review verdicts, the exit codes of `kiro-behavior tests` and `final`, and any remaining concern. Otherwise return what the last case below lists. Mid-run review still follows the `review` setting.
- **Every sub-task in the spec is `[x]`** (for a `small` spec, its item; whatever the `review` value), no `_Conditions pending:_` remains, and you are not the agent `kiro:implementer`: run `/kiro:validate-impl {feature}` as the GO/NO-GO gate.
  - GO → apply `kiro:verify-completion` to the feature-level claim with the validation result and evidence about the current content as `kiro-check` returns it, then report success.
  - NO-GO → fix only the concrete findings (a test named on the report's `- TEST_INTERFACES:` line is rewritten to go through the listed interfaces; a test named on its `- TEST_RULES:` line is rewritten to follow `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`), as commits in the usual format, and validate again; after 3 remediation rounds still NO-GO, stop and report the remaining findings.
  - MANUAL_VERIFY_REQUIRED → stop and report the missing verification step.
- **Otherwise** (a numbered run, blocked tasks remain, or a `_Conditions pending:_` remains): report the remaining and blocked sub-tasks, the tasks awaiting a condition change from the designer with the names that wait, any carried-over review, and any range held as "review pending: blocked by <task-id>", and suggest `/kiro:validate-impl {feature}` once all tasks are done.

## Questions to the user

- Every judgment question during implementation (a STOP_FOR_HUMAN decision, a spec that conflicts with reality and needs a choice, an ambiguity found while building a task brief that requirements.md and design.md do not settle) goes into the spec's QA record `.kiro/specs/{feature}/qa/`, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md`. Never ask one only in the chat or only on a question card.
- Who writes it follows "Who writes the questions" in `qa-record.md`. In no role, you write it. The agent `kiro:implementer` does not: it holds only the tasks the answer affects, goes on with the others, and returns the point to its caller (`kiro:spec-manager`) as a 【質問】 with the facts and a recommendation. The spec manager writes the question and calls the implementer again once it is settled.
- Implementer, reviewer, and debugger subagents never write questions and never ask the user; they report the point (for example as STOP_FOR_HUMAN or a blocker) and you handle it as above ("Who writes the questions" in `qa-record.md`).
- While a question is unsettled, the affected task stays unchecked (blocked), and the feature is not reported as complete.

## Constraints

These protect history and state that cannot be recovered once lost:
- **No destructive reset**: never use `git checkout .`, `git reset --hard`, or similar rollback during the run. The worktree may hold the user's or another task's uncommitted work.
- **Explicit-path staging**: never use `git add -A` or `git add .`. They sweep unrelated changes into a task's history, where the review range would then include them.
- **Bounded rounds**: one re-dispatch per blocked implementer, two fix rounds per rejected range, two debug rounds per sub-task, three final-validation remediation rounds. Past these, more attempts rarely converge, and the run should end in a report or a question instead.
- **Strict parsing**: read `VERDICT` and `NEXT_ACTION` only from their exact structured fields, never from surrounding prose, because a misread decides whether unverified work is accepted.
- **Upstream ownership**: if review, debug, or validation shows the root cause belongs to an upstream, foundation, shared-platform, or dependency spec, keep the downstream task blocked and route the fix to the owning spec rather than patching around it here; re-run validation for dependent specs after the upstream fix lands.

## Output

Concise, in the language specified in spec.json:
- Before starting: the resolved flow (see **Flow**).
- Per sub-task: id, who implemented it (you or an implementer subagent), commit SHA, and at each review boundary the reviewer's verdict.
- At the end: the final validation result (or, as the agent `kiro:implementer`, what **Final Validation** says to return), or the remaining and blocked sub-tasks with reasons. With `review = none`, state that mid-run review was skipped.
