# Testing Standards

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

[Purpose: guide what to test, where tests live, and how to structure them]

## Philosophy
- Test behavior, not implementation
- Prefer fast, reliable tests; minimize brittle mocks
- Cover critical paths deeply; breadth over 100% pursuit

## Organization
Options:
- Co-located: `component.tsx` + `component.test.tsx`
- Separate: `/src/...` and `/tests/...`
Pick one as default; allow exceptions with rationale.

Naming:
- Files: `*.test.*` or `*.spec.*`
- Suites: what is under test; Cases: expected behavior

## Test Types
Spec tests follow the plugin's `rules/test-rules.md`.
- Behavior tests: call the outermost function of the feature in the test's process; everything inside the process stays real; no sleeps (a fake clock for time); fast
- Boundary checks: the few tests, marked `boundary`, that start a real process, write a real file, or call a real HTTP or network port, one small set per boundary

## Structure (AAA)
```typescript
it('does X when Y', () => {
  // Arrange
  const input = setup();
  // Act
  const result = act(input);
  // Assert
  expect(result).toEqual(expected);
});
```

## Mocking & Data
- Fake only the boundaries the design lists in `### Test Boundaries` (another process, a file written, the network and HTTP ports, the clock); never fake anything that runs inside the process, including the system under test
- Use factories/fixtures; reset state between tests
- Keep test data minimal and intention-revealing

## Coverage
- Target: [% overall]; higher for critical domains
- Enforce thresholds in CI; exceptions require review rationale

---
_Focus on patterns and decisions. Tool-specific config lives elsewhere._
