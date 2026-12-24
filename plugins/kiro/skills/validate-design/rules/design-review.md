# Design Review Process

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

Criteria, process, and output format for reviewing a design document: is it solid enough to proceed to implementation with acceptable risk?

## Scope

The review evaluates the design document against the project's context and standards and ends in GO/NO-GO. It does not do implementation-level design, deep technology research, or final technology choices; such items go back to an iteration of the design phase.

## Review Criteria

### 1. Existing Architecture Alignment (Critical)
- Integration with existing system boundaries and layers
- Consistency with established architectural patterns
- Dependency direction and coupling
- Alignment with the current module organization

### 2. Design Consistency & Standards
- Project naming conventions and code standards
- Consistent error handling and logging
- Uniform configuration and dependency management
- Alignment with established data modeling patterns

### 3. Extensibility & Maintainability
- Flexibility for future requirements
- Separation of concerns and single responsibility
- Testability and debuggability
- Complexity proportionate to the requirements

### 4. Type Safety & Interface Design
- Type definitions and interface contracts
- No unsafe patterns (for example `any` in TypeScript)
- Clear API boundaries and data structures
- Input validation and error handling coverage

### 5. Lean Model (a Lean target only)
For a spec whose `lean_target` is true (the plugin's `rules/lean-model.md`), read the `## Lean Model` section:
- Each condition's Japanese explanation says what its formula says: no stronger, no weaker, and with the same cases.
- Every acceptance criterion that states a rule that can be stated as formulas is covered by a condition, or the section gives the reason it is not.
A mismatch between an explanation and its formula, or a missing condition, is a critical issue: the user is not asked to approve the conditions, and reads those explanations later, in the completion report.

## Review Process

### Step 1: Analyze
Analyze the design against all criteria, looking for what affects integration, maintainability, complexity, and fulfillment of the requirements.

### Step 2: Identify Critical Issues (≤3)
Only issues that significantly affect success. For each:
```
🔴 **Critical Issue [1-3]**: [Brief title]
**Concern**: [Specific problem]
**Impact**: [Why it matters]
**Suggestion**: [Concrete improvement]
**Traceability**: [Requirement ID/section from requirements.md]
**Evidence**: [Design doc section/heading]
```
- Traceability links the issue to the requirement(s) in `requirements.md` (ID or section).
- Evidence cites the place in the design document (section or heading, diagram, or artifact) that supports the assessment.
- Where a steering constraint justifies the issue, reference it.
- The suggestion is a concrete improvement that can be implemented, not only criticism.

### Step 3: Recognize Strengths
Name 1-2 strong aspects, so the review stays balanced and the designer knows what to keep.

### Step 4: Decide GO/NO-GO
- **GO**: no critical architectural misalignment, requirements addressed, a clear implementation path, acceptable risks
- **NO-GO**: fundamental conflicts, critical gaps, high risk of failure, disproportionate complexity

## Output Format

### Design Review Summary
2-3 sentences on overall quality and readiness.

### Critical Issues (≤3)
For each: Issue, Impact, Recommendation, Traceability (e.g., 1.1, 1.2), Evidence (design.md section). 5–7 lines per issue.

### Design Strengths
1-2 positive aspects.

### Final Assessment
Decision (GO/NO-GO), Rationale (1-2 sentences), Next Steps.

### Interactive Discussion
Engage on the designer's perspective, alternatives, clarifications, and necessary changes. Questions that need the user's decision go into the QA record (the plugin's `rules/qa-record.md`), not only into the discussion.

Keep the whole review to about 400 words.
