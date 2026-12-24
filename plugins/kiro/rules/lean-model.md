# Lean Model: When a Spec Gets a Lean Model, and What Each Phase Does

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Some specs add or change a rule that can be stated as formulas. For such a spec, the rule is written in Lean as a model, the conditions it must keep are proved, the agent that wrote the model checks each condition against the requirements before going on (the user is not asked to approve them; the completion report lists them for the user to read), and differential tests compare the model with the implementation. The `kiro:*` skills that decide, record, read, or act on this point here. The Lean tools are described in `lean/README.md`.

## Which specs are targets

A spec is a **Lean target** when its change adds or changes a rule that can be stated as formulas: a rule that, from an input and the current state, decides the result and the next state. This covers operations that change state (saving, moving through statuses, versioning) and pure functions (a calculation, a judgment, a conversion).

Read "can be stated as formulas" this way: at least one condition about the rule can be written that is not a restatement of its definition. Such conditions say what is preserved, what is restored, what stays within a range, what keeps its order, what is refused, or how two operations relate. A rule whose only conditions would restate its definition (skipping empty lines, for example) is not a target: the proof would only show that the definition is the definition.

A change is not a target when all it changes is wording, appearance, or layout on a screen (with no new states for the screen to move between, such as hiding and showing a part), the text of documents or skills, or the value of a setting (a rule that checks, caps, or applies a setting is a rule like any other).

When the criterion and the known facts do not settle it, the spec is a target.

The decision does not depend on the implementation language. When the language has no helper that runs a model from its tests (the repository agent-web-developer has one for Python, `app/backend/tests/lean_oracle.py`, and one for TypeScript with vitest, `app/frontend/src/test/lean-oracle.ts`), the notice that reports the spec as a target says so, and says that building the helper is part of the spec (the tasks skill puts that task before the differential tests).

## Whether the project uses Lean

A project chooses whether it uses Lean at all, in `.kiro/settings/lean.yaml`. The user writes it from the project settings screen of the Web chat, which saves it in the project folder without committing it, or by hand. The skills read it from the project folder, not from the worktree they work in, as the plugin's `rules/project-settings.md` says; the value there is the one that counts, committed or not:

```yaml
enabled: true
```

- **`enabled: false`**: the project does not use Lean. No spec is a target. The skill that decides (discovery, or design for a spec with no record) records it as not a target, gives the setting as the reason (for example 「プロジェクトの設定(`.kiro/settings/lean.yaml`)で Lean を使わない」), states it as "Telling the user" says, and never asks the user whether the spec should be a target. While designing, such a spec does not become a target.
- **`enabled: true`, no file, or no key**: the project uses Lean; this is the default. The criterion in "Which specs are targets" decides. Whether the project already has the Lean tools (`lean/check`) does not enter the decision: a spec that meets the criterion is a target even when they are missing.
- **Any other value, or a file that cannot be read**: the skill treats the project as using Lean and adds one sentence, saying the file could not be read and why, to the message that states the decision.
- The message that states the decision also says where the skill read the file and the value it read (or that the project folder has no file), as `project-settings.md` says.
- The skill reads the file each time it decides. A spec that already records `lean_target` keeps its record when the setting changes later.
- The user's word about one spec ("The user's word") comes before the setting: a spec the user says is a target is one even when `enabled` is `false`.

**Installing the tools**: when a spec is a target and the project has no `lean/check`, the skill that writes the model runs `kiro-lean init` from the project root just before it writes the model (design, before step 1 of "Design" below; for a `small` spec, implementation, before it changes the model). The command copies the tools into `lean/` and lists, one per line, what it copied and what it skipped because it was already there; it changes no file that exists. The copied tools go into the same commit as the model. When it exits 1, it could not write (the reason is on its error output): write no model and no `design.md`, report the reason, and stop, as when `lean/check` does not reach 0.

**Running Lean**: run `lake` and `lean` through `kiro-lean run`, from `lean/` (for example `kiro-lean run lake build`). It finds the Lean version that `lean/lean-toolchain` names, installs it and bubblewrap when they are missing, puts them on `PATH`, and returns the command's exit code. `lean/check` does this by itself, so call it directly.
- The first installation takes several minutes and about 3.1 GB; allow for it in the command's time limit, or run `kiro-lean install` first. Later runs start at once.
- When Lean cannot be installed, `kiro-lean` exits 1 with the reason. It is a failed check: report the reason, and stop, as when `lean/check` does not reach 0. When only bubblewrap cannot be installed, it warns and goes on, and `lean/check` exits 2.

