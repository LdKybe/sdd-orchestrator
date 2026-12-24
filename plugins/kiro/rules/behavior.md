# Existing Behavior: Keep What the User Did Not Ask to Remove

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

A spec is a request to change what exists, not a rewrite of the whole specification. Behavior the spec does not mention stays. The `kiro:*` skills and agents point here for what counts as a reason to remove something, how a removal is recorded, and how the command `kiro-behavior` and a second AI look for behavior that disappeared unasked.

**Existing behavior** is what a user can see the project do before the spec starts, and every criterion of the current requirements (`.kiro/baseline/`). An internal rework that changes nothing a user can see is not a removal.

## What may remove existing behavior

- **Not mentioned means kept.** Existing behavior the spec's documents do not mention is kept, in the requirements, the design, the tasks, and the code. When in doubt, keep it.
- **Only two grounds remove it**: the user's own words (a request or an instruction the user wrote, quoted as written), or an answer (a question of the QA record whose status is `確定`). A summary an agent wrote (the brief's Scope, Approach, or Constraints, the design, a report from another agent) is not a ground. The words or the answer must ask for the removal of *that* behavior.
- **Four reasons are never a ground**, however sound they look:
  1. "It is tied to what the user wants removed in the implementation." Separate it and keep it.
  2. "There is a substitute for it", or "the feature that uses it is going away".
  3. "It cannot work in this environment anyway."
  4. "The design gets simpler without it."
- **A removal is not an assumption.** Never write a removal that neither the user's words nor an answer covers into a brief's scope, into the assumptions of the QA record, or anywhere else as something to go ahead with. An instruction to "go on without asking about what can be read from the request" does not cover removals.
- **The design and the tasks add no removal.** They remove only what the approved requirements list under `## Behavior Removals`. A removal that turns out to be needed while designing, planning, or implementing is a question to the user, not a decision of that phase.

### When it cannot be kept

If the user's request cannot be met without removing existing behavior, ask before removing it. Until the answer is settled, the behavior stays: do not remove it "for now", and do not write requirements, a design, or tasks that assume the removal.

