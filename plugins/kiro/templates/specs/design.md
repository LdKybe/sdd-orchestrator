# Design Document Template

---
**Purpose**: Give enough detail that different implementers build the same thing.

**Approach**: Which sections a design has follows the spec's change size (the plugin's `rules/change-size.md`). Every design has Boundary Commitments, File Structure Plan, Design Decisions, and Testing Strategy. A `standard` change adds another section only when an implementer would build the wrong thing without it; a `large` change fills every section, with the optional sections at the end when they are relevant. Prefer diagrams and tables to long prose. A design approaching 1000 lines usually means the feature should be simplified or split into several specs.

---

> Sections may be reordered when it helps clarity (for example Requirements Traceability earlier, or Data Models next to Architecture); keep the headings of the sections you write. Within a section, go Summary → Scope → Decisions → Impacts/Risks.

## Overview 
2-3 paragraphs at most.
**Purpose**: This feature delivers [specific value] to [target users].
**Users**: [Target user groups] will utilize this for [specific workflows].
**Impact** (if applicable): Changes the current [system state] by [specific modifications].

### Goals
- Primary objectives and success criteria

### Non-Goals
- Functionality explicitly excluded, deferred integrations, future considerations

## Boundary Commitments

The responsibility boundary of this spec, in concrete terms. Architecture, tasks, and later validation are anchored on it.

### This Spec Owns
- Capabilities and behaviors this spec is responsible for
- Data it owns or is authoritative for
- Interfaces or contracts it defines or stabilizes

### Out of Boundary
- Related concerns this spec does not own
- Work left to another spec, an existing subsystem, or a later phase
- Changes this spec must not absorb as "just one more thing"

### Allowed Dependencies
- Upstream systems, specs, components, and shared infrastructure this design may depend on
- Dependency constraints that must not be violated

### Revalidation Triggers
Changes that should make dependent specs or consumers re-check integration:
- Contract shape, data ownership, dependency direction, startup or runtime prerequisites

## Architecture

> Capture the structure and every contract here so `design.md` stands alone; the decisions behind them go to Design Decisions, and `research.md` is background. Let diagrams carry structure. Keep the sections below as light as the boundary, dependency rules, and integration seams allow.

### Existing Architecture Analysis (if applicable)
When modifying an existing system: current patterns and constraints, domain boundaries to respect, integration points to keep, technical debt addressed or worked around.

### Architecture Pattern & Boundary Map
A Mermaid diagram of the chosen pattern and the system boundaries (needed for complex features, optional for simple additions).

**Architecture Integration**:
- Selected pattern: [name and brief rationale]
- Domain/feature boundaries: [how responsibilities are separated to avoid conflicts]
- Existing patterns preserved: [list key patterns]
- New components rationale: [why each is needed]
- Steering compliance: [principles maintained]

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| Frontend / CLI | | | |
| Backend / Services | | | |
| Data / Storage | | | |
| Messaging / Events | | | |
| Infrastructure / Runtime | | | |

> List only the layers this feature touches. Keep rationale short; trade-offs and benchmarks go to `research.md`.

## Design Decisions

What a reader cannot recover from the code: why this way and not another, a constraint that comes from outside the code, a rule that several files must keep, something deliberately left undone. One entry per decision. What the code makes obvious (a name, a signature, a parameter list) stays out. A `large` change includes the decision that made it large.

### [Decision title]
- **Decision**: what was decided
- **Why**: the reason, in terms of this feature's requirements and constraints
- **Not chosen**: the alternative(s) considered, and why not

> State each decision here in full; the investigation and long comparisons behind it stay in `research.md`.

## File Structure Plan

The directory structure and file responsibilities for this feature. Task `_Boundary:_` annotations and task briefs are derived from this section, so each entry names the requirement IDs it serves (`2.1, 2.3`). A feature with few files lists them individually; a feature with many describes the directory-level structure and one per-module pattern, listing only non-obvious files.

### Directory Structure
```
src/
├── domain-a/              # Domain A responsibility
│   ├── controller.ts      # Endpoint handlers (1.1, 1.2)
│   ├── service.ts         # Business logic (1.3, 2.1)
│   └── types.ts           # Domain types (1.1)
├── domain-b/              # Domain B (same pattern as domain-a)
└── shared/
    └── cross-cutting.ts   # Non-obvious: why this exists
```

### Modified Files
- `path/to/existing.ts` — What changes and why (2.1, 2.3)

> One clear responsibility per file. Describe the physical layout that the components map to; do not repeat Components and Interfaces.

