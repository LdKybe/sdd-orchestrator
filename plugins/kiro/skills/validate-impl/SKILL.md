---
name: validate-impl
description: Validate feature-level integration after all tasks are implemented. Checks cross-task consistency, full test suite, and overall spec coverage.
allowed-tools: Read, Write, Edit, Bash, Grep, Glob, Agent
argument-hint: <feature-name> [task-numbers]
---

# kiro:validate-impl Skill

Tasks are usually reviewed one at a time during implementation. This skill is the feature-level gate: it catches what only shows when the completed tasks are viewed together. Its main question is whether, taken together, they still respect the designed boundary seams and dependency direction.

It does not replace task-local review during `/kiro:impl`, and does not re-check individual task acceptance criteria, per-file reality (mock/stub detection), or single-task spec alignment.

The boundary terms run through the phases: discovery identifies `Boundary Candidates`, design fixes `Boundary Commitments`, tasks constrain execution with `_Boundary:_`, and this validation looks for cross-task `Boundary Violations`.

## Rules that always hold

- **`GO` only when every check passed.** A concrete failure is `NO-GO`. A mandatory validation that could not be completed (no canonical test command, no trustworthy smoke command, runtime environment unavailable) is `MANUAL_VERIFY_REQUIRED`, never `GO`: an unverified feature reported as GO is treated as finished by everything downstream.
- **Boundary integrity over convenience.** A feature that only works by smearing responsibilities across boundaries is not `GO`, even when the tests pass.
- Before returning `GO`, apply the `kiro:verify-completion` protocol to the feature-level claim, with evidence about the current content for the full suite, runtime liveness, coverage, integration, design alignment, existing behavior, and blocked-task status. Tests alone are not enough.
- **Checks run through `kiro-check`** (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`), with `--role 最終検証者 --spec <feature>`: the full test suite, lint, builds, the smoke command, `lean/check`, the differential tests, and the quality gate. That file says when to add `--fresh` and when a recorded result does; follow it, and take no recorded result where it says to run. `kiro-behavior` is started directly, as D.8 says.
- **What needs judgment is your own work.** Checks E to H, and the reading of D.8, compare the implementation with the requirements and the design. No record and no other role's result stands for them.
- `NO-GO` carries `REMEDIATION` that names the exact issue and what has to change; vague feedback cannot be acted on.
- A failure owned upstream is not folded into local remediation for this feature (step 4).
- `spec.json` is changed only in step 5, only on `GO` with every task done.
- If `spec.json`, `requirements.md`, or `design.md` is missing, stop and say which. If no `[x]` task is found, report "No implementations detected". A `small` spec needs `spec.json` and `requirements.md`, and its completed work is the item `small` of `implementation.md` (see "A `small` spec" below).
- Report in the language set in `spec.json`.

## Steps

### 1. Detect the validation target

- **No arguments**: look through the conversation for `/kiro:impl` invocations and scan `.kiro/specs/` for features with completed tasks `[x]` (for a `small` spec, the item `- [x] small:` of `implementation.md`); report what was detected (for example "user-auth: 1.1, 1.2, 1.3").
- **Feature only**: that feature, with all completed tasks `[x]` in `.kiro/specs/{feature}/tasks.md`.
- **Feature and tasks** (for example `user-auth 1.1,1.2`): only those tasks.

### 2. Gather context

Reuse what the conversation already holds and load only what is missing, for each detected feature:
- `.kiro/specs/<feature>/spec.json`, `requirements.md`, `design.md`, and `tasks.md` (task list and `## Implementation Notes`)
- Steering: `product.md`, `tech.md`, `structure.md`; other steering files only when they bear on the validated boundaries, runtime prerequisites, integrations, domain rules, security or performance constraints, or team conventions that affect the GO/NO-GO call
- Skills the user asked for, and local skills or playbooks relevant to the feature's domain (design, accessibility, UX); read only the guidance you need

**A `small` spec** (`change_size: small` in `spec.json`; `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`) has `requirements.md`, `brief.md` when discovery wrote one, and `implementation.md` in place of `design.md` and `tasks.md`. Its implementation is the item `small`: when the item is `- [x] small:`, validate the whole change; when it is not, report "No implementations detected" and leave `phase` as it is. Its feature files are the files touched by this feature's commits that carry `Task: small` (`git log -E --all-match --grep '^Task: small$' --grep '^(feat|fix)\(<feature>\): '`). The checks below say how each applies to it.

**A switched spec** (`implementation.md` exists and `change_size` is `standard` or `large`) was started as `small`: the files touched by its `Task: small` commits (found the same way) are feature files too, alongside those of its tasks.

**Discover the canonical validation commands**:
- Read `.kiro/settings/checks.yaml` first when the project has one: its checks are the project's validation commands, by name, and its comments (or the project's own instructions) say which of them make up the full test suite.
- For what it does not name, inspect repository-local sources of truth in this order: project scripts/manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, app manifests), task runners (`Makefile`, `justfile`), CI/workflow files, existing e2e/integration configs, then `README*`.
- Derive the feature-level set: `TEST_COMMANDS`, `BUILD_COMMANDS`, and `SMOKE_COMMANDS`. Prefer commands the repo's automation already uses over ad hoc shell pipelines.
- For `SMOKE_COMMANDS`, choose the lightest trustworthy runtime-liveness check for the app shape (root URL load, Electron launch, CLI `--help`, service health endpoint, an existing mobile simulator/e2e harness). Among several candidates, take the one with the smallest setup cost that still exercises the real built artifact.