Write the question into the QA record (the plugin's `rules/qa-record.md`):
- Say what the user will no longer be able to do, as the user sees it: the screen, the action, and what will happen instead. A name of a function, a tool, or a file does not tell the user what is lost.
- Say why it cannot be kept together with the request.
- Offer keeping it as a choice, with what keeping it costs.

Do not turn every candidate into a question: what can be kept is kept without asking.

An agent that may not write the QA record returns the question, with these facts, to its caller.

## Which specs take part

A spec takes part when its `spec.json` has `"behavior_check": true`. The init template writes it. A spec without it, and a spec already reflected into the baselines (`baseline_reflected`), is out of the check, and `kiro-behavior` says so and exits 0. The key, and `baseline_start`, are never changed afterwards: the check reads the history of `spec.json` and fails when they were. A spec started outside a git repository, or in one that had no commit yet, has no start to compare with, so it does not take part (`/kiro:spec-init` leaves the key out); the rules above hold there all the same, and the reports say that nothing was checked.

## Commit the approval

`final` compares with the documents as they were when the user approved the requirements: the last commit in which `approvals.requirements.approved` of `spec.json` became `true`. So whoever records the approval in a spec that takes part commits it at once, before the design and before the first change of the source: `spec.json`, `requirements.md`, `behavior.md` if there is one, `brief.md`, and `qa/`, by explicit path, as `docs(<feature>): requirements approved`. Without that commit `final` exits 2. Committed only together with the implementation, a later change of the documents would look approved.

## The records

### `## 利用者の言葉` in `brief.md`

What the user wrote, sentence for sentence, not reworded or shortened, with where it came from. In a brief written in English the heading is `## User's Words`. A later instruction of the user is added to it. Text that came through another agent goes here only when it is the user's own sentence. In a spec with no `brief.md`, `## Project Description (Input)` of `requirements.md` takes its place, and then holds the user's sentences as written.

### `## Behavior Removals` in `requirements.md`

After `## Requirements`. The user approves this list with the requirements.

```markdown
## Behavior Removals
- D-1: 会話を、役を選んでから始めることができなくなる(利用者「ロールという考え方を無くして」)
- D-2: 一覧で、終わった会話を絞り込めなくなる(Q-03)
```

- Each item says what the user can no longer do, and ends with its ground in parentheses: `利用者「<quote>」` (`user "<quote>"` in English) or `Q-<number>`, or several joined with `、`. Every ground of an item must hold.
- The quote is part of the user's-words section, character for character except for spaces.
- When the same question number exists in two of the QA folders the spec names, write the folder's spec name before it: `kiro-orchestration Q-03`.
- With nothing to remove, the section is still there, with `- なし` (`- none`).
- An item added after the requirements were approved needs an answer (`Q-<number>`) as its ground.

### `behavior.md` in the spec's folder

Where each thing that is gone went. Two sections, each only when there is something to write.

```markdown
## Sources
- sidebar-list: app/frontend/src/lib/nesting.ts、app/frontend/src/routes/root.tsx
- new-feature: なし(このスペックで初めて作る機能)

## Accounts
- spec-viewer R-11.4 -> 2.3
- spec-viewer R-53.* -> D-1
- app/backend/tests/test_a.py::test_old -> app/backend/tests/test_b.py::test_new
- app/backend/tests/test_c.py::* -> D-1
- app/frontend/src/routes/root.tsx:41-49 -> D-1
- app/backend/app/helper.py:12-20 -> app/backend/app/main.py「def load_rows(」
- app/backend/app/helper.py:31 -> internal: 使われていない変数
- 1a2b3c4:app/frontend/src/x.ts:8-9 -> commit 5d6e7f8
- old app/backend/tests/test_d.py::test_limit -> 2.1
```

**`## Sources`** is needed for each feature a `_Baseline:_` mark names that has no `.kiro/baseline/<feature>/`: the files that make the feature behave as it does now. The source is what is true; do not write a list of behaviors by hand instead, because such a list leaves things out. `なし(<reason>)` is for a feature this spec builds for the first time. A file has to exist now or at the commit the spec started from, so leave a line as it is when the spec later moves or deletes the file.

**`## Accounts`** has one line per thing that is gone: on the left the thing, on the right where it went. When the check fails, it prints the left side as it has to be written: copy it. Line numbers are those of the commit compared from, and a range can grow while the implementation goes on, so bring the lines written earlier into line with the check's output at the end.

What may stand on the right:

| Right side | Meaning | For |
|---|---|---|
| `2.3` | a criterion of this spec. For a criterion of the current requirements: the new criterion that says the same. For code: the criterion that asked for this change, so that the old line is not needed | everything. A current criterion goes only to a criterion this spec wrote newly |
| `D-1` | an item of `## Behavior Removals` | everything |
| a place | where it moved: a file, `<test file>::<name>`, or `<file>「<text>」` with text that is in the file now | files, tests, lines |
| `internal: <reason>` | nothing a user can see | code and tests, never a current criterion |
| `commit <SHA>` | another change removed it, not this spec. The check confirms the commit is between the start and now, removed it, and is not this spec's | files, tests, lines, `old` tests |

- **`internal`** is for what no user can notice. Good: an unused variable or import, a helper whose callers now call another one with the same result, a type name, a log line only developers read, a comment the check could not tell from code. Not `internal`: a changed message, default, order, limit, permission, or key; a branch for a case that "does not happen"; an error that is no longer reported; a setting or a command an operator uses.
- **A criterion number on a code line** is for a line the criterion itself replaced. Good: 2.3 says the limit becomes 50, and the gone line held the limit 20. Not good: 2.3 adds a filter to a list, and the gone line sorted that list; nobody asked for the order to change.
- **`*`** groups what is under one file or one requirement, and only with `D-<number>`: a whole requirement that is removed, or a file that is gone as a whole. In a file that is still there, write each thing on a line of its own.
- **Merging two current criteria into one**: write the merged criterion as a new sentence, and point both old ones at it. If one of the two stays as it was, it is not a new criterion, and the other cannot point at it: that would hide a loss.
- Write an account when you remove the thing, while you still know why. If you cannot name a right side that is true, the behavior goes back in, or you ask the user.

## The command

Run it at the top of the project.

```
kiro-behavior requirements <spec>   before the requirements are approved, and before the design (a small spec: before the implementation)
kiro-behavior tests <spec>          runs the old version of rewritten tests against the present source, and records the results
kiro-behavior final <spec>          compares the start of the spec with now
```

| Exit code | Meaning |
|---|---|
| 0 | Passed, or the spec does not take part |
| 1 | Failed: something is gone with no account, or a removal has no ground. One line per thing, with the right sides that may be written |
| 2 | Could not check: uncommitted changes outside `.kiro/specs/` (`tests` and `final` read committed source), a commit or document that cannot be read, no commit of the approval, no usable record of the old tests, more than 9 minutes. The output says which |

Only 0 is a pass. `tests` exits 0 when it wrote its record, even when tests failed: `final` judges them. A skill or an agent does not recount or overrule the verdict.

- `requirements` checks that each criterion of the current requirements that the spec replaces or removes is still there word for word or has an account, that each item of `## Behavior Removals` has a ground, and that each feature with no baseline has its `## Sources`.
- `final` checks the same, and compares the commits: tests, files, execute permissions, and groups of lines that are gone, and rewritten tests whose old version no longer passes. Lines that were reworded with every word kept, moved as they were, or were only comments or brackets need no account.
- The output's `読む物:` lists what passed but only a reader can judge (see "The second AI"). It is printed on a pass too.

### `tests`, commit, `final`: one procedure

Always run them together, in this order. It takes the source as committed, so commit first.

1. Commit the source. `kiro-behavior tests <spec>`. It copies the repository to a temporary folder and runs the project's tests there, so it can take more than 10 minutes: run it in the background and wait for it to finish (on a host with the Bash tool: `run_in_background`, and end the wait on its notification, not on repeated sleeping). With no rewritten test it says so at once, and there is nothing to commit in step 2.
2. Commit the record it wrote, `.kiro/specs/<spec>/behavior-tests.json`. Never edit the record by hand.
3. `kiro-behavior final <spec>`.
4. If it fails, bring the behavior back, or write the account. After a change to the source, start again from 1 (the record belongs to the source it was made from; `final` refuses an old one). After a change to `behavior.md` only, repeat 3.

### An old test that fails

`old <test file>::<name>` in the output is a test this spec rewrote, whose old version passed before the spec and does not pass now. The rewritten test passes, so an ordinary test run does not show it. Read the old test and ask what it made sure of:

- **The user can see it, and nobody asked for it to change**: bring the behavior back in the source. Do not write an account.
- **A criterion asked for exactly this change**: `-> 2.1`.
- **It is an item of the removals**: `-> D-1`.
- **It only relied on the inside** (a private function's name, a mock's shape, the number of calls) and what it made sure of still holds: `-> internal: <what it relied on>`.
- **Another spec changed it**: `-> commit <SHA>`.

### How the tests are started: `.kiro/settings/behavior.yaml`

Needed only when a spec rewrites tests; without it `tests` and `final` then exit 2. The template is the plugin's `templates/settings/behavior.yaml`, which explains each key. In short: one entry of `tests` per way to start tests, with the files it runs (`include`), the files that go back to the old version with them (`helpers`), how to install the libraries (`setup`), and a `command` that takes `{files}` and writes a JUnit XML to `{report}`. Files that are not run go under `exclude`, each with a `reason`. A project that cannot run its tests writes `tests: []` and a `reason`; the reports then say that the old tests were not checked. Do not exclude a file to make a failure go away.

### Where it stops the work

- `/kiro:spec-requirements` before it asks for approval; `/kiro:spec-design`, and `/kiro:impl` for a `small` spec, before they start.
- `/kiro:impl` after the last task; `/kiro:validate-impl` before `GO`.
- A hook runs the check when `spec.json` is about to record that the requirements are written or the implementation is complete (by a write or in a `git commit`), and before `kiro-baseline apply` or `archive`. It refuses the action unless the check exits 0. Do not go around it with a script: fix what it names. Before `kiro-baseline`, a refusal means that the final validation has to be done again. The hook does not find a `git commit` written in a here-document, with `coproc` or `find -exec`, inside a script file, or in the same command that writes the record; a record committed in one of these ways is still stopped by the check before `kiro-baseline`, unless that command too is run inside a script.

### In the middle of the implementation

The check is not part of the ordinary task reviews: the final validation compares with the starting commit, and git can bring back whatever was lost on the way. It runs earlier in two cases only, because git cannot bring these back:

- **A task destroys or converts something git does not hold** (stored data, for example). The design finds this and writes what cannot be brought back into its decisions. The tasks put that work into one task of its own after the others, and mark the task right before it with `_Behavior check: <reason>_`. The marked task is always reviewed, with any `--review`. Before the review, whoever implemented does the procedure above until `final` exits 0; the reviewer runs `final` again, and compares what the next task will destroy with the design's decision. Unless it passes, the next task does not start.
- **The change goes to production before the final validation.** Run the procedure above right before it. Unless `final` exits 0, do not deploy.

## The second AI

A program can count what is gone; whether a sentence means the same, and whether the user really asked for it, needs a reader. The one who wrote it takes their own inference for a ground, so the reader is another AI: one fresh subagent (not a fork), launched twice in a spec. If you cannot launch one, do not judge in its place: return the list below to your caller, ask it to have the reading done, and stop before the approval or the `GO` that depends on it.

Never give it your reasons, your opinion on an item, the answer you expect, or a summary of what the user wants. Give it paths and the command's output as printed.

### While the requirements are written

After `kiro-behavior requirements` exits 0. Give it:
- the user's-words section (`brief.md`, or the Project Description) and the QA folders, with the instruction to read only `確定` questions
- the complete output of `kiro-behavior requirements`
- this file's path
- as the thing to be judged: `requirements.md`, and `behavior.md` with the present source files its `## Sources` names. Where the feature has a baseline: `.kiro/baseline/<feature>/requirements.md`

Ask it to return, and nothing else:
1. for each item of `## Behavior Removals`: `DECIDED` (利用者が決めた), with the user's words or the answer quoted, or `INFERRED` (推論). An answer that says to keep it, and an answer about something else, are `INFERRED`.
2. for each current criterion that points at a new one: `SAME` (同じ), or `WEAKER` (弱くなった) with what the new one no longer asks for.
3. `UNLISTED`: existing behavior, read from the source files and the current requirements, that would be gone if the requirements were followed as written and that is not in `## Behavior Removals`. With the file and line it was read from.

### At the final validation

After `kiro-behavior final` exits 0. Another AI reads even when the one validating did not implement. Give it:
- the same user's words, QA folders, and this file's path, and `requirements.md` and `behavior.md`
- the complete output of `kiro-behavior final`
- the range of commits, so that it reads the code's difference itself
- as the places to look: 1 to 8 of "What the check cannot see" below

Ask it to return: for each entry of `読む物:` whose right side is a place, a criterion, `internal`, or a commit, `TRUE` or `FALSE` with the reason; for each D-item, the things listed under it that the item does not cover; and `GONE`: every existing behavior that is gone or weaker with no item for it, with the file and line before and after.

### What to do with the result

- `INFERRED`, `WEAKER`, `UNLISTED`, `FALSE`, `GONE`, and things a D-item does not cover: change the requirements or the source so that the behavior stays, or ask the user. Do not argue with the reader, and do not send the same text to another one in the hope of a different answer.
- While one is left, the requirements are not put up for approval, and the final validation is `NO-GO`.
- After a correction, the corrected items are read again by a fresh subagent.

## What the check cannot see

The exit code says that nothing countable is gone without an account. It does not say that nothing changed. These pass it:

1. **Behavior without a test, stopped by added lines**: a line that returns early, a setting that overrides. No line is gone and no test fails.
2. **Behavior without a test, changed in a way the check does not count as gone**: no account is asked for these. They are listed under `読む物:`, but whether behavior is gone is not decided.
   - The order of lines, the place of a bracket, or the indentation changes.
   - Words are added and every old word stays: `if a:` becomes `if a and b:`, `limit = 20` becomes `limit = min(20, 5)`.
   - One of two or more equal words becomes another word: `f(a, a)` becomes `f(a, b)`.
   - Lines of 20 or more letters are moved as they were to a place that is not used, such as the inside of a function nobody calls.
   - A comment a tool reads is removed: `// @ts-expect-error`, or a comment that turns a lint rule off. Only its place is listed.
3. **Values outside the test's own text, rewritten to fit the new behavior**: a file of expected values, `conftest.py`, a constant at the top of a test file. The test's text is the same, so its old version is not run. The changed lines are listed under `読む物:`.
4. **A false account**: the check confirms that one is written and that what it names exists, not that it is true.
5. **Changes outside the source**: stored data, the inside of an external library, settings of the production environment.
6. **An execute permission taken away while the file is renamed**: a file moved with the same content is listed under `読む物:` as moved only; that its permission is gone is not said. When the content changed a little too, only the changed lines are listed.
7. **Changes inside a file git does not treat as text**: a file with a NUL character, or one marked `-diff` in `.gitattributes`. Its gone lines cannot be counted, and only its name is listed under `読む物:`. A file that is gone as a whole is still counted.
8. **Rewritten tests whose old version is not run**: tests under `exclude` in the settings, and every test of a project with `tests: []`. Their names and the reason are listed under `読む物:`.
9. **Reflecting without the check**: when the command that reflects a spec is itself run inside a script, or the record of the tests is edited by hand.

Report the check as what it is. "`kiro-behavior final` exited 0" is a fact; "no existing behavior was lost" is not what it shows.
