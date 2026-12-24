---
name: spec-quick
description: Quick spec generation with interactive or automatic mode
allowed-tools: Read, Skill, Bash, Write, Edit, Glob, Agent
argument-hint: <project-description> [--auto]
---

# Quick Spec Generator

Run the four spec phases in order from one invocation: initialize, requirements, design, tasks. A `small` spec runs the first two only, since it has no design or tasks (`${CLAUDE_PLUGIN_ROOT}/rules/change-size.md`). Each phase is its own skill and does its own checks; this skill only sequences them and reports.

## Rules that always hold

- **The requirements are the only approval; `--auto` and `-y` skip that prompt only.** Design and tasks never wait for the user's approval, in either mode. If a phase wrote a judgment question into the spec's QA record (the `qa/` folder the phase reports, see `${CLAUDE_PLUGIN_ROOT}/rules/qa-record.md`) and stopped, the whole run stops there: do not invoke the next phase, report which phase stopped and the folder of the QA record, and tell the user to continue with the skill of that phase (for example `/kiro:spec-design {feature-name}`) once the questions are settled. A later phase built on an unanswered question would treat a guess as decided.
- **Whether the spec is a Lean target is never a question that stops the run.** The phases decide it by `${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`, including the project's setting `.kiro/settings/lean.yaml`, read from the project folder (`${CLAUDE_PLUGIN_ROOT}/rules/project-settings.md`), and report it; with `enabled: false` it is not asked at all.
- **Any phase that fails or stops ends the run.** This includes the tasks phase stopping on its own review. Report the completed phases, what stopped, and the command to continue from. Do not repair another phase's output here.
- A phase's "next step" message is for standalone use; the sequence below decides what comes next.
- The requirements approval in interactive mode is a checkpoint and stays in the chat.
- **Each phase has its documents reviewed for natural Japanese**, as its own skill and `${CLAUDE_PLUGIN_ROOT}/rules/wording-review.md` say, before it updates `spec.json`. In automatic mode, before recording the requirements approval in step 3, `kiro-wording status {feature-name}` exits 0. Neither mode skips the review.

- **Existing behavior is checked in both modes.** The requirements phase runs `kiro-behavior requirements {feature-name}` and has a second AI read what would be gone (`${CLAUDE_PLUGIN_ROOT}/rules/behavior.md`). In automatic mode, before recording the requirements approval in step 3, that command exits 0 and the reading has left nothing open. A removal with no ground in the user's words or an answer is kept or becomes a question, which stops the run; `--auto` does not approve it.

## Steps

1. **Mode**: with `--auto` in the arguments the run is automatic (the requirements are approved without a prompt); otherwise it is interactive (the user approves the requirements in the chat). The rest of the arguments is the project description. Tell the user the mode, and that `/kiro:validate-gap` and `/kiro:validate-design` are not part of a quick run.
2. **Initialize**: invoke `/kiro:spec-init <project-description>` via the Skill tool. It decides the feature name and uses an existing `brief.md` as the description. Take `{feature-name}` from its result, and the change size from `change_size` in its `spec.json`. Its checks apply here too: a description that does not say who has the problem, the current situation, and what should change stops the run at this phase with judgment questions, as the first rule describes.
3. **Requirements**: invoke `/kiro:spec-requirements {feature-name}`, then settle its approval. For a `small` spec, the run ends with this phase.
   - In automatic mode, record the approval of the requirements in `spec.json` (`approvals.requirements.approved: true`, `ready_for_implementation: true`, `updated_at`). In a spec with `"behavior_check": true`, commit it at once with the requirements, as "Commit the approval" in `${CLAUDE_PLUGIN_ROOT}/rules/behavior.md` says. This record and the final report take the place of the requirements skill's request to approve.
   - In interactive mode, the requirements skill asks in the chat whether to approve, and records the approval on the reply. If the user asks for changes instead, stop and show the command to continue once the requirements are approved.
4. **Design**: invoke `/kiro:spec-design {feature-name} -y` (`-y` only records the requirements approval, already settled in step 3). It does not wait for the user's approval of the design.
5. **Tasks**: invoke `/kiro:spec-tasks {feature-name} -y` (again the requirements approval only). It records the design and tasks as approved itself. Its task-graph sanity review by an independent reviewer is the review of this run; note its verdict and mode for the final report.

After each phase, show one line of progress (for example "Requirements approved; writing the design"). Do not ask whether to continue between the design and the tasks.

## Output

In the language of `spec.json`:

- the files generated under `.kiro/specs/{feature-name}/` (`spec.json`, `requirements.md`, `design.md`, `tasks.md`) with the number of requirements, components, and tasks
- what the user will no longer be able to do: every item of `## Behavior Removals`, in full, or that nothing is removed (in automatic mode the user has not seen them before)
- what was skipped: `/kiro:validate-gap`, `/kiro:validate-design`
- the verdict and mode of the task-graph sanity review, as the tasks phase reported them
- for a spec whose `lean_target` is true (`${CLAUDE_PLUGIN_ROOT}/rules/lean-model.md`), in automatic mode: that it is a target and why, the number of conditions (`lean/formulas count <name>` for each name in `lean_models`), the names of the conditions that could not be proved (`lean/Models/<name>/unproved.txt`), the assumptions, and the `## Lean Model` section of `design.md` as the part to read first, since the user did not approve them
- next steps: review the generated spec (the design above all); optionally `/kiro:validate-gap {feature-name}` and `/kiro:validate-design {feature-name}`; then `/kiro:impl {feature-name}`

For a `small` spec, the report has these items in place of the ones above:

- the files generated (`spec.json`, `requirements.md`) with the number of requirements, and the change size with its reason
- in automatic mode, that the requirements were approved automatically; in interactive mode, the approval result
- what the user will no longer be able to do, as above
- the document to read before implementation: `requirements.md`
- the next step: `/kiro:impl {feature-name}`, which implements the change without a design or tasks
