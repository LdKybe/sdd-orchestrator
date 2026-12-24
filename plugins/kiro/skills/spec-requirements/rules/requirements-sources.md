# Requirement Sources

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Rules that keep `requirements.md` to what the user asked for. An instruction not to widen the scope does not hold on a large task, and an author who reviews their own draft finds only a minority of what they added. So every acceptance criterion names its source, what has no source goes to the user as a choice, and a reader who did not write the draft checks it against the sources.

## The sources

A requirement comes from one of these, and from nothing else:

- **The request**: what the user asked for. In a spec with a brief, `brief.md` is its record: discovery writes the brief's scope only from the user's request and answers, and the user reads the brief, so what the brief puts in scope counts as requested. Without a brief, the request is the Project Description in `requirements.md`.
- **An answer**: a question of the spec's QA record whose status is `確定` (its `answer` and `conclusion`). A brief may point to a record in another folder (its `## QA` line); that record counts too.

Steering, existing code, other specs, common practice, and your own judgment of what a good feature has are not sources. They may show that something is missing; what is missing then becomes a proposal (below), not a requirement.

**A removal of existing behavior needs more.** Only the user's own words (the brief's `## 利用者の言葉`; without a brief, the Project Description) or an answer can be its ground. The brief's `Scope` is a summary an agent wrote: a removal that stands there and not in the user's words is not requested. Behavior that nothing mentions is kept (the plugin's `rules/behavior.md`).

The brief's `Scope` → `Out` and `Out of Boundary` are sources for what the document excludes.

## Source marks

End every acceptance criterion with its source in parentheses:

- `(brief)` when it comes from the request and the spec has a `brief.md`: the brief is the record of the request, and the reader can open it. Write the word `brief` as it is, in every language
- `(依頼)` when it comes from the request and the spec has no brief, so the request is the Project Description (`(request)` in a document written in English)
- `(Q-03)` when it comes from the answer to that question
- `(brief、Q-03)` or `(Q-01、Q-04)` when it rests on several

The mark is the last thing in the criterion; a full stop may follow it. A criterion that states only what the request or an answer says gets that mark. A criterion that goes further than its source (another case, another actor, a limit the source does not give) is not covered by the mark: split it, keep the part the source says, and treat the rest as a proposal.

A hook checks the form after `requirements.md` is written (a criterion without a mark, a missing or empty `Out of scope`) for specs whose `spec.json` has `"requirement_sources": true`. It does not check that a mark is true; the source review below does.

## Out of scope

`Boundary Context` is required, and its `Out of scope` lists what this document decided not to do. Take the items from the sources. If the sources give nothing to list, do not fill it with guesses: ask as a judgment question (an open question, or choices that list candidate exclusions).

## Proposals

A proposal is a requirement you would add that no source covers: an error case nobody mentioned, a setting, a neighbouring feature, a non-functional target.

- Keep proposals out of the draft. Collect them while drafting and while checking.
- Drop a proposal you cannot recommend for the aim of this request. Ask only for those where you can say what the user loses without it.
- Ask for all of them in **one** question in the QA record with `select: 複数可`, one choice per proposal, written as the plugin's `rules/qa-record.md` says (a question has 2 to 4 choices):
  - `background`: split by the headings of `qa-record.md` (the `headings` of `.kiro/settings/rules/qa-style.yaml`). The `decide` line says that these are additions the user did not ask for and that the user chooses which to build. Under `now`, one bullet per choice with one concrete example: what happens when it is chosen, and what happens when it is not (name the screen or message the user would see). A choice the user cannot picture gets no useful answer.
  - each choice: what gets built, in one or two lines, in plain words.
  - `recommended: true` on the choices you recommend, with the reason in `recommendation` in terms of the request's aim, not of how little work it is.
- **One proposal only**: a question needs two choices, so ask it with `select: 1 つだけ`: A builds it, B does not. Mark the one you recommend. It enters the draft only when A is chosen.
- **Five or more**: split them into several `複数可` questions of 2 to 4 choices each, related proposals together, and ask them in the same round.
- Stop until every such question is settled, as for any judgment question.
- **Chosen** proposals enter the draft as criteria marked with that question's number (`(Q-05)`). Text the user added to the answer is part of the answer: follow it.
- **Unchosen** proposals are written nowhere in `requirements.md`: not as criteria, not under Out of scope, not as notes. The QA record keeps them.

When the user later asks, in the chat or at approval, to add or remove something, record that as a judgment question first; its number is the mark.

## Source review

After your own checks pass and before `requirements.md` is written, a reviewer that did not write the draft checks every criterion against the sources. Launch one fresh subagent (not a fork: it must not inherit your reasoning). Give it only:

- the paths of the sources: `brief.md` (or, without one, `requirements.md` for its Project Description) and the QA folder(s), with the instruction to read only questions whose status is `確定`
- the full draft, as text
- this file's path, for the definitions of a source and a mark

Do not give it your reasons, your list of proposals, or a summary of what the user wants. Ask it to return, for each acceptance criterion by its number, exactly one of:

- `TRACEABLE`: with the words of the source it rests on, quoted
- `NOT_TRACEABLE`: no source says this, or the criterion goes beyond what its source says (say which part)
- `WRONG_MARK`: a source covers it, but not the one the mark names (give the right one)

and nothing else: no rewrites, no suggestions for new requirements.

Then:

- `NOT_TRACEABLE`: take the criterion (or the part named) out of the draft and add it to the proposals. Do not argue for it and do not send it back for a second opinion; if it matters, the user will choose it. The rule about dropping proposals you cannot recommend applies to it too.
- `WRONG_MARK`: correct the mark.
- A criterion that removes existing behavior and that the reviewer finds in the brief's `Scope` only is `TRACEABLE` here, but it still needs its ground in the user's words or an answer. That is checked afterwards by `kiro-behavior requirements` and the second AI (the plugin's `rules/behavior.md`), which this review does not replace.
- The review runs once per draft. Criteria added afterwards from chosen proposals are the user's choice and are not reviewed again.

If the host cannot launch subagents (you are a subagent yourself), do the same check yourself, criterion by criterion, quoting the source words for each, and report the review as `inline`; otherwise it is `independent`. Say which in the message that asks for approval, in the language of the spec (in Japanese: 「点検は別の AI」 for `independent`, 「点検は本人」 for `inline`).
