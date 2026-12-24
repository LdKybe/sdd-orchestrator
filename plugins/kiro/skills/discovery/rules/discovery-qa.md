# Discovery Interview

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Rules for the discovery interview (Step 4). Read it before the first round and again after a resume or context compaction.

**Read the plugin's `rules/qa-record.md` first.** It defines the QA record that holds the interview (its files and how to write them), how questions are written and checked, the chat message for a round, question cards, how answers are received, withdrawal, and resuming. Everything there applies to the interview. This file adds only what is particular to the discovery interview.

## Core rules

- The interview's questions and answers live in the QA record of the work name chosen in Step 2, the folder `.kiro/specs/<work-name>/qa/`, not in the conversation. This is the interview's record; the "Where to write" list of `qa-record.md` does not move it.
- The interview is not over while any question is unsettled. Do not move on to Step 5 until every question is `確定` or `取り下げ` (see Ending the interview).

- Existing behavior the request does not mention is kept, and that is not a question. Whether to remove it is one only when it cannot be kept together with the request. Never write a removal that neither the user's words nor an answer covers into `assumptions`, even when you were told to go on without asking about what can be read from the request (the plugin's `rules/behavior.md`, "What may remove existing behavior"; how to write the question: `qa-record.md`, "Asking about a removal").

## Relation to grilling

Run the interview the way the plugin's `skills/grilling/SKILL.md` says: map the design tree, ask the whole frontier in rounds, recommend an answer for every question, look up facts yourself, leave decisions to the user, and finish when the frontier is empty. The rules below and in `qa-record.md` override grilling on four points; on these points, this file and `qa-record.md` take precedence over grilling:

1. **Question bodies go to the question files, not the chat.** Do not post grilling's `❓ **Q1** ...` round format. In the chat, give only the QA record's folder path, the number and title of each question in this round, and how to answer (see "Chat message for a round" in `qa-record.md`).
2. **Facts without a subagent.** If you cannot use subagents, or were told not to, look the facts up yourself (Read, Glob, Grep) instead of dispatching one. Never ask the user for them.
3. **Discovery research counts as settled facts.** Anything already answered by the discovery research (`rules/discovery-research.md`), steering, or existing specs is a fact. Do not ask about it.
4. **No final confirmation.** Grilling's last sentence (do not act until the user confirms a shared understanding) does not apply in discovery. When every question is settled and the frontier is empty, go on to Step 5 without asking; understanding is confirmed later by each spec's requirements approval. Discovery never starts implementation: it ends at Step 8 by suggesting the next command and stopping.

Grilling's "word each question so 'yes' accepts your recommendation" does not apply: the user answers each question by number, or with 「推奨どおり」 to accept the recommendations.

## Ending the interview

- While any question is `未回答`, `回答済`, or `回答済(変更)`, the interview is not over. Do not go on to Step 5 or write discovery results.
- When every question is settled and the frontier is empty, the interview is over: go on to Step 5 without asking. You may say in one line in the chat that the interview is over and you are moving to the approaches; do not wait for a reply. The same holds when a resumed discovery finds every question settled.

## After the interview: choosing the approach

The choice among the approaches proposed in Step 5 is a judgment question. After presenting the approaches in the chat, write the choice as the next question in the same QA record (the approaches as its choices, your recommendation marked), and wait for it to be settled before the viability check and Step 6. The same applies to any later scope decision in Step 6 that changes the brief or the roadmap (what is in and what is out). Whether to make a spec and how many specs to split the work into is not a question: decide it yourself and tell the user in Step 8. Once these questions are all settled, go on to Step 7 without asking the user to confirm the direction as a whole.

## One QA record per interview

There is exactly one QA record per interview, in the folder of the work name chosen in Step 2. When discovery splits into several new specs (Path D/E), the interview still uses that single folder; the roadmap and each brief point to it. Later phases of each spec write their questions as `qa-record.md` "Where to write" says (in the spec's own folder, referring back to this one when the folder differs).
