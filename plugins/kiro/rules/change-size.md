# Change Size: How Much Design a Spec Gets

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Every spec has a change size. It decides which documents a spec gets before implementation and which sections its `design.md` contains, so that the documents are as long as the change needs. The `kiro:*` skills that decide, record, read, or show the size point here.

## The three sizes

- `small`: a narrow change that is easy to reverse. The spec has requirements and goes to implementation once they are approved, without a `design.md` or a `tasks.md`.
- `standard`: the default for a change that is not `small`.
- `large`: the change meets at least one of the criteria below.

## When a change is `large`

A change is `large` when either of these holds, however few files it touches:

1. **It contains a decision that is hard to reverse.** Changing the decision later would mean reworking one of these:
   - **Stored data**: a file or record format, a schema, or where the data is kept, when another version of the product must still read what this one wrote (a later version, or an earlier one after a rollback).
   - **A contract with an external party**: an API, protocol, or file shape that someone outside this repository depends on, so that it cannot be changed from this side alone.
   - **User authentication**: how a user signs in, to the product or through it to an outside service, and where the credentials are kept.
   - **The deployment mechanism**: how what the project builds reaches the environment it runs in.

   The decision counts whether the brief already settles it or leaves it to design.
2. **It spans features.** The change does not fit inside one spec's boundary: it defines or changes a seam between this spec's feature and a feature that another spec owns and goes on owning. A seam is an interface that both sides depend on, or a data shape they share. Using another feature's interface as it stands does not change a seam. Neither does taking over part of a feature that an earlier, completed spec built and changing it inside this spec's own boundary, even when that rewrites the earlier spec's requirements for that part; nor does editing a file that another spec also edits.

When the criteria and the known facts do not settle it (for example, it is not yet known whether the stored format will change), the size is `large`. A design with every section costs reading time; a design that skipped a hard-to-reverse decision costs rework.

## When a change is `small`

A change is `small` when both of these hold:

1. It meets neither criterion for `large`.
2. It changes (adds, edits, or deletes) at most **5 files**, counted without test files and without the files in the spec's own folder (`.kiro/specs/<feature>/`). A test file is a file inside a test directory (`tests/`, `test/`, `__tests__/`) or a file whose name has a test form (`test_*`, `*_test.*`, `*.test.*`, `*.spec.*`).

