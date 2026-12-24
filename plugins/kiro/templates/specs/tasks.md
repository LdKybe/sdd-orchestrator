# Implementation Plan

## Task Format Template

Use whichever pattern fits the work breakdown:

### Major task only
- [ ] {{NUMBER}}.{{PARALLEL_MARK}} {{TASK_DESCRIPTION}}
  - {{DETAIL_ITEM_1}} (Include details only when needed. If the task stands alone, omit bullet items.)
  - _Requirements: {{REQUIREMENT_IDS}}_

### Major + Sub-task structure
- [ ] {{MAJOR_NUMBER}}. {{MAJOR_TASK_SUMMARY}}
- [ ] {{MAJOR_NUMBER}}.{{SUB_NUMBER}}{{SUB_PARALLEL_MARK}} {{SUB_TASK_DESCRIPTION}}
  - {{DETAIL_ITEM_1}}
  - {{DETAIL_ITEM_2}}
  - {{OBSERVABLE_COMPLETION_ITEM}} (At least one detail item should state the observable completion condition for this task.)
  - _Boundary: {{COMPONENT_NAMES}}_ (Only for (P) tasks. Omit when scope is obvious.)
  - _Depends: {{TASK_IDS}}_ (Only for non-obvious cross-boundary dependencies. Most tasks omit this.)
  - _Interfaces: {{INTERFACE_NAMES}}_ (When the design has a `### Test Interfaces` table: the interfaces this task's tests go through; on a skeleton task, the interfaces it builds.)
  - _Requirements: {{REQUIREMENT_IDS}}_ (IDs only; do not add descriptions or parentheses.)
  - _Behavior check: {{WHAT_THE_NEXT_TASK_CANNOT_UNDO}}_ (Only on the task right before one that destroys or converts something git cannot bring back.)
  - _Lean baseline: <short SHA>_ (Lean targets only: written by the implementation skill under the task that takes in the model.)
  - _Conditions pending: <name, …>_ (Lean targets only: while a condition change waits for approval; replaced by `_Conditions approved: <name, …> @ <SHA>_` with the commit that holds the approved form; with more than one model, names are written `<model>.<name>`.)

> **Parallel marker**: Insert ` (P)` immediately after the task number for tasks that can be executed in parallel. Omit the marker when running in `--sequential` mode.
>
> **Optional test coverage**: When a sub-task is deferrable test work tied to acceptance criteria, mark the checkbox as `- [ ]*` and explain the referenced requirements in the detail bullets.
>
> **Interfaces**: names from the design's `### Test Interfaces` table, comma-separated. Tasks that add or change behavior and the skeleton task carry it; tasks that change no behavior, and tasks of a design with `No test interface`, omit it.
>
> **Behavior check**: the marked task is reviewed right after it is done, with any review setting, and the reviewer runs `kiro-behavior final` (the plugin's `rules/behavior.md`). The next task, the one that cannot be undone, starts only after that review passes. Write the start of the annotation in English exactly as shown.
>
> **Lean annotations**: for a spec that is a Lean target (the plugin's `rules/lean-model.md`), the implementation skill writes `_Lean baseline:_` under the task that takes in the model, and `_Conditions pending:_` / `_Conditions approved:_` under the task whose work changed a condition or a state definition. Write the start of each annotation in English exactly as shown.