## Who decides, and where it is recorded

- **Discovery** decides it for every new spec, when it writes that spec's `brief.md`, and states it with the size (see "Telling the user").
- **Spec initialization** copies it from the brief to `spec.json`.
- **The design skill** decides it at the start of design when the spec has no record of it, in `spec.json` or in the brief, and no `design.md`. While designing, it makes a spec a target when it finds a rule that meets the criterion, and removes the target when writing the model shows that no condition beyond a restatement can be written (it then deletes the model files and the `lakefile.toml` entries it wrote). Either change is recorded right away and stated, with what was found, in the message that reports the design.

In `brief.md`, written by discovery, after `## Change Size`:

```markdown
## Lean
- **Target**: yes | no
- **Reason**: [which rule can be stated as formulas, and one condition about it; or why there is none. When the language has no helper, say so]
```

In `spec.json`:

- `lean_target`: `true` or `false`
- `lean_target_reason`: one or two sentences in the spec's language
- `lean_models`: the names of the model folders the spec writes or changes (`lean/Models/<name>/`), written by the design skill when it writes the model (by the implementation skill for a `small` spec); absent or empty until then

Once `spec.json` has `lean_target`, it is the record: later skills and tools read `spec.json`.

A spec with no record of it whose design is already approved (it was designed before this rule existed) is not a target: every skill handles it as it did before.

## Telling the user

State whether the spec is a target, and why, in a message the skill sends anyway: discovery with the next command it suggests, next to the size; the design skill with its report of the design. The statement is a notice: the skill goes on without waiting for a reply, and adds no stop of its own.

## The user's word

