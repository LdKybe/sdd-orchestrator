---
name: discovery
description: Entry point for new work. Determines the best action path or work decomposition (create new spec, mixed decomposition, or no spec needed) and refines ideas through structured dialogue.
allowed-tools: Read, Write, Edit, Glob, Grep, Agent, Skill, WebSearch, WebFetch, AskUserQuestion
argument-hint: <idea-or-request>
---

# kiro:discovery Skill

The entry point for new work. Decide from the project's current state which action path the request takes, and for work that needs a new spec, interview the user, research, choose an approach, and leave the result on disk as `brief.md` (and `roadmap.md` for several specs) so the spec skills can continue from it.

## Rules that always hold

- **Judgment questions go into the QA record** `.kiro/specs/<work-name>/qa/`, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md` and `rules/discovery-qa.md`: the interview, the choice of approach (Step 5), a scope decision (Step 6). Whether to make a spec and how many specs to split the work into is not a question: you decide it (Step 2, Step 6) and tell the user (Step 8). Write the question into its file before telling the user about it. The record is what the QA screen shows and what later phases read, so a question asked only in the chat or on a question card never reaches either.
- **Discovery has no checkpoint in the chat.** It decides the action path itself (Step 2) and tells the user at the end (Step 8); it does not ask permission to research externally (`rules/discovery-research.md`); and it does not ask the user to confirm shared understanding or the final direction. Each spec's requirements approval is where the user approves.
- **While any question is `未回答`, `回答済`, or `回答済(変更)`, do not go on to Step 5 or to Step 7.** When every question is `確定` or `取り下げ`, go on without asking.
- **The QA record is the record of the interview** and is never moved or deleted. Re-read it after a resume or context compaction; conversation text does not survive either.
- **Results live on disk.** For Path C/D/E, write `brief.md`, `research.md`, and `roadmap.md` (as the path needs) before suggesting the next command; what stays only in the conversation is lost when the session ends.
- **Research before commitment.** Approaches are proposed after the similar-systems and technology-options research of `rules/discovery-research.md` has run, or was skipped with a stated reason.
- **Discovery ends by suggesting the next command.** It does not run spec generation itself.
- Path B has no interview and creates no QA record.
- **Every request that needs a spec gets a new spec.** A request that changes what an existing feature does (an extension, enhancement, or fix of behavior an earlier spec built) is a new spec that changes that feature's baseline (`${CLAUDE_PLUGIN_ROOT}/rules/baseline.md`). A completed spec is never extended or rewritten, so it stays the record of the change it was.

- **Existing behavior stays unless the user asked to remove it.** A spec is a request to change what exists. Only the user's own words or a settled answer remove existing behavior; your inference does not (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, "What may remove existing behavior"). Do not write a removal nobody asked for into the scope, the approach, or an assumption, and do not add one when splitting the work into specs. Behavior that cannot be kept together with the request is a question of the interview.

## Steps

### Step 1: Lightweight scan

Gather metadata only; the path is decided from it, and full contents are loaded in Step 3 only for the paths that need them.

- **Specs inventory**: glob `.kiro/specs/*/spec.json` and read each for `name`, `phase`, and `approvals`.
- **Steering**: which of `product.md`, `tech.md`, `structure.md`, `roadmap.md` exist in `.kiro/steering/` (existence only).
- **Roadmap**: if `.kiro/steering/roadmap.md` exists, read it. It holds the project-level context (approach, scope, constraints, spec list) of an earlier discovery; use it to restore that context before asking anything.
- **Top-level structure**: list the project root, without recursing.
- **QA records**: glob `.kiro/specs/*/qa/index.yaml`. For each, note its work name and the number of unsettled questions: the sum of `未回答`, `回答済`, and `回答済(変更)` under `counts`. For a `qa/` folder without `index.yaml`, count those statuses in the `status:` lines of its `Q-*.yaml` files. The questions themselves are read in Step 4.

If there are no specs and no steering, note "greenfield project" and go on.

### Step 2: Determine the action path

From the request and the Step 1 metadata:

A request that changes an existing feature takes Path C, D, or E like any other: the new spec names the features it changes in the brief's `## Baseline` section, and its requirements say which of their current requirements they add, replace, or remove. There is no path that adds to an existing spec.

