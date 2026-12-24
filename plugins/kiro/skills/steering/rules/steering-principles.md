# Steering Principles

Steering files are project memory, not exhaustive specifications. Every file in `.kiro/steering/`, core or custom, is loaded into conversations and carries the same weight.

## Granularity

Golden rule: "If new code follows existing patterns, steering shouldn't need updating."

Document what guides a decision:
- Organizational patterns (feature-first, layered)
- Naming conventions
- Import strategies (absolute vs relative)
- Architectural decisions (state management)
- Technology standards (the key frameworks)

Leave out what the code already says or what goes stale:
- Complete file listings and per-component descriptions
- All dependencies
- Implementation details
- Agent-specific tooling directories (e.g. `.cursor/`, `.gemini/`, `.claude/`)
- `.kiro/` metadata directories (settings, automation). Light references to `.kiro/specs/` and `.kiro/steering/` are acceptable.

Specification-like (avoid):
```markdown
- /components/Button.tsx - Primary button with variants
- /components/Input.tsx - Text input with validation
- /components/Modal.tsx - Modal dialog
... (50+ files)
```

Project memory (write this):
```markdown
## UI Components (`/components/ui/`)
Reusable, design-system aligned primitives
- Named by function (Button, Input, Modal)
- Export component + TypeScript interface
- No business logic
```

## Security

Never include API keys, passwords, credentials, database URLs, internal IPs, or other secrets and sensitive data.

## Quality

- **Single domain**: one topic per file
- **Concrete examples**: show the pattern with code
- **Rationale**: say why a decision was made
- **Maintainable size**: 100-200 lines is typical

Templates are starting points; adapt them to the project.

## Updating an existing file

- Keep the user's sections and custom examples
- Add rather than replace
- Add an `updated_at` timestamp
- Note why the change was made

## What each file is for

- **product.md**: purpose, value, business context (not every feature)
- **tech.md**: key frameworks, standards, conventions (not every dependency)
- **structure.md**: organization patterns, naming rules (not directory trees)
- **Custom files**: specialized patterns (API, testing, security, ...)