**When the default branch was merged in after the verification passed** ("After the verification passed" in `${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`), validate again: go through every check of step 3, and start every command. Which of them take `--fresh` then is the row for this case in `check-records.md` and the rules under its table; the full test suite takes none, except where they say so. The checks whose input the merge changed run again, and the others return their records, except those that file has you run every time. Do the judgment checks (E to H) in full, over the whole feature, as in any validation: the merge reduces only which commands run again, not what you read. Do D.8 as it says.

### 3. Validate

**Who runs the checks.** These validation dimensions are independent of each other, so each can go to a subagent via the Agent tool; they run in parallel, and the bulky output (test logs, file-by-file comparison) stays out of the context where you make the GO/NO-GO call:
- **Test execution**: run the complete test suite, report pass/fail with details
- **Requirements coverage**: build the requirements → implementation matrix, report gaps
- **Design alignment**: verify the implementation against the sections `design.md` contains, report drift and dependency violations
- **Cross-task integration**: verify data flows, API contracts, shared-state consistency

Decide the decomposition from the feature's scope: split a dimension over several subagents, merge dimensions into one, or run a dimension yourself without a subagent. Every check in the list below is still run by someone; a check that belongs to no dispatched dimension is yours. For a simple feature (few tasks, small scope), run the checks yourself; dispatch would cost more than it saves. Give each subagent the spec paths, the feature's files or change range, the checks of its dimension from the list below, and the commands it needs in the form `kiro-check run --role 最終検証者 --spec <feature> …`; ask for a structured findings summary (what was checked, what failed, with evidence, and the notice line of `kiro-check` for each command). The GO/NO-GO synthesis, the report, and step 5 stay with you.

If the implementation run skipped task-local review (for example `--review none`), look harder for obvious task-level gaps that surface during these checks, and say in the report that review coverage was reduced.

#### Mechanical checks (run commands, use the results)

Command output is the primary signal.

**A. Full Test Suite**
- Run the canonical full-test command through `kiro-check` and use the exit code. The first time in this verification, run it yourself: add `--fresh`, whatever records other roles left (the exception is the merge after the verification passed, step 2). When the full suite is made of several checks, that goes for each of them.
- Tests fail → NO-GO. No judgment needed.
- The canonical test command cannot be identified → `MANUAL_VERIFY_REQUIRED`; explain which command is missing.

**B. Residual TBD/TODO/FIXME**
- Run: `grep -rn "TBD\|TODO\|FIXME\|HACK\|XXX" <files-in-feature-boundary>`
- Matches introduced by this feature → Warning

**C. Residual Hardcoded Secrets**
- Run: `grep -rn "password\s*=\|api_key\s*=\|secret\s*=\|token\s*=" <files-in-feature-boundary>` (case-insensitive)
- Matches that are not environment variable references → Critical