**Path B: No spec needed**
- The request is a bug fix, config change, simple refactor, or trivial addition
- No meaningful part of the request needs a spec boundary
- The request does not change any requirement of an existing feature either

**Path C: New single-scope spec**
- The request fits in one spec: a new feature, or a change to one or more existing features

**Path D: Multi-scope decomposition needed**
- The request spans multiple domains or would produce 20+ tasks in a single spec

**Path E: Mixed decomposition**
- The request contains a mix of one or more new specs and direct-implementation work that needs no spec

For Path B, skip Steps 3-7: recommend the next action as in Step 8 and stop.
For Path C/D/E, decide the path yourself and go on without asking the user to confirm it: the user leaves the path to you, and how large the work is often shows only after the interview. If the interview or research shows that the work is larger or smaller than the path assumed, decide the path again in Step 6. Step 8 tells the user the path that was decided.

**Work name (Path C/D/E)**: once the path is decided, decide the kebab-case work name that holds the interview; the QA record is the folder `.kiro/specs/<work-name>/qa/`. For Path C it is the feature name. For Path D/E, choose one name for the whole interview, even if it later splits into several specs. If Step 1 found a QA record for this same work, reuse its work name. The record does not move later: if the feature name changes, the brief's `## QA` line still points to the original folder. If neither the interview nor the choice of approach produces a question, no QA record is created and the `## QA` line says so; if the interview had no question, the approach question creates the record.

### Step 3: Deep context loading (Path C/D/E)

