# Full Discovery Process for Technical Design

For new features and complex integrations. The goal is a design based on what is actually true of the codebase and of the technologies involved today, not on memory. Do the parts that apply; skip what `research.md` already answers.

## What to establish

1. **Technical needs of the requirements**: the functional requirements, the non-functional ones (performance, security, scalability), the constraints and dependencies, and the core technical challenges.
2. **The existing system** (when modifying or extending): structure and architecture patterns, reusable components and utilities, domain boundaries and data flows, integration points, and the approach that follows from them: extend, refactor, or wrap.
3. **External dependencies**: for each external service or library, verify against official documentation and the repository rather than recall: API signatures and authentication, version compatibility with the current stack, rate limits and usage constraints, known issues, security considerations. Note anything that still needs investigation during implementation.
4. **Architecture pattern and boundaries**: compare the patterns that plausibly fit, against the existing architecture and steering. Identify the domain boundaries and ownership seams needed to keep work from colliding. Record the preferred pattern and the rejected alternatives.
5. **Risks**: performance bottlenecks, security exposure, integration complexity and coupling, technical debt created or resolved.

## Web research

When the design depends on an external API, library, or service, search for its current documentation, versions, and migration paths; recall goes stale without notice. Search also for security practice when the feature handles authentication, authorization, or sensitive data, for compliance requirements of the domain, and for performance techniques once you have identified a bottleneck. Prefer official documentation and repositories, then recent articles, then similar open-source implementations.

## What to record in `research.md`

Using the shared template: the findings that affect architecture, technology choices, and contracts; constraints discovered; the selected pattern with its rationale and the rejected alternatives (Design Decisions); boundaries that inform the components and their contracts; risks with mitigations; and open points for implementation.
