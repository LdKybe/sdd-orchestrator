---
name: steering-custom
description: Create custom steering documents for specialized project contexts. Use when creating domain-specific steering files.
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
metadata:
  shared-rules: "steering-principles.md"
---

# kiro:steering-custom Skill

Create a steering document for one specialized domain (API standards, testing, security, ...) beyond the core files `product.md`, `tech.md`, and `structure.md`. Custom files are loaded as project memory exactly like the core ones.

## Rules that always hold

- **One domain per file**, written as patterns with concrete examples, not as a list of every file or component. Aim for 100-200 lines (a 2-3 minute read).
- **No secrets or sensitive data.** Steering is read into every conversation.
- Do not repeat what the core steering files already say.
- Leave agent tooling directories (`.cursor/`, `.gemini/`, `.claude/`) out. Light references to `.kiro/specs/` and `.kiro/steering/` are fine; other `.kiro/` directories are not project knowledge.

Read `rules/steering-principles.md` from this skill's directory before writing; the same granularity principles apply as for core steering.

## Steps

1. **Ask the user** what they need: the domain or topic, and the specific requirements or patterns to document.
2. **Template**: if `${CLAUDE_PLUGIN_ROOT}/templates/steering-custom/{name}.md` exists for the domain, read it and use it as the starting point, adapted to this project. Without a template, write from domain knowledge.
3. **Analyze the codebase** for the patterns of that domain. It can run in parallel with reading the template and the principles.
4. **Write** the document: the template's structure if there is one, the project's actual patterns as content.
5. **Create the file** at `.kiro/steering/{name}.md`.

Templates in `${CLAUDE_PLUGIN_ROOT}/templates/steering-custom/`:

- `api-standards.md`: REST/GraphQL conventions, error handling
- `testing.md`: test organization, mocking, coverage
- `security.md`: auth patterns, input validation, secrets
- `database.md`: schema design, migrations, query patterns
- `error-handling.md`: error types, logging, retry strategies
- `authentication.md`: auth flows, permissions, session management
- `deployment.md`: CI/CD, environments, rollback procedures

## Output

A chat summary; the file itself is written directly: where it was created, what it was based on (template, the code analyzed, the patterns extracted), and what it covers, with a note to review and adjust it.
