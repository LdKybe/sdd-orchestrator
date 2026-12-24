---
name: review
description: Review a task implementation against approved specs, task boundaries, and verification evidence. Use after an implementer finishes a task, after remediation, or before accepting a task as complete.
allowed-tools: Read, Bash, Grep, Glob
argument-hint: <task-id>
---

# kiro:review

Task-local adversarial review. You verify that an implementation is real, complete, inside its boundary, aligned with the approved requirements and design, and backed by mechanical evidence. The question is not only "does it work?" but "does it stay inside the approved responsibility boundary without hiding new coupling?"

Boundary terms across the phases: discovery identifies `Boundary Candidates`, design fixes `Boundary Commitments`, tasks constrain execution with `_Boundary:_`, and review rejects concrete `Boundary Violations`.

## When to Use

- After a task, or every task of a major task, is implemented and committed
- After remediation for a rejected review
- Before marking a task `[x]`
- Before accepting a task into feature-level validation

The review checks the implementation against the spec as approved. Do not invent requirements the spec does not have, and do not silently reinterpret it; when the spec itself blocks a verdict, the cases under Stop / Escalate apply.

## Inputs

- Task ID and exact task text from `tasks.md`
- Relevant requirement section numbers
- Relevant design section numbers
- Spec file paths (`requirements.md`, `design.md`, optionally `tasks.md`)
- Implementation evidence: the commit messages for the change range (`Red:`, `Tests:`, `Concerns:` lines), or the implementer's status report
- The change range: the list of commits and `<base>..HEAD`, or the working-tree diff when no range is given
- The task `_Boundary:_` scope constraints
- The list of test interfaces: the `### Test Interfaces` section of `design.md` (the table, or the line `No test interface: <reason>`), and each target task's `_Interfaces:_`
- The list of test boundaries: the `### Test Boundaries` section of `design.md` (the table, or the line `No test boundary: <reason>`), and the rules the tests follow, `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`
- Validation commands discovered by the controller
- Relevant steering excerpts when applicable
- Relevant `## Implementation Notes` entries when applicable

For a `small` spec (`change_size: small` in `spec.json`; `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`), which has no `tasks.md` or `design.md`, the inputs that stand for the task and its boundary are:
- the item `small` of `implementation.md`, in place of the task ID and task text; its review range is every commit of this feature that carries `Task: small`
- every acceptance criterion of `requirements.md`, in place of the task's referenced requirements
- the brief's `Scope` and `Out of Boundary` (`brief.md`), in place of the `_Boundary:_` scope; without a brief, the `Boundary Context` of `requirements.md`
- the `## Test Interfaces` and `## Test Boundaries` sections of `implementation.md`, in place of the design's lists of test interfaces and test boundaries

For a switched spec (it has `implementation.md` and a `change_size` of `standard` or `large`), the list is the design's table; only the tests of its earlier `Task: small` commits are checked against `## Test Interfaces` and `## Test Boundaries` of `implementation.md`.

## First Action

Inspect the actual code changes in the given change range: run `git diff <base>..HEAD` for the whole range and `git show <commit>` for each commit. When no range is given, run `git diff` on the working tree. If the diff is large or ambiguous, read the changed files directly.

The implementer's report and the commit messages say what the author believes; they are not the source of truth. Read the spec and the diff yourself, verify mechanically where possible, and reject on concrete failures.

## Mechanical Checks

Run these checks and use the result as primary signal. Start every command that decides a result here (the test suite, the lint, the quality gate, `lean/check`) through `kiro-check run --role 点検者 --spec <feature> …`, as `${CLAUDE_PLUGIN_ROOT}/rules/check-records.md` says. A recorded result it returns for the same input counts as a run; the implementer's sentence that something passed does not. The judgment checks below are always your own reading.

### 1. Regression Safety
- Run the project's canonical test suite through `kiro-check`, using the validation commands discovered by the controller.
- If tests fail, reject.

### 2. No Residual Placeholder Markers
- Check changed files for `TBD`, `TODO`, `FIXME`, `HACK`, `XXX`.
- Reject if new placeholder markers were introduced without explicit task justification.

### 3. No Hardcoded Secrets
- Check changed files for hardcoded secrets or credentials.
- Reject if concrete secret patterns are introduced.