The user may say that a spec is, or is not, a target until its design is approved (which `/kiro:spec-tasks` records when it starts); for a `small` spec, which has no design, until its implementation is complete. The skill running at that moment records it in `spec.json` (in the brief's `## Lean` while `spec.json` does not exist yet), gives the user's instruction as the reason, and works by it from then on. If `design.md` is already written, the design skill rewrites it for the decision before it is approved. A decision the user made holds until the user changes it: when a skill finds a reason to change it, it keeps the user's decision and says what it found in the message that reports the design.

## The model folder

Each model lives in `lean/Models/<name>/`. That folder is where the conditions and their explanations are written by hand, once; it stays the source after the spec is complete, and the next spec that changes the rule changes the same folder.

- `Defs.lean`: the state types and operations, each with a doc comment (`/-- … -/`) that explains it.
- `Statements.lean`: the conditions, each with a doc comment right above it: its meaning on the first line, and how to read the formula from the second line when that helps. This is the one place for the Japanese explanation of a condition.
- `Proofs.lean`: the same theorems with their proofs, leaving out the conditions in `unproved.txt` (`sorry` outside `Statements.lean` fails `lean/check`).
- `Oracle.lean`: the entry the differential tests call, with its executable in `lean/lakefile.toml`. Design writes it, so that the model folder is complete before implementation starts.
- `README.md`: the file list, `## 仮定` (what the model leaves out: concurrency, file failures, and so on), and, when some condition could not be proved, `## 証明できなかった条件` with the test that checks each one instead.
- `unproved.txt`: the names of the conditions that could not be proved, one per line.

The files must keep the shape that `lean/formulas` can copy ("写せる形" in `lean/README.md`). Requirement numbers are per spec, so they go in the design, not in the model folder.

Condition formulas and their explanations are never written into the QA record. They belong in the model folder, which is read again long after the question is settled.

## What each phase does for a target

### Design

Before writing `design.md`:

1. Write the model folder (`Defs.lean`, `Statements.lean`, `Proofs.lean`, `Oracle.lean`, `README.md`) and add its libraries and the oracle's executable to `lean/lakefile.toml` (`lean/README.md`, "モデルを足す手順"). Record the model name in `lean_models`.
2. Prove each condition. Count `kiro-lean run lake build` runs from the first failed proof of a condition; after **10** runs without a proof, keep the condition's statement, leave it out of `Proofs.lean`, add its name to `unproved.txt`, write the test that checks it instead under `## 証明できなかった条件`, and go on. If a statement was weakened to get a proof, the design report says which one and how.
3. Run `lean/check` until it exits 0 (see "Reading `lean/check`"). If it does not reach 0, write neither `design.md` nor the phase in `spec.json`: report the failed checks (exit 1) or the checks that could not run and why (exit 2), and stop.
4. Check each condition yourself against the acceptance criteria it covers: it says what they say, no stronger and no weaker; its explanation says what its formula says; and no formula-like rule in them is left without a condition or a reason. Record the result in the spec's `research.md`, one line per condition (its name, the requirement numbers, and what you compared). When a condition does not match, fix the model and go back to step 3. This check takes the place of the user's approval of the conditions: do not wait for the user.
5. Commit the model folder and `lean/lakefile.toml`, with the tools `kiro-lean init` copied, if it ran ("Installing the tools"). Implementation starts from that commit, and a conversation that may not write the model folder can still build on it.

Then write `design.md` with a `## Lean Model` section (the plugin's `templates/specs/design.md`): by hand, outside the copy frame, the table that maps each condition to the requirement numbers it covers, and each acceptance criterion that states a formula-like rule but has no condition, with the reason; inside the frame, the copy that `lean/formulas sync <design.md>` writes. The `Testing Strategy` lists a differential test for each operation of the model and the alternative test for each unproved condition, with requirement numbers. Before reporting the design, `lean/formulas check <design.md>` exits 0. The design report states that the spec is a target and why, the number of conditions, how many were proved and how many were not, any weakened statement, the assumptions, the `lean/check` result, and that the conditions were checked against the requirements (step 4). It does not ask the user to approve the conditions. `lean/formulas count <name>` gives the counts.

A spec that is not a target gets no `## Lean Model` section, and its review does not count the missing section as a gap.

### Tasks

- The first Lean task takes in the model written and committed during design: it only runs `lean/check` and `lean/formulas check`, and the implementation skill records `HEAD` at the start of implementation as the baseline (see "Changing conditions").
- One differential-test task for each operation of the model. It writes the tests only: the entry they call (`Oracle.lean`) was written during design. A differential test drives the implementation through the same code path that the user's action goes through, generates inputs that reach every kind of result the model returns, and fails, not skips, where Lean is not available.
- One task for each unproved condition, writing the test that checks it instead.
- When the implementation language has no helper that runs a model from its tests, a task that builds one, placed before the differential tests.

### Implementation

- Before a task that changed the model folder, or code the model describes, is marked done, run `lean/check` and that feature's differential tests as the plugin's `rules/check-records.md` says, and both pass.
- When a differential test finds the model and the implementation disagree, decide which one differs from the requirements. If the implementation does, fix it. If the model does, change the model following "Changing conditions". Never get a differential test to pass by narrowing the inputs it generates or dropping what it compares.

### Review and validation

- The reviewer checks, besides its usual items: every operation of the model has a differential test; the generated inputs reach every kind of result; no condition or state definition has an unapproved change (see "Changing conditions"), leaving out the names under `_Conditions pending:_`.
- Validation checks, besides its usual items: `lean/check` exits 0; the feature's differential tests pass; when the spec has a `design.md`, `lean/formulas check <design.md>` exits 0; every unproved condition has an alternative test, and it passes. If any of these fails, the spec does not pass, and the report names what failed.
- For a `small` target, the reviewer and validation check the same items over the whole change, leaving out those about `design.md`.
- The completion check (`kiro:verify-completion`) includes, for a target, the `lean/check` result and the differential-test result for the current content, both returned by `kiro-check` (the plugin's `rules/check-records.md`).

### Reflection into the baseline design

A feature's current design (`.kiro/baseline/<feature>/design.md`, the plugin's `rules/baseline.md`) is where the current copy of its formulas lives. A spec's own `design.md` keeps the copy it had when it was written and is not compared again after the spec is complete.

- A baseline design of a feature with a Lean model has a `## Lean Model` section with one copy frame per model (`<!-- lean-formulas:begin model=<name> -->` … `<!-- lean-formulas:end -->`). A feature with no rule that can be stated as formulas has neither the section nor a model.
- When `/kiro:reflect` reflects a spec, it runs `lean/formulas sync .kiro/baseline/<feature>/design.md` for each reflected feature with a model, after rewriting the design's text, so the copy is the model as it is after this spec.
- `kiro-baseline check <feature>` runs `lean/formulas check` on a baseline design with a frame and fails when it does not exit 0, or when the project has no `lean/formulas`. The reflection runs it for the features it reflected; it is not run on every baseline at every validation, so that a model changed by a spec still waiting to be reflected does not fail unrelated validations.

## Reading `lean/check`

Only exit code 0 counts as passed. Exit 1 means a check failed. Exit 2 means nothing failed but the sandboxed comparison did not run; it is not a pass: report the checks that could not run and the reason, do not report the design as written, do not mark a task done, and do not return GO. During implementation, write `_Blocked: lean/check exit 2: <checks not run and why>_` under the task, commit only verified changes, tell the user, and stop: every later Lean task would meet the same exit code.

## Changing conditions

A **condition change** adds, changes, or removes a condition or a state definition (`structure`, `inductive`) in the model folder. Changing only a proof, an operation's body, or the test entry is not a condition change.

**Baseline**: the commit that holds the model as written and checked during design: `HEAD` when implementation starts (for a `small` spec, also when the spec becomes a target later). The implementation skill writes its short SHA as `_Lean baseline: <SHA>_` under the task that takes in the model (for a `small` spec, under the item of `implementation.md`).

**Approved form**: each approved change is recorded as `_Conditions approved: <name, …> @ <SHA>_`, where the SHA is the commit that holds the approved form of those names. The approved form of a name is its form at the most recent such commit that names it (the latest in the branch's history), or at the baseline when no approval names it. The names to check are those that `lean/formulas diff <model> --base <baseline>` lists as changed, added, or removed, and every name in a `_Conditions approved:_` annotation. Such a name has an **unapproved change** when `lean/formulas diff <model> --base <SHA>`, from the commit of its approved form, lists it as changed, added, or removed. When `lean_models` has more than one model, the annotations write each name as `<model>.<name>`.

`lean/formulas diff <name> --base <SHA>` compares the working tree with that commit and lists, by name, what was changed ("文が変わった"), what had only its explanation changed ("説明だけ変わった"), and what was added ("足した") or removed ("消した").

When the implementation needs a condition change, during the implementation of a `small` spec or after the design of a `standard` or `large` spec:

**Whoever may write the model folder** (the agent `kiro:designer`, or a conversation that is in no role) makes the change and checks it itself:

1. Change the model folder, and run `lean/check` until it exits 0.
2. Check each changed condition against the acceptance criteria it covers, as in "Design", step 4, and add the result to the spec's `research.md`.
3. Commit the change, and write `_Conditions approved: <name, …> @ <SHA>_` under the task (under the item of `implementation.md` for a `small` spec), with the commit that holds the new form. Run `lean/formulas sync` on the design when the spec has one.

**The agent `kiro:implementer`** may not write the model folder (its writes there are refused) and does not change it:

1. Write `_Conditions pending: <name, …>_` under the task with the names to change, other than names already under another task's `_Conditions pending:_`.
2. Go on with the tasks that do not depend on the change. The task that depends on it is not marked done, and validation does not start.
3. When no other task is left, return to the caller (`kiro:spec-manager`) with the request: the names, why each must change, and the meaning proposed. This is not a question in the QA record and does not go to the user.
4. The spec manager gives the request to `kiro:designer`, which changes the model and checks it as above (steps 1–2), runs `lean/formulas sync` on the design when the spec has one, commits, and returns the names and the commit. The spec manager then calls the implementer again with that answer. The agents of one spec work in one folder, so the commit is already in the branch. Replace the annotation with `_Conditions approved: <name, …> @ <SHA>_` from the answer; the design is already synced, so the implementer does not edit it.
5. If the designer keeps the approved form instead, remove the annotation. If the implementation cannot go on with that form, write `_Blocked: <reason>_`, report it, and stop.

The user is not asked to approve a condition change. The conditions of a completed spec are listed in the validation report, where the user reads them.

A change of explanation only needs no approval: re-sync the design when there is one, and show the new explanation in the final report.

A `small` spec that is a target changes a model that already exists. When it turns out to need a new model, it leaves `small` by the rules of the plugin's `rules/change-size.md` ("Raising and lowering"): the model files alone go over the file limit.

## The Lean version

Skills do not change the Lean version (`lean/lean-toolchain`). It changes only when the user asks (`lean/README.md`, "版の上げ方").
