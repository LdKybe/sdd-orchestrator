# Requirements Document

## Introduction
{{INTRODUCTION}}

<!-- Required in every requirements document. "Out of scope" is the list of what this document decided not to do; it is never left empty (the requirements-check hook reports an empty one). When the sources do not say what is out, ask instead of guessing. -->
## Boundary Context
- **In scope**: {{IN_SCOPE_BEHAVIORS}}
- **Out of scope**: {{OUT_OF_SCOPE_BEHAVIORS}}
- **Adjacent expectations**: {{ADJACENT_SYSTEM_OR_SPEC_EXPECTATIONS}}

## Requirements

### Requirement 1: {{REQUIREMENT_AREA_1}}
_Baseline: {{FEATURE}} new_
<!-- Requirement headings MUST include a leading numeric ID only (for example: "Requirement 1: ...", "1. Overview", "2 Feature: ..."). Alphabetic IDs like "Requirement A" are not allowed. -->
<!-- Baseline mark (the plugin's rules/baseline.md), on the line right after the heading, exactly one per requirement: `_Baseline: <feature> new_` adds the requirement to the feature's current requirements (.kiro/baseline/<feature>/requirements.md); `_Baseline: <feature> R-<number>_` replaces that current requirement as a whole. The requirements-check hook reports a missing or malformed mark, and an R-number the feature does not have. -->
**Objective:** As a {{ROLE}}, I want {{CAPABILITY}}, so that {{BENEFIT}}

#### Acceptance Criteria
<!-- Every criterion ends with its source mark in parentheses: `brief` when it comes from the spec's `brief.md` (without a brief: 依頼, or `request` in an English document), or the number of the QA question whose answer it comes from; several are separated by 、 or a comma. The requirements-check hook reports a criterion without one. -->
1. When [event], the [system] shall [response/action] (brief)
2. If [trigger], then the [system] shall [response/action] (Q-01)
3. While [precondition], the [system] shall [response/action] (brief、Q-02)
4. Where [feature is included], the [system] shall [response/action] (Q-03)
5. The [system] shall [response/action] (brief)

### Requirement 2: {{REQUIREMENT_AREA_2}}
_Baseline: {{FEATURE}} R-{{NUMBER}}_
**Objective:** As a {{ROLE}}, I want {{CAPABILITY}}, so that {{BENEFIT}}

#### Acceptance Criteria
1. When [event], the [system] shall [response/action] (brief)
2. When [event] and [condition], the [system] shall [response/action] (Q-01)

<!-- Additional requirements follow the same pattern -->

<!-- Required. What the user will no longer be able to do, one item each, in words the user understands, ending with its ground: the user's own words quoted from the brief's `## 利用者の言葉`, or the number of a settled question. Nothing else is a ground (the plugin's rules/behavior.md). Write `- なし` when the spec removes nothing. `kiro-behavior requirements` checks it. -->
## Behavior Removals
- D-1: {{WHAT_THE_USER_CAN_NO_LONGER_DO}}(利用者「{{QUOTE}}」)
- D-2: {{WHAT_THE_USER_CAN_NO_LONGER_DO}}(Q-01)

<!-- Current requirements this spec removes, one line each: `- <feature> R-<number>: <reason>`. Leave the section out when the spec removes none. -->
## Baseline Removals
- {{FEATURE}} R-{{NUMBER}}: {{REASON}}
