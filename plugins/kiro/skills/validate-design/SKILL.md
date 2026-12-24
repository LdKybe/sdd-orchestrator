---
name: validate-design
description: Interactive technical design quality review and validation. Use when reviewing design before implementation.
allowed-tools: Read, Write, Edit, Grep, Glob, AskUserQuestion
argument-hint: <feature-name>
metadata:
  shared-rules: "design-review.md"
---

# kiro:validate-design Skill

Review a technical design with the user and decide whether it is solid enough to move on to tasks: a GO/NO-GO decision, at most 3 critical issues, and the strengths worth keeping. This is optional; it catches problems before they become tasks.

## Rules that always hold

- If `.kiro/specs/{feature}/design.md` does not exist, stop and point to `/kiro:spec-design {feature}`. If `spec.json` does not mark the design as generated, say so and review anyway.
- **A judgment question goes into the spec's QA record** `.kiro/specs/{feature}/qa/`, following `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md` (read it before writing the first question): a clarifying question about intent, or a choice between the alternatives you propose for a critical issue. The record is what the QA screen shows and what later phases read, so a question asked only in the chat or on a question card never reaches either.
- If a critical issue needs the user's decision, write the question, tell the user, and give NO-GO until it is settled.
- This skill does not edit `design.md`; revisions go through `/kiro:spec-design`. The only files it writes are the QA files, with Write and Edit.
- Explaining findings, strengths, and the GO/NO-GO assessment stays in the chat. Moving on to tasks after GO does not wait for the user's approval: give the next command.
- At most 3 critical issues, only those that significantly affect success. The review is quality assurance, not a search for perfection: accept acceptable risk, since a longer list buries the issues that matter.
- Review in the language set in `spec.json`.

## Steps

### 1. Gather context

Reuse what the conversation already holds and load only what is missing:
- `.kiro/specs/{feature}/spec.json`, `requirements.md`, and `.kiro/specs/{feature}/design.md`
- Steering: `product.md`, `tech.md`, `structure.md`; other steering files only when they bear on architecture boundaries, integrations, runtime prerequisites, domain rules, security or performance constraints, or team conventions that affect implementation readiness
- Skills the user asked for, and local skills or playbooks relevant to the feature's domain (design, accessibility, UX); read only the guidance you need
- `rules/design-review.md` from this skill's directory (review criteria, process, and output format)
- For a spec whose `lean_target` is true, the model folder named in `lean_models` (`lean/Models/<name>/`): its `Statements.lean` holds the conditions and their explanations that the `## Lean Model` section copies
- The codebase: the existing architecture patterns, naming conventions, and component structure the design has to fit

### 2. Review

Follow the process in `rules/design-review.md`: Analysis → Critical Issues → Strengths → GO/NO-GO.
- Take the conversation into account: the earlier discussion of the requirements and the design intent the user stated.
- Review with the user rather than handing down a verdict: explain the findings and propose alternatives in the chat. Every suggestion has to be something that can actually be done.
- Name the strengths as well as the weaknesses.

### 3. Decide and point to the next step

Give a clear GO/NO-GO decision with its rationale, then:
- **GO**: apply agreed improvements if any, then `/kiro:spec-tasks {feature}`, which records the design as approved when it starts (`-y` would only approve the requirements).
- **NO-GO**: address the critical issues, re-run `/kiro:spec-design {feature}`, then validate again with `/kiro:validate-design {feature}`.

## Output

In the language of `spec.json`, in the output format of `rules/design-review.md`: a review summary of 2-3 sentences, the critical issues (at most 3), 1-2 design strengths, and the final assessment with the next steps.
