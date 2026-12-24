# Technical Design Rules and Principles

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Rules for writing `design.md`. The template gives the structure; this file says what makes the content usable by task generation, implementation, and review.

## Boundary first

- Say what the spec owns, and what is out of boundary, before describing how it works. A design that explains components but leaves responsibility seams ambiguous is not ready.
- If two areas appear to co-own the same behavior or data, the design is incomplete: decide the seam.
- Do not put downstream-specific behavior or assumptions into an upstream boundary.
- Draw boundaries so that work on different components can proceed in parallel without colliding.
- In a design with a size, state boundary decisions, with their reason and the alternative not chosen, in `Design Decisions`; `research.md` keeps the investigation behind them.

## Design, not implementation

- Define interfaces, contracts, and behavior (pre- and postconditions); leave code and algorithms to implementation.
- Each component has one clear responsibility and a minimal, focused interface.
- Write declaratively and precisely ("The system authenticates users", not "should authenticate"), and use one term for one thing throughout.

## Type safety

- Public interfaces and contracts carry explicit types for parameters, returns, and errors; type safety across components depends on them.
- TypeScript: never `any`; prefer precise types, generics with stated constraints, and discriminated unions for errors. Other statically typed languages: explicit types, no unsafe casts.
- Dynamically typed languages: type hints where the language has them (for example Python), and input validation at boundaries.

## Dependency direction

- State the dependency direction, in the Architecture section or, in a design without one, under `Allowed Dependencies` (for example Types → Config → Repository → Service → Runtime → UI). Each layer imports only from layers to its left.
- Implementation and review treat a violation as an error, so the File Structure Plan must make clear which imports are allowed.

## Requirement IDs

- Reference requirements as `2.1, 2.3`, the numeric IDs of `requirements.md`, without a "Requirement" prefix. `N` is the requirement number and `M` the criterion within it.
- Every component, traceability row, File Structure Plan entry, Testing Strategy item, and later task uses the same IDs.
- A design without a Requirements Traceability table carries each ID in two places: on the File Structure Plan entry or Design Decision that realizes it, and on the Testing Strategy item that verifies it.
- Redo the traceability mapping whenever requirements or components change.

## Test interfaces

The rules tests follow are in the plugin's `rules/test-rules.md` ("Entry points", "Boundaries and fakes"); the design writes the two tables they read.

- The `### Test Interfaces` table lists, for each behavior, the outermost function of the feature: the function an HTTP route, a command launch, or a screen event hands the request to. Tests call it directly in their own process. The HTTP route, the command run as a process, and the network port are not entry points; they are boundaries in `### Test Boundaries`. For a feature whose behavior is the screen, the entry point is the screen's component, rendered in the test's process.
- No inner entry point is added, for many input combinations or any other reason. A behavior that no listed entry point reaches means an entry point is missing: list the outermost function that reaches it. A module that several features share may list its own outermost function, to test that module's behavior; it is not listed as a way into a feature that uses it. Helper functions that exist for the implementation's convenience stay off the list.
- `Status`: `New` is an entry point that does not exist yet. `Extended` is an existing entry point that gets a new input, option, or path. `Existing` keeps its shape and changes only its behavior.
- `Fixed value`: every `New` and `Extended` interface gets the value its skeleton returns before the real implementation exists. Choose a value of the right type that no Testing Strategy item expects and that a reader recognizes as a skeleton. Do not choose an empty value (an empty list, `0`, an empty string): the "no data" case usually expects it, and a test that expects the fixed value passes before anything is implemented. An `Extended` interface returns the fixed value only when the added input, option, or path is used, and behaves as before otherwise. An interface that returns what another listed interface (a shared module's) gives it has `passes on <interface>`.
- `Calls` names the listed interfaces each one calls, so that the chain from the feature's function to the shared modules it calls has no break.

## Test boundaries

- The `### Test Boundaries` table lists every place where the feature's code leaves its process, of four kinds: starting another process, writing a file, the network and HTTP ports, and the clock. A feature that crosses none writes `No test boundary: <reason>` in place of the table.
- Per boundary: `Boundary` (the kind, and the parameter, object, or function the code crosses it through), `Real check` (the few tests that cross it for real and carry the mark `boundary`, or `none`), `Fake` (what the other tests put in its place), `Requirements`.
- A boundary the code crosses is designed so that a test can replace it (passed in, or reached through one object or function). Only the listed boundaries are replaced; everything inside the process, and a Lean oracle, stays real.
- A behavior that waits for time (a timeout, a delay, a retry interval, an expiry, a measured duration) lists the clock, so that its tests advance a fake clock instead of waiting.

## Level of detail

- Which sections a design has follows the change size (the plugin's `rules/change-size.md`). In a `standard` design, a section beyond the four that every design has earns its place when an implementer would build the wrong thing without it: an interface or data shape that two files must agree on (that contract, under Components and Interfaces), an interaction among three or more parties or a non-obvious order of steps (System Flows), a data shape that several files pass between them (Data Models; a stored format that another version must still read is a hard-to-reverse decision and makes the change `large`), a failure the caller must handle in one particular way (Error Handling). A section that would only restate what the File Structure Plan and the code will show is left out.
- `Design Decisions` holds what the code cannot tell a reader: why this way and not another, a constraint that comes from outside the code, a rule several files must keep, something deliberately left undone. Each entry states the decision, the reason, and the alternative not chosen, so that it can be understood from `design.md` alone. Names, signatures, and parameter lists are read from the code and stay out.
- Full component blocks only for components that introduce a new boundary (logic hooks, shared services, external integrations, data layers); presentational components get the summary row.
- Dependencies are marked Inbound, Outbound, or External, with criticality: `P0` blocking, `P1` high-risk, `P2` informational.
- Tick only the contract types that apply (Service, API, Event, Batch, State) and include only those subsections. Service interfaces declare method signatures with inputs, outputs, and error envelopes; API, event, and batch contracts state trigger, payload, delivery, and idempotency.
- Technology Stack lists only the layers this feature touches, with tool, version, and role; highlight deviations from the current stack and new dependencies.
- Error handling, testing, security, and performance sections record what is specific to this feature and refer to steering for the baseline.
- Say a thing once: do not repeat diagram content in prose or the same fact across Overview, Architecture, and Components.
- `design.md` must stand alone for a reviewer. Investigation logs, comparisons, and long vendor detail go to `research.md`, with their conclusions restated in the design.

## Diagrams

Include a diagram when it clarifies: architecture when three or more components or external systems interact, sequence for multi-step interactions, state or flow for complex lifecycles, ER for non-trivial data models. A one-component change usually needs none.

Mermaid renders in strict mode, so:
- Plain Mermaid only, no custom styling.
- Node IDs: alphanumeric and underscores (`Client`, `ServiceA`). No `@`, `/`, or leading `-`.
- Labels: simple words. No parentheses `()`, square brackets `[]`, quotes `"`, or slashes `/` inside a label; `DnD[@dnd-kit/core]` and `UI[KanbanBoard(React)]` fail to render, `DndKit[dnd-kit core]` works. Keep technology detail in the surrounding text.
- Edges show the direction of data or control flow. Subgraphs may group related components, sparingly.

```mermaid
graph TB
    Client --> ApiGateway
    ApiGateway --> ServiceA
    ApiGateway --> ServiceB
    ServiceA --> Database
```
