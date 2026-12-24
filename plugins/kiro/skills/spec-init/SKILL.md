---
name: spec-init
description: Initialize a new specification with detailed project description
allowed-tools: Bash, Read, Write, Edit, Glob, AskUserQuestion
argument-hint: <project-description>
---

# Spec Initialization

Create the folder and the two starting files of a new spec: `spec.json`, and a `requirements.md` that holds only the project description. Requirements, design, and tasks are written by the later skills.

## Rules that always hold

- A judgment question (a missing point of the project description, an ambiguous feature name) goes into the QA record, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md`; read that file before writing the first question. Then tell the user and stop. The record is what the QA screen shows and what later phases read, so a question asked only in the chat or on a question card never reaches either.
- While a question is unsettled, write neither `spec.json` nor `requirements.md`. Later phases treat whatever is in them as decided.
- Before the name is decided, the QA record goes into the folder of the name you recommend (`.kiro/specs/<recommended-name>/qa/`), and it never moves afterwards. If the chosen name differs, add a line `QA: .kiro/specs/<recommended-name>/qa/` to the Project Description when you write the new spec's `requirements.md`; without it the later phases cannot find the answers ("Where to write" in `qa-record.md`).

## Steps

1. **Brief and earlier answers**: if the argument names an existing spec folder, or the description matches one, read what it holds. `.kiro/specs/{feature-name}/brief.md` (written by `/kiro:discovery`) is the project description. Settled questions in its `qa/` (from an earlier run that stopped) are part of the description too, so do not ask them again.
2. **Project description**: it has to say (a) who has the problem, (b) the current situation, and (c) what should change. A brief that covers the three needs no question. Otherwise ask for each missing point as a judgment question; a gap filled with your own assumption becomes a requirement nobody chose.
3. **Feature name**: kebab-case, 2-4 words, taken from the description. A folder `.kiro/specs/<name>/` that has no `spec.json` and holds only `brief.md` and/or `qa/` is this spec's own folder (discovery, or an earlier run that stopped on a question, created it), so use it. If another spec already has the name, append `-2`, `-3`, ... and tell the user. If the description allows clearly different names, ask.
4. **Files**: read `${CLAUDE_PLUGIN_ROOT}/templates/specs/init.json` and `${CLAUDE_PLUGIN_ROOT}/templates/specs/requirements-init.md`, fill them in, and write `spec.json` and `requirements.md` into the spec folder.
   - `{{FEATURE_NAME}}` → the feature name
   - `{{TIMESTAMP}}` → the current UTC time in ISO 8601
   - `{{PROJECT_DESCRIPTION}}` → the user's description; with a brief, one paragraph that summarizes it (the brief stays in the folder as the source, so do not paste it in). Without a brief, write the user's sentences as the user wrote them, not reworded: this section is then the record of the user's words, and a removal of existing behavior can only quote it (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, "The records")
   - `language` in `spec.json` → the code of the language the user writes in; keep the template's value only when that is unclear
   - `change_size` and `change_size_reason` in `spec.json` → when the brief has a `## Change Size` section, add these two keys with its size and reason (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`). A spec whose brief has no such section, or that has no brief, gets its size at the start of design, so its `spec.json` is written as the template has it
   - `lean_target` and `lean_target_reason` in `spec.json` → when the brief has a `## Lean` section, add `lean_target` (`true` when its `**Target**` line says `yes`, `false` when it says `no`) and `lean_target_reason` with its reason (`${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`). Without that section, leave both out: the design skill decides it at the start of design
   - `baseline_start` in `spec.json` → the output of `git rev-parse HEAD` (the commit the spec starts from). The template's `"baseline": true` makes the spec take part in reflecting into the baselines (`${CLAUDE_PLUGIN_ROOT}/rules/baseline.md`); the reflection compares the feature's revision at this commit with its revision when the spec is reflected. Outside a git repository, and in one that has no commit yet (`git rev-parse HEAD` fails), leave `baseline_start` out
   - `behavior_check` in `spec.json` → stays `true` as the template has it: the spec takes part in the check that no existing behavior disappears unasked (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`). That check compares with the commit in `baseline_start`. Neither key is changed after this step. Where `baseline_start` is left out, leave `behavior_check` out too: there is no start to compare with, and `final` would exit 2 for good. Tell the user that this check does not run for the spec, and why

## Output

In the language of `spec.json`, briefly: the feature name and why it fits, a one-sentence summary, the files created, and the next command `/kiro:spec-requirements <feature-name>`.
