# QA Review: Checking Questions Before the User Sees Them

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Before the user is told about a round of judgment questions, a reviewer subagent reads them as the user will, and the writer fixes what it finds. The reviewer also checks that the Japanese reads naturally, by the points of `wording-review.md`. This file says how to ask for that review, what the reviewer checks, what it returns, and how many rounds there are. It is read from `qa-record.md` (Writing order, step 3). How to write a question is in `qa-record.md`; the headings, length guides, and words to avoid are in `qa-style.yaml`: the project's `.kiro/settings/rules/qa-style.yaml`, or the plugin's `rules/qa-style.yaml` when the project has none. The natural-Japanese review, its record (`kiro-wording`), and the project's list of unnatural words (`.kiro/settings/wording.yaml`) are in the plugin's `rules/wording-review.md`.

## When

After you wrote this round's question files and the automatic check reported no problem, and before you tell the user about them. Review the whole round's set of questions at once, with one reviewer.

Only questions you wrote or rewrote in this round are reviewed. Recording an answer, a conclusion, or a withdrawal is not reviewed.

## Launching the reviewer

Launch one fresh subagent with the Agent tool (not a fork: it must not inherit your reasoning). It reads the files the way the user will, without what you know.

## What to give the reviewer

Give it only these paths:

- the question files of this round (`.kiro/specs/<name>/qa/Q-NN.yaml`);
- `interview.yaml` of the same QA record (the user can read it too);
- The plugin's `rules/qa-record.md`, `rules/qa-review.md` (this file), and `rules/wording-review.md`.

Do not give it the conversation, what you looked up, your reasons, or a summary of what the user wants. A reviewer that knows them reads past the gaps the user will trip on.

## What the reviewer checks

1. Run the lint tool on the question files, from the project root:
   `qa-check lint <question file> …`

   Go through each reported point. Unless it is a false positive (for example a long name that cannot be shortened), it is a fix. If the command cannot run (it says that it cannot read the project's `qa-style.yaml` when the project has none), check the same points by reading, against `qa-style.yaml`.

   Then run `kiro-wording lint <question file> …`. Every word it reports is a fix.
2. Read each question as the user, who has not seen the research, the code, or the conversation:
   - From the first line alone (the `decide` line), can the user tell what to decide?
   - Does the question ask about one thing only?
   - Is anything listed in "What the background leaves out" of `qa-record.md` in it?
   - Is there an unexplained word (a term the user has not used in this QA record and the question does not explain)?
   - Does each choice say only what the user gets and its main cost, in a sentence or two?
   - Does the Japanese read naturally? Check the four points of "読み直し役がすること" in `wording-review.md` (coined words, wording translated from English, a word used in an unusual sense, a sentence that reads two ways), and leave out what that section says not to check.
3. Record the review of each question file: `kiro-wording reviewed <question file> --findings <number of points for that question>` (`--findings 0` for `問題なし`).

## What the reviewer returns

For each question, in number order, exactly one of:

- `Q-NN: 問題なし`
- `Q-NN: 直す`, followed by bullets, one per point: the field, what is wrong, and how to fix it. For a point about natural Japanese, give the quote, the reason, the fix, and the kind (`言葉` or `文`), as "指摘の返し方" in `wording-review.md` says.

Do not return rewritten text of the question; say what to change. The reviewer does not edit the question files (or any QA record file): only the writer changes them, with Write and Edit, so that the version number and the automatic check work as `qa-record.md` says.

## Rounds

Count the reviews of the same set of questions.

1. **First review.** If every question is `問題なし`, there is no fix: tell the user.
2. If any question is `直す`, fix those points with Edit (increase `version` as usual), then ask for a **second review** of the same set, with a fresh reviewer and the same inputs. Add every point of the kind `言葉` to the list of words, as "言葉の一覧に加える" in `wording-review.md` says.
3. **After the second review**: if there is no fix, tell the user. If there are fixes, make them, run `kiro-wording settle <question file>` for each question you fixed, and tell the user without a third review.

Before telling the user, run `kiro-wording status <name>` as Writing order, step 3, of `qa-record.md` says.

## When no subagent can be launched

If the Agent tool is not available, or you are the agent `kiro:spec-manager` (which may call only the roles), do the review yourself: run `qa-check lint` and `kiro-wording lint`, read each question against the points in What the reviewer checks, and fix what you find. Then record each question file with `kiro-wording reviewed <question file> --findings 0 --self`. The spec manager may not write the project's list of words: it names the words it would add in what it returns. Then add 「点検は本人」 to the message that tells of the round (the chat message, or what you return to your caller), so the user knows no other reader checked it.