The limit counts files, not lines: the files a change touches can be estimated by reading the code before implementation, and counted during implementation with `git diff --name-only`. Test files stay out of the count so that writing thorough tests never pushes a change over the limit. The files of a Lean model folder (`lean/Models/<name>/`; see the plugin's `rules/lean-model.md`) and `lean/lakefile.toml` count like any other file.

When the criteria and the known facts do not settle whether a change is `small` or `standard`, the size is `standard`.

Decide from these criteria and from the facts already found: the interview, the research, the brief, the requirements, the code. The size is a classification by rule: the skill decides it and reports it, and does not ask the user to choose it. The user corrects it when they disagree (see "The user's word").

## Who decides, and when

- **Discovery** decides the size of every new spec, from all three sizes, when it writes that spec's `brief.md`.
- **The design skill** decides it at the start of design when the spec has no recorded size, in `spec.json` or in the brief, and no `design.md` (a spec that did not get a size from discovery). It decides between `standard` and `large`: such a spec goes through design, so `small` comes only from discovery or from the user.

## Where it is recorded

In `brief.md`, written by discovery, between `## Constraints` and `## QA`:

```markdown
## Change Size
- **Size**: standard | large | small
- **Reason**: [which criterion applies, and to what; or that neither applies]
```

In `spec.json`, as two keys that are written together:

- `change_size`: `"small"`, `"standard"`, or `"large"`
- `change_size_reason`: one or two sentences in the spec's language

Spec initialization copies both from the brief's `## Change Size` section. The design skill writes them when it decides the size, raises it, or finds the size in the brief and not yet in `spec.json`. The implementation skill writes them when it raises `small`. Once `spec.json` has them, it is the record: later skills and tools read `spec.json`, and the brief's section stays as what discovery decided.

## Telling the user

State the size and its reason in a message the skill sends anyway: discovery with the next command it suggests; the requirements skill, for a `small` spec, with its request to approve the requirements; the design skill, for a `standard` or `large` spec, with its report of the design. The statement is a notice, and the skill goes on without waiting for a reply to it.

## The user's word

The user may name a different size while that size can still shape the spec's documents:

- `small`: until the requirements are approved.
- `standard` or `large`: until the design is approved, which `/kiro:spec-tasks` records when it starts (the user does not approve the design separately). For a `small` spec, which has no design, until its implementation is complete.

The skill running at that moment records it (in `spec.json`, or in the brief's section while `spec.json` does not exist yet), gives the user's instruction as the reason, and works by that size from then on. If `design.md` is already written, the design skill rewrites it for the new size before it is approved. When the named size takes a `small` spec to `standard` or `large`, the steps of "Raising and lowering" for a `small` spec apply as well.

A size named after its deadline is not recorded: the skill running says that the size can no longer change this spec's documents, and that further change goes into a new spec.

A size the user named holds until the user changes it. When a skill finds that a criterion holds for a spec the user set to `standard`, it keeps `standard` and says which criterion it found, and in what, in the message that reports the design, so that the user decides with that in view before the tasks are started. When the implementation skill finds that a change the user set to `small` does not fit, it keeps `small`, stops, and asks the user in the QA record whether to continue as `small` or to switch.

## Raising and lowering

The design skill raises `standard` to `large` as soon as one of the criteria turns out to hold while it designs. It updates the record and says why. The one exception is a size the user named (see "The user's word"). After the design is approved, the size stays as it is. Lowering `large` to `standard` is the user's decision alone.

The implementation skill raises `small` as soon as the change turns out not to fit while it implements: the files changed go over the limit, or a hard-to-reverse decision or a seam with another feature appears. It raises the size to `standard` or `large` by the criteria above, updates the record, and tells the user to continue with `/kiro:spec-design {feature}`. A `small` the user named is the exception (see "The user's word").

Whenever a `small` spec becomes `standard` or `large`, by the implementation skill or by the user's word, the skill that changes the size also:

- sets `ready_for_implementation` in `spec.json` to `false`, since a design and tasks come next;
- keeps the approved requirements as they are, so that the design starts from them;
- adds `_Switched: <size>: <reason>_` under the item of `implementation.md` when the spec has one; the reason is what the implementation skill found, or the user's instruction. When the spec has no `implementation.md` but this feature has commits that carry `Task: small`, it first creates the record from the template, listing those commits in its notes, so that the spec is recognized as switched.

## A switched spec

A spec that has `implementation.md` and a `change_size` of `standard` or `large` was switched from `small`. The design, tasks, implementation, and validation skills recognize it by exactly this test. Its earlier commits carry `Task: small` and stay in history. The design and tasks skills read `implementation.md` and build on the change those commits already made; the implementation and validation skills include those commits in the first review and in validation.

## What a `small` spec contains

A `small` spec has `requirements.md`, its QA record, and, from the start of implementation, `implementation.md` (the implementation record, from the plugin's `templates/specs/implementation.md`). The design and tasks skills, called on a `small` spec, stop without writing and point to `/kiro:impl {feature}`, or to naming `standard` or `large` when the user wants a design (until its implementation is complete; see "The user's word"). When the user names `standard` or `large` in that call, the design skill records it (see "The user's word") and designs.

Its `spec.json` moves through these states:

| State | `phase` | Requirements approved | Design and tasks (`generated`, `approved`) | `ready_for_implementation` | Item in `implementation.md` |
|---|---|---|---|---|---|
| Requirements written | `requirements-generated` | `false` | `false` | `false` | no file |
| Requirements approved | `requirements-generated` | `true` | `false` | `true` | no file |
| Implementing | `requirements-generated` | `true` | `false` | `true` | `- [ ] small:` |
| Implemented | `requirements-generated` | `true` | `false` | `true` | `- [x] small:`, then `_Reviewed:_` (or `_Review skipped:_` when `review` is `none`) |
| Complete | `implementation-complete` | `true` | `false` | `true` | `- [x] small:` |
| Switched | `requirements-generated` | `true` | `false` | `false` | `- [ ] small:` with `_Switched:_`; `change_size` is `standard` or `large` |
| Held | `requirements-generated` | `true` | `false` | `true` | `- [ ] small:` with `_Blocked: size: ..._` |

- The requirements approval is recorded in any of three ways, each writing `approvals.requirements.approved: true`, `ready_for_implementation: true`, and `updated_at`: the requirements skill on the user's approval reply in the chat, `/kiro:impl {feature} -y`, or `/kiro:spec-quick {feature} --auto` when its requirements phase ends.
- The design and tasks approvals keep `generated` and `approved` at `false`, so that the record shows only documents the spec has. The approvals stay booleans and the phase stays one of the existing values.
- Validation moves the phase to `implementation-complete` when it returns GO with the item checked.

## A spec without a recorded size

A spec with no recorded size, in `spec.json` or in the brief, that already has a `design.md` was designed before it had a size. Its design keeps the sections it has, every skill handles it as it did before specs had a size (with a design and tasks), and its `spec.json` stays as it is. A spec with no recorded size and no `design.md` gets `standard` or `large` at the start of design.

## What the size means for `design.md`

Section names are those of the plugin's `templates/specs/design.md`.

- **`small`**: the spec has no `design.md`. Its implementation works from the requirements, the brief's scope, and the existing code.
- **Every design written under a size** has `Boundary Commitments` (with `This Spec Owns`, `Out of Boundary`, `Allowed Dependencies`, and `Revalidation Triggers`), `File Structure Plan`, `Design Decisions`, and `Testing Strategy`.
- **`standard`**: those four, plus any other template section without which an implementer would build the wrong thing.
- **`large`**: the whole template, written as designs were before specs had a size: every section, with the template's optional sections when they are relevant. Its `Design Decisions` include the decision that made the change large (the hard-to-reverse decision, or the seam with the other feature): what was decided, why, and what was not chosen.