**D. Runtime Liveness (Smoke Boot)**
- Run, through `kiro-check` (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md` says how a check that starts what was built is run), the canonical smoke command that proves the built artifact starts and reaches its first usable state. Examples: open the root URL in a headless browser and require zero boot-time console errors; launch Electron and wait for the main-process ready signal and the first renderer load; run a CLI with `--help`; start a service and hit its health endpoint.
- When the smoke command starts something a build made, build it first; `check-records.md` says when the build needs `--fresh`.
- A runtime crash, unhandled exception, module-load failure, native ABI mismatch, or missing required env/config at boot → NO-GO.
- No trustworthy smoke command, or the required runtime environment is unavailable → `MANUAL_VERIFY_REQUIRED`

**D.5 Lean Model** (only for a spec whose `lean_target` in `spec.json` is true; `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`, "Review and validation")
- Run `lean/check` through `kiro-check`. Only exit code 0 passes. Exit 1 → NO-GO. Exit 2 (the sandboxed comparison did not run) is not a pass → `MANUAL_VERIFY_REQUIRED`, naming the checks that could not run and why.
- Run the feature's differential tests through `kiro-check`; a failure → NO-GO.
- When the spec has a `design.md`, run `lean/formulas check <design.md>`; a non-zero exit → NO-GO.
- Every condition in the `unproved.txt` of each model named in `lean_models` has an alternative test, and it passes; a missing or failing one → NO-GO.
- The report names each of these that failed.

**D.7 Quality Gate** (`${CLAUDE_PLUGIN_ROOT}/rules/quality-gate.md`)
The result of this check is the exit code of `kiro-quality check`. You copy it; you do not recount the result or restate the verdict.
- Confirm that the command exists: `command -v kiro-quality`. If it does not, the plugin is older than this check → `MANUAL_VERIFY_REQUIRED`, saying so.
- Decide the base commit:
  1. `S` = the start of the spec: `baseline_start` in `spec.json`; for a spec without it, the parent of the oldest `feat` or `fix` commit of this feature.
  2. `M` = `git merge-base HEAD <default branch>`, where the default branch is the one `origin/HEAD` points to (`git symbolic-ref --short refs/remotes/origin/HEAD`).
  3. If `M` differs from `git rev-parse HEAD` and `git merge-base --is-ancestor <S> <M>` exits 0, the base is `M` (the default branch was merged in after the spec started; the lines it brought in belong to other specs). Otherwise the base is `S`.
- At the top of the project, run `kiro-quality check --phase final --base <base>` through `kiro-check`. Keep the JSON it writes to standard output.
- Copy the exit code. 0 → pass. 1 → NO-GO, naming `reasons`. 2 → `MANUAL_VERIFY_REQUIRED`, naming `error`. An exit code other than 0 is never a pass: do not return `GO` because the reasons look harmless, and do not call a failure acceptable.
- Copy from the JSON into the report: for each target, the status and the numbers of each measurement (`MECHANICAL_RESULTS`); every entry of `exclusions` (`- QUALITY_EXCLUSIONS:`); every entry of `loosened` (`- QUALITY_LOOSENED:`).
- In `REMEDIATION`, point at `quality-gate.md` ("When the gate fails"): add tests, split a function by responsibility, never lower a threshold to pass, and exclude only what no test can notice, with the reason written.

**D.75 Narrowed Input Ranges** (only when `.kiro/settings/checks.yaml` exists; otherwise `N/A`)
- Run `kiro-check narrowed --base <base>` with the base commit of D.7, and copy its output into `- CHECK_NARROWED:`. It lists the changes to the settings that let a recorded result stand for more. They are reported, and are not a failure by themselves.
- Exit code 2 (the settings of one of the two sides cannot be read) → `MANUAL_VERIFY_REQUIRED`, naming the reason.

**D.8 Existing Behavior** (only for a spec whose `spec.json` has `"behavior_check": true`; `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`)
This check looks for existing behavior that is gone and that the approved requirements do not remove. Its result is two exit codes and the reading of another AI. When the validation covers only some of the tasks, it is `N/A`: it needs the whole change.
- Confirm that the command exists: `command -v kiro-behavior`. If it does not, the plugin is older than this check → `MANUAL_VERIFY_REQUIRED`, saying so.
- Do the procedure "`tests`, commit, `final`: one procedure" of `behavior.md` yourself: run `kiro-behavior tests <feature>` in the background and wait for its end (it can take more than 10 minutes), commit the record `.kiro/specs/<feature>/behavior-tests.json` alone as `docs(<feature>): 前の版のテストの結果`, then run `kiro-behavior final <feature>`. Do not use a record that is already there, whoever wrote it. When a commit after that changes the source, do it again.
- Copy both exit codes. `tests`: 0, or 2 → `MANUAL_VERIFY_REQUIRED`, naming the reason. `final`: 0 → go on. 1 → NO-GO, naming each thing without an account. 2 → `MANUAL_VERIFY_REQUIRED`, naming the reason. Do not return `GO` because a loss looks harmless; you do not write accounts yourself.
- **Have another AI read**, after `final` exits 0: launch one fresh subagent and give it what "The second AI" → "At the final validation" in `behavior.md` lists: the user's words, the settled answers, `behavior.md`, the complete output of `final`, and the range of commits, with 1 to 8 of "What the check cannot see" as the places to look. Give it no expectation of the result. This reading is not yours, even when you did not implement. If you cannot launch a subagent, ask your caller to have it done, and return `MANUAL_VERIFY_REQUIRED` until it is.
- For each thing it returns as `FALSE`, `GONE`, or not covered by its item, look at the source it names. Existing behavior that is gone and that no item of `## Behavior Removals` covers → NO-GO; one is enough. Name the behavior, as the user sees it, with the file and line before and after, in `REMEDIATION`: bring it back, or ask the user. When the reader and you disagree, it stays a finding.
- Copy into the report: the two exit codes, how many old tests ran and how many failed, what the reader returned, and, when the settings say that the old tests cannot be run or leave some out, that they were not checked and why.

#### Judgment checks (read code, compare to the spec)

**E. Cross-Task Integration**

This check compares tasks with each other; a `small` spec is one change with no tasks, so for it this check has nothing to compare.
- Identify where tasks share interfaces, data models, or API contracts.
- Verify that Task A's output format matches Task B's expected input.
- Check for conflicting assumptions between tasks (naming conventions, error codes, data shapes).
- Verify that shared state (database schemas, config, environment) is consistent across tasks.
- Verify that integration happens at the intended seams, not by leaking one boundary's behavior into another.

**F. Requirements Coverage Gaps**
- For a `small` spec: map every acceptance criterion of `requirements.md` to the code that implements it and to a test or check that exercises it; a criterion without either is a gap.
- Map every requirement section to at least one completed task.
- Identify requirements that no single task fully covers (cross-cutting requirements).
- Identify requirements partially covered by several tasks but fully by none.
- Use the original section numbering of `requirements.md`. Do not invent `REQ-*` aliases; they cannot be traced back.

**G. Design End-to-End Alignment**

Compare the implementation with each section `design.md` contains. A `small` spec has no design: the checks of this section G do not apply to it, and every `- DESIGN:` line of its report is `N/A`. G.5, G.6, and G.7 still apply to it, each as its own `small` case says. A `standard` design leaves out the sections the change did not need (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`): a section the design does not have is not checked, and its absence is never a reason for `NO-GO`. A spec whose `spec.json` has no `change_size` was designed before specs had a size: it is checked as before, on the File Structure Plan and on the component graph, integration patterns, and dependency direction.
- Verify that the File Structure Plan matches the actual file layout.
- With a recorded size: verify that what was built follows each entry of `Design Decisions`; a decision silently replaced by another approach is drift.
- With a recorded size: verify that each `Testing Strategy` item has a test or check that exists and passes.
- Where the design has the sections: verify that the overall component graph matches `design.md`; check that the integration patterns (event flow, API boundaries, dependency injection) work as designed; verify that dependency direction follows the design's architecture (no upward imports).
- Identify architectural drift from the original design.
- Use the original section numbering of `design.md`.

**G.5 Boundary Audit**
- Compare the completed work against the design's `Boundary Commitments`, `Out of Boundary`, `Allowed Dependencies`, and `Revalidation Triggers`. For a `small` spec, compare the feature files against the brief's `Scope` and `Out of Boundary` (or the requirements' `Boundary Context` when there is no brief).
- Identify cross-task spillover, where one area quietly absorbed another boundary's responsibility.
- Identify downstream-specific workarounds embedded upstream "to make integration easier".
- Identify hidden dependencies or shared ownership the design did not declare.
- If a revalidation trigger fired, verify that the affected adjacent specs or integration points were actually re-checked.

**G.6 Tests Through Interfaces**

The spec's tests are written against the interfaces it lists, so that they stay valid when the code behind an interface is restructured.
- The list is the `### Test Interfaces` section of `design.md`. For a `small` spec it is the `## Test Interfaces` section of `implementation.md`. For a switched spec it is the design's table, and only the tests of its `Task: small` commits are checked against `implementation.md`.
- Take the tests added or changed by this feature's commits (`git log -E --grep '^(feat|fix)\(<feature>\): '`, and the files those commits touch). Tests that existed before and were not touched are outside this check, even when they call internal functions.
- Each of those tests calls only the listed interfaces: read what it imports, calls, and patches. What it may replace is checked by G.7.
- A test that imports or calls an internal function, or reads or writes internal state → NO-GO; name the test and what it calls.
- Test helpers and fixtures, and the Lean oracle a differential test calls, are not internal functions of the feature; what a helper calls is checked as if the test called it.
- `N/A` when the list is `No test interface: <reason>` (or the design, or for `Task: small` commits the `implementation.md`, was written before designs and implementation records had the section), or when the feature added and changed no tests.

**G.7 Test Rules**

The spec's tests follow `${CLAUDE_PLUGIN_ROOT}/rules/test-rules.md`, so that they do not wait for real time, do not cross a boundary for real beyond the few marked checks, and check behavior.
- Take the same tests as G.6: those added or changed by this feature's commits. Tests that existed before and were not touched are outside this check.
- Read each of them against every section of `test-rules.md`: no sleep and no polling loop that sleeps (a wait for a completion signal with a limit is fine); time checked with a fake clock, with a short real timeout only in the test that stops a stuck process; the entry point is the outermost function of the feature (or of a shared module, not used as a way into a feature); the test replaces only the boundaries of the list and nothing that runs inside the process, and calls a Lean oracle for real; a test that crosses a boundary for real is one the list's `Real check` names (or the stuck-process test) and carries the mark `boundary`, and a Lean differential test does not; none of the tests the file says not to write (always skipped, timing comparison, reading source text, fixing the text of skills or rules).
- The list of boundaries is the `### Test Boundaries` section of `design.md`. For a `small` spec it is the `## Test Boundaries` section of `implementation.md`. For a switched spec it is the design's table, and only the tests of its `Task: small` commits are checked against `implementation.md`. For a design or record without the section, it is the four kinds of boundary (starting another process, writing a file, the network and HTTP ports, the clock).
- A test that breaks a rule → NO-GO; name the test and the rule it breaks.
- `N/A` when the feature added and changed no tests.

**H. Blocked Tasks & Implementation Notes**
- For any task still marked `_Blocked:_`, report why and assess the impact on feature completeness. For a `small` spec, the item `small` and its annotations.
- Review `## Implementation Notes` in tasks.md (for a `small` spec, in `implementation.md`) for cross-cutting insights that need attention.

### 4. Report

Classify each concrete failure by ownership before writing remediation:
- `LOCAL`: the defect belongs to the feature being validated
- `UPSTREAM`: the root cause belongs to a dependency, foundation, shared platform, or earlier spec
- `UNCLEAR`: ownership cannot be established from the available evidence

For `UPSTREAM`, name the owning upstream spec and say which dependent specs should be revalidated after the upstream fix lands. A local patch here would leave the cause in place for every other dependent.

Report in this form:

```
## Validation Report
- DECISION: GO | NO-GO | MANUAL_VERIFY_REQUIRED
- MECHANICAL_RESULTS:
  - Tests: PASS | FAIL (command and exit code)
  - TBD/TODO grep: CLEAN | <count> matches
  - Secrets grep: CLEAN | <count> matches
  - Smoke boot: PASS | FAIL | MANUAL_REQUIRED
  - Lean model: PASS | FAIL | MANUAL_REQUIRED | N/A (lean/check exit code, differential tests, formulas check, alternative tests)
  - Quality gate: PASS | FAIL | MANUAL_REQUIRED (exit code and reasons; per target, the status and numbers of each measurement)
- CHECK_RECORDS:
  - <check>: 自分で走らせた(<exit code>) | 記録の結果(<role that made the record>、<when it started>、<exit code>)
- CHECK_NARROWED: <the output of `kiro-check narrowed --base <base>` | N/A>
- INTEGRATION:
  - Cross-task contracts: <status>
  - Shared state consistency: <status>
  - Boundary audit: <status>
- COVERAGE:
  - Requirements mapped: <X/Y sections covered>
  - Coverage gaps: <list of uncovered requirement sections>
- DESIGN:
  - Architecture drift: <findings | N/A>
  - Dependency direction: <violations if any | N/A>
  - File Structure Plan vs actual: <match/mismatch>
  - Design Decisions vs built: <followed/deviations | N/A>
- TEST_INTERFACES: ONLY | <tests that call internals> | N/A
- TEST_RULES: FOLLOWED | <tests and the rule each breaks> | N/A
- BEHAVIOR: PASS | FAIL | MANUAL_REQUIRED | N/A (`tests` exit <code>, `final` exit <code>; old tests: <n> run, <n> failed, <n> not checked and why; second AI: <nothing left | each behavior that is gone or account that is false>)
- QUALITY_EXCLUSIONS: <each new exclusion comment as `<file>:<line> <marker> (<kind>): <reason | no reason>` | none>
- QUALITY_LOOSENED: <each loosened setting as `<key>: <old> → <new>` | none>
- OWNERSHIP: LOCAL | UPSTREAM | UNCLEAR
- UPSTREAM_SPEC: <feature-name | N/A>
- BLOCKED_TASKS: <list and impact assessment>
- LEAN_CONDITIONS: <for a Lean target: each condition as `<model>.<name>: <first line of its explanation>`, and where to read them (`lean/Models/<model>/Statements.lean`, the design's `## Lean Model`) | N/A>
- REMEDIATION: <if NO-GO: specific, actionable steps to fix each issue>
```

`- CHECK_RECORDS:` has one line for each check started in this verification, by you or by a subagent, copied from the notice line of `kiro-check` (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`, "Reporting"). The checks of the full test suite are `自分で走らせた`, except after a merge as step 2 says.

`- BEHAVIOR:` says what was checked, not more: it does not show that no behavior changed ("What the check cannot see" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`). `N/A` is for a spec that does not take part and for a validation of some of the tasks.

Under `- DESIGN:`, a line is `N/A` when the design does not have its section or its check does not apply to the spec.

For a Lean target, `- LEAN_CONDITIONS:` lists every condition of each model named in `lean_models`, so that the completion report carries them: the user does not approve the conditions during design or implementation, and reads them here (`${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`).

### 5. Record completion in spec.json (GO only)

No other skill moves `phase` past `tasks-generated`, so without this step a finished spec keeps reporting `tasks-generated`.

Only when the decision is `GO` and every task in `tasks.md` is `- [x]` (for a `small` spec, the item `- [x] small:` of `implementation.md`):
- In `.kiro/specs/<feature>/spec.json`, set `phase` to `"implementation-complete"` and `updated_at` to the current UTC timestamp (ISO 8601). Change nothing else in the file.
- Say in the report that `phase` was updated.
- For a spec with `"behavior_check": true`, a hook runs `kiro-behavior final` before this write and before the commit, and refuses it unless the check exits 0. When it refuses, the decision was not `GO`: read what it says and go back to D.8. Do not write the record in another way.

On `NO-GO` or `MANUAL_VERIFY_REQUIRED`, or when the validation covered only some of the tasks, `phase` stays as it is. If `phase` is already `implementation-complete`, leave the file untouched.

## Next steps

- **GO**: the feature is validated end-to-end and ready for deployment or the next feature; `spec.json` now has `phase: "implementation-complete"`. Reflecting the spec into the current requirements and design of its features, and archiving it, is `/kiro:reflect {feature}`.
- **NO-GO**: address the issues listed in REMEDIATION, re-run `/kiro:impl {feature} [tasks]` for targeted fixes, then validate again with `/kiro:validate-impl {feature}`.
- **MANUAL_VERIFY_REQUIRED**: the feature is not complete. Give the exact missing validation step or environment prerequisite.