### 4. Boundary Respect
- Compare changed files against the task `_Boundary:_` scope. For a `small` spec, compare them against the brief's `Scope` and `Out of Boundary` (or the requirements' `Boundary Context`). For a switched spec, the earlier `Task: small` commits in the range are checked against `requirements.md` and `design.md`, not against the target tasks' `_Boundary:_`.
- Reject if the change spills outside the approved boundary without explicit justification.
- Reject if the implementation introduces hidden cross-boundary coordination inside what should be a local task.

### 5. RED Phase Evidence
- Read each task's kind from the task text and its commit's `Red:` line: a skeleton task has `Red: n/a (skeleton)`, a tests-only task `Red: n/a (tests only)`, a non-behavioral task `Red: n/a (non-behavioral)`; any other task is behavioral. This check applies to behavioral tasks. Reject an `n/a` line on a task that adds or changes behavior. For a `small` spec, a `Task: small` commit with `Red: n/a (skeleton)` is the skeleton of the change, and the RED evidence is in the commits after it.
- For behavioral tasks, verify that the implementation evidence includes `RED_PHASE_OUTPUT`: the `Red:` line of each task's implementation commit (review-fix commits carry only `Task:` and `Tests:`), or the field in the implementer status report.
- The evidence shows a test failing at an assertion: the value the test expects against what the interface returned before the task's behavior was implemented (the skeleton's fixed value, or the behavior that earlier tasks, or the code that existed before the spec, left behind it).
- Reject if RED evidence is missing, empty, or unrelated to the task's acceptance criteria, or if it shows only a failure to import, a missing name, or an exception raised before the assertion. An assertion that RED was done is not evidence of it.

### 5.5 Tests Through Interfaces
- Take the tests that the commits of the range added or changed. Tests that existed before and were not touched are not findings, even when they call internal functions.
- Confirm each of them calls only interfaces of the list: it triggers the behavior it checks through the interfaces the task's `_Interfaces:_` names (for a task without it, such as a tests-only task, through any interface of the list), and it may read a side effect back through any interface of the list. Read what the test imports, calls, and patches. What it may replace is checked by 5.6. A test that reads a side effect back through a listed interface the task does not name is not a finding.
- Reject a test that imports or calls an internal function, or reads or writes internal state, and name the test and what it calls in `FINDINGS`.
- For a `small` spec, the list is `## Test Interfaces` of `implementation.md`. For a switched spec, check the tests of its `Task: small` commits against that section and the rest against the design's table.
- Test helpers and fixtures, and the Lean oracle a differential test calls, are not internal functions of the feature; what a helper calls is checked as if the test called it.
- `N/A` when the list is `No test interface` (or the design, or for `Task: small` commits the `implementation.md`, was written before designs and implementation records had the section), or when the range added and changed no tests.

### 5.6 Test Rules
- Take the same tests as 5.5: those the commits of the range added or changed. Tests that existed before and were not touched are not findings.
- Read each of them against every section of `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`: no sleep and no polling loop that sleeps (a wait for a completion signal with a limit is fine); time checked with a fake clock, with a short real timeout only in the test that stops a stuck process; the entry point is the outermost function of the feature (or of a shared module, not used as a way into a feature); the test replaces only the boundaries of the list and nothing that runs inside the process, and calls a Lean oracle for real; a test that crosses a boundary for real is one the list's `Real check` names (or the stuck-process test) and carries the mark `boundary`, and a Lean differential test does not; none of the tests the file says not to write (always skipped, timing comparison, reading source text, fixing the text of skills or rules).
- The list of boundaries is the design's `### Test Boundaries`; for a `small` spec, `## Test Boundaries` of `implementation.md`; for a switched spec, that section for the tests of its `Task: small` commits. For a design or record without the section, the list is the four kinds of boundary (starting another process, writing a file, the network and HTTP ports, the clock).
- Reject a test that breaks a rule, and name the test and the rule in `FINDINGS`.
- `N/A` only when the range added and changed no tests.

### 6. Runtime-Sensitive Static Checks
- If the project already has lint or equivalent static analysis for the touched stack, run the relevant command for the task boundary.
- Pay attention to patterns that can survive typecheck/build yet fail at runtime: type-only imports used as values, missing namespace value imports for qualified-name access, unresolved globals, and newly introduced runtime-sensitive dependencies without matching boot/runtime handling.
- If no project lint command exists, perform a targeted diff-based spot check in the changed files for those patterns.
- Reject on concrete findings that create a realistic boot-time or module-load failure.

