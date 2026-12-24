# Requirements Review Gate

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Checks to run on the draft before `requirements.md` is written. Repair what is local to the draft. A check that cannot pass because the project description or steering is ambiguous, contradictory, or underspecified is not repaired by guessing: it is a judgment question. Hold it until the source review has run, then write it into the QA record (the plugin's `rules/qa-record.md`) together with any proposals, at the "Questions" item of the skill's step 3, and stop there, so that the user gets every question of the draft in one round.

## Mechanical checks

These break later phases when they fail, so verify each one by scanning the draft:
- **Numeric IDs**: every requirement heading has a numeric ID (1, 2, ...), with no alphabetic labels mixed in. Design and tasks refer to criteria as `N.M`.
- **Acceptance criteria**: every requirement has at least one numbered acceptance criterion, and each criterion follows `ears-format.md`.
- **No implementation language**: no database, framework, library, or API-pattern names that belong in `design.md`.
- **Source marks**: every acceptance criterion ends with a source mark in the form `requirements-sources.md` gives (`(brief)`, `(Q-03)`, `(brief、Q-03)`).
- **Out of scope**: `Boundary Context` is present and its `Out of scope` has at least one item.
- **Baseline marks** (only when `spec.json` has `"baseline": true`; the plugin's `rules/baseline.md`): every requirement has exactly one mark on the line right after its heading, `_Baseline: <feature> new_` or `_Baseline: <feature> R-<number>_`; every `R-<number>` exists in `.kiro/baseline/<feature>/requirements.md`; every line under `## Baseline Removals` has the form `- <feature> R-<number>: <reason>`; no current requirement is touched twice (two replacements, or a replacement and a removal).

- **Behavior removals** (only when `spec.json` has `"behavior_check": true`; the plugin's `rules/behavior.md`): `## Behavior Removals` is present after `## Requirements`, with `- なし` or one item per removal in the form `- D-<number>: <what the user can no longer do>(<ground>)`; every ground is a quote from the user's words or a `確定` question; every criterion of a current requirement that the draft replaces or removes is still there word for word, or its place is noted for `behavior.md` (which is written after `requirements.md`). The command `kiro-behavior requirements` checks this again after the file is written.

## Coverage and boundary

- Within what the sources put in scope (`requirements-sources.md`), the draft covers the core user journeys, the main error cases, and the edge conditions a user or operator can see. A journey, error case, or edge condition the sources do not cover is not added to make the draft complete: it is a proposal.
- Business and domain rules, compliance, security and privacy expectations, and operational constraints that shape visible behavior are stated when the sources put them in scope.
- Where the feature touches adjacent systems, specs, or workflows, the draft says what it expects from them and what it does not own, in user- or operator-observable terms and without prescribing components, layers, or internal ownership.
- No criterion takes away existing behavior in passing: words such as "only", "instead of", "no longer", or a full list of what a screen shows, remove whatever they leave out. Either the removal is an item of `## Behavior Removals` with its ground, or the criterion is worded so that the behavior stays.
- Each criterion describes a single behavior that design and validation can verify. Vague words ("fast", "robust", "secure") are replaced by concrete observable expectations wherever the source material supports it.
- The same obligation is not stated in two requirements.
