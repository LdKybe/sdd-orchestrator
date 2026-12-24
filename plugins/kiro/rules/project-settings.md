# Project Settings: Where the Skills Read the Settings the Screen Writes

Paths written as "the plugin's `…`" are under the folder that the `kiro-root` command prints.

The project settings screen of the Web chat writes two settings files. It writes them into the project folder and does not commit them:

- `.kiro/settings/lean.yaml`: whether the project uses Lean (the plugin's `rules/lean-model.md`, "Whether the project uses Lean")
- `.kiro/settings/impl-flow.yaml`: how `/kiro:impl` runs (`implementer`, `review`)

An agent often works in a git worktree, made from a commit, so a value saved on the screen is not in the worktree until someone commits it. To make the screen's value count at once, the skills read these two files from the project folder, wherever the agent works.

## Where to read

1. Run `git rev-parse --path-format=absolute --git-common-dir`. Its parent is the project folder of the main checkout, also when you are in a worktree. When that folder has `.kiro/`, read the files there.
2. When that folder has no `.kiro/` (the project is a folder below the repository's top, or a submodule), or when you are not in a git repository, go up from the current folder and use the highest folder that has `.kiro/`.
3. Do not read a file of the same name inside the worktree. A committed copy there may be older than the value the user chose on the screen.

When the file is not in the project folder, the setting has its default, as the rule for that setting says. This holds even when the worktree has a copy.

## Saying what was read

When a skill states a decision that one of these settings decided, it adds where it read the file and the value it read. For example: 「`/workspace/<project>/.kiro/settings/lean.yaml` の `enabled: false`」, or 「`.kiro/settings/impl-flow.yaml` は無く、既定の値」. The user can then see whether the screen's value was used.

## Not covered

- `.kiro/settings/quality.yaml` is read as its own rule says. That rule compares it with earlier commits, so it is not read from the project folder this way.
- `.kiro/settings/checks.yaml` is read by `kiro-check` from the top of the working tree where it runs the check, not from the project folder: the names and input ranges of the checks belong with the code they check (the plugin's `rules/check-records.md`).
- `.kiro/settings/rules/qa-style.yaml` is read where the agent works. When the project has none, the plugin's `rules/qa-style.yaml` is used.
- Rules, templates, and skills come with the plugin, not from the project.