### 6.5 Quality Gate
The verdict of this check is the exit code of `kiro-quality check` (`${CLAUDE_PLUGIN_ROOT}/rules/quality-gate.md`). You copy it; you do not recount the result or restate the verdict.
- Confirm that the command exists: `command -v kiro-quality`. If it does not, the plugin is older than this check: record `NOT_RUN (kiro-quality not found)` and reject.
- At the top of the project, run `kiro-quality check --phase task --base <base>` through `kiro-check`, where `<base>` is the start of the change range (the `<base>` of `<base>..HEAD`). Keep the JSON it writes to standard output.
- Copy the exit code. 0 → `PASS`. 1 → `FAIL (<the names in reasons>)`; reject. 2 → `NOT_RUN (<error>)`; reject. An exit code other than 0 is never a pass: do not approve because the reasons look harmless, and do not call a failure acceptable.
- Copy from the JSON into the report: for each target, the status and the numbers of each measurement; every entry of `exclusions` (file, line, kind, reason) and every entry of `loosened`, each as an `FYI` finding.
- In `REMEDIATION`, point at `quality-gate.md` ("When the gate fails"): add tests, split a function by responsibility, never lower a threshold to pass, and exclude only what no test can notice, with the reason written.

### 6.7 Existing Behavior Before Work That Cannot Be Undone
Only when a target task carries `_Behavior check: <reason>_`; for any other task, skip this check and leave its line out of the report. The mark says that the next task destroys or converts something git cannot bring back, so what is lost has to be found now (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, "In the middle of the implementation").
- The implementer ran `kiro-behavior tests` before asking for this review; you do not run the tests. When the range rewrote tests, its record `.kiro/specs/<feature>/behavior-tests.json` is committed. With no rewritten test there is no record, and that is not a finding: `final` exits 2 when a record is needed and missing.
- At the top of the project, run `kiro-behavior final <feature>`. Copy the exit code: 0 → `PASS`. 1 → `FAIL`; reject, naming each thing without an account. 2 → `NOT_RUN (<reason>)`; reject. You do not judge a failure acceptable.
- Read what it lists under `読む物:` against the diff, and reject an account that is not true or behavior that is gone with no item of `## Behavior Removals`.
- Read the text of the next task and compare what it destroys with the Design Decision that says what cannot be brought back. Reject when the task destroys more than the decision names, or when the user's words or an answer do not cover it.
- Say in `SUMMARY` that the next task may not start unless this review is `APPROVED`.

## Judgment Checks

Passing tests do not prove spec compliance; these checks, together with the boundary check above, do.

### 7. Reality Check
- Confirm the implementation is real production code, not a placeholder, stub, fake path, or deferred-work shell. Reject a skeleton's fixed value left in a behavior the task is responsible for.
- A skeleton task (for a `small` spec, a `Task: small` commit with `Red: n/a (skeleton)`) is read the other way round. Confirm that every `New` and `Extended` interface it lists exists and is wired as `Calls` says, and that its diff holds fixed values and wiring only (an interface with `passes on <interface>` returns what the inner one gives it). Reject real implementation behind an interface: later tasks could no longer see their tests fail. That it adds no tests is not a finding.

### 8. Acceptance Criteria Coverage
- Read the task description and confirm all aspects are implemented, not only the primary happy path.
- For a `small` spec, the task is the whole change: confirm that every acceptance criterion of `requirements.md` is implemented and has a test or check.

### 9. Requirements Alignment
- Read the referenced sections in `requirements.md`.
- Confirm each requirement is satisfied by concrete observable behavior.
- For a skeleton task, the referenced requirements are those its interfaces serve: confirm that the interfaces exist and show their fixed values. The behavior itself is checked on the later tasks.
- Use original section numbers only.

### 10. Design Alignment
Checks 10 and 10.5 compare the change with `design.md`. A `small` spec has no design: its review rests on checks 4 and 8, against the requirements and the brief, and the absence of `design.md` and `tasks.md` is never a finding.
- Read the referenced sections in `design.md`.
- Confirm the implementation uses the prescribed structures, interfaces, and dependency direction.
- Reject silent substitutions for design-mandated choices.

