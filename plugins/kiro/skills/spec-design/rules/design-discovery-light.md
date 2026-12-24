# Light Discovery Process for Extensions

For features that extend an existing system. The goal is to find where the extension attaches and what it must stay compatible with. Skip what `research.md` already answers.

## What to establish

1. **Extension point**: the existing extension points or interfaces, the files and components to modify, the patterns to follow, and what must stay backward compatible.
2. **Dependencies**: version compatibility of anything new, and whether the API contracts you rely on still hold.
3. **New libraries only**: verify usage, known compatibility issues, and licensing against official documentation; record the result in `research.md`.
4. **Integration risk**: impact on existing functionality, performance, security, and what needs testing.

## Switch to full discovery when

You find that significant architectural change is needed, an external service integration is complex, the implementation is security-sensitive or performance-critical, or a dependency is unknown or poorly documented. Then say so and continue with the full discovery process the design skill names.

## What to record

The integration approach (with boundary impacts noted in `research.md`), the files and components to modify, new dependencies with versions, integration risks with mitigations, and the areas testing should focus on.
