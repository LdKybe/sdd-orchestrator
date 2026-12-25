# Running Checks and Their Records

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

A check is a command whose result decides something: a test suite, a build, a linter, `lean/check`, `kiro-quality check`. The command `kiro-check` runs a check and leaves a record of its result. When the same check is started again on the same input, it returns the recorded result, with the same output and exit code, instead of running the check. The skills and the roles point here for how checks are run, what counts as evidence, and how a recorded result is reported.

## The command

```
kiro-check run --role <role> [--spec <spec>] [--fresh] <check> [-- <more arguments> …]
kiro-check run --role <role> [--spec <spec>] [--fresh] -- <command> …
kiro-check list --spec <spec>
kiro-check narrowed --base <commit>
kiro-check prune [--days <days>]
```

- `<check>` is a name from `.kiro/settings/checks.yaml` (template: the plugin's `templates/settings/checks.yaml`). Arguments after `--` are added to its command. The second form runs a command the settings do not name, in the current directory; a shell line is written as `-- bash -c '…'`.
- `<role>` is who runs the check: `実装者`, `点検者`, `最終検証者`, or the name of what you are. `--spec` counts the run for that spec's `list`.
- The output and the exit code are those of the check. The last line of standard error, starting with `kiro-check:`, is the **notice line**. `走らせた(…)` means the check ran now; `記録の結果(…)` means the result comes from a record, and the line names the role that made it, when it started, how long it took, and its exit code. `記録なし: <reason>` in the line means that no record was kept, and `次は使わない: <reason>` that the result is not reused (the check did not get as far as a verdict, or what it builds is missing). Either way the next start runs the check again.
- Exit code 2 with a notice line that gives only a reason (a wrong argument, an error in `checks.yaml`, a command that cannot start) means the check did not run.
- The input of a check is the content of the files of its ranges in the working tree (committed or not), the commits it reads, its command, folder, and environment settings, and the versions of its tools. Without ranges, every file git does not ignore counts. Changing any of them runs the check again.
- When the same check is already running in the same working tree, the command waits for it and returns its result.

## How to run each check

| Occasion | How |
|---|---|
| A check that supports a claim that something is complete or passed | `kiro-check run --role <role> --spec <spec> …`. When the settings have the same check, by its name |
| Trying some of the tests while working (RED, GREEN) | Running it directly is fine. It does not support a claim of completion |
| The full test suite at the final verification | `--fresh` the first time. When it is needed again within the same verification, without it |
| An end-to-end (e2e) test, and a check that starts what was built to see that it works | Always `--fresh` |
| A build whose product is used afterwards | Without `--fresh` when the settings give the check `makes`; otherwise `--fresh` |
| Any other check | Without `--fresh`. Add it only when you think a failure was accidental, or after you repaired something that is not counted as input (the environment) |
| The default branch was merged in after the verification passed | Start every check, without `--fresh` except for the two rows above on e2e and starting, and on builds. The full test suite is started without it too, except when a rule below applies. Only what the merge changed the input of runs |
| `kiro-check` does not exist (`command -v kiro-check` finds nothing: the plugin is older than this rule) | Run the check directly, and say so in the report |

- **The full test suite at the final verification is run by the validator.** When a check that belongs to the full test suite returns a recorded result, and the role that made the record is not `最終検証者`, start it again with `--fresh`. After a merge, another role may be the only one that has run the full test suite on the merged content.
- **A check that reads commits.** When the settings do not name the check and it reads the content of commits, add `--fresh`. `kiro-quality` does not need it, with or without settings.
- **"After the verification passed"** means that `phase` in `spec.json` is `implementation-complete`, and that the commits after the one that set it are only merges of the default branch. When there is any other commit, the full test suite takes `--fresh` the first time.
- The settings may mark a check `always: true`. It then runs every time, with or without `--fresh`.

## What counts as evidence

- Evidence is what `kiro-check` returned in this verification: its output, its exit code, and its notice line. Where `kiro-check` does not exist, evidence is the output and the exit code of the check you ran directly on the current content. A recorded result counts as much as a run, because the command has compared the input with the current content.
- A sentence such as "it passed earlier", without a notice line, is not evidence, and neither is another role's report that something passed. Start the check yourself; when the input is the same, the answer comes back at once.
- Only the command writes records. Do not write, edit, or copy the files in the record folder (`kiro/records/` in the git folder the working trees share).
- Comparing the work with the requirements and the design, and every other check that needs judgment, is not something a record can stand for. The role does it itself. This holds after the default branch was merged in as well: a merge reduces only the commands that run again, and the role reads the whole again, not just what the merge changed.

## Reporting

The verdict of a review and the report of a final verification carry one line for each check that was started:

```
- CHECK_RECORDS:
  - <check>: 自分で走らせた(<exit code>)
  - <check>: 記録の結果(<role that made the record>、<when it started>、<exit code>)
```

For a check without a name, `<check>` is its command. Copy the values from the notice line. The commits a recorded result shows in its output (`base` and `head` of `kiro-quality`) are those of the time the record was made; where the report names commits, write the current ones.

The final verification also carries `- CHECK_NARROWED:`, the output of `kiro-check narrowed --base <base>`, where `<base>` is the base commit of the quality gate (the plugin's `rules/quality-gate.md`). It lists the changes to `checks.yaml` that let a recorded result stand for more: a range written for the first time, taken out of a check, or made smaller, a dropped `always`, a check that was removed, and so on. A removed check is listed as `<check>: 検査を消した`, because its `always` and its other conditions went with it: the same command, given to `kiro-check run` without a name, can then be answered from a record. Renaming a check lists the old name this way, and compares the new name as a check that was not there before. They are not failures; the reader of the report decides whether they are right.

## How much was saved, and old records

- `kiro-check list --spec <spec>` shows, for each check and in total, how often it ran and for how long, and how often a record saved a run.
- Records are kept until someone removes them. `kiro-check prune` removes records saved more than 30 days ago (`--days` changes the number), and the launch lists of specs last used before that. A removed record only means that the check runs again. Remove them when the user asks.