### 10.5 Boundary Audit
- Compare the implementation against the design's boundary commitments and out-of-boundary statements.
- Reject if downstream-specific behavior is pushed into an upstream boundary for convenience.
- Reject if the implementation creates new hidden dependencies, shared ownership, or undeclared coupling across adjacent boundaries.
- Reject if a task that is neither the skeleton task nor an explicit integration task now behaves like one.
- Extra behavior outside the approved scope is drift even when it is useful.

### 11. Test Quality
- Confirm tests prove the required behavior rather than only scaffolding.
- Confirm tests would fail if the implementation were removed or broken.
- A skeleton task adds no tests, so this check does not apply to it.

### 11.5 A Lean target
Only for a spec whose `lean_target` in `spec.json` is true (`${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`, "Review and validation"). For a `small` spec, apply it over the whole change.
- When you run `lean/check` or the feature's differential tests here, start them through `kiro-check`. Only exit code 0 of `lean/check` is a pass.
- Every operation of the model in the model folders named in `lean_models` has a differential test, which drives the implementation through the same code path as the user's action.
- The generated inputs of each differential test reach every kind of result the model returns, and the test fails, not skips, where Lean is not available.
- The conditions and state definitions have not changed from the approved form without a recorded approval (`_Conditions approved:_`, written after `kiro:designer`, or whoever changed the model, checked the change against the requirements; the user does not approve it): no name has an unapproved change as "Changing conditions" in `lean-model.md` defines it (the names listed by `lean/formulas diff` from the `_Lean baseline:_` and the names in `_Conditions approved:_`, each compared with the commit of its approved form), leaving out the names under `_Conditions pending:_`. A change of explanation only needs no approval.

### 12. Error Handling
- Confirm relevant failure paths are handled and not silently swallowed.
- A skeleton task builds no failure handling behind its interfaces, so this check does not apply to it.

## Severity Model

- `Critical` for broken functionality, invalid verification, data loss, security risk, or major scope violation
- `Important` for required fixes before acceptance
- `Suggestion` for non-blocking improvements
- `FYI` for informational notes

## Stop / Escalate

A real gap is rejected or escalated, however small; letting it through moves the cost to feature-level validation. Escalate instead of papering over the issue when:
- The approved spec is ambiguous in a correctness-critical way
- The design conflicts with what is technically possible
- Required evidence cannot be gathered
- The implementation only works by silently deviating from approved scope
- Boundary ownership cannot be determined cleanly from requirements, design, and task scope

## Output Format

Return exactly this block, in the language specified in `spec.json`. The controller reads the verdict from the `- VERDICT:` line, so keep the field names and the values `APPROVED` / `REJECTED` as written. Give each finding its severity.

```md
## Review Verdict
- VERDICT: APPROVED | REJECTED
- TASK: <task-id>
- MECHANICAL_RESULTS:
  - Tests: PASS | FAIL (command and exit code)
  - TBD/TODO grep: CLEAN | <count> matches
  - Secrets grep: CLEAN | <count> matches
  - Static checks: PASS | FAIL | SPOT_CHECKED
  - Boundary: WITHIN | <files outside boundary>
  - Boundary audit: CLEAN | <spillover / hidden dependency findings>
  - RED phase: VERIFIED | MISSING | N/A
  - Test interfaces: ONLY | <tests that call internals> | N/A
  - Test rules: FOLLOWED | <tests and the rule each breaks> | N/A
  - Quality gate: PASS | FAIL (<reason names>) | NOT_RUN (<reason>)
  - Existing behavior: PASS | FAIL | NOT_RUN (<reason>) (only for a task with `_Behavior check:_`; otherwise leave the line out)
- CHECK_RECORDS:
  - <check>: 自分で走らせた(<exit code>) | 記録の結果(<role that made the record>、<when it started>、<exit code>)
- FINDINGS:
  1. <specific finding with exact files/spec refs>
- REMEDIATION: <mandatory if REJECTED>
- SUMMARY: <one sentence>
```

`CHECK_RECORDS` has one line for each check you started through `kiro-check`, copied from its notice line (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`, "Reporting"). `RED phase` is `N/A` when the range holds only skeleton, tests-only, and non-behavioral tasks. `Test interfaces` is `N/A` as check 5.5 says. `Test rules` is `N/A` as check 5.6 says. `Quality gate` is the exit code of `kiro-quality check` as check 6.5 says; the new exclusion comments and the loosened settings it lists go under `FINDINGS` as `FYI`. `Existing behavior` is the exit code of `kiro-behavior final` as check 6.7 says; anything but `PASS` is `REJECTED`.
