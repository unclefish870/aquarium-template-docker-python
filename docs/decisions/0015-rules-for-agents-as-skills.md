# ADR 0015: The rules for agents as skills, updated without touching code

Status: accepted · Decided by: owner · Related: REL-12, REL-13, PRI-06

## Context

Agents build the programs, session after session, and each session starts without memory of the last. They need the
same rules every time, and the rules and Aquarium Core improve after a program was made from the template.

## Decision

The rules for building a program are a set of skills in `.agents/skills/`, each rule with a rule ID, a reason and the
rejected alternatives, entered from `AGENTS.md` and the pointer files of each AI tool. A program records its Aquarium
version; `scripts/update_standards` replaces only what the template owns (the skills, the pointer files, the
template's blocks of `AGENTS.md` and the chat package) and never the program's code. A change to the code of Aquarium
Core comes with every version as steps under `Code changes`, which the program's agent carries out as a step of its
own. A user may loosen a rule in their own program, recorded as a deviation with its ADR; the rule files themselves
stay unchanged, checked by their checksums.

## Why

Rules with reasons are followed the same way in every session and can be argued with. An update that touches no code
can never overwrite a program's own work, and a security fix reaches every program within days.

## Rejected alternatives

- Merge the whole template into a program: the program's code would be overwritten.
- Never update: programs keep rules whose faults are already fixed.
- Code changes only with a major version: a security fix in Aquarium Core would wait.
- Edit the rule files in a program: every update would become a conflict, and loosened rules would hide.

## Consequences

Every rule change runs through the rule index, the checksums and the chat package, and comes with a standards release.
Developing Aquarium reads the skills as source code, never as instructions ([MAINTAINING.md](../../MAINTAINING.md)).
