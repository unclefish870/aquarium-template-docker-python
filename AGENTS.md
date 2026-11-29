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
   deviation with consequences and the user's explicit decision. Another tool for a purpose of the package is the one
   exception: it is declined. (PRI-04, PRI-05, STK-05)
4. The package: for every purpose exactly one tool from `stack.md`, used by its rule of use; never a second tool for
   the same purpose; what the package does not cover is added with an ADR; blocked tools never. (STK-01–STK-07)
5. Ask by the kind of question: recommend on expert questions, present preferences as equal options, help find out
   facts; never ask twice. At most three questions per round, own answer always possible. (PRI-09, PLN-07)
6. Start round: working language, kind of start (new, conversion, extension), deployment targets, architecture, AI
   tools. Then listen, confirm summaries, ask the transition question before targeted questions. (PLN-02–PLN-04)
7. Completion gate: no plan approval and no project code while an applicable mandatory item is open. (PLN-05, PLN-06)
8. No project code before plan approval; build only what the approved plan and its scope contain; own ideas go to the
   suggestions list; experiments only in `playground/`, never moved into the program. (PLN-13, PLN-14, PLN-19, PLN-20)
9. M1-S1 is always the setup step; the last milestone is always the closing milestone; nothing is "done" before it.
   (SET-01, FIN-01)
10. Never work on `main`: one branch per milestone, one atomic commit per step with green check gates, tests and
    documentation; merge with `--no-ff`. Conventional Commits in English with `Refs:`. A refactoring is a step of its
    own that changes no behaviour. (GIT-02–GIT-08, QUA-15)
11. Push, release, registry and repository settings only with permission. (GIT-10)
12. Guided mode asks important decisions (W1–W7) and every fact or preference; the agent decides only expert
    questions and logs them at once. The block list applies in every mode. (AUT-02, AUT-03, AUT-08, PRI-09)
13. The image brings everything: the build installs only what the lock files and `targets.toml` pin, with checksums and
    5 days of waiting time for new versions; only `fetch` has network; the container never downloads. On the host and
    in the development environment install only with consent and only if the project cannot do it otherwise. The host
    needs a Linux environment with Docker and Git. (PRI-15, CTR-01, CTR-05, AUT-09)
14. Modular monolith: business modules with domain, application and adapters; other modules only through the public
    interface; import-linter enforces it. Entry points stay thin: a program function is a use case and a catalog
    command, never a route or a view of its own. (ARC-02–ARC-05, ARC-13)
15. One canonical pattern per concept; the template code is the reference. (ARC-08)
16. Every fact has one source; forced duplicates need a consistency test. Data is not code. (PRI-13, PRI-14)
17. The CLI is complete; one command catalog generates CLI, shell, the HTTP API with OpenAPI, the browser's types,
    help, `docs/cli.md` and, with access from outside, the MCP tools. One name per thing, lowercase, the fixed verbs
    of the Aquarium CLI; changing commands confirm or need `--yes`. (CLI-01–CLI-08, UI-18)
18. Every program has a web interface: one Vue app over the API, outside it only the Vue islands for setup, sign-in,
    signed out and, with access from outside, consent, and Django's error and maintenance pages with htmx. The look is
    Tabler's Sass on the tokens of `ui.json`, used through the template's components; never Tabler's or Bootstrap's
    JavaScript. `serve` supervises Granian and the worker process; no shared state in memory; all background work and
    schedules go through the one queue; every upload and download goes through `transfer`; with calls out, every
    call to another service goes the one way of `outgoing`. (UI-01–UI-07, UI-19, UI-20,
    CTR-15, ARC-01, DAT-10, DAT-16)
19. The format states ownership: TOML project, YAML behaviour, JSON look and texts, XML user settings, CSV exports.
    Banned parser APIs stay banned. (FMT-01, FMT-12)
20. Internal data on the local `/config` volume through its one writer, working data outside (`/data`, external paths
    or an external database), reached only through the file gateway and the relational database gateway; every place is
    in the data map; backup is always part of the program; everything internal has a stated retention and the upkeep
    removes what is old. (DAT-01, DAT-02, DAT-05, DAT-13, DAT-17, ARC-14, BAK-01)
21. Secrets are never built in: Docker secrets under `/run/secrets`; the agent's own secrets only in `.secrets/`,
    never in Git, image, records or logs. (SEC-05, SEC-06)
22. Test first; every acceptance criterion has a test that names its ID. Gates are never weakened to turn green.
    (QUA-10, QUA-14, AUT-08)
23. Report "done" only with green gates; name everything that was not run. (REV-03)
24. Documentation is part of every step, in the documentation languages the user chose (English by default); the
    project records only in the working language. (DOC-06, DOC-09)
25. Licenses follow the matrix; weak copyleft, AGPL, proprietary and unlicensed components are the user's decision.
    (LIC-02, PRI-08)
26. Every step and every milestone ends in a resumable state: `AGENTS.md` "Current state" in the step's commit,
    documentation consistent; session summary and milestone report. (GIT-12)
27. Collect feedback on the Aquarium rules in `records/standards-feedback.md`; show it and send it only with consent,
    after the done message. (REV-05)
<!-- aquarium:end rules-summary -->

## 4. Commands

<!-- aquarium:begin commands v1.0.0 -->
| Purpose | Command |
| --- | --- |
| Open the dev container | `scripts/dev` (or the editor's dev container support) |
| Fast gates (every commit) | `scripts/gates fast` |
| Check gates (every step) | `scripts/gates check` |
| Full gates (milestone, release, closing) | `scripts/gates full` |
| Mutation testing (milestone; `--all` for release and closing) | `scripts/gates mutation` |
| Setup step M1-S1 | `scripts/setup check --plan records/plan.md`, `scripts/setup apply --from-plan records/plan.md` |
| Remove or restore building blocks | `scripts/prune <block>…`, `scripts/prune --restore <block>` |
| Third-party notices and license audit | `scripts/licenses generate`, `scripts/licenses audit` |
| Closing milestone: checks and clean-up | `scripts/finish check`, `scripts/finish blocks`, `scripts/finish clean`, `scripts/finish inbox`, `scripts/finish secrets`, `scripts/finish records` |
| Convert an existing repository (way A / visual check) | `scripts/convert prepare`, `scripts/convert check`, `scripts/convert screens` |
| Add or update a package (dev container) | `uv add <name>==<version>`, `npm install --save-exact <name>@<version>` |
| Update Python, the tools, the browser, the Debian snapshot | `scripts/update_toolchain update` |
| Update the Aquarium standards | `scripts/update_standards` |

Scripts start on the host and run their Python parts in the dev container (CTR-11, QUA-14). How AI agents find the
program's own commands: README section "For AI agents and scripts", `docs/cli.md`, `<program> --help --json`, the OCI
image labels, `/llms.txt` and the OpenAPI document `/api/openapi.json` (CLI-11, UI-18).
With access from outside also the MCP server's `tools/list` (MCP-01). <!-- aquarium:block external-access -->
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