## System Flows

Only the diagrams needed to explain non-trivial flows, in plain Mermaid: sequence (multi-party interactions), process or state (branching, lifecycle), data or event flow (pipelines, async messaging). After a diagram, state the flow-level decisions (gating conditions, retries) instead of restating each step. Omit this section for simple CRUD changes.

## Requirements Traceability

Map each requirement ID (for example `2.1`) to the design elements that realize it.

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | | | | |
| 1.2 | | | | |

> A `large` design has this table (omit it only when a single component satisfies a single requirement); simple 1:1 mappings can live in the Components summary table. A design without the table carries every requirement ID in two places: on the File Structure Plan entry or Design Decision that realizes it, and on the Testing Strategy item that verifies it.

## Components and Interfaces

Start with a summary table or compact list:

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies (P0/P1) | Contracts |
|-----------|--------------|--------|--------------|--------------------------|-----------|
| ExampleComponent | UI | Displays XYZ | 1, 2 | GameProvider (P0), MapPanel (P1) | Service, State |

Components that introduce a new boundary (logic hooks, external integrations, persistence) get a full block below; simple presentation components need only the summary row and a short note. Group blocks by domain or layer, list requirement IDs as `2.1, 2.3`, and reference a shared base interface instead of repeating it.

### [Domain / Layer]

#### [Component Name]

| Field | Detail |
|-------|--------|
| Intent | 1-line description of the responsibility |
| Requirements | 2.1, 2.3 |
| Owner / Reviewers | (optional) |

**Responsibilities & Constraints**
- Primary responsibility, domain boundary and transaction scope, data ownership and invariants

**Dependencies**
- Inbound: Component/service name — purpose (Criticality)
- Outbound: Component/service name — purpose (Criticality)
- External: Service/library — purpose (Criticality)

**Contracts**: Service [ ] / API [ ] / Event [ ] / Batch [ ] / State [ ]  ← check only the ones that apply, and include only those subsections.

##### Service Interface
```typescript
interface [ComponentName]Service {
  methodName(input: InputType): Result<OutputType, ErrorType>;
}
```
- Preconditions:
- Postconditions:
- Invariants:

##### API Contract
| Method | Endpoint | Request | Response | Errors |
|--------|----------|---------|----------|--------|
| POST | /api/resource | CreateRequest | Resource | 400, 409, 500 |

##### Event Contract
- Published events:  
- Subscribed events:  
- Ordering / delivery guarantees:

##### Batch / Job Contract
- Trigger:  
- Input / validation:  
- Output / destination:  
- Idempotency & recovery:

##### State Management
- State model:  
- Persistence & consistency:  
- Concurrency strategy:

**Implementation Notes**
- Integration: 
- Validation: 
- Risks:

## Data Models

Only the parts of the data landscape that change with this feature. Skip subsections that do not apply.

### Domain Model
- Aggregates and transactional boundaries; entities, value objects, domain events; business rules and invariants
- A Mermaid diagram when relationships are non-trivial

### Logical Data Model
- Structure: entity relationships and cardinality, attributes and types, natural keys, referential integrity
- Consistency: transaction boundaries, cascading rules, temporal aspects (versioning, audit)

### Physical Data Model
Include when implementation needs specific storage decisions: table or collection definitions, keys and constraints, indexes, partitioning or sharding, TTL, as fits the store in use.

### Data Contracts & Integration
- API data transfer: request/response schemas, validation rules, serialization format
- Event schemas: structure, versioning, compatibility rules
- Cross-service data: synchronization and consistency strategy

## Error Handling

### Error Strategy
Concrete handling and recovery for each error type this feature can produce.

### Error Categories and Responses
User errors (invalid input, unauthorized, not found), system errors (infrastructure failures, timeouts, exhaustion), and business-logic errors (rule violations, state conflicts), each with the response the user or caller gets. Add a Mermaid flowchart only for complex error scenarios.

### Monitoring
Error tracking, logging, and health monitoring for this feature.

## Lean Model

