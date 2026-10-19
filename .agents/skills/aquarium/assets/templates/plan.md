<!-- Template for records/plan.md (PLN-10). Write it in the working language. IDs stay in English. -->
# Plan: <program_name>

Status: <draft / approved on YYYY-MM-DD by …>
Requirements: [requirements.md](requirements.md), version <n>

## Mandatory items

Open: <N> of <M> mandatory items.

| Key | Answer | Origin | Decided by | Reason |
| --- | --- | --- | --- | --- |
| `working_language` | <…> | <first message / round of questions / recommendation accepted / derived from rule> | <user / agent> | <…> |
| <… every applicable item from PLN-05 …> | | | | |

## Non-goals

- <…>

## Module cut

| Module | Business area | Use cases | Depends on |
| --- | --- | --- | --- |
| `<name>` | <…> | <…> | <public interfaces of …> |

## Working agreement

| Question | Agreed |
| --- | --- |
| Autonomy mode | <interactive / guided / autonomous (includes the deviation authority)> |
| Scope | <minimal version first / full scope> |
| Checks during the build | <…> |
| Report pauses | <…> |
| Own acceptance | <…> |
| Independent review | <…> |
| New session per milestone | <…> |
| Step commits | <…> |
| Milestone merge | <…> |

## Milestones

### M1 <title>

| Step | Content | Function IDs | Acceptance criteria |
| --- | --- | --- | --- |
| M1-S1 | setup step (SET-01) | – | M1-S1-AC1 all gates green after pruning and decoupling |
| M1-S2 | <one use case complete with tests> | F-<AREA>-01 | M1-S2-AC1 <…> |

### M<n> Closing milestone

| Step | Content | Function IDs | Acceptance criteria |
| --- | --- | --- | --- |
| M<n>-S1 | closing checklist (FIN-01) | – | M<n>-S1-AC1 every item of FIN-01 done |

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
