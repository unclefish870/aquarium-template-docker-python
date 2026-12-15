<!-- Template for records/plan.md (PLN-10). Write it in the working language. IDs stay in English. -->
# Plan: <program_name>

Status: <draft / approved on YYYY-MM-DD by …>
Requirements: [requirements.md](requirements.md), version <n>

## Mandatory items

Open: <N> of <M> mandatory items.

| Key | Kind | Answer | Origin | Decided by | Reason |
| --- | --- | --- | --- | --- | --- |
| `working_language` | preference | <…> | <first message / round of questions / recommendation accepted / derived from rule> | <user / agent> | <…> |
| `scope` | preference | <…> | <…> | user | <…> |
| `testing` | preference | depth <short / standard / thorough>, coverage <on / off>, mutation <changed / off>; further tests: <property-based / browser / end-to-end / none> | <…> | user | <…> |
| `ci` | preference | <yes / no> (only with GitHub: local first or full GitHub) | <…> | user | <…> |
| <… every applicable item from PLN-05, with its kind (fact / preference / expert question / derived) …> | | | | | |

## Scope

Option: <trial: walking skeleton / trial: playground / minimal version / single modules / pre-release / full version>
(PLN-19). Pre-release stage (only when the project publishes): <alpha / beta / rc / –>. Version of the closing
milestone: <the next 0.x / 1.0.0 / 1.0.0-alpha.1 / 1.0.0-beta.1 / 1.0.0-rc.1>; every milestone before it gets its 0.x
version (REL-08).

<For single modules: the selected modules and the modules they depend on; the other modules of the module cut are
"planned, not built yet".>

## Building blocks

The base of the package is always there (STK-03). Building blocks this program keeps (BLK-02, BLK-04): an asked
block by the user's answer to its mandatory item, a block by need for a function of the interface.

| Block | Kind | Kept for (mandatory item, or requirement or function ID) |
| --- | --- | --- |
| `<block>` | <asked / by need> | <…> |

## Retention of working data

For every folder of the program under `/data` and every table of its own external database (`data_retention`,
DAT-17). A rule that removes data is the user's explicit answer; the removing command and its schedule are named.

| Folder or table | Holds | Kept | Removed by (command, schedule) |
| --- | --- | --- | --- |
| `<files/ or table>` | <…> | <without end / <n> days / the newest <n>> | <– / `<command>`, `<schedule>`> |

## Tools beyond the package

Only what the package does not cover, each with an ADR (STK-06):

| Purpose | Tool | Why no package tool covers it | License class | ADR |
| --- | --- | --- | --- | --- |
| <…> | <…> | <…> | <…> | <docs/adr/NNNN-…> |

## Non-goals

- <…>

## Module cut

| Module | Business area | Use cases | Depends on | Status |
| --- | --- | --- | --- | --- |
| `<name>` | <…> | <…> | <public interfaces of …> | <in this scope / planned, not built yet> |

## Functions

Every function with the mechanism of the program it builds on (jobs, schedules, transfer, outgoing calls,
notifications, backup, the gateways; STK-01), or why none fits (PLN-10). Its entry in `docs/functional-spec.md` has
the same ID (DOC-05).

| Function ID | Function | Module | Builds on | Steps | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| F-<AREA>-01 | <…> | `<module>` | <mechanism, or why none fits> | <M2-S1> | <M2-S1-AC1, …> |

## Working agreement

| Question | Agreed |
| --- | --- |
| Autonomy mode | <autonomous (includes the deviation authority) / guided / expert> |
| Checks during the build | <…> |
| Report pauses | <…> |
| Planned stops for usage limits | <straight through / after every milestone / after every step / after every part of a step> |
| User acceptance | <…> |
| Independent review | <…> |
| New session per milestone | <…> |
| Single-agent or multi-agent mode | <single agent / multi-agent, at most two helpers at the same time / multi-agent, … helpers> |
| Step commits | <…> |
| Milestone merge | <…> |
| Playground on the agent's own initiative | <allowed / only after asking> |
| Installations in the development environment and the playground | <ask every time / allowed in advance for this project> |

## Milestones

### M1 <title>

| Step | Content | Function IDs | Acceptance criteria |
| --- | --- | --- | --- |
| M1-S1 | setup step (SET-01) | – | M1-S1-AC1 the gates of a milestone end green after pruning and decoupling |
| <M1-S2> | <only for a UI language besides English and German: translate config/frontend/i18n/<code>.json (UI-15)> | – | <M1-S2-AC1 every text in <language>, the structural tests green> |
| M1-S2 | <one use case complete with tests> | F-<AREA>-01 | M1-S2-AC1 <…> |

### M<n> Closing milestone

| Step | Content | Function IDs | Acceptance criteria |
| --- | --- | --- | --- |
| M<n>-S1 | closing checklist (FIN-01) | – | M<n>-S1-AC1 every item of FIN-01 done |

<Scope "pre-release" (PLN-19): closing milestone → pre-release `1.0.0-<stage>.1` → milestone "trial and feedback" →
second closing milestone → the release the user chooses (REL-08): a further pre-release, a later stage, or `1.0.0`.>

## Edge cases and assumptions

| Case | Decision or assumption | Confirmed |
| --- | --- | --- |
| already processed | <…> | <yes / to confirm> |
| missing permissions | <…> | |
| empty input | <…> | |
| concurrent runs | <…> | |

## Suggestions

| Date | Suggestion | From | Decision |
| --- | --- | --- | --- |

## Plan changes

| Date | Change | Reason | Approved by |
| --- | --- | --- | --- |

## Deviation log

| Date | Rule or plan item | Deviation | ADR | Commits |
| --- | --- | --- | --- | --- |