Only for a spec that is a Lean target (`lean_target: true` in `spec.json`; the plugin's `rules/lean-model.md`), in a `standard` or `large` design. A spec that is not a target has no such section.

Write by hand, outside the frame: a table mapping each condition (theorem name) to the requirement IDs it covers, and each acceptance criterion that states a formula-like rule but has no condition, with the reason. Inside the frame, `lean/formulas sync <this design.md>` writes the copy from the model folder (state definitions, operations, conditions with their Japanese explanations and formulas, unproved conditions, assumptions); never edit inside it by hand. One frame per model.

| Condition | Requirements |
|---|---|
| `[theorem_name]` | 1.1, 1.2 |

<!-- lean-formulas:begin model=<ModelName> -->
<!-- lean-formulas:end -->

## Testing Strategy

Say what verifies each acceptance criterion. Every item names the behavior it checks, the interface it is checked through, the test or check that shows it, and the requirement IDs it covers (`1.1, 1.2`); every requirement ID appears on at least one item. For a Lean target, list a differential test for each operation of the model and the alternative test for each unproved condition.

### Test Interfaces

The interfaces this spec's tests are written against. Tests call these and nothing behind them; tasks, implementation, review, and validation all read this table.

| Interface | Contract | Status | Fixed value | Calls | Requirements |
|-----------|----------|--------|-------------|-------|--------------|
| `report.main` | `main(argv, deps) -> int`; the function the `report` command hands its arguments to; writes the report to stdout | Extended | `"SKELETON report"` on stdout when `--format json` is given | — | 1.1, 1.2, 2.1 |

- **Interface**: the outermost function of the feature, by the name the code uses: the function an HTTP route, a command launch, or a screen event hands the request to (for a feature whose behavior is the screen, the screen's component). Tests call it in their own process. No inner function is listed; a shared module may list its own outermost function (the plugin's `rules/test-rules.md`, "Entry points").
- **Contract**: inputs, outputs, and errors, as far as a test needs them. When a `large` design states the contract under `Components and Interfaces`, write where it is there instead of repeating it.
- **Status**: `New` (a new entry point), `Extended` (an existing entry point that gets a new input, option, or path), or `Existing` (the shape of the entry point stays; only its behavior changes).
- **Fixed value**: for `New` and `Extended`, the value the skeleton returns before the real implementation exists. An `Extended` interface returns it only when the added input, option, or path is used. An interface that returns what another listed interface (a shared module's) gives it has `passes on <interface>`. `Existing` has `—`.
- **Calls**: the interfaces of this table that this one calls, so that the chain from the feature's function to the shared modules it calls can be followed. `—` when it calls none.
- **Requirements**: the requirement IDs whose behavior is verified through this interface.

A spec that adds or changes no code interface has one line in place of the table: `No test interface: <reason>`.

### Test Boundaries

The places where the feature's code leaves its process. Tests replace these and nothing else; a few tests cross each one for real (the plugin's `rules/test-rules.md`, "Boundaries and fakes").

| Boundary | Real check | Fake | Requirements |
|----------|------------|------|--------------|
| Starting a process (`deps.run`) | one test that runs a short real command and reads its output | a `run` that returns a fixed output and exit code | 1.1, 2.1 |
| Clock (`deps.clock`) | none | a fake clock the test advances | 2.1 |

- **Boundary**: one of four kinds (starting another process, writing a file, the network and HTTP ports, the clock), and the parameter, object, or function the code crosses it through.
- **Real check**: the few tests that cross the boundary for real; they carry the mark `boundary`. `none` when no test needs to, for example a clock that is only passed through.
- **Fake**: what every other test puts in place of the boundary.
- **Requirements**: the requirement IDs whose tests use the boundary.

A spec whose code crosses no boundary has one line in place of the table: `No test boundary: <reason>`.

### Items (grouped by interface; adapt the grouping to fit the domain)
- Per interface of the table: the behaviors verified through it, 3–5 items each, starting from the outermost interface
- Flows that cross several interfaces (if applicable): 3–5 items, each naming the interface the test enters through
- Boundary checks (if applicable): the marked real checks of `### Test Boundaries`, the fewest that show each boundary behaves as its fake assumes
- Performance/Load (if applicable): 3–4 items, measured by a benchmark or load run outside the test suite; no test compares times (the plugin's `rules/test-rules.md`, Tests not to write)

## Optional Sections (include when relevant)

### Security Considerations
_For features handling auth, sensitive data, external integrations, or permissions. Record only decisions unique to this feature; baseline controls live in steering._

### Performance & Scalability
_When there are performance targets, high load, or scaling concerns: targets, how they are measured, and the feature-specific trade-offs._

### Migration Strategy
When schema or data moves: phases, rollback triggers, validation checkpoints (a Mermaid flowchart helps).

## Supporting References (Optional)
- Create this section only when keeping the material in the main body would hurt readability (very long type definitions, vendor option matrices, exhaustive schema tables). Decisions stay in the main sections; link here from the text.