Read yourself, because the dialogue with the user needs it:
- `product.md` and `tech.md` (if they exist), for goals, constraints, and the tech stack
- `requirements.md` of an existing spec the request is adjacent to, to see its boundary and avoid overlap
- `.kiro/baseline/<feature>/requirements.md` of each existing feature the request changes, when it exists (the feature's current requirements; `${CLAUDE_PLUGIN_ROOT}/rules/baseline.md`)

Delegate the codebase exploration to a subagent. Exploring means reading many files of which only a summary matters here, and the interview needs the room.
- Give it the user's request, and ask for a summary under 200 lines: (1) tech stack and frameworks, (2) directory structure and key modules, (3) patterns and conventions, (4) the areas relevant to the request. For Path D/E also: natural domain boundaries, existing module separation, and which existing features the request changes versus which boundaries are new.
- Do not dispatch it for a small or obvious request where the top-level listing from Step 1 is enough.

Keep what you load into your own context under about 500 lines.

### Step 4: Understand the idea

Run the interview with the `kiro:grilling` skill, recording questions and answers in the QA record. In this order:

1. **Read the rules**: `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md` (the QA record: its files, how questions are written and checked, how answers are received), then `rules/discovery-qa.md` from this skill's directory (what is particular to the interview, and where it overrides `kiro:grilling`). Follow both; they are not repeated here.
2. **Load grilling**: call the Skill tool with `kiro:grilling`.
3. **Confirm it loaded**: grilling's instructions are in context when you can see the design tree, rounds over the frontier, a recommended answer for every question, and facts looked up by you versus decisions left to the user. If they are not, read `${CLAUDE_PLUGIN_ROOT}/skills/grilling/SKILL.md` and follow it. If that file does not exist either, do not start the interview: tell the user that the `kiro:grilling` skill was not found, and stop.
4. **Interview**: as `kiro:grilling` says, under the rules of `qa-record.md` and the overrides of `rules/discovery-qa.md`, in `.kiro/specs/<work-name>/qa/`. If that record already exists (a resumed discovery), read it first (`index.yaml`, then the unsettled questions, as the rules' Resuming says) and continue from it without re-asking `確定` questions. Take the first branches of the design tree from these viewpoints, boundary discovery before feature detail:
   1. **Who and why**: Who has the problem? What pain does it cause?
   2. **Desired outcome**: What should be true when this is done?
   3. **Boundary candidates**: What are the natural responsibility seams in this work? Where could this be split so implementation can proceed independently?
   4. **Out of boundary**: What should this spec explicitly NOT own, even if related?
   5. **Existing vs new**: Which existing features does this change, and which parts are genuinely new boundaries? (Both become new specs; a change to an existing feature is recorded in the new spec's `## Baseline`.)
   6. **Upstream / downstream**: What existing systems, specs, or components does this depend on? What future work is likely to depend on this?
   7. **Constraints**: Are there technology, timeline, or compatibility constraints?
5. **Similar-systems research**: once viewpoints 1-2 are clear and before asking the boundary questions (viewpoints 3-5), read `rules/discovery-research.md` and run its "Similar systems" research. Its findings sharpen the boundary questions, so the user is not asked what existing systems already answer.

Ask only what you cannot infer from the loaded context; what steering or the user's description already settles is not a question. The aim here is the cleanest responsibility boundaries that can later become specs, tasks, and review scopes, not final owners.

**Gate before Step 5**: stay in this step while any question is unsettled; when every question is `確定` or `取り下げ` and no new question remains, go on to Step 5 without asking the user to confirm shared understanding. A resumed discovery that finds every question settled goes on the same way. See "Ending the interview" in `rules/discovery-qa.md`.

### Step 5: Propose approaches

First run the "Technology options" research in `rules/discovery-research.md`; each approach cites the findings it rests on.

Propose 2-3 concrete approaches, each with: a one-line name, how it works (2-3 sentences), pros, cons, and a rough effort (small / medium / large). Recommend one and say why. Then write the choice of approach into the QA record as a judgment question (see "After the interview: choosing the approach" in `rules/discovery-qa.md`) and wait for it to be settled.

Once it is settled, dispatch a subagent to verify viability before Step 6. A check by a context that did not argue for the approach is less inclined to wave problems through, and its page reading stays out of yours.
- Give it the chosen tech stack and key libraries and the use case.
- Ask it to check: (1) are these technologies still actively maintained, (2) any license incompatibility (for example GPL contamination), (3) do the components actually work together for the use case, (4) any known showstopper (critical bugs, security vulnerabilities, platform limitations); and to return only the issues found, or "No issues found".

If it finds issues, present them and revisit the approach as a changed answer or a new question in the QA record (see "Changed answers" in `qa-record.md`). Otherwise go on to Step 6.

### Step 6: Refine

- Address the user's questions or concerns about the approaches.
- Narrow scope if needed: favor smaller, deliverable increments and cleaner responsibility seams.
- For Path D/E, decide the work decomposition with dependency ordering yourself (it is not a question for the QA record; Step 8 tells the user):
  - each new boundary-worthy feature is one spec
  - changes to existing features belong to the new specs; each spec names the features it changes
  - truly small direct-implementation items are listed separately instead of being forced into a spec
  - dependencies between specs and workstreams are explicit
  - choose vertical slices (end-to-end value) or horizontal layers by what the project needs
- If what the interview and research established no longer fits the path of Step 2 (a single spec turns out to need several, or several turn out to fit in one), decide the path again here, without asking the user, and proceed by the new path.
- When the approach question and every scope question raised here are settled, go on to Step 7 without asking the user to confirm the direction.

### Step 7: Write files to disk

**Change size (Path C/D/E)**: for every brief written in this step, first decide that spec's change size, `small`, `standard`, or `large`, by `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`, from what the interview, the research, and the chosen approach established; for `small`, estimate from the code which files the change touches. Each new spec gets its own size. Write the size and its reason into the brief's `## Change Size` section; later phases read it to know which documents the spec gets before implementation and how much design. The size follows from the rule and the facts, so it is decided here and is not a question for the QA record.

**Lean target (Path C/D/E)**: for every brief written in this step, also decide whether that spec is a Lean target, by `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`. First read the project's setting `.kiro/settings/lean.yaml` ("Whether the project uses Lean" in that rule) from the project folder, not from the worktree you work in (`${CLAUDE_PLUGIN_ROOT}/rules/project-settings.md`): with `enabled: false`, the spec is not a target, the reason names the setting, and whether it should be a target is not asked; when it has any other value or cannot be read, decide as below and say so in the message that suggests the next command. Otherwise decide by the criterion: whether its change adds or changes a rule that can be stated as formulas, with at least one condition that is not a restatement of the rule's definition. When it cannot be settled, the spec is a target; a project without the Lean tools (`lean/check`) does not change this, since the design installs them. Each new spec gets its own decision, and the implementation language does not change it. Write it into the brief's `## Lean` section: for a target, which rule and one condition about it; otherwise why there is none; and when the implementation language has no helper that runs a model from its tests, say so and that building it is part of the spec. Like the size, it is decided here and is not a question for the QA record.

**Scope sources (Path C/D/E)**: in every brief written in this step, each item of `## Scope` (`In` and `Out`) comes from the user's request or from a settled answer in the QA record, and ends with its source mark in parentheses, in the form the requirements use: `(依頼)` for the request (`(request)` in a brief written in English), `(Q-03)` for an answer, `(依頼、Q-03)` for several. Write one item per line so that each carries its own mark. An item that neither the request nor an answer covers is not written into the scope: if the work needs it, ask it as a question of the interview before this step. The brief becomes the source the requirements are checked against, and the user reads it to see what was asked for; an item you added yourself would be inherited by the requirements as if it had been requested. No automated check and no reviewer compares the brief's scope with its sources; the marks are what lets the user check it by eye. (Its Japanese is reviewed, as Wording review below says.)

**The user's words (Path C/D/E)**: every brief written in this step has the section `## 利用者の言葉` (`## User's Words` in a brief written in English): the sentences the user wrote about this spec, the first request and every later instruction, quoted as written with the date, not reworded, shortened, or put together (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, "The records"). `kiro-behavior` later compares the quotes in the requirements with this section character for character, so a sentence you changed or left out cannot be the ground of a removal. Answers stay in the QA record and are not copied here. For Path D/E, each brief gets the user's sentences that bear on its spec; a sentence that bears on several goes into each.

**Removals in the scope (Path C/D/E)**: an item of `## Scope` that removes existing behavior says what the user will no longer be able to do, not only the name of the part that goes. Behavior that is only tied to it is not part of the item: if the user's words or an answer do not name it, it is kept, and the brief does not say otherwise. When the work is split, the removals of all the briefs together are the ones the user asked for and no more: moving a part between specs, or giving it a spec of its own, is not a reason to remove it.

**For Path C (single spec)**:

Write `.kiro/specs/<feature-name>/brief.md` with this structure:

```
# Brief: <feature-name>

## 利用者の言葉
- [the first request, YYYY-MM-DD]: 「[the user's sentences, exactly as written]」
- [each later instruction that bears on this spec, the same way]

## Problem
[who has the problem, what pain it causes]

## Current State
[what exists today, what's the gap]

## Desired Outcome
[what should be true when done]

## Approach
[chosen approach and why]

## Scope
- **In**:
  - [what this feature includes, one item per line, each ending with its source mark: (依頼) or (Q-NN)]
- **Out**:
  - [what's explicitly excluded, one item per line, each ending with its source mark]

## Boundary Candidates
- [responsibility seam 1]
- [responsibility seam 2]

## Out of Boundary
- [explicit non-goals this spec does not own]

## Upstream / Downstream
- **Upstream**: [existing systems/specs this depends on]
- **Downstream**: [likely consumers or follow-on specs]

## Existing Spec Touchpoints
- **Adjacent**: [neighbor specs or modules to avoid overlapping]

## Baseline
- **Changes**: [each existing feature whose current requirements this spec adds to, replaces, or removes, one per line: `<feature>` -- baseline at `.kiro/baseline/<feature>/` exists, or no baseline yet (gathered from the earlier specs at reflection; `${CLAUDE_PLUGIN_ROOT}/rules/baseline.md`)]
- **New features**: [features this spec creates, if any]

## Constraints
[technology, compatibility, or other constraints]

## Change Size
- **Size**: standard | large | small
- **Reason**: [which criterion of `${CLAUDE_PLUGIN_ROOT}/rules/change-size.md` applies, and to what; or that neither applies, and for `small`, the files the change is expected to touch]

## Lean
- **Target**: yes | no
- **Reason**: [by `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`: which rule can be stated as formulas, and one condition about it; or why there is none. When the language has no helper that runs a model from its tests, say so]

## QA
- Interview record: `.kiro/specs/<work-name>/qa/`
```

**For Path D (multi-spec decomposition)**:

Write `.kiro/steering/roadmap.md` with this structure:

```
# Roadmap

## Overview
[Project goal and chosen approach -- 1-2 paragraphs]

## Approach Decision
- **Chosen**: [approach name and summary]
- **Why**: [key reasoning]
- **Rejected alternatives**: [what was considered and why it was rejected]

## Scope
- **In**: [what the overall project includes]
- **Out**: [what is explicitly excluded]

## Constraints
[technology, compatibility, timeline, or other project-wide constraints]

## QA
- Interview record: `.kiro/specs/<work-name>/qa/`

## Boundary Strategy
- **Why this split**: [why these spec boundaries improve independence]
- **Shared seams to watch**: [cross-spec boundaries needing careful review]

## Specs (dependency order)
- [ ] feature-a -- [one-line description]. Dependencies: none
- [ ] feature-b -- [one-line description]. Dependencies: feature-a
- [ ] feature-c -- [one-line description]. Dependencies: feature-a, feature-b
```

Then write `.kiro/specs/<feature>/brief.md` in the Path C format for every feature listed under `## Specs (dependency order)`; each spec starts from its brief (`/kiro:spec-init <feature>`), so it can be taken up in a conversation of its own.

**For Path E (mixed decomposition)**:

Use the same roadmap structure as Path D, plus these additional sections:

```
## Direct Implementation Candidates
- [ ] small-item-a -- [why this stays direct implementation]
- [ ] small-item-b -- [why this stays direct implementation]

## Specs (dependency order)
- [ ] new-feature-a -- [one-line description]. Dependencies: none
- [ ] new-feature-b -- [one-line description]. Dependencies: new-feature-a
```

`## Specs (dependency order)` holds the specs only: it is the list of the specs still to write. True no-spec work goes under `## Direct Implementation Candidates`, and `brief.md` is written only for the specs.

**Re-entry (`roadmap.md` already exists)**: read it to restore the project context before asking anything, and pick the next spec from the status of the completed ones. Write `brief.md` for the next new spec only (just in time). Update `roadmap.md` if scope or ordering changed, preserving completed items and prior phases; a request that expands the project is appended as a new phase.

**Research log (Path C/D/E)**: in the same pass, write `.kiro/specs/<feature>/research.md` for each new spec with the results of the discovery research (similar systems, technology options, viability), following "Persisting research" in `rules/discovery-research.md`. `/kiro:spec-design` reads this file, so research done here is not repeated there.

**Wording review (Path C/D/E)**: once the files of this step are written, and before Step 8, have every `brief.md` and `research.md` written or changed in this step reviewed for natural Japanese, and fix what the review finds, as `${CLAUDE_PLUGIN_ROOT}/rules/wording-review.md` says (it covers a folder that has `brief.md` and no `spec.json` yet; `roadmap.md` is not reviewed). Right before Step 8 tells the user, `kiro-wording status <feature>` exits 0 for each of these specs.

**QA record (Path C/D/E)**: every `brief.md` written here has the `## QA` line pointing to the QA folder of Step 4. For Path D/E, `roadmap.md` and every `brief.md` point to the same single folder, even when its work name differs from the spec's feature name.

**Split marker (Path D/E)**: when the work is split into two or more specs and the work name of Step 2 differs from every spec's name, write `.kiro/specs/<work-name>/split.json` as `{"split_into": ["<feature>", ...], "date": "YYYY-MM-DD"}`: the specs it was split into, in the roadmap's dependency order, and today's date. The spec list hides a folder that has this file, so the interview folder no longer shows as a spec of its own. Commit it with the other files of this step so that it reaches main with them. When the work name is one of the specs' names, do not write it: that folder is that spec.

**QA transfer (Path D/E)**: when the work is split into two or more specs, copy each settled question (`status: 確定`) that a spec needs into that spec's QA record (`.kiro/specs/<feature>/qa/`), with Write, keeping its number and content as they are. In the copy, set `interview` to the spec's name, add a history entry 「<work-name> の Q-NN から転記」, and increase `version` by 1 (`rules/qa-record.md`). Create the spec's `interview.yaml` if it has none, and add one item to its `findings` that gives the original record's path (`.kiro/specs/<work-name>/qa/`) and says it holds the earlier questions for this spec ("Where to write" in `rules/qa-record.md`). Skip the spec whose name is the work name: its record is the original.

Read the written files back to confirm they exist.

### Step 8: Suggest next steps

Suggest the next command and stop. First tell the user, in plain words, the path that was decided and what happens next: what will be made and in what order (for example 「スペックを 1 つ作って、要件・設計・タスクの順に進めます」, 「スペックを 2 つに分け、<名前> から順に進めます」, 「スペックは作らずに直します」). Do not use the names of this skill's paths (Path B to E) or other names internal to these steps: the user does not know them. This is a notice, not a question. For Path C/D/E, state with it each new spec's change size and reason, one line per spec, and until when the user can name a different size (by the rule: `small` until the requirements are approved; `standard` or `large` until the design is approved, and for a `small` spec until its implementation is complete). For a `small` spec, say also that it goes to implementation once its requirements are approved, without a design or tasks. On the same line, state whether the spec is a Lean target and why (one clause), and, for a target whose language has no helper that runs a model from its tests, that building it is part of the spec; the user can name it a target or not until its design is approved (for a `small` spec, until its implementation is complete). Say once, for all the specs, where you read `.kiro/settings/lean.yaml` and the value you read, or that the project folder has no such file (`${CLAUDE_PLUGIN_ROOT}/rules/project-settings.md`). This is a notice, not a question: discovery ends here as it always does. If the user names a different size while this conversation is still open, rewrite that brief's `## Change Size` section with it, giving the user's instruction as the reason; if the user says a spec is or is not a Lean target, rewrite its `## Lean` section the same way.

- Path B: direct implementation, without a spec
- Path C: `/kiro:spec-init <feature-name>`; `/kiro:spec-quick <feature-name>` only when the user explicitly wants to continue immediately
- Path D: `/kiro:spec-init <first-feature-name>` in this conversation, for the first spec in the roadmap's dependency order; each other spec is started the same way in a conversation of its own, one per spec. A spec that builds on another can write its requirements right away, and its design after the design of the spec it builds on is committed
- Path E: by the new-spec part of the decomposition: exactly one new spec → `/kiro:spec-init <new-feature-name>`; several → as in Path D, one conversation per spec
- Re-entry: `/kiro:spec-init <next-feature-name>`; if several specs remain, as in Path D, one conversation per spec

The agent `kiro:designer` does not take the specs of a split itself: it returns the split (each spec's name, what it covers, and its dependencies) to its caller, and the orchestrator gives each spec to a spec manager of its own.
