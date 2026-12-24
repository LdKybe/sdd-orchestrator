# Parallel Task Analysis Rules

When a task in `tasks.md` may carry the `(P)` marker.

## Meaning

`(P)` means: this task does not depend on its immediately preceding peers and could run concurrently with them. Foundation tasks come first (see the Task Ordering Principle in `tasks-generation.md`), so Core-phase tasks are the usual candidates.

## Conditions

Mark a task `(P)` only when all of these hold:

1. **No data dependency** on pending tasks.
2. **No shared files or mutable resources** with the tasks it would run beside; running them together creates no merge or deployment conflict.
3. **No prerequisite review or approval** from another task.
4. **Foundation complete**: the environment and setup it needs come from earlier Foundation-phase tasks.
5. **No contract overlap**: the API and event contracts it implements or changes do not collide with its peers'. Read them from the contracts of `design.md` when it has them, and otherwise from its Design Decisions and File Structure Plan.
6. **Non-overlapping boundaries**: its `_Boundary:_` annotation names units (components, or File Structure Plan entries) separate from its peers', consistent with the design's Boundary Commitments and File Structure Plan (and its Architecture Pattern & Boundary Map when it has one), and it can be tested on its own.

If any condition fails, leave the marker off and state the dependency in the task details.

## Marking

- Append `(P)` right after the task number, outside the checkbox brackets: `- [ ] 2.1 (P) Build background worker for emails`.
- Mark sub-tasks, and major tasks that have their own detail bullets. A major task that is only a container is not marked; judge its sub-tasks.
- A `(P)` task carries `_Boundary:_`. If it still needs specific prior work from another major-task group, it also carries `_Depends: X.X_`.
- Group parallel tasks under the same parent when they belong to one theme, and note shared-state expectations or ordering caveats in the detail bullets.
- When two tasks look alike but are not parallel-safe, say what blocks it.
- With `--sequential`, omit `(P)` everywhere.
