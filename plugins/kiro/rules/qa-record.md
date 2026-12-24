# QA Record: Questions to the User in Spec Work

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Rules for every question you put to the user during spec work, at every phase, and for the QA record that holds those questions. The `kiro:*` skills point here. Read it before you write the first question of a phase, and again after a resume or context compaction.

The discovery interview adds its own rules on top of this file: the plugin's `skills/discovery/rules/discovery-qa.md`.

## When this applies

**Spec work** is any work done with the `kiro:*` skills that create, advance, or check a spec (`.kiro/specs/<feature>/`): discovery, spec-init, requirements, gap validation, design, design validation, tasks, spec-quick, implementation, and implementation validation.

During spec work, a **judgment question** is a question whose answer changes what goes into the spec's documents (brief, requirements, design, tasks) or into the implementation: scope, behavior, edge cases, which option to take, what to do when a task plan turns out wrong.

- **Every judgment question goes into the QA record**, at every phase, with no exception. Never ask one only in the chat text, and never ask one only on a question card.
- **Checkpoints are not judgment questions.** Approving the requirements is asked and answered in the chat, as before. The design and the tasks are not waited on: `/kiro:spec-tasks` records their approvals, and no one asks "may I go on to the next phase?" after the requirements. Their result is recorded in `spec.json`, not in the QA record. If a checkpoint answer comes with a decision about content (「承認。ただし範囲から X を外して」), that decision is a judgment: record it as a question in the QA record.
- **Facts are not questions.** Never ask what code, config, existing documents, steering, or research can answer. Look it up yourself (see Before writing: the check).
- Work outside spec work (a bug fix, a config change, a question with no spec behind it) is not covered: ask as you normally would.

## Core rules

- The judgment questions and their answers live in the QA record, the folder `.kiro/specs/<name>/qa/` (see Where to write), not in the conversation.
- Write the QA record files only with the **Write** and **Edit** tools, never with Bash. The web chat finds the record from those tool events, and the automatic check runs only after Write and Edit (a file written with Bash is never checked).
- Write every question into its question file **before** telling the user about it.
- The phase is not done while any of its questions is unsettled (see The gate).
- The question files are the source of truth. After a resume or compaction, re-read the record (see Resuming) instead of relying on memory.

## Where to write

Decide the QA record (the folder) for a judgment question like this:

