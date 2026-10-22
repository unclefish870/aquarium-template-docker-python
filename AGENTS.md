# AGENTS.md

The entry point for every AI agent working on this project. Tool-specific files (`CLAUDE.md`, `GEMINI.md` and others)
only point here. Sections marked "template-owned" are replaced by Aquarium standards updates; all other sections
belong to the project.

## 1. About this project

<!-- project-owned -->
- Name: not decided yet – run the planning workflow
- Purpose: not decided yet – run the planning workflow
- Built with: Aquarium v1.0.0 (see `[standards]` in `config/build/targets.toml`)

## 2. Mandatory first action

<!-- aquarium:begin first-action v1.0.0 -->
Before any planning, coding, review or answer about this project, load the Aquarium skill:
`.agents/skills/aquarium/SKILL.md`. If your tool does not load skills automatically, read that file directly. Then
load the reference files in `.agents/skills/aquarium/references/` that it names for the current phase.

If this is a new project (section 1 still says "not decided yet – run the planning workflow"), start with the start
round of the skill (§4).
<!-- aquarium:end first-action -->

## 3. Binding rules summary

<!-- aquarium:begin rules-summary v1.0.0 -->
1. Load the Aquarium skill (`.agents/skills/aquarium/SKILL.md`) before any planning, coding, review or answer about
   this project, and the reference files it names for the current phase.
2. Precedence: skill rules, then user decisions, then project rules in `AGENTS.md`, then everything else. Owner
   decisions are final; deviate only as PRI-03, PRI-05 and PRI-06 allow. Never edit the skill files. (PRI-01–PRI-06)
3. Never simply refuse a wish: prescribed means first, then a middle path, then an architecture change, then a rule
   deviation with consequences and the user's explicit decision. (PRI-04, PRI-05)
4. Ask by the kind of question: recommend on expert questions, present preferences as equal options, help find out
   facts; never ask twice. At most three questions per round, own answer always possible. (PRI-09, PLN-07)
5. Start round: working language, deployment targets, architecture, AI tools. Then listen, confirm summaries, ask the
   transition question before targeted questions. (PLN-02–PLN-04)
6. Completion gate: no plan approval and no project code while an applicable mandatory item is open. (PLN-05, PLN-06)
7. No project code before plan approval; build only what the approved plan and its scope contain; own ideas go to the
   suggestions list; experiments only in `playground/`, never moved into the program. (PLN-13, PLN-14, PLN-19, PLN-20)
8. M1-S1 is always the setup step; the last milestone is always the closing milestone; nothing is "done" before it.
   (SET-01, FIN-01)
9. Never work on `main`: one branch per milestone, one atomic commit per step with green fast gates, tests and
   documentation; merge with `--no-ff`. Conventional Commits in English with `Refs:`. (GIT-02–GIT-08)
10. Push, release, registry and repository settings only with permission. (GIT-10)
11. Guided mode asks important decisions (W1–W7) and every fact or preference; the agent decides only expert
    questions and logs them at once. The block list applies in every mode. (AUT-02, AUT-03, AUT-08, PRI-09)
12. The image brings everything: the build installs only from the toolchain with checksums (very large files directly
    from their source in `fetch`); the container never downloads. On the host and in the development environment
    install only with consent and only if the toolchain cannot do it. The host needs a Linux environment with Docker
    and Git. (PRI-15, CTR-01, CTR-05, AUT-09)
13. Modular monolith: business modules with domain, application and adapters; other modules only through the public
    interface; import-linter enforces it. (ARC-02–ARC-05)
14. One canonical pattern per concept; the template code is the reference. (ARC-08)
15. Every fact has one source; forced duplicates need a consistency test. Data is not code. (PRI-13, PRI-14)
16. The CLI is complete; one command catalog generates CLI, shell, MCP tools, help and `docs/cli.md`. One name per
    thing, lowercase, DOS verbs with fixed meanings; changing commands confirm or need `--yes`. (CLI-01–CLI-08)
17. The format states ownership: TOML project, YAML behaviour, JSON look and texts, XML user settings, CSV dumps.
    Banned parser APIs stay banned. (FMT-01, FMT-12)
18. Program data on `/data`, processed data outside; recommend external storage; backup stays unless refused. (DAT-01,
    DAT-02, BAK-01)
19. Secrets are never built in: Docker secrets under `/run/secrets`; the agent's own secrets only in `.secrets/`,
    never in Git, image, records or logs. (SEC-05, SEC-06)
20. Test first; every acceptance criterion has a test that names its ID. Gates are never weakened to turn green.
    (QUA-10, QUA-14, AUT-08)
21. Report "done" only with green gates; name everything that was not run. (REV-03)
22. Documentation is part of every step, in English, plus German in the same file if the working language is German;
    the project records only in the working language. (DOC-06, DOC-09)
23. Licenses follow the matrix; weak copyleft, AGPL, proprietary and unlicensed components are the user's decision.
    (LIC-02, PRI-08)
24. Every step and every milestone ends in a resumable state: `AGENTS.md` "Current state" in the step's commit,
    documentation consistent; session summary and milestone report. (GIT-12)
25. Collect feedback on the Aquarium rules in `records/standards-feedback.md`; show it and send it only with consent,
    after the done message. (REV-05)
<!-- aquarium:end rules-summary -->

## 4. Commands

<!-- aquarium:begin commands v1.0.0 -->
| Purpose | Command |
| --- | --- |
| Open the dev container | `scripts/dev` (or the editor's dev container support) |
| Fast gates (every commit) | `scripts/gates fast` |
| Full gates (milestone, release, closing) | `scripts/gates full` |
| Remove or restore building blocks | `scripts/prune <block>…`, `scripts/prune --restore <block>` |
| Update the toolchain | `scripts/update_toolchain update` |
| Update the Aquarium standards | `scripts/update_standards` |

Scripts start on the host and run their Python parts in the dev container (CTR-11, QUA-14). How AI agents find the
program's own commands: README section "For AI agents and scripts", `docs/cli.md`, `<program> --help --json`, the OCI
image labels, `/llms.txt` for web interfaces, and the MCP server's `tools/list` (CLI-11).
<!-- aquarium:end commands -->

## 5. Architecture in brief

<!-- project-owned -->
not decided yet – run the planning workflow

Details: `docs/architecture.md`.

## 6. Project decisions

<!-- project-owned -->
not decided yet – run the planning workflow

The full mandatory items table is in `records/plan.md`; architecture decisions are in `docs/adr/`.

## 7. Deviations from the standard

<!-- project-owned -->
None.

| Rule ID | Deviation | ADR | Decided by |
| --- | --- | --- | --- |

## 8. Project rules

<!-- project-owned -->
None yet. Project rules refine the Aquarium rules, never contradict them, and use the rule form (PRI-10, DOC-14).

## 9. Current state

<!-- project-owned -->
- Milestone: not decided yet – run the planning workflow
- Step: –
- Done: –
- Next: start round (skill §4)
- Open points: –
