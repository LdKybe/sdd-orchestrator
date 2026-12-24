# Test Rules: Time, Entry Points, Boundaries, and Marks

These are the rules every test written under a spec follows, in every project and every language. The design skill writes the tables they refer to (`### Test Interfaces` and `### Test Boundaries` in `design.md`; `## Test Interfaces` and `## Test Boundaries` in the `implementation.md` of a `small` spec), `kiro:impl` writes tests that follow them, and `kiro:review` (check 5.6) and `kiro:validate-impl` (check G.7) read the tests against them. This file is the reference those skills point to; they do not restate the rules.

The rules apply to the tests a spec adds or changes. Tests that existed before the spec and that it leaves as they are are not checked against them.

The rules name no language and no test tool. Where a tool is named, it is an example ("for example"), not a requirement.

## Waiting and time

A test does not wait for real time to pass.

- **No sleeps.** A test does not sleep for a fixed time (a sleep, a delay, a timer it waits out) and does not poll in a loop that sleeps between looks. Both make a test slow when the wait is long and flaky when the machine is busy.
- **Wait for a signal.** When a test must wait for background work to finish, it waits for a signal the code gives when the work is done (an event, a condition, a completed future or promise, a message on a subscription). A limit on that wait has one purpose: the test stops when the code fails. Correct code never reaches it, however busy the machine is, so the limit is far longer than the work takes (for example 10 seconds or more for work that ends at once). No test passes because a real limit was reached.
- **Fake the clock.** A test that checks a timeout, a delay, a retry interval, an expiry, or a measured duration does not wait for it. The clock is a boundary in `### Test Boundaries`; the test replaces it with a fake clock and advances the fake clock (for example a clock object passed in, a fake-timer facility of the test tool, a fake sleep that only advances the fake clock).
- **Time out a stuck process from the test.** A test that checks that the code stops a child process that does not finish starts the process, waits for the signal that the process is running, and then makes the code's wait time out itself: it advances the fake clock when the code waits through a clock, and otherwise replaces the wait at the process boundary with one that reports a timeout. It then checks the limit the code gave, that the process and its children have ended, and what the code returns. Such a test runs a real process, so it is a real check of the process boundary and carries the mark (see **Marks**).

## Entry points

A test calls the outermost function of the feature, in the same process.

