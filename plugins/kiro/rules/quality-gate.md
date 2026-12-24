# Quality Gate: Coverage, Mutation Testing, and Function Size

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

The quality gate is the command `kiro-quality check`. It measures a change with the project's own tools, compares the result with the thresholds in `.kiro/settings/quality.yaml`, and reports pass or fail. `kiro:review` (task verification) and `kiro:validate-impl` (final verification) run it and copy its verdict. This file is the reference those skills point to.

The verdict belongs to the command. A skill or an agent does not recount the result, does not decide that a failure is acceptable, and does not report a pass for any exit code other than 0.

## The command

Run it at the top of the project (the current directory is read as the project):

```
kiro-quality check --phase task|final --base <commit> [--head <commit>]
```

Start it through `kiro-check` (the plugin's `rules/check-records.md`): `kiro-check run --role <role> --spec <spec> <check> -- --phase … --base …` when `.kiro/settings/checks.yaml` names it, otherwise `kiro-check run --role <role> --spec <spec> -- kiro-quality check --phase … --base …`. The JSON, the summary, and the exit code are the same as when it is run directly, and the same change is not measured twice.

- `--phase task` is the task verification, `--phase final` the final verification. The phase selects which scopes of the settings apply.
- `--base` is the commit the change starts from. `--head` defaults to `HEAD`. Only committed changes between the two are read; uncommitted changes in the working tree are not.
- Standard output is the result as JSON. Standard error is a short summary for a person.

### Which commit is the base

- **Task verification**: the start of the review range (the `<base>` of the `<base>..HEAD` the reviewer was given).
- **Final verification**: the start of the spec, or, when the default branch was merged into the spec's branch after that, the merged tip. Decide it with these commands:
  1. `S` = the start of the spec: `baseline_start` in `spec.json`. For a spec without it, the parent of the oldest `feat` or `fix` commit of the feature.
  2. `M` = `git merge-base HEAD <default branch>`, where the default branch is the one `origin/HEAD` points to (`git symbolic-ref --short refs/remotes/origin/HEAD`; usually `origin/main`).
  3. If `M` differs from `HEAD` (`git rev-parse HEAD`) and `git merge-base --is-ancestor <S> <M>` exits 0, the base is `M`. Otherwise (nothing was merged in, or the work is done directly on the default branch) the base is `S`.

  The lines a merge brought in from other specs are not this spec's change; each of them is measured by its own spec's verification.

### Exit codes

| Exit code | Meaning | Task verification (`kiro:review`) | Final verification (`kiro:validate-impl`) |
|---|---|---|---|
| 0 | Passed | `PASS` | `PASS` |
| 1 | Failed. `reasons` in the result says why | `FAIL` → `REJECTED` | `FAIL` → `NO-GO` |
| 2 | Could not run (wrong arguments, not a git repository, a commit that does not exist, an error in the command itself). `error` says why | `NOT_RUN` → `REJECTED` | `MANUAL_REQUIRED` → `MANUAL_VERIFY_REQUIRED` |

Only exit code 0 is a pass. If the command is not installed (`command -v kiro-quality` finds nothing), the plugin is older than this rule: treat it like exit code 2.

## What is measured

For each target (a group of source files with its own tools, see Settings):

- **Coverage**: the lines the tests executed, out of the lines that can be executed. Fails with `coverage_below` when the percentage is under `coverage.threshold`.
- **Mutation testing**: the tool changes the code in small ways (mutants) and runs the tests. A mutant no test notices is a survivor; a mutant on a line no test executes counts as a survivor too. Fails with `survivors` when at least one is left. A timeout counts as noticed.
- **Function size**: a linter measures each function's cyclomatic complexity, statement count, argument count, and nesting depth. Fails with `function_too_large` when a function **the change touched** is over a limit. Functions the change did not touch are not judged.
- **Exclusion comments**: comments that take code out of a measurement (`# pragma: no cover`, `# pragma: no mutate`, `# noqa`, `/* v8 ignore … */`, `// Stryker disable …`, `// eslint-disable…`). Fails with `exclusion_without_reason` when a line the change added has one without a reason.

Function size and exclusion comments are checked on the changed lines in both phases. Coverage and mutation testing follow the scope of the phase:

| Scope | Coverage | Mutation testing |
|---|---|---|
| `all` | every file of the target | every file of the target |
| `diff` | the lines the change added or changed | mutants in the functions the change touched (see "Mutation testing in the `diff` scope") |
| `none` | not measured in this phase | not measured in this phase |

By default, both are measured only at the final verification: coverage on every file (`coverage.task: none`, `coverage.final: all`), so that a task that only builds a skeleton is not stopped for code whose tests come later, and mutation testing on the diff (`mutation.task: none`, `mutation.final: diff`), because it is too heavy to run at every task boundary. A project that wants either at each task writes `diff` (or `all`) for its `task`.

The command never turns "could not measure" into a pass:

- `coverage_tool_missing`, `mutation_tool_missing`, `size_tool_missing`: the target has no setting for the measurement, or the tool is not installed. A measurement whose scope is `none` in **both** phases needs no tool; a measurement that is `none` only in this phase still needs it.
- `coverage_unreadable`, `mutation_unreadable`, `size_unreadable`: the tool failed, timed out, wrote no result, wrote a result that cannot be read, or measured nothing although files were in scope (for mutation testing, in the `all` scope; the `diff` scope follows its own rules below). `detail` gives the command, its exit code, and the end of its output.
- `settings_invalid`: the settings file cannot be read or has a value outside the allowed ones. No tool is run. `settings_problems` lists each problem.

In the `diff` scope, a change that touches no file of a target (documents only, for example) has nothing to measure for it (`empty`), and that is not a failure.

## Mutation testing in the `diff` scope

In the `diff` scope, mutation testing is run and counted by **function**, not by line, and only the functions the change touched are tested. A whole function the change touched is tested, so a survivor on an unchanged line of that function counts, and moving lines around does not push a survivor out of the change. A function the change did not touch is never in the range, even when the same tests pass through it.

### Units

- **Python** (`mutmut`): each top-level function and each method directly inside a top-level class is a unit, from its first decorator to its last line. Nested functions and lambdas belong to the unit around them. Lines outside functions are not units (mutmut does not mutate them).
- **TypeScript** (`stryker`): the outermost functions that oxlint reports are units; nested functions belong to the unit around them. Consecutive added or changed lines outside any function form one more unit (`(module)`).

### The range

The range is the set of units whose mutants are run and counted: the units the change **touched**. The rule is the same for both languages. A unit is touched when, in the file after the change, one of these holds:

1. It contains a line the change added or changed.
2. The change deleted lines inside it: the line before the deleted lines and the line after them are both in the unit.
3. The change deleted lines at its end: the line before the deleted lines is the unit's last line, or one of the blank or deeper-indented lines that follow it, and the deleted lines were indented deeper than the unit's first line (a last statement, for example).

Deleting a whole function, or lines between functions, touches neither the function before nor the one after. Lines deleted outside any function leave nothing to test. Two limits are known: deleting only the topmost decorators of a function (or its only one) does not touch it, and in TypeScript, deleting the remaining arguments of a call after a function passed to it touches that function.

Deleted lines count only here. Coverage, function size, and exclusion comments look at the added and changed lines.

### What each language needs

The range is decided without running any test, so mutation testing in the `diff` scope works for a target without a `coverage` setting. The tool is run once; when the range is empty, it is not run.

- **Python**: the units come from the syntax tree of the changed files; a changed file that cannot be parsed makes the measurement `mutation_unreadable`. mutmut is given the name pattern of each unit in the range (`module.x_function__mutmut_*`, `module.xǁClassǁmethod__mutmut_*`).
- **TypeScript**: StrykerJS is given the line range of each unit (`--mutate file:start-end,…`). The target needs a `function_size` setting with `oxlint`, which gives the function ranges; without it the measurement is `mutation_unreadable`. oxlint reads the working tree, so ranges that run past the end of the committed file (uncommitted changes) are `mutation_unreadable` too.

### Counting

- Only the mutants of the range are counted. Mutants outside it (including ones that did not run) do not change the result.
- A range with no mutants (a change outside any function in Python, a deleted function, a function with nothing to mutate) is measured with nothing missed: it is not a failure.
- A mutant of the range without a result is `mutation_unreadable`: an exit code `null` left in mutmut's `.meta` for a key of the range, a StrykerJS mutant left `Pending`, or a file of the range missing from the StrykerJS report. StrykerJS leaves out a file it made no mutant for (a change to types only), so a missing file counts as no mutants when the two info lines of its output (`Found N of M file(s) to be mutated`, `Instrumented N source file(s) with K mutant(s)`) show that it found every file it was given and that all K mutants are in the report. Without those lines, or when the numbers differ, the measurement stays `mutation_unreadable`.

## Settings (`.kiro/settings/quality.yaml`)

A missing file or a missing key means the default. The template is the plugin's `templates/settings/quality.yaml`.

```yaml
version: 1
coverage:
  task: none          # all | diff | none
  final: all
  threshold: 90       # percent, an integer from 0 to 100
mutation:
  task: none
  final: diff
function_size:        # each an integer of 1 or more
  complexity: 10
  statements: 50
  arguments: 5
  nesting: 5
rules:
  exclusion_reason: true      # fail on a new exclusion comment without a reason
  lint_suppression: true      # count comments that silence the function size rules as exclusion comments
  loosened_settings: true     # list changes that loosen these settings
  function_size_tool: true    # fail when the function size tool is missing
targets: []
```

`targets` has no default: a project with no target fails with the three `*_tool_missing` reasons until it either adds targets or turns the measurements off (see "A project without settings").

### Targets

```yaml
targets:
- name: backend               # shown in the result; unique in the file
  root: app/backend           # folder of the target, relative to the top of the project
  include: ['app/**/*.py']    # patterns relative to root
  exclude: []
  coverage:
    tool: coverage-json
    command: [uv, run, pytest, --cov=app, '--cov-report=json:coverage.json']
    report: coverage.json
    probe: [uv, run, python, -c, 'import pytest_cov']
  mutation:
    tool: mutmut
    command: [uv, run, mutmut]
  function_size:
    tool: ruff
    command: [uv, run, ruff]
```

Keys of a measurement (`coverage`, `mutation`, `function_size`):

| Key | Meaning |
|---|---|
| `tool` | Required. Which built-in adapter reads the result (table below) |
| `command` | Required. The command as a list of arguments. It is started without a shell |
| `cwd` | Folder to start it in, relative to the top of the project. Default: the target's `root` |
| `env` | Environment variables to add |
| `report` | Where the tool writes its result, relative to `cwd`. Default: per adapter |
| `probe` | Command that exits 0 when the tool is installed. Default: `command` plus `--version`. Required for `coverage-json` and `lcov` |
| `timeout_seconds` | Default 3600. A run that takes longer is `*_unreadable` |

| `tool` | Measurement | What the command adds to `command` | `report` |
|---|---|---|---|
| `coverage-json` | coverage (coverage.py JSON) | nothing | the JSON file. Default `coverage.json` |
| `lcov` | coverage (lcov) | nothing | the lcov file. Default `coverage/lcov.info` |
| `mutmut` | mutation testing | `run` and name patterns: in the `all` scope, one per file in scope; in the `diff` scope, one per unit of the range (`module.x_function__mutmut_*`, `module.xǁClassǁmethod__mutmut_*`) | **the folder mutmut writes its copies and results to** (its `mutants_dir`). Default `mutants` |
| `stryker` | mutation testing | `--mutate <files> --reporters json` in the `all` scope; in the `diff` scope, line ranges `--mutate <file>:<start>-<end>,… --reporters json` | the JSON report. Default `reports/mutation/mutation.json` |
| `ruff` | function size | `check --isolated --preview --select C901,PLR0913,PLR0915,PLR1702` with the limits, and the changed files | not used |
| `oxlint` | function size | `-c <temporary settings> --format json --no-ignore` and the changed files | not used |

Notes:

- For `mutmut`, `report` is a folder, not a file, and the command deletes it before each run so that an old result is never read. It deletes the folder only when it contains `mutmut-stats.json`; point `report` at mutmut's own folder and nowhere else.
- The coverage command must write a report that names every file of the target that is in scope. A file that is missing from the report makes the measurement `coverage_unreadable`, not 100%.
- Targets that share the same measurement setting (same `cwd`, `command`, `env`, `report`, `probe`) share one run of the tool.
- In the `all` scope, a file the mutation tool cannot make mutants for goes into the target's `exclude`. This does not apply to the `diff` scope, where a range with no mutants is measured with nothing missed.
- The linters are run with the limits of `function_size` and without the project's own lint settings, so the project's lint configuration does not change the verdict.
- Only committed text counts, whatever the repository's git settings and attributes say: a file marked as binary in `.gitattributes`, or one with a `textconv` driver, is still read line by line. A changed file whose name git has to quote (a name with `"`, `\`, or a control character) cannot be read, and the command stops with exit code 2.

## Reading the result

```json
{
  "version": 1,
  "phase": "task",
  "base": "<SHA>",
  "head": "<SHA>",
  "passed": false,
  "reasons": ["survivors"],
  "settings": {"coverage": {}, "mutation": {}, "function_size": {}, "rules": {}},
  "settings_problems": [],
  "targets": [
    {
      "name": "backend",
      "reasons": ["survivors"],
      "coverage": {"scope": "diff", "status": "measured", "covered": 42, "total": 44, "threshold": 90, "missed": [{"file": "app/x.py", "lines": [10, 11]}]},
      "mutation": {"scope": "diff", "status": "measured", "killed": 30, "survived": 1, "survivors": [{"file": "app/x.py", "line": 12, "status": "survived", "description": "…"}]},
      "function_size": {"status": "measured", "violations": [{"file": "app/x.py", "function": "f", "line": 3, "metric": "complexity", "value": 12, "limit": 10}]},
      "exclusions": [{"file": "app/x.py", "line": 20, "kind": "coverage", "marker": "pragma: no cover", "reason": "runs only at startup"}]
    }
  ],
  "loosened": [{"key": "coverage.threshold", "old": 90, "new": 80}],
  "error": null
}
```

- `passed` and `reasons` are the verdict. `targets[].reasons` says which target each reason comes from.
- `status` of a measurement: `measured`, `skipped` (scope `none` in this phase), `unused` (scope `none` in both phases), `empty` (no file in scope), `tool_missing`, `unreadable`. The last two carry `detail`.
- `survivors[].status` is `survived` (the tests ran and noticed nothing) or `no_coverage` (no test executes the line).
- `exclusions` lists every exclusion comment the change added, with or without a reason (`reason` is `null` without one). `kind` is `coverage`, `mutation`, or `lint`.
- `mutation.range` (`diff` scope, measured): the units of the range, each `{file, name, start, end}`.
- `loosened` lists settings the change loosened compared with the settings file at `--base`: a scope weakened (`all` → `diff` → `none`), `coverage.threshold` lowered, a `function_size` limit raised, a rule turned off, a target narrowed (`targets.<name>.target` removed, a measurement removed, an `include` removed, an `exclude` added). It does not change the verdict; it is there to be reported.

What the skills copy into their reports: the verdict from the exit code, per target the status and the numbers of each measurement, every entry of `exclusions` (place, kind, reason), and every entry of `loosened`.

## Reasons for exclusion comments

An exclusion comment the change adds needs a reason a reader can check. Write it in one of two places:

- In the same comment, after the marker:
  - `# pragma: no cover - runs only when the platform has no fcntl`
  - `# pragma: no mutate: the default encoding of the test environment is also UTF-8`
  - `# noqa: PLR0913 -- the signature is fixed by the framework`
  - `/* v8 ignore next 3 -- unreachable: the type is exhaustive */`
  - `// Stryker disable next-line all: the log text is not part of the behavior`
  - `// eslint-disable-next-line max-params -- the signature is fixed by the library`
- On the line directly above, as a comment that starts with `reason:` or `理由:`:

  ```python
  # reason: the default encoding of the test environment is also UTF-8
  text = path.read_text(encoding="utf-8")  # pragma: no mutate
  ```

A comment that names only other markers, or only punctuation, is not a reason. With `rules.lint_suppression: true`, a `noqa` or `eslint-disable` comment counts when it names no rule or names one of the four function size rules. Exclusion comments that were already in the code before the change are not judged.

## When the gate fails

Fix the change, not the gate.

- `coverage_below`: add tests that execute the lines in `coverage.missed`, through the interfaces the design lists under `Test Interfaces`.
- `survivors`: for each entry of `mutation.survivors` (in the `diff` scope it may sit on a line the change did not touch, in a function of the range), add or sharpen a test so that it fails when the code is changed that way. When the mutant changes nothing a caller can observe, simplify the code so that the redundant part is gone.
- `function_too_large`: split the function by responsibility. Do not move lines around only to get under the number.
- `exclusion_without_reason`: write the reason, or remove the exclusion comment and test the code.
- `*_tool_missing`: install the tool or write the target's measurement setting.
- `*_unreadable`: read `detail`, make the tool run, and run the command again.
- `settings_invalid`: fix the problems listed in `settings_problems`.

Do not lower a threshold, raise a limit, weaken a scope, turn a rule off, or narrow a target to make a change pass. Such a change shows up in `loosened` and is reported to the user. Use an exclusion comment only for code that no test can notice, and write the reason.

## A project without settings

A project that has not set the gate up yet fails with the `*_tool_missing` reasons. It has two ways forward, and the choice is the project's:

1. **Measure.** Install a coverage tool, a mutation testing tool, and a linter for each language, and write the `targets` into `.kiro/settings/quality.yaml` (start from the template).
2. **Do not measure.** Write the settings so that nothing is measured: the four scopes `none` and the function size tool rule off.

   ```yaml
   version: 1
   coverage: {task: none, final: none}
   mutation: {task: none, final: none}
   rules: {function_size_tool: false}
   ```

   The gate then passes without measuring. If the file at `--base` measured, this change is listed in `loosened`.
