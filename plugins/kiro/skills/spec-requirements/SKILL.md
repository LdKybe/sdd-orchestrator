---
name: spec-requirements
description: Generate EARS-format requirements based on project description and steering context. Use when generating requirements from project description.
allowed-tools: Read, Write, Edit, Glob, Grep, Agent, WebSearch, WebFetch, AskUserQuestion
metadata:
  shared-rules: "ears-format.md, requirements-review-gate.md"
---

# kiro:spec-requirements Skill

Write `.kiro/specs/{feature}/requirements.md`: what the feature must do, as numbered requirements with EARS acceptance criteria. How it is built belongs to the design phase.

## Rules that always hold

- A judgment question goes into the spec's QA record `.kiro/specs/{feature}/qa/`, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md` (read it before writing the first question; it also says how to continue a record that discovery started). Then tell the user and stop. The record is what the QA screen shows and what later phases read, so a question asked only in the chat or on a question card never reaches either.
- **Every acceptance criterion names its source, and nothing without a source enters the document.** A source is the user's request or a settled answer in the QA record. A requirement you would add yourself is a proposal: it goes to the user as a choice and enters only if chosen. `rules/requirements-sources.md` from this skill's directory has the rules; an instruction not to widen the scope does not hold by itself, so they are enforced by a source review and a hook.
- **Existing behavior stays unless the user asked to remove it.** Only the user's own words or a settled answer are a ground for a removal; your inference, the brief's summary, and the reasons listed in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` ("What may remove existing behavior") are not. For a spec with `"behavior_check": true` in `spec.json`, approval is asked for only after `kiro-behavior requirements {feature}` exits 0 and the second AI's reading has left nothing open (step 3).
- While a question of this phase is unsettled, do not write `requirements.md` or update `spec.json`, even when an auto-approve flag was given. Requirements that contain your own assumption get approved as if the user had decided them. Continue from the draft once every question is settled.
- Approving the requirements is a checkpoint: ask for it in the chat, not in the QA record. For a `small` spec, this approval is the only one before implementation, so the reply is recorded here (see Output).
- Write the document in the language set in `spec.json` (`language`; `en` if it is not set).

**What is a judgment question here**: functional scope (what is in, what is out), user-observable behavior ("when X happens, what should the user see?"), business rules, limits and edge cases, non-functional expectations the user can observe, adjacent expectations that change what users or operators see, and any scope ambiguity or contradiction you find in the project description or the brief. A missing project description is one too.

**What is not**: technology choices, architecture patterns, API and data design, internal component structure, and how a non-functional target is reached. These are decided in design. The test: if an acceptance criterion can be written without naming a technology, it belongs here.

## Steps

### 1. Gather context

Reuse what the conversation already holds and load only what is missing:
- `.kiro/specs/{feature}/spec.json`, `brief.md` if it exists (discovery's problem, approach, scope decisions, boundary candidates), and `requirements.md` (the project description)
- The change size, `change_size` and `change_size_reason` in `spec.json` (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`). A `small` spec goes from these requirements to implementation, without a design or tasks. Its requirements are drafted, checked, and questioned by the same steps as for any other size, including what they say about adjacent specs whose requirements they replace.
- Steering: `product.md`, `tech.md`, `structure.md`; other steering files only when they bear on the feature's scope, users, domain rules, or compliance, security, and operational constraints
- Skills the user asked for, and local skills or playbooks relevant to the feature's domain (design, accessibility, UX); read only the guidance you need
- `rules/ears-format.md` from this skill's directory (EARS syntax), `rules/requirements-sources.md` (sources, source marks, proposals, the source review), and `${CLAUDE_PLUGIN_ROOT}/templates/specs/requirements.md` (document structure)
- The sources of this spec, as `rules/requirements-sources.md` defines them: the brief (without one, the Project Description) and every `確定` question of the QA record
- When `spec.json` has `"baseline": true`: `${CLAUDE_PLUGIN_ROOT}/rules/baseline.md` ("Marking a spec's requirements"), and the current requirements `.kiro/baseline/<feature>/requirements.md` of each feature the brief's `## Baseline` names (a feature without that file has no baseline yet). These say what each feature does now; they are context for the marks, not sources of this spec

