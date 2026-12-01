<!-- Template for docs/adr/<NNNN>-<slug>.md. ADRs are program documentation, in the documentation languages (DOC-06).
Rule form: PRI-10. -->
# ADR <NNNN>: <title>

Status: <proposed / accepted / superseded by ADR NNNN> · Date: <YYYY-MM-DD> · Decided by: <user / owner / agent under
the deviation authority>
Related: <rule IDs, acceptance criteria IDs, decisions D<n>>

## Context

<The situation and the requirement that forces a decision.>

## Rule

<What is decided, stated as a rule.>

## Why

<True, concrete reasons that relate to this project. If it is the user's decision, say so.>

## Rejected alternatives

- <Alternative>: <technically suitable, but …>

## Applies when

<The scope of the decision.>

## Consequences

<For architectures, image size, maintenance, licenses, users.>

<!-- Only for a tool beyond the package (STK-06): -->
## Addition beyond the package

- Purpose: <…>; checked against the purpose table (STK-02): <not covered / covered only at this effort: …>
- Tool and version: <…>; not a blocked tool (STK-07)
- License class: <LIC-02>; entry: <`uv.lock` / `package-lock.json` / `targets.toml`, from its source or archived
  (REL-03)>
- Rule of use, added to the purpose table in `docs/architecture.md`: <when it is used, when not>

<!-- Only for deviations under the deviation authority (AUT-07): -->
## Deviation record

- Trigger: <failing acceptance criterion or gate, with evidence>
- Attempts at level 1 and 2: <three each, with results>
- Prescribed means that was not enough: <…>
- Commits: <…> (revert to undo)
