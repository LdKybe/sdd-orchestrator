---
name: steering
description: Maintain .kiro/steering/ as persistent project memory (bootstrap/sync). Use when initializing or updating steering documents.
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
metadata:
  shared-rules: "steering-principles.md"
---

# kiro:steering Skill

Maintain `.kiro/steering/` as the project's persistent memory: create the three core files from the codebase the first time (bootstrap), and keep steering and code aligned afterwards (sync). Every `.kiro/steering/*.md` file, core or custom, is loaded as project memory and treated the same.

## Rules that always hold

- **Patterns and principles, not exhaustive lists.** The test: if new code follows the existing patterns, steering should not need updating. Describe how the directory tree is organized, with an example, instead of listing its files; a catalog goes stale with every commit.
- **No keys, passwords, or secrets** in steering. These files are read into every conversation.
- **Add, don't replace.** Sections the user wrote stay. When in doubt whether steering or code is right, report both states and ask.
- `.kiro/settings/` content is not documented in steering: settings are metadata, not project knowledge.

Read `rules/steering-principles.md` from this skill's directory before writing; it holds what belongs in each file.

## Steps

Look at `.kiro/steering/`. If it is empty or any core file (`product.md`, `tech.md`, `structure.md`) is missing, bootstrap. If all three exist, sync. Reuse steering already in the conversation instead of rereading it, and read code when a question needs it rather than everything upfront.

### Bootstrap

1. Read the templates in `${CLAUDE_PLUGIN_ROOT}/templates/steering/`.
2. Analyze the codebase. The three areas are independent of each other and can be analyzed in parallel:
   - **Product**: README, manifests, documentation, for purpose, value, and core capabilities
   - **Tech**: config files, dependencies, frameworks, for technology decisions and conventions
   - **Structure**: directory tree, naming, import patterns, for how the code is organized
3. Extract the patterns that guide decisions from what you found.
4. Generate the steering files, following the templates.
5. Present a summary for the user to review.

### Sync

1. Read all existing steering (`.kiro/steering/*.md`).
2. Analyze the codebase for changes.
3. Detect drift:
   - **Steering → code**: something steering describes is missing from the code → warning
   - **Code → steering**: a new pattern steering does not describe → update candidate
   - **Custom files**: check they are still relevant
4. Propose updates that add to the existing files and keep the user's sections.
5. Report updates, warnings, and recommendations.

## Output

A chat summary; the files themselves are written directly.

- Bootstrap: the files generated with one line each on what they capture, and a request to review them as the source of truth.
- Sync: what changed per file, the code drift found, and recommendations (for example a custom steering file worth adding).
