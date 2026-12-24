# Task Generation Rules

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

How tasks in `tasks.md` are written, ordered, and checked. The format lines here are read by the implementation flow and by tools, so keep them exactly.

## Principles

### What a task says
A task describes the functional work and its outcome in natural language: the capability, the behavior, the domain concept. File paths, function names, types, and API contracts live in `design.md`; repeating them in tasks creates a second copy that drifts.

Tasks cover what is done in code: implementation, tests (through the design's test interfaces, and the marked real checks of its test boundaries), and technical setup (infrastructure, configuration). Deployment, documentation, user testing, and business activities are outside `tasks.md`.

### Task Ordering Principle
Order implies dependency: task N depends on every task before it. Tasks follow this phase order:
1. **Foundation**: environment setup, test infrastructure, shared utilities, database schema, configuration
2. **Skeleton**: the new and extended interfaces of the design, returning fixed values and wired end to end (see Skeleton task; only when the design has such interfaces)
3. **Core**: the feature itself, built behind the interfaces the skeleton connected (parallel-capable tasks sit here)
4. **Integration**: connections the skeleton did not make: wiring to other features, external systems, and components outside the interface list
5. **Validation**: tests that cross the finished behaviors through the design's test interfaces, and regression checks (the edge cases of one behavior are tested in the task that builds it)

Setup placed early keeps later tasks from being blocked. The skeleton connects the interfaces before any behavior exists, so each Core task fills in behavior behind an interface that is already reachable from the outside, and no code is left orphaned; integration tasks wire whatever the skeleton does not cover. Tasks respect the boundaries of `design.md`: its Boundary Commitments and File Structure Plan, and the Architecture Pattern & Boundary Map and interface contracts when the design has them.

### Skeleton task
The skeleton task (a tracer-bullet task) builds every interface whose `Status` is `New` or `Extended` in the design's `### Test Interfaces` table so that it returns its `Fixed value`, and wires them to each other as `Calls` says. Later tasks write their tests against these interfaces and watch them fail on the fixed values before implementing.
- **When**: the table has at least one `New` or `Extended` interface. A design whose interfaces are all `Existing`, or that has no table (`No test interface: <reason>`, or a design written before designs had the section), gets no skeleton task.
- **Where**: after the Foundation tasks when there are any, and before every Core task. It is the first task only when nothing has to be set up before the interfaces can run.
- **What it contains**: the interfaces in their designed shape, each returning its fixed value (an `Extended` interface only when the added input, option, or path is used; `passes on <interface>` returns what the inner interface gives), and the wiring between them. No real implementation: no rule, calculation, persistence, or validation behind an interface belongs here, and neither do tests. Say in the task description that it builds the interfaces with fixed values and implements nothing behind them.
- **Completion condition**: the fixed value is visible from the outermost interface when it is actually run: on the screen when the feature has one, otherwise in the response or output of the outermost API, command, or function.
- **Size**: normally one sub-task that crosses the boundaries the interfaces live in. When it does not fit in 1–3 hours, split it from the outermost interface inward, so that after each sub-task the outermost interface still runs and shows a fixed value.

### Tests
A test that verifies a behavior is written in the task that builds that behavior, before its implementation; it is not split off into a later task. A task that only writes tests is allowed in three cases: the Lean differential tests and alternative tests (A Lean target, below), tests in the Validation phase that cross behaviors already built, and optional test tasks (`- [ ]*`).

The real check of a boundary (`Real check` in the design's `### Test Boundaries`) is written in the task that builds the code crossing that boundary, carries the mark `boundary`, and is kept to the fewest the design names. No task adds end-to-end tests that run real processes or ports beyond those. Tests follow the plugin's `rules/test-rules.md`.

### Existing behavior
A task removes only what the requirements list under `## Behavior Removals`, and says which item (`D-1`). Do not write a task that deletes "what is no longer used" or its tests in general terms: name what goes. What the requirements do not list stays (the plugin's `rules/behavior.md`).

When the design names work that destroys or converts something git cannot bring back, such as stored data:
- Put that work alone into one task, after every other task of the plan. Nothing else goes into it.
- Mark the task right before it with `_Behavior check: <what cannot be brought back by the next task>_`. That task is reviewed as soon as it is done, with the check of existing behavior, and the destroying task does not start until it passes.
- A plan without such work carries no mark.

### Dependencies
Ordering covers most dependencies. Write `_Depends: 1.2, 2.3_` (beside `_Requirements:_`) only when the dependency is not obvious from order: a task in another major-task group, or a `(P)` task that still needs specific prior work.

### Boundary
Each task declares the part of the design it touches, in the units `design.md` gives. When the design defines components, the unit is the component name: `_Boundary: AuthService_` or `_Boundary: API Layer, UserRepository_`. When it does not (a `standard` design often has no component section; see the plugin's `rules/change-size.md`), the unit is an entry of the File Structure Plan, a file or a directory: `_Boundary: src/report/format.py_`. The annotation points at the design's unit; the task description still says what the work is, not where the code goes. The implementer and the reviewer read it as what to touch and what to leave alone. It is required on `(P)` tasks, where it is also the evidence of parallel safety. Omit it only on a sequential task whose scope is obvious from its description.

An executable task stays inside one responsibility boundary. Work that must cross boundaries becomes the skeleton task or an explicit integration task, so cross-boundary coordination is never hidden inside a task that looks local.

### Size
A sub-task is about 1–3 hours of work with 3–10 detail bullets. A major task has as many sub-tasks as its content needs; group by cohesion, not by a target count.

### Requirements mapping
Each task's detail section ends with `_Requirements: X.X, Y.Y_`: numeric requirement IDs only, comma-separated, with no descriptive text, parentheses, or translations. IDs are `N.M`, where `N` is the requirement number in `requirements.md` and `M` the criterion within it. Cross-cutting tasks list every relevant ID. If `requirements.md` has requirements without numeric IDs, stop and have it corrected first. A design reference may be added when it helps (`_Contracts: AuthService API_`).

### Interfaces
When the design has a `### Test Interfaces` table, a task that adds or changes behavior carries `_Interfaces: <names>_`: the interfaces of the table that its tests go through. On a skeleton task it lists the interfaces the task builds. Like `_Contracts:_`, it is a reference to a unit of the design, written with the names the table uses; it is not a copy of the contract. The implementer writes the task's tests against these interfaces only, and the reviewer compares the tests in the diff with them.

### Observable completion
Every executable sub-task has at least one detail bullet that answers "what will be true when this task is done?": a deliverable, runtime behavior, persisted state, UI state, endpoint behavior, test result, or integration outcome. "Implement support" or "handle logic" alone does not say that. Keep it in the task body; add no extra bookkeeping fields.

### A Lean target
For a spec whose `lean_target` is true (the plugin's `rules/lean-model.md`), the plan also has these tasks.
- **Taking in the model** comes first among the Lean tasks, in Foundation: run `lean/check` and `lean/formulas check` on the model written and committed during design. It commits nothing. The implementation skill writes `_Lean baseline:_` under this task with `HEAD` at the start of implementation.
- **A differential test for each operation** of the model. Each task writes the tests only (the entry they call, `Oracle.lean`, was written during design), and its detail bullets require that the test drives the implementation through the same code path as the user's action, that its generated inputs reach every kind of result the model returns, and that it fails, not skips, where Lean is not available.
- **An alternative test for each condition in `unproved.txt`**, checking that condition by other means.
- **A helper that runs a model from the tests**, when the implementation language has none, placed before the differential tests.

### Optional test tasks
`- [ ]*` marks a purely test-oriented follow-up as optional. Use it only when the design already guarantees functional coverage, MVP speed is the priority, and the sub-task's bullets reference acceptance criteria from `requirements.md`. Implementation work and integration-critical verification are never optional.

## Task Plan Review Gate

Run this on the draft before `tasks.md` is written. Repair task-plan-local issues and run it again, however many passes it takes; an issue that can be repaired in the draft never stops the plan. Stop only for an issue that cannot be closed without changing requirements or design: escalate it as a spec gap. When two passes in a row find no fewer issues than the fewest of the earlier passes, look at what remains: escalate any spec gap among them; otherwise go on to the independent review, whose rounds settle the rest.

**Coverage**
- Every requirement ID from `requirements.md` appears in at least one task. An intentionally deferred requirement is documented with its rationale.
- Every design component, interface/contract, integration point, runtime prerequisite, and validation concern from `design.md` is represented by at least one task.
- When the design has a `### Test Interfaces` table: every `New` and `Extended` interface is built by a skeleton task that comes before the Core tasks; no skeleton task contains real implementation or tests; every task that adds or changes behavior has `_Interfaces:_` naming interfaces of the table, and writes its own tests.
- For a Lean target, every operation of the model has a differential-test task, every condition in `unproved.txt` has an alternative-test task, and the model is taken in by a task before them.
- For a spec with a recorded change size (`change_size` in `spec.json`), so is every file in the File Structure Plan, every Design Decision that constrains the implementation, and every Testing Strategy item. A `standard` design may define no components, and then these are what coverage is checked against.
- A design is not sent back for a section it does not have: a `standard` design leaves out the sections the change does not need. Send it back when task boundaries cannot be drawn from its Boundary Commitments and File Structure Plan (together with its Design Decisions and Testing Strategy, which every design with a recorded size has): stop without writing `tasks.md` and return to design.
- No task removes behavior that `## Behavior Removals` does not list. Work that the design says git cannot undo is in one task of its own after the others, and the task right before it carries `_Behavior check:_`.
- If coverage cannot be added cleanly because requirements or design are ambiguous, contradictory, or underspecified, stop and return to that phase. Do not paper over the gap in `tasks.md`.

**Executability**
- Every sub-task is executable as written (about 1–3 hours), produces a verifiable deliverable, and states its observable completion condition.
- Split tasks that combine several independently verifiable outcomes, or several responsibility boundaries without being the skeleton task or an explicit integration task.
- Merge tasks that are too small, bookkeeping-only, or not meaningful units of execution.
- Make implicit prerequisites explicit as preceding tasks.
- If many tasks need broad `_Boundary:_` scopes or repeated cross-boundary coordination, stop and return to design or roadmap decomposition.
- `_Boundary:_` is present on every `(P)` task and, as a rule, on the other executable tasks.
- After edits, re-check `_Depends:_`, `_Boundary:_`, and `(P)` so concurrency claims still match the design boundaries and the dependency graph.

## Format

### Hierarchy and numbering
- Two levels only: major tasks (`1.`, `2.`) and sub-tasks (`1.1`, `1.2`); no `1.1.1`.
- Major numbers increment without repeats; sub-task numbers restart under each major task.
- A major task with a single actionable item is collapsed: promote the sub-task to the major level.
- A major task that is only a container keeps its description short and does not repeat the details of its sub-tasks.

### Parallel markers
Parallel analysis is on unless `--sequential` is given. The conditions and the marking rules are in `tasks-parallel-analysis.md`.

### Checkbox format
```markdown
- [ ] 1. Foundation: environment and test infrastructure setup
- [ ] 1.1 Sub-task description
  - Detail item 1
  - Detail item 2
  - Observable completion condition
  - _Requirements: X.X_

- [ ] 2. Skeleton: interfaces with fixed values, wired end to end
- [ ] 2.1 Sub-task description
  - The interfaces built, each returning its fixed value; no implementation behind them
  - Observable completion condition: the fixed value is visible from the outermost interface
  - _Boundary: API Layer, AuthService_
  - _Interfaces: POST /auth/login, AuthService.login_
  - _Requirements: Y.Y, Z.Z_

- [ ] 3. Core feature A
- [ ] 3.1 (P) Sub-task description
  - Detail items...
  - Observable completion condition
  - _Boundary: API Layer_
  - _Interfaces: POST /auth/login_
  - _Requirements: Y.Y_

- [ ] 3.2 (P) Sub-task description
  - Detail items...
  - Observable completion condition
  - _Boundary: AuthService_
  - _Interfaces: AuthService.login_
  - _Requirements: Z.Z_

- [ ] 4. Integration and wiring
- [ ] 4.1 Sub-task description
  - Detail items...
  - Observable completion condition
  - _Depends: 3.1, 3.2_
  - _Requirements: W.W_
```