- **The entry point is the outermost function.** The `### Test Interfaces` table lists, for each behavior, the outermost function of the feature: the function an HTTP route, a command launch, or a screen event hands the request to. A test calls that function directly, in the test's own process. The HTTP route, the command run as a process, and the network port are not entry points; they are boundaries (see **Boundaries and fakes**), crossed only by the few marked real checks.
- **A feature whose behavior is the screen**: rendering the screen's component in the test's process is the entry point.
  - A component kept in its own file (a page, or a part such as a form or a panel) may be rendered on its own and exercised the way the user does: clicks, typing, and what the user sees (for example with Testing Library's `render`, `userEvent`, and queries by role and label).
  - A hook is tested through a component that uses it. Only a hook that several non-test files import may be called directly (for example with `renderHook`); a hook that one file uses is tested through that file's component.
  - A computation function — one that renders nothing and computes a result from its input (for example, how an archive screen groups its items, or how a chat history is ordered) — may be called directly even when only one screen uses it. This is the one exception to **No inner entry points** for screens: the function's cases are checked at the function, and the screen's own tests check that the screen uses it. A helper that only formats a value for display (for example, a byte count shown as text) is not a computation function; it is tested through the component that shows it.
- **No inner entry points.** An inner function is not added to the list because its input combinations are many, or for any other reason (the only exception is a screen's computation function, above). A behavior that cannot be reached through a listed entry point means the design is missing an entry point; it is not tested through an inner function.
- **Shared modules.** A module that several features use may list its own outermost function as an entry point, and a test may call it to check that module's behavior. It is not a way into a feature: a test does not call a shared module's entry point to reach behavior that belongs to the feature that uses it.
- **Helpers stay off the list.** Functions that exist for the implementation's convenience are not listed and are not called by tests.

## Boundaries and fakes

A test replaces only the boundaries listed in the design, and keeps everything in the process real.

- **Four kinds of boundary.** A boundary is where the code leaves its process: starting another process, writing a file, the network and HTTP ports, and the clock.
- **The table.** `### Test Boundaries` (in a `small` spec, `## Test Boundaries` of `implementation.md`) lists the boundaries the feature crosses, with these columns:
  - `Boundary`: the boundary, and where the code crosses it (the parameter, object, or function the code calls).
  - `Real check`: the few tests that cross the boundary for real (`none` when the boundary has no real check, for example a clock that is only passed through).
  - `Fake`: what the other tests put in its place.
  - `Requirements`: the requirement IDs whose tests use the boundary.
  A feature that crosses no boundary has one line in place of the table: `No test boundary: <reason>`.
- **Fake only the listed boundaries.** A test may replace a boundary in the table, and nothing else. A design or implementation record without the section (written before these rules) is read as listing the four kinds of boundary: a test may replace those four and nothing else.
- **Keep the process real.** A test does not replace anything that runs inside the process: other modules, shared modules, the feature's own functions, in-process state, an in-process database or store the code owns.
  - **The one exception: what the test's browser lacks.** A screen test runs in a browser-like environment (for example jsdom) that lacks some browser behavior: layout sizes, scrolling, media queries, element observers, and similar. A test may stand in for that missing behavior with a made-up version. The stand-ins live in one place shared by all tests (for example `src/test/browser.ts`), not inside a test file, and a test file does not rewrite a prototype itself. The real behavior is checked by tests in a real browser (for example Playwright end-to-end scripts).
- **Keep the Lean oracle real.** A differential test calls the Lean model's oracle for real. The oracle produces the expected values; a fake oracle checks nothing.
- **A few real checks per boundary.** Each boundary is checked for real by the tests named in its `Real check`, and only those. They show that the real boundary behaves as the fake assumes (the process starts and its output arrives, the file is written and reads back). Every other test uses the fake. Keep the real checks to the minimum that covers the boundary.

## Marks

The tests that cross a boundary for real carry one mark, `boundary`.

- **Which tests.** A test that starts a real process, writes a real file through the boundary, or calls a real HTTP or network port (including a test that sends requests to the application's own HTTP routes) carries the mark. These are the tests named in `Real check`.
- **Which tests do not.** A Lean differential test does not carry it: the oracle supplies expected values and is not a boundary of the code. A test that uses only fakes does not carry it.
- **How.** Use the mechanism the project's test tool has for selecting tests (for example a pytest marker, a tag, or the word `boundary` in the test's name or description), so that the marked tests can be run or left out together. Use the one name `boundary`; do not add other names for the same purpose.
- **Few.** Marked tests are slow; keep them to the minimum of **A few real checks per boundary**.

## Tests not to write

These tests check nothing about behavior, or check it in a way that breaks for the wrong reasons:

- **Always skipped**: a test that is skipped on every run (unconditionally, or on a condition that always holds where the suite runs). It reports nothing and hides that the behavior is untested.
- **Timing comparison**: a test that measures how long something takes and compares the time with a limit or with another run. The result depends on the machine's load.
- **Reading source text**: a test that opens the project's source files and checks their text (that a function is called, that a name or comment is present). It fixes how the code is written, not what it does.
- **Fixing the text of skills or rules**: a test that checks the wording of skills, rules, templates, or other prose documents (that a heading or sentence is present). It breaks whenever the prose is improved.

A test of code that reads documents is not of the last kind: when the behavior under test is the code's reading of a document (a parser, a checker, a tool that reads `tasks.md`), the test gives it a document as input and checks what the code does with it.

## How review and validation check

- **What is read.** `kiro:review` reads the tests the review range adds or changes (check 5.6), and `kiro:validate-impl` reads the tests the feature's commits add or change (check G.7). Tests outside that range are not checked.
- **Against what.** Each test is read against every section of this file, with the boundaries of the design's `### Test Boundaries` (for a `small` spec, `## Test Boundaries` of `implementation.md`; without the section, the four kinds of boundary).
- **The verdict.** A test that breaks a rule makes the review `REJECTED` and the validation `NO-GO`. The finding names the test and the rule it breaks.
- **The line.** The review's verdict block has `Test rules: FOLLOWED | <test and rule broken, ...> | N/A`. `N/A` is used only when the range adds and changes no test.