1. **Discovery interview**: the folder of the work name chosen in discovery's Step 2 (see `discovery-qa.md`). This takes precedence over the rest of this list.
2. **The spec's name is not decided yet** (for example, spec-init is still choosing it): create the record in the folder of the name you propose (`.kiro/specs/<proposed-name>/qa/`). If the name later changes, never move the record; the spec's folder refers to it instead: right away, in a `QA:` line of the Project Description in its `requirements.md` (`QA: .kiro/specs/<proposed-name>/qa/`), and in `findings` when the spec's folder gets its own QA record (see below).
3. **The spec's own folder already has a QA record** (`.kiro/specs/<feature>/qa/interview.yaml` exists, for example from discovery): write into it, numbering after the highest existing number. Do not create a second record.
4. **The spec's own folder has no QA record**: create one there (`.kiro/specs/<feature>/qa/`), starting with `interview.yaml` (see Writing order). In its `purpose`, say which phase the questions are for (「要件を書く前に決めておくことを確かめます」). If the spec's discovery interview lives in another folder (for example, the brief's `## QA` line points to `.kiro/specs/<name>/qa/`), or the spec started from a record under another name (point 2), add one item to `findings` that gives that folder's path and says it holds the earlier questions for this spec.

One spec has one QA record for all its phases after discovery. Never split it per phase (no separate "requirements record" and "design record"); questions of later phases continue the numbering.

## The gate

- **Write, tell, stop.** After writing a round of judgment questions, tell the user in the chat (see Chat message for a round) and stop. Do not keep working on the phase's documents in the same turn.
- **Do not finish the phase while a question is unsettled.** While any question you wrote for this phase is `未回答`, `回答済`, or `回答済(変更)`, do not write the phase's final document (for example `requirements.md`, `design.md`, `tasks.md`), do not advance `phase` or `approvals` in `spec.json`, and do not mark the task or the feature done.
- **Auto-approval does not skip it.** `-y`, `--auto`, and any other "do not stop for approval" flag skip checkpoints only. If a judgment question is needed, write it and stop even then.
- **Continue after the answers.** When answers arrive (in the chat, by the send message, or by 「ファイルに書いた」), receive them (see Receiving answers). When every question of this phase is `確定` or `取り下げ`, continue the phase where it stopped. For the requirements phase, the approval is still a separate checkpoint in the chat.
- **Resume.** When the phase is resumed in another conversation or after compaction, read the QA record first (see Resuming); never re-ask a `確定` question.

## Who writes the questions

Who meets a judgment question decides how it is handled.

- **A conversation in no role** (the user called a `kiro:*` skill in it directly) writes the question into the QA record itself, under these rules, and applies The gate.
- **The agent `kiro:designer`** writes the questions of its own work (discovery, requirements, design, tasks) into the QA record itself, under these rules. It cannot reach the user: where these rules say to tell the user in the chat, it returns to its caller with what it is waiting for (the QA record's folder and the question numbers), and does not wait.
- **The agent `kiro:spec-manager`** writes the questions that other agents raise: the point a 【質問】 states, as a question under these rules. Then it returns the same way as the designer.
- **The agents `kiro:implementer`, `kiro:validator`, and `kiro:reflector`** never write the QA record. They stop only the work the answer affects, go on with the rest, and then return to their caller with a text that starts with 【質問】: the facts and a recommendation. The implementer's and the validator's caller is the spec manager, which writes the question. The reflector's caller is the orchestrator, which has the spec manager of that spec write it.
- **The orchestrator** (the conversation that called `/kiro:orchestration`) writes no question, and does not ask the user for an answer.
- **A subagent for a single check or piece of research** (a reviewer, a debugger, a research agent) never writes judgment questions into the QA record and never asks the user. When it finds something only the user can decide, it returns that to whoever launched it, with the facts and a recommendation, and that one handles it by the cases above.

## The QA record

One QA record is one folder, `.kiro/specs/<name>/qa/`, holding three kinds of YAML files:

| File | What it holds | Who writes it |
|---|---|---|
| `interview.yaml` | The QA record as a whole: `purpose`, `how_to_answer`, `findings` (facts you looked up, with their sources), `assumptions` (premises you proceed on without asking), `version`. | You, with Write (first) and Edit. |
| `Q-NN.yaml` | One question: its text, choices, recommendation, answer, conclusion, history, and `version`. The file name is the question number (`Q-04.yaml` holds `id: Q-04`). | You, with Write (new question) and Edit (every later change). The web chat also saves answers into it. |
| `index.yaml` | Every question's number, title, status, and conclusion, plus a count per status. | **Never you.** It is a machine-made copy that the check rebuilds from the question files. Never Write or Edit it, even to fix it. |

Templates (they show every field, the field order, and how to write each value):

- the plugin's `templates/specs/qa/interview.yaml`: the interview file.
- the plugin's `templates/specs/qa/question.yaml`: a question with choices.
- the plugin's `templates/specs/qa/question-open.yaml`: an open question (no choices; see Open questions).

Every file carries the record's name (its folder name under `.kiro/specs/`) in `interview` (in a question file, together with `id`, this identifies the question on its own). Keep the fields in the template's order, and keep the field names exactly as in the template (English); write the values in the language of the spec documents (see Writing a question: Language). Replace every `{{…}}` placeholder; no `{{…}}` text may ever reach disk.

## Writing YAML

The files are read by a program, so a small slip can silently change a value. Follow these rules in every QA record file:

- **Block style for text**: write every field whose text can run to more than one line with `|` and the text indented on the following lines, even when it is one line now: `background`, `question`, `why`, each `choices[].text`, `recommendation`, `answer.text`, `conclusion`, each `history[].note`, and each item of `findings` and `assumptions`. The one exception is the fixed text of the open question's `推奨どおり` choice: copy it from the template as it is.

  ```yaml
  why: |
    消す仕組みを作るかどうかが変わります。
  ```

  An empty text is written `''` (`answer.text: ''`, `conclusion: ''`), as in the templates.
- **Quote risky one-line values**: a one-line value that could be read as a number, a date, `true`/`false`/`yes`/`no`, or `null`, or that contains `: ` or ` #`, goes in single quotes (`date: '2026-12-04'`, `title: '30 日: 期限の決め方'`). The templates quote `id`, `interview`, and `title`; keep that.
- **No leading blank line or space**: do not start a text with an empty line or with spaces.
- **No comments**: never write `#` comments. Saving an answer from the web screen rewrites the file and drops them.
- **Lists**: `answer.selected`, `findings`, `assumptions`, and `history` are lists. An empty one is `[]`.

## The automatic check

After every Write or Edit of a QA record file, a check runs by itself (a PostToolUse hook) and reports back to you:

- **It reports problems**: the file breaks the rules (bad YAML, a wrong value, a missing field, a `version` that was not increased, …). Fix every reported problem with Edit **before** telling the user about the question or going on. The index is not rebuilt while a problem remains.
- **It reports a notice** (for example, a `未回答` question that already has an answer): not an error. Act on it under the normal rules (here: Receiving answers).
- **It says it could not check** (「検査できませんでした」, for example because no python was found): run `qa-check <name>` by hand from the project root. Running it also rebuilds `index.yaml`. If it cannot run, compare each file you wrote with its template field by field, and with the Writing YAML rules.
- **The plugin's hook does not run** (for example, hooks are turned off): nothing is reported. Check by hand as in the previous point after each round, after recording answers, and before reading `index.yaml` on a resume (it may be stale).

If you wrote `index.yaml` by mistake, the check rebuilds it and tells you so. Do not write it again.

## The version number

Every question file and `interview.yaml` has an integer `version`, starting at `1` when the file is first written.

- **Increase `version` by 1 in the same Edit** whenever you change any value in the file: status, answer, conclusion, history, any text, or (in `interview.yaml`) purpose, findings, or assumptions.
- Read the file just before editing it and add 1 to the value you read. The web chat also increases it when the user saves an answer from the screen, so never reuse a value from memory.
- The check compares the values before and after; a change without the increase is reported as a problem.

## Writing order

1. **First round**: first create `interview.yaml` with Write, from the template `interview.yaml`: set `interview` to the record's name, fill `purpose`, keep `how_to_answer` as the template has it, and fill `findings` and `assumptions` (or write `findings: []` / `assumptions: []` if there is nothing to record). Then create one question file per question with Write, numbered from `Q-01`, from the template `question.yaml` (or `question-open.yaml` for an open question). Write `interview.yaml` before any question file; the check treats a question folder without it as broken.
2. **Later rounds**: create this round's question files with Write, each `status: 未回答`, with `answer.selected: []`, `answer.text: ''`, `conclusion: ''`, `history: []`, and `version: 1`. Number them after the highest existing number (see Numbering). If you looked up a new fact, add it to `findings` in `interview.yaml` with Edit (and increase its `version`).
3. **Every round, after writing**: make sure the automatic check reported no problem (see The automatic check). Then have the round's questions reviewed and fix them as the plugin's `rules/qa-review.md` says (at most two reviews); that review also checks that the Japanese reads naturally, and the words it finds unnatural go into the project's list of words (`.kiro/settings/wording.yaml`), as the plugin's `rules/wording-review.md` says. Right before telling the user, run `kiro-wording status <name>`; if it does not exit 0, do not tell the user yet: have the questions it lists reviewed first. Then tell the user in the chat (see below), then, where Question cards allows it, show this round's questions with choices as question cards. Then stop and wait for answers. Do not ask the next round before this round's answers arrive. The cards are part of the round you just wrote, not a new round. Once you have recorded the answers given on them, you may go on to the next round, as you would after answers in the chat.

Chat message for a round (in the user's language; Japanese example):

```
質問を QA ファイルに書きました: .kiro/specs/<name>/qa/
- Q-04 <件名>
- Q-05 <件名>
答え方: Web チャットでは、選択肢を選ぶか、選択肢の最後の「その他」に書いて、「回答を送信」を押してください。「複数可」の質問では、両方を使っても構いません。Claude Code では、表示された質問のカードで選ぶか、会話欄に「Q-04: A」のように番号を添えて書いてください。質問のファイル(Q-04.yaml など)の answer.selected に選んだ記号を、answer.text に文章を書いてから、「書いた」と伝えても構いません。どれでも「推奨どおり」で構いません。選択肢に無い答えは、「その他」(または会話欄)に書けます。「1 つだけ」の質問で選択肢に補足を添えたいときは、会話欄に書いてください。
```

Do not tell a Claude Code user to press a button; keep this text in line with the template's `how_to_answer`.

The QA record must work with only the question files and the chat. Do not assume the web chat's QA screen or the automatic check exists; the folder path in the message is how a Claude Code user opens the files.

## Question cards

A question card is the `AskUserQuestion` tool: the user picks an option on a card instead of typing 「Q-04: A」. It is an extra way to answer, not a replacement: the full question still goes into its question file first, and the question file stays the record.

**When not to show cards** (never show them in these cases):

- The system prompt tells you not to present judgment questions (interview questions included) as question cards, for example with the words 「質問のカード(AskUserQuestion)では出さないでください」. The web chat says this, because its user answers in the answer fields on the screen. Follow it; do not decide this from the app's name.
- The `AskUserQuestion` tool is not available to you.

In both cases the user answers in the chat or in the question file, as before.

**When to show them**: otherwise (for example in Claude Code), in every round:

1. Write the round's question files (see Writing order).
2. Post the chat message with the folder path and the question list (see Chat message for a round).
3. Only then show this round's questions that have choices as cards. One `AskUserQuestion` call takes at most 4 questions; put the rest into further calls, in question-number order.

An open question (no `select`, and only the `推奨どおり` choice) is never put on a card; it is answered in the chat or in the question file.

**Building a card from the question file**: take everything from the question file's fields.

| Card field | Value |
|---|---|
| `question` | The `question` text with its number in front (「Q-04: 保存した下書きを、他の人の一覧にも出しますか。」). |
| `header` | A short label of at most 12 characters; the number (`Q-04`) is fine. |
| `options` | One option per entry of `choices`, in the same order and with the same letters (`id`) as the file. Never reorder them, not even to put the recommended option first. |
| option `label` | `<id>: <short wording>` (1–5 words), with `(推奨)` on each choice whose `recommended` is `true` (「A: 一覧に出す(推奨)」). |
| option `description` | That choice's `text` (what the user gets and its main cost), shortened if it is long. |
| `multiSelect` | `true` only when `select` is `複数可`; `false` for `1 つだけ`. |

The card adds a free-text "Other" option by itself. Never add one yourself.

**Recording card answers**: record them exactly like Answers in the chat. Map each chosen label back to its letter by the `<id>:` prefix and put those letters in `answer.selected` (all of them on a `複数可` question). Text the user typed in "Other" is a free-text answer: write it into `answer.text` in the user's words. Then apply Unclear answers and set `確定` as for any chat answer.

**No answer on the card**: if the user dismisses a card, leaves a question on it unanswered, or the tool call fails:

- leave those questions `未回答` (record any that were answered);
- do not show the card again and again;
- tell the user in the chat that they can answer those questions in the chat or in the question file, and wait.

**The gate does not change**: cards do not relax The gate (or, in discovery, the end of the interview). Every question, on a card or not, must be settled before you move on.

**No mechanism stops a card yet**: nothing in the web chat refuses a question card today; following the system prompt and these rules is what keeps judgment questions off cards. A later piece of work is planned to make the web chat refuse them during spec work.

## What a round contains

- **The whole frontier at once**: every question that the answers so far make answerable. A question that depends on another still-open question waits for a later round.
- **A recommendation with a reason** on every question.
- **Open questions are allowed** when asking about the user's goal or pain itself: give no choices, so the answer is not steered. Still give a recommendation or your current reading of the goal. How to write one: see Writing a question.
- **Next round**: after receiving answers, recompute the frontier and ask the questions those answers unblocked.
- **No lookups**: never ask what code, config, existing documents, or research can answer. Find it yourself.

## Numbering

- Number questions `Q-01`, `Q-02`, … through the whole QA record, across all phases. Rounds and phases do not restart numbering. The file name follows the number: `Q-01.yaml`.
- Never renumber, and never reuse a number, including the number of a withdrawn question. A new question always takes the next unused number.

## Facts you looked up

When a fact you found yourself matters for a later decision, record it as one item of `findings` in `interview.yaml`, with its source (file path or URL) in the same item, kept separate from the questions. Use `findings: []` if there is nothing to record. Premises you proceed on without asking go into `assumptions` the same way.

A removal of existing behavior is never such a premise. If neither the user's own words nor a settled answer asks for it, keep the behavior, or ask when it cannot be kept (the plugin's `rules/behavior.md`).

## Statuses

`status` is one of these exact values:

| Value | Meaning |
|---|---|
| `未回答` | `answer.selected` is empty and `answer.text` is empty. |
| `回答済` | An answer is given (letters in `answer.selected`, text in `answer.text`, or both) but you have not accepted it yet. |
| `回答済(変更)` | A `確定` answer was rewritten and not yet accepted. Counts as `回答済`. |
| `確定` | You accepted the answer and used it in the spec work. Has a `conclusion`. |
| `取り下げ` | No answer is needed any more. Only you set this. Has a `conclusion` (the reason). |

A question is **settled** when it is `確定` or `取り下げ`.

## The conclusion

`conclusion` says in one sentence what the question ended in, so that a reader of `index.yaml` knows the result without reading the choices or the history, and the user can notice if you took the answer differently.

- **When you set `確定`**, write `conclusion` in the same Edit: one sentence that states the decided content itself, understandable on its own. Never only the letter (「B。」「推奨どおり」 are not conclusions); say what B means (「作業の記録は 30 日で消し、それより前の会話では作業の記録を出さない。」). Include a condition the user added to the selection.
- **When a `確定` answer changes and you set `確定` again**, rewrite `conclusion` to match the new answer.
- **When you set `取り下げ`**, write the reason for the withdrawal as one sentence in `conclusion` (「Q-02 で下書きを共有しないと決まり、共有の範囲を決める必要が無くなった。」).
- While a question is `未回答`, `回答済`, or `回答済(変更)`, `conclusion` may stay as it is (empty for a new question).

## Resuming

When spec work on the same spec is resumed (in another conversation, or after context compaction), re-read the record before doing anything else:

1. **Read `index.yaml` first** to see the whole record: every question's number, title, status, and conclusion, and the count per status. If it is missing, or the check says it is out of date, run the check command (see The automatic check) to rebuild it; if no command can run, read `id`, `title`, `status`, and `conclusion` from every `Q-*.yaml` instead.
2. **Then read `interview.yaml`** and the question files of every unsettled question (`未回答`, `回答済`, `回答済(変更)`), plus any settled question file you need for the next decision (for example, a premise a new question depends on).
3. Continue from there: do not re-ask `確定` questions, and number new questions after the highest existing number.

Any `回答済` or `回答済(変更)` questions found on re-reading are answers waiting to be received. So is a `未回答` question that already has `answer.selected` or `answer.text` (see The send message).

## Writing a question

Write every question for a reader who has **not** seen your research, the code, or this conversation: a customer or a boss who knows the product but none of your premises. They must be able to answer from that one question file alone, without opening another file.

**Language**: write all QA text (purpose, background, questions, options, history, conclusions) in the language of the spec documents (`spec.json` `language`; in discovery, the language that brief.md and roadmap.md use). The field names and the fixed values (`status`, `select`, `推奨どおり`) stay exactly as in the templates.

Each question file has these fields, in the template's order. Write each one as follows:

| Field | How to write it |
|---|---|
| `id` | The question number, the same as the file name (`'Q-04'` in `Q-04.yaml`). |
| `interview` | The record's name (its folder name under `.kiro/specs/`). |
| `title` | A title that says what the question is about in the user's words (「保存した下書きを他の人に見せるか」). Never just a number or an internal name (「Q-03」「DraftStore の扱い」). `index.yaml` shows this title. |
| `status` | `未回答` when first written. See Statuses. |
| `select` | Only for a question with choices. Exactly `1 つだけ` (the user picks one option) or `複数可` (the user may pick several that can hold together). Decide which from the question itself: options that exclude each other are `1 つだけ`. An open question has no `select` line at all. |
| `background` | Comes before the question. Split it by the headings (see The background's headings below): one sentence on what to decide, then what is true now as bullets, then, only if needed, what else is not decided yet. Explain here every term the question and options need (see below). Keep only what helps answer (see What the background leaves out). |
| `question` | One complete interrogative sentence that asks exactly one thing (「〜しますか。」「どれにしますか。」). Not a noun phrase, not two separate questions joined into one sentence (a choice like 「A と B のどちらにしますか」 is one question). No implementation detail the user does not need to decide. |
| `why` | What changes depending on the answer: which screen, behavior, or piece of work differs. If you cannot write this, the question must not be asked. |
| `choices` | 2 to 4 options (see Choices below). For each, say in `text` what the user gets and its main cost (the effort, or what becomes impossible), in a sentence or two (see Short and one thing). Use user-facing consequences, not implementation terms (「一覧に出る」, not 「フラグを立てる」). A question about the user's goal or pain itself may omit options (see What a round contains); it still gets one choice (see Open questions below). |
| `recommendation` | The option letter(s) and the reason, in terms of the consequences above. The letters here are the ones with `recommended: true`. For an open question, your current reading of the goal. |
| `answer` | `selected: []` and `text: ''` when written. |
| `conclusion` | `''` when written. Filled when the question is settled (see The conclusion). |
| `history` | `[]` when written. Filled later by the receiving and withdrawal rules. |
| `version` | `1` when written. See The version number. |

**Choices**: each choice is `id`, `recommended`, `text`, in that order:

```yaml
choices:
- id: A
  recommended: false
  text: |
    選ぶと、利用者から見て何が起きるか
- id: B
  recommended: true
  text: |
    選ぶと、利用者から見て何が起きるか
```

- The letters are uppercase `A`, `B`, … in order, each used once in the question.
- Mark the recommended option(s) with `recommended: true` and every other one with `recommended: false`: exactly one `true` when `select` is `1 つだけ`, one or more when it is `複数可`. Then name the same letter(s) and the reason in `recommendation`.

**Open questions** (no options): write no `select` line, and give exactly one choice (copy it from `question-open.yaml`):

```yaml
choices:
- id: 推奨どおり
  recommended: true
  text: 下の「推奨」に書いた理解で進めます。
```

Write your current reading of the goal in `recommendation` as usual. The user selects `推奨どおり` to accept it, or writes their own answer in `answer.text`.

**Unexplained words**: any term or internal name that the user has not used themselves in this QA record is explained in the same question, in `background`, before it is used. Explaining it in another question or in `findings` is not enough. If the user does not need the name to decide, leave the name out and describe the thing instead. File paths, function names, and requirement numbers are left out, not explained (see What the background leaves out). Refer to options by letter in prose (「A を選ぶと…」).

**Answers outside the options**: the template's `how_to_answer` already tells the user they may answer outside the options, add notes, or write 「分からない」. Keep that text; do not restrict answers to the letters in the question.

### The background's headings

Every question's `background` uses the same headings, in this order. The words of the headings are the `headings` of the project's `.kiro/settings/rules/qa-style.yaml` (when the project has none, the plugin's `rules/qa-style.yaml`), in the spec's language (`ja` when it has no entry for the language). Copy them from that file; do not invent other headings.

1. `decide`: one line that starts with the heading and says, in one sentence, what the user decides. Always write it, as the first line.
2. `now`: the heading on its own line, then bullet lines (`- `) with what is true now. Always write it.
3. `open`: the heading on its own line, then bullet lines with what else is not decided yet. Write it only when something besides this question is still open; otherwise leave it out.

Put an empty line between the parts. A reader who reads only the first line knows what the question is for.

### Short and one thing

- Write short sentences. Break a long sentence into several, and put a line break after each one, or make it a bullet. The length guides (one sentence, the background, the question, `why`, each choice, `recommendation`) are the `limits` of `qa-style.yaml`; do not go over them without a reason.
- Ask about one thing in one question. If the background needs two `decide` lines, or the question two question sentences, split it into two questions.
- Each choice says what the user gets and its main cost (the effort, or what becomes impossible), in a sentence or two.
- Do not use the words listed in `words` of `qa-style.yaml`; use their `instead`.

### What the background leaves out

Write only what helps the user answer. Leave out:

- how you investigated, the order in which you tried things, and how counts or review rounds changed along the way;
- file paths, function names, and requirement numbers (when the user needs one of them to decide, describe it in words instead);
- the story of an earlier question (when it matters, one sentence with its conclusion).

When you find such text in a question, delete it; do not move it to another field or another question. If a later phase needs the fact, record it in `findings` of `interview.yaml` (see Facts you looked up).

### Asking about a removal

Ask whether to remove existing behavior only when it cannot be kept together with what the user asked for (the plugin's `rules/behavior.md`, "When it cannot be kept"). In such a question:

- `now` says what the user can do today, and what they will no longer be able to do if it is removed: the screen, the action, and what happens instead. The name of a feature or a part alone does not tell the user what is lost.
- It says in one sentence why it cannot be kept together with the request.
- One choice keeps the behavior and says what keeping it costs. The choice that removes it names everything that goes with it: what the choice does not name is not removed.
- Until the answer is settled, the behavior is kept.

### Example

Bad (unexplained file name and internal name, needs premises the user does not have, two questions in one):

```yaml
title: run_store の件
question: |
  events.jsonl は run_store に寄せますか、それとも今のままで、TTL も入れますか?
```

Good (only the part the user decides; where the data is stored is not the user's call, so it is dropped; the background follows the headings, in short lines). `Q-03.yaml`:

```yaml
id: 'Q-03'
interview: 'agent-run-log'
title: '作業の記録をいつまで残すか'
status: 未回答
select: 1 つだけ
background: |
  決めたいこと: 作業の記録を、どのくらいの期間残すかを決めます。

  今の状態:
  - エージェントが作業するたびに、その記録がサーバーに 1 件ずつ増えます。
  - 記録には、何を読み、何を書いたかが残ります。
  - 今は消す仕組みが無く、記録は増え続けます。
question: |
  作業の記録を、どのくらいの期間残しますか。
why: |
  過去の会話を開いたときに、作業の記録がどこまで見えるかが変わります。
choices:
- id: A
  recommended: false
  text: |
    ずっと残す。いつまでも見えるが、サーバーの記録が増え続け、いずれ手で消す。
- id: B
  recommended: true
  text: |
    30 日で消す。30 日より前の会話では作業の記録が見えないが、手で消す手間は要らない。
recommendation: |
  B。30 日より前の作業の記録を見返すことはほぼ無く、手で消す手間が要らなくなるからです。
answer:
  selected: []
  text: ''
conclusion: ''
history: []
version: 1
```

## Before writing: the check

Before writing any question file, check the question against all eight points:

1. **One question alone**: someone who has not seen this conversation can answer it by reading only this question file.
2. **No unexplained words**: every term and internal name the user has not used in this QA record is explained in this question's `background`; paths and function names are left out (see What the background leaves out).
3. **One thing**: it does not ask two things. If it does, split it into two questions.
4. **Not a lookup**: it is not something code, config, existing documents, steering, or research can answer. If it is, look it up instead.
5. **The answer matters**: different answers change what gets built.
6. **Headings**: the background starts with the `decide` line and has the `now` heading with bullets, in the order of The background's headings.
7. **Short sentences**: each sentence is short and on its own line or bullet; the fields stay within the `limits` of `qa-style.yaml`.
8. **Nothing extra**: nothing listed in What the background leaves out is in the question. Delete it if it is.

Rewrite a question that fails a point until it passes, or drop it. Never ask a question whose answer changes nothing that gets built, whatever the answer is. Apply the same check to questions in later rounds and to questions re-asked under a new number.

## Receiving answers

Answers arrive in three ways: in the chat, by the send message, or by 「ファイルに書いた」. Answers on question cards are received as answers in the chat (see Question cards). Whichever way, write to the question file with Edit, and increase its `version` in every Edit (see The version number). Never touch `index.yaml`; the check rebuilds it.

**History entries**: each entry of `history` is a date and a note, appended at the end (oldest first):

```yaml
history:
- date: '2026-12-02'
  note: |
    変更前の回答: 選択 A, C / 文章
```

The date is always quoted; the note is always written with `|`. When the rules below say "add a history entry 「X」", the note is X and the date is today.

### What the answer is

The answer to a question is its **`answer.selected` and its `answer.text` together**. Read both every time you read an answer: on the send message, on 「ファイルに書いた」, and on any re-read.

- `answer.selected` lists the chosen letters (`[A]`, `[A, C]`, `[推奨どおり]`). `[]` means nothing is chosen.
- **A selection alone is an answer.** Letters in `answer.selected` with an empty `answer.text` answer the question with those options.
- **Text alone is an answer**, as before (an answer outside the options, 「分からない」, …).
- **Both**: take the selected letters as the answer, and the text as a supplement or condition to that selection (「B。ただし…」).
- A user who wrote letters into the question file directly is treated exactly like one who chose them on the web screen. It does not matter how the letters got there.

**Editing the selection yourself**: write `answer.selected` as the chosen letters in the order of `choices` (`[A, C]`, not `[C, A]`). On a `1 つだけ` question, at most one letter. Change nothing else in the `answer` when you only change the selection.

### Answers in the chat

The user writes answers in the conversation, by number (「Q-04: A」「Q-05 は B、ただし…」) or in bulk (「推奨どおり」「残りは推奨どおり」).

1. Re-read the question files first. Work out which question each answer belongs to. A bulk answer covers the questions it names, or all `未回答` questions when it names none. Questions already `回答済` or `回答済(変更)` in the file, or with `answer.selected` or `answer.text` the user put there, keep the user's answer: receive them as in the next section, never overwrite them with the recommendation.
2. Record each answer in that question so that the web screen shows it as chosen:
   - **A letter** (「Q-04: A」, 「Q-05 は B、ただし…」): put that letter in `answer.selected`. On a `複数可` question, put every letter named. Write only the user's added words (「ただし…」) into `answer.text`; leave it `''` if there are none.
   - **「推奨どおり」** (for one question or in bulk): put the letter(s) of the choice(s) with `recommended: true` in `answer.selected`; for an open question, `[推奨どおり]`. Leave `answer.text` empty unless the user added words.
   - **Free text** that is not a letter or 「推奨どおり」: write it into `answer.text` in the user's words, as before. Add a letter to `answer.selected` only when the user clearly named it.
   When the user names letters for a question that already has a selection (for example, chosen on the web screen), make `answer.selected` exactly the letters named. If the question was `確定`, first record its previous answer as in Changed answers.
3. Set `status` to `確定` and write `conclusion` (see The conclusion). Apply Unclear answers first if the recorded selection and text do not give one clear answer.

If you cannot tell which question an answer is for, do not guess and do not record it. Ask the user which question it answers.

### The send message, or "I wrote it in the file"

The web chat sends this message when the user presses 「回答を送信」 on the QA screen (lines with no entries are omitted). The path on the first line is the QA record's folder:

```
QA ファイルに回答しました: .kiro/specs/<name>/qa
- 回答: Q-01, Q-03
- 回答を変更: Q-02
```

Recognize it by the first-line wording 「QA ファイルに回答しました」 and the question numbers. Treat a Claude Code user's 「ファイルに書いた」 (or similar) exactly the same way. In both cases:

1. Re-read the record (`index.yaml`, then the question files of the unsettled questions). The files, not the message, are what you accept: also take any other `回答済` or `回答済(変更)` question you find. Read each answer as its `answer.selected` and `answer.text` together (see What the answer is); a question answered only by a selection is answered.
2. Accept each clear answer by setting `回答済` and `回答済(変更)` to `確定` and writing `conclusion`. Do not rewrite the user's selection or text when accepting.
3. A partial answer is fine: accept what is answered and leave the rest `未回答`.

If the user wrote a selection or text into the file but left `status` at `未回答`, the question is still answered: treat it as `回答済` and accept it the same way. (The automatic check reports such a question as a notice.)

### Unclear answers

If an answer does not answer the question, or can be read in more than one way, do not set `確定`. In particular, do not set `確定` when:

- a `1 つだけ` question has more than one letter in `answer.selected` (ask which one it is);
- the selection and the text contradict each other so that you cannot tell which to take (「`selected` は A、`text` は『B にしたい』」). Text that only adds a condition to the selection is not a contradiction.

Instead, in that question:

1. Move the answer and what was unclear into `history`, including the selected letters (add a history entry 「確認し直し: 選択 A, B / 回答「どちらでもよい」は、1 つだけの質問で、どちらにするかが読み取れなかった」).
2. **Empty the answer** (`selected: []`, `text: ''`), and set `status` to `未回答`. `未回答` always means an empty selection and an empty text.
3. Ask again in the chat, naming the question number and what was unclear (for a contradiction, say which letter and which words disagreed).

### Changed answers

A `確定` answer can be changed from the web panel (status `回答済(変更)`) or in the chat. If the web panel cleared a `確定` answer, the question is back to `未回答` with a new `変更前の回答` entry in its `history`: whenever you re-read the record, treat such a question as a changed answer too (step 3 below), and ask the user about it again in the chat.

1. Check that the previous answer, both its selection and its text, is in `history` as one entry whose note is `変更前の回答: <元の回答>`. The web panel adds this entry itself; when the change came through the chat, add it yourself before replacing the answer, in the same form the web panel uses:
   - selection and text: `変更前の回答: 選択 A, C / 文章` (letters in choice order, joined by `, `, or `選択 推奨どおり` for an open question; text after ` / `);
   - selection, empty text: `変更前の回答: 選択 A`;
   - text, no selection: `変更前の回答: 文章`;
   - neither: `変更前の回答: (空)`.
   Join a multi-line text into one line with spaces, dropping blank lines. Then record the new answer as in Answers in the chat (remove the letters the user no longer chooses).
2. Set `status` to `確定` and rewrite `conclusion` to match the new answer.
3. Review every question that depends on the changed answer: settled or not, does its premise still hold? Re-ask under a new number where a decision is still needed, and withdraw what no longer applies (see Withdrawing a question).

## Answers while agents do the work

The user answers on the QA screen, which saves the answer into the question file (`回答済`), or by editing the question file. The agents do not wait for an answer: they have returned, and are called again when the user says to go on.

- **`kiro:spec-manager`**, each time it is called, reads the QA record first. It receives every `回答済` and `回答済(変更)` question as Receiving answers says, up to `確定`, and then goes on. When a new answer changes something that a document already says, or opens a question that depends on it, it gives that to `kiro:designer`, which is the one that writes the documents.
- **`kiro:designer`**, when it is called to continue a phase, reads the QA record and does not ask a `確定` question again. It receives a `回答済` question that the spec manager has not received yet in the same way.
- **The orchestrator** does not take an answer or carry its content. When the user writes an answer in its chat, it tells them, in one line, to give the answer on the QA screen or in the question file (`answer`), and to say when to go on.
- The implementer, the validator, and the reflector read the conclusions of the `確定` questions, and change nothing in the record.

## Withdrawing a question

Only you set `取り下げ`. Never ask the user to withdraw a question.

**When**: an answer or a changed answer alters a premise so that an unsettled question is no longer needed or can no longer be answered. Then, in one Edit of that question file:

1. Set `status` to `取り下げ`.
2. Add a history entry with the reason: which answer changed which premise (「取り下げ: Q-02 で「下書きを共有しない」と決まり、共有の範囲を決める必要が無くなった」). If the question had an answer, leave `answer` as it is and quote that answer in this entry.
3. Write the reason as one sentence in `conclusion` (see The conclusion).
4. Tell the user in the chat the question number and the reason.

**"The premise changed, I can't answer"**: when the user answers 「前提が変わったので答えられない」「もう関係ない」 in the chat or in `answer.text`, take it as an answer, not as an instruction. Judge it yourself:

- Nothing is left to decide → withdraw the question as above.
- Something is still to decide → write a new question for the changed premise under the next unused number, then withdraw the old one, and record the relation in both histories (「Q-09 として出し直した」「Q-04 の出し直し」).

**A `確定` question that loses its premise** after a later change: decide whether to withdraw it or re-ask it as a new question. Add a history entry saying which you chose and why, then act as above.

**Withdrawn questions are permanent**:

- Never delete the question file. After withdrawal, only add entries to its `history` (and increase `version`); change nothing else in it.
- Never reuse its number.
- If it is needed again later, do not reopen it: ask a new question under a new number, and record the relation in both questions' `history`.
