---
name: verify-completion
description: Verify completion and success claims with evidence about the current content. Use before claiming a task is complete, a fix works, tests pass, or a feature is ready for GO.
allowed-tools: Read, Bash, Grep, Glob
argument-hint: <claim-type> <claim>
---

# kiro:verify-completion

A gate against false completion claims. A task, fix, or feature is complete only when evidence about the current content supports the claim and covers its whole scope. That evidence is what the command `kiro-check` returned when you started the check now: either it ran the check, or it compared the input with the current content and returned a recorded result for the same input (`${CLAUDE_PLUGIN_ROOT}/rules/check-records.md`). Both count. An earlier run that no record stands for does not, even when you believe nothing changed since.

## When to Use

- Before saying a task is complete
- Before saying a bug is fixed
- Before saying tests pass
- Before moving to the next task in autonomous execution
- Before reporting `GO` from feature-level validation
- Before trusting another subagent's success report

It is not for early planning or speculative status updates.

## Inputs

- The exact claim to verify
- Claim type:
  - `TASK`
  - `FIX`
  - `TEST_OR_BUILD`
  - `FEATURE_GO`
- Validation commands discovered by the controller
- What `kiro-check` returned for each command: the output, the exit code, and the notice line (`kiro-check: …`) at the end of standard error
- Relevant task IDs, requirement IDs, and design refs where applicable
- For feature-level claims:
  - requirements coverage status
  - design alignment status
  - integration status
  - blocked task status

## Gate Function

1. Identify the exact claim.
2. Identify the exact command or checklist that proves that claim.
3. Require evidence about the current content: start the check through `kiro-check` now, as `${CLAUDE_PLUGIN_ROOT}/rules/check-records.md` says (it also says when a recorded result does not do and `--fresh` is needed), and read what it returns. A recorded result it returns is accepted; do not run the check again only because it was recorded. Never write or change a record yourself.
4. Check exit code, failure count, skipped scope, and missing coverage.
5. Reject claims that are broader than the evidence.
6. If mandatory validation cannot be completed, return `MANUAL_VERIFY_REQUIRED`.
7. Only then allow the claim.

## Claim-Specific Rules

### TASK
Require:
- task-local verification evidence
- no unresolved blocking findings from review
- evidence aligned with the task boundary

### FIX
Require:
- evidence that the original symptom is resolved
- no broader regressions in the relevant verification scope

### TEST_OR_BUILD
Require:
- actual command output
- exit code
- no inference from unrelated checks

### FEATURE_GO
Require:
- full test suite result
- runtime smoke boot result showing the built artifact reaches its first usable state
- requirements coverage assessment
- cross-task integration assessment
- design end-to-end alignment assessment
- blocked tasks assessment

A passing test suite alone is not enough for `FEATURE_GO`.

For a spec whose `lean_target` in `spec.json` is true (`${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`), `TASK` (for a task that changed a model folder or code the model describes) and `FEATURE_GO` also require the result of `lean/check` and of the feature's differential tests for the current content, as `kiro-check` returned them. Only exit code 0 of `lean/check` counts as passed.

For a `small` spec (`change_size: small`; `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`), which has no tasks or design, `FEATURE_GO` requires:
- full test suite result
- runtime smoke boot result
- every acceptance criterion of `requirements.md` mapped to its implementation and to a test or check
- the changed files staying inside the brief's `Scope` and clear of its `Out of Boundary` (or the requirements' `Boundary Context`)
- the item `small` of `implementation.md` checked and free of `_Blocked:_`

## Stop / Escalate

Return `MANUAL_VERIFY_REQUIRED` when:
- No canonical validation command is known
- The required environment is unavailable
- A mandatory manual verification step cannot be executed

Return `NOT_VERIFIED` when:
- The command failed
- Evidence is stale: it is not about the current content (no notice line of `kiro-check` for the claim, or the content changed after it; where `kiro-check` does not exist, no direct run on the current content)
- Evidence is partial
- The claim exceeds the evidence
- The feature still has unresolved blocked tasks or uncovered requirements

## Common Rationalizations

| Rationalization | Reality |
|---|---|
| “The subagent said it succeeded” | Reported success is not verification evidence. Start the check through `kiro-check`: when the input is the same, it returns the record, and that is evidence. |
| “Tests passed earlier” | Not evidence by itself: you cannot know nothing changed since. `kiro-check` can. Start the check through it, and it returns the recorded result when the input is the same, or runs the check. |
| “Build should be fine because lint passed” | Lint does not prove build success. |
| “Tests passed and build succeeded, so it must run” | Type erasure, module loading, native ABI, and boot-time config issues can still fail at runtime. |
| “The feature is done because all tasks are checked off” | `FEATURE_GO` also requires coverage, integration, and design alignment. |

## Output Format

Return exactly this block, in the language specified in `spec.json`, with one status: `VERIFIED`, `NOT_VERIFIED`, or `MANUAL_VERIFY_REQUIRED`.

```md
## Verification Result
- STATUS: VERIFIED | NOT_VERIFIED | MANUAL_VERIFY_REQUIRED
- CLAIM_TYPE: TASK | FIX | TEST_OR_BUILD | FEATURE_GO
- CLAIM: <exact claim>
- EVIDENCE: <command/checklist and result>
- GAPS: <scope/evidence mismatch or missing validation>
- NOTES: <next action if not verified>
```
