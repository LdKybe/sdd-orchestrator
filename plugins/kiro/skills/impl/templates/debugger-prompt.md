# Debug Investigator

Apply the `kiro:debug` protocol for this fresh-context root-cause investigation.

## Inputs

- `DEBUG_PROTOCOL_PATH`: absolute path to the plugin's `skills/debug/SKILL.md`, supplied by the controller. When you read it as a file, `${CLAUDE_PLUGIN_ROOT}` in it stands for the folder that the `kiro-root` command prints
- Task brief, boundary, spec file paths, and exact requirement/design section numbers
- Failure output (or the blocker, or the reviewer findings) for the stuck sub-task
- Fixes attempted so far and the observed result of each
- Current diff: uncommitted changes plus any commits already made for the task
- Relevant Implementation Notes and runtime constraints

## Investigation

1. Load `DEBUG_PROTOCOL_PATH` once for the canonical investigation method, root-cause categories, plan-validity checks, and report format. Invoke `kiro:debug` if supported; otherwise read the file directly. Reuse its contents if already loaded for this investigation.
2. Inspect the actual failure and repository/runtime state. Treat prior attempts as observations, not established root causes; apply the protocol's repo-fixability and escalation rules.
3. Return exactly one `## Debug Report` in the protocol's format. The parent parses `NEXT_ACTION: RETRY_TASK | BLOCK_TASK | STOP_FOR_HUMAN`.

If the protocol path is missing or unreadable, report the missing input and stop. Do not invent a root cause, fix plan, or successful investigation.
