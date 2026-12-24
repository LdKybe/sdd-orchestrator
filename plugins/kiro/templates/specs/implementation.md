# Implementation Record: {{FEATURE_NAME}}

- [ ] small: {{SUMMARY}}
  _Reviewed: <short SHA>_
  _Review skipped: review = none_
  _Blocked: <reason>_
  _Switched: <standard|large>: <what was found>_
  _Lean baseline: <short SHA>_
  _Conditions pending: <name, …>_
  _Conditions approved: <name, …> @ <SHA>_

## Test Interfaces

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|-----------|----------|--------|-------------|-------|--------------|
| <name the code uses> | <inputs, outputs, errors a test needs> | <New, Extended, or Existing> | <the skeleton's value, `passes on <interface>`, or —> | <listed interfaces it calls, or —> | 1.1 |

## Test Boundaries

| Boundary | Real check | Fake | Requirements |
|----------|------------|------|--------------|
| <kind, and what the code crosses it through> | <the few marked tests that cross it for real, or none> | <what the other tests put in its place> | 1.1 |

## Implementation Notes
- <one line per finding>

> **Creating the record**: `kiro:impl` writes `.kiro/specs/{feature}/implementation.md` from this template when the implementation of a `small` spec starts (or, when a `small` spec with `Task: small` commits is switched before it has a record, the skill that switches it; the plugin's `rules/change-size.md`, "Raising and lowering"): the title, the unchecked item with a one-line summary of the change, no annotation lines, the headings `## Test Interfaces` and `## Test Boundaries` with nothing under them yet, and an empty `## Implementation Notes`. This guidance stays in the template.
>
> **Fixed parts**: the start of the item line (`- [ ] small:`, `- [x] small:` once done), the start of each annotation (`_Reviewed:`, `_Review skipped:`, `_Blocked:`, `_Switched:`, `_Lean baseline:`, `_Conditions pending:`, `_Conditions approved:`), and the headings `## Test Interfaces`, `## Test Boundaries`, and `## Implementation Notes` are written in English exactly as shown, in that order; so are the column names of both tables and the `Status` values. Resume, `kiro:spec-status`, review, validation, and the trial tools read them. The summary, the reasons, the contracts, and the notes are written in the spec's language (`language` in `spec.json`).
>
> **Annotations**: one per line, indented two spaces under the item, and only those that apply.
> - `_Reviewed:_` after the reviewer approved the change, with the short SHA of HEAD.
> - `_Review skipped:_` when `review` is `none`.
> - `_Blocked:_` while the item is held, with the reason. `_Blocked: size: <what was found>_` when the change does not fit a `small` the user named.
> - `_Switched:_` when the spec left `small`, with the new size and what was found (or the user's instruction).
> - `_Lean baseline:_` for a spec that is a Lean target, with the short SHA of HEAD when implementation starts or the spec becomes a target (the plugin's `rules/lean-model.md`, "Changing conditions").
> - `_Conditions pending:_` while a condition change waits for `kiro:designer` (when the implementer may not write the model folder), with the names to change; replaced by `_Conditions approved:_` with the same names and the commit that holds the approved form once approved. With more than one model, names are written `<model>.<name>`.
>
> **Test Interfaces**: a `small` spec has no design, so `kiro:impl` settles here, before any test or code is written, which interfaces the change is tested through: the outermost functions of the feature, with no inner function (the plugin's `rules/test-rules.md`, "Entry points"). The table has the columns of the design template's `### Test Interfaces`: `Status` is `New`, `Extended`, or `Existing`; a `New` or `Extended` interface has the fixed value its skeleton returns (`passes on <interface>` when it returns what another listed interface gives it); `Calls` names the listed interfaces it calls. A change that adds or changes no code interface has one line in place of the table: `No test interface: <reason>`. Whoever runs `kiro:impl` writes this section. Review and validation read it as the list the tests are checked against.
>
> **Test Boundaries**: written with `## Test Interfaces`, before any test or code. It lists the places where the change's code leaves its process (starting another process, writing a file, the network and HTTP ports, the clock), with the columns of the design template's `### Test Boundaries`: the few tests that cross each one for real (`Real check`, marked `boundary`, or `none`) and what the other tests put in its place (`Fake`). A change that crosses no boundary has one line in place of the table: `No test boundary: <reason>`. Tests replace these boundaries and nothing else (the plugin's `rules/test-rules.md`). The conversation that runs `kiro:impl` writes it; review and validation read it.
>
> **Implementation Notes**: one line per finding that later work needs (a runtime quirk, a pattern to follow, an answer from the QA record).
