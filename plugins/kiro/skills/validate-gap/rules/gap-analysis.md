# Gap Analysis Process

What to investigate and what the analysis contains. The analysis gives the design phase information and options; it does not make the final choice.

## 1. Current state

- **Assets related to the feature's domain**: key files and modules, directory layout, reusable components, services, and utilities, the dominant architecture patterns and their constraints.
- **Conventions**: naming, layering, dependency direction, import/export patterns and dependency hotspots, where tests live and how they are written.
- **Integration surfaces**: data models and schemas, API clients, auth mechanisms.

## 2. Feasibility of the requirements

- From the EARS requirements, list the technical needs: data models, APIs and services, UI and components, business rules and validation, and non-functionals (security, performance, scalability, reliability).
- Identify the gaps: capabilities the codebase lacks, constraints from the existing architecture and patterns, and unknowns. Mark an unknown as "Research Needed" in a line or two; deep research belongs to the design phase.
- Note the complexity signals: simple CRUD, algorithmic logic, workflows, external integrations.

## 3. Implementation approach options

Evaluate each option that is credible for this feature, with its trade-offs.

**Option A: Extend existing components** (the feature fits naturally into the existing structure)
- Which files and modules change, the impact on existing functionality, and backward compatibility.
- Whether the extension respects existing interfaces and consumers, and what it does to test coverage.
- Whether the extended component still has a single responsibility and a manageable size.
- Trade-offs: fewer new files, faster start, reuse of existing patterns and infrastructure; against the risk of bloating components and complicating existing logic.

**Option B: Create new components** (the feature has a distinct responsibility, lifecycle, or dependencies, or the existing components are already complex)
- Why a new component is justified.
- How it connects to the existing system: the interfaces it exposes and the existing components it depends on.
- What it owns, and the data flow and control flow across its boundary.
- Trade-offs: clean separation, easier isolated testing, less complexity in existing components; against more files to navigate and interfaces that need careful design.

**Option C: Hybrid** (a complex feature that needs both)
- Which parts extend existing components, which parts are new, and how they interact.
- Phasing: the minimal first step, later refactoring or new components, and a migration strategy if one is needed.
- Risk mitigation: incremental rollout, feature flags or configuration, rollback.
- Trade-offs: balanced and open to iterative refinement; against more planning and the risk of inconsistency if the parts are not coordinated.

## 4. Effort and risk

Label each with a one-line justification.

- **Effort**:
  - S (1–3 days): existing patterns, minimal dependencies, straightforward integration
  - M (3–7 days): some new patterns or integrations, moderate complexity
  - L (1–2 weeks): significant functionality, multiple integrations or workflows
  - XL (2+ weeks): architectural changes, unfamiliar technology, broad impact
- **Risk**:
  - High: unknown technology, complex integrations, architectural shifts, unclear path for performance or security
  - Medium: new patterns with guidance available, manageable integrations, known performance solutions
  - Low: extends established patterns, familiar technology, clear scope, minimal integration

## Output Checklist

- Requirement-to-Asset Map with gaps tagged (Missing / Unknown / Constraint)
- Options A/B/C with short rationale and trade-offs
- Effort (S/M/L/XL) and Risk (High/Medium/Low) with a one-line justification each
- Recommendations for the design phase: the preferred approach and key decisions, and the research items to carry forward
- Unknowns and assumptions stated explicitly