- When `spec.json` has `"behavior_check": true`: `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`, and the source files that make each changed feature behave as it does now, whether or not the feature has a baseline. The source, not a document, says what exists

**Existing code**: when the brief, `research.md`, or steering already point at the code this feature touches, read that code yourself; what you learn is needed for drafting, and a subagent would only hand back a summary you then have to trust. Delegate to a subagent in two cases only, because both would otherwise flood the context you need for drafting:
- The relevant code is not located yet and finding it means sweeping many directories. Give the subagent the feature area and ask for a summary under 150 lines: what already exists, the relevant interfaces, and the patterns new requirements should align with.
- The requirements depend on outside knowledge (standards, domain rules) that takes several web pages to establish. Give it the question and ask for the findings with their sources.

When both apply, launch them together; they do not depend on each other. A small or greenfield project needs neither.

### 2. Draft

Keep the draft in the conversation until step 3 passes. Draft from the sources only.
- Group related behavior into requirement areas. Write every acceptance criterion in EARS, with a concrete subject (the system or service name for software).
- Requirement headings carry a leading numeric ID only ("Requirement 1", "1.", "2 Feature ..."), never "Requirement A": design, tasks, and validation trace requirements by these numbers. If an existing document uses other labels, renumber it consistently.
- Describe behavior the user or operator can observe; leave out implementation.
- End every acceptance criterion with its source mark (`rules/requirements-sources.md`). What no source covers stays out of the draft: note it as a proposal.
- When `spec.json` has `"baseline": true`, put one baseline mark on the line right after each requirement heading: `_Baseline: <feature> R-<number>_` when the requirement replaces that current requirement of the feature (write the whole new requirement), `_Baseline: <feature> new_` when it is new behavior. List the current requirements the spec removes under `## Baseline Removals` (`- <feature> R-<number>: <reason>`). A requirement that changes two features is split into two. These marks say where each requirement goes, not where it came from: they are separate from the source marks, and the source review does not check them.
- When `spec.json` has `"behavior_check": true`, find the existing behavior that would be gone if the requirements were followed as written, while you draft (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`):
  - For each current requirement the spec replaces or removes, go through its criteria one by one: each is still in the new requirement word for word, or says the same in a new criterion, or is gone. Note where each went for `behavior.md`.
  - For every changed feature, and above all one with no baseline, read the present source and the callers of what changes, and ask what a user can do today that they could not do afterwards.
  - Compare each thing that would be gone with the user's own words and the settled answers, not with the brief's summary. With no ground there, write a requirement that keeps it, or, when it cannot be kept, hold a question for step 3.
  - Write what the user did ask to remove under `## Behavior Removals`, each item as what the user can no longer do, with its ground. Write `- なし` when nothing is removed.
- Always write `Boundary Context`: what is included, what is excluded (`Out of scope`, never empty; when the sources do not say what is out, that is a judgment question, not a guess), and what the feature expects from adjacent systems or specs. This continues discovery's `Boundary Candidates` and becomes design's `Boundary Commitments`; do not assign architecture ownership here.

### 3. Check, then write

In this order; `requirements.md` is not written before step 4 of the list, and `spec.json` is not updated before steps 5 and 6 pass.

1. **Your checks**: run the checks in `rules/requirements-review-gate.md` from this skill's directory on the draft and repair what they find. If a check cannot pass because the project description is ambiguous, contradictory, or underspecified, that is a judgment question: hold it for item 3.
2. **Source review**: have the draft checked against the sources by a reviewer that did not write it, as "Source review" in `rules/requirements-sources.md` says (one fresh subagent, given the source paths and the draft only; once per draft). Move every criterion it returns as not traceable out of the draft and into the proposals, and correct the marks it names. This is part of this step, not a separate phase or command, and no flag skips it.
3. **Questions**: if there is a proposal or a judgment question, write it into the QA record (proposals as "Proposals" in `rules/requirements-sources.md` says) and stop. When the answers arrive, add the chosen proposals to the draft with that question's number as their mark, and go on; they are not reviewed again.
4. **Write** `.kiro/specs/{feature}/requirements.md`. A hook checks the written file (source marks, `Out of scope`, and, for a spec with `"baseline": true`, the baseline marks) and reports errors to you. While it reports any, repair the file; do not update `spec.json` and do not ask for approval. If it reports that the check could not run, verify the two mechanical checks on sources in the review gate yourself.
5. **Existing behavior** (when `spec.json` has `"behavior_check": true`; `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` has the forms and the wording of the request to the reader):
   - Write `.kiro/specs/{feature}/behavior.md`: `## Sources` for each changed feature with no baseline, and under `## Accounts` where each criterion went that is no longer there word for word. Without either, the file is not needed.
   - Run `kiro-behavior requirements {feature}` and repair the documents until it exits 0. Exit 1 names each thing without an account and each removal without a ground: keep the behavior, or ask. Never invent a ground or an account to pass. Exit 2 is not a pass.
   - Have the second AI read, as "The second AI" → "While the requirements are written" says: one fresh subagent, given only what is listed there. For every `INFERRED`, `WEAKER`, and `UNLISTED` it returns, change the requirements so that the behavior stays, or ask the user; then run the command again and have the corrected items read by a fresh subagent. While one is left, do not go on: when it needs the user, word the requirements so that the behavior stays, write the question into the QA record, and stop without updating `spec.json`.
   - Without a way to launch a subagent, stop here and return the reading to your caller, as that section says.
6. **Wording review**: have `requirements.md` reviewed for natural Japanese and fix what the review finds, as `${CLAUDE_PLUGIN_ROOT}/rules/wording-review.md` says. Do not update `spec.json` or ask for approval before `kiro-wording status {feature}` exits 0. When the requirements change later (on the user's request), the changed file is reviewed again before you tell the user, and item 5 is done again for what changed.
7. **Update `spec.json`** (a hook runs `kiro-behavior requirements` before this write, or before the commit of it, and refuses it unless the check passes):
   - `phase: "requirements-generated"`
   - `approvals.requirements.generated: true`
   - `updated_at`: the current timestamp

## Output

In the language of `spec.json`, briefly: the requirement areas (3-5 bullets), that `requirements.md` and `spec.json` were updated, who did the source review (another AI, or you; `rules/requirements-sources.md`), who did the wording review (another AI, or you: 「点検は本人」), **what the user will no longer be able to do** (every item of `## Behavior Removals`, in full, with its number and its ground, so that the user sees it without opening the file; or one sentence that nothing is removed), and a request to approve or ask for changes. If the answer adds or removes content, record that decision as a judgment question before changing `requirements.md`.

For a `small` spec, the request to approve also states the change size and its reason, that the change goes to implementation once the requirements are approved, without a `design.md` or `tasks.md`, and the command to use after approval, `/kiro:impl {feature}`. When the user approves in the chat, record it in `spec.json`: `approvals.requirements.approved: true`, `ready_for_implementation: true`, and `updated_at`. The design and tasks approvals stay `false`.

Whenever you record an approval in a spec with `"behavior_check": true`, of any size, commit it at once with the requirements, as "Commit the approval" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` says.

Next step once approved: `/kiro:spec-design {feature}` (or with `-y` to approve the requirements and continue in one go). For an existing codebase, `/kiro:validate-gap {feature}` first is optional. For a `small` spec: `/kiro:impl {feature}` (or `/kiro:impl {feature} -y` to approve the requirements and implement in one go).
