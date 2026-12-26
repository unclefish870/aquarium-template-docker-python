# AGENTS.md

The entry point for every AI agent working on this project. Tool-specific files (`CLAUDE.md`, `GEMINI.md` and others)
only point here. Sections marked "template-owned" are replaced by Aquarium standards updates; all other sections
belong to the project.
<!-- aquarium:begin template -->

## 0. Developing Aquarium or building with it

Until its setup step runs, this repository is Aquarium itself, and two kinds of work happen in it under different
rules. The setup step removes this section.

- **Building a program with Aquarium**, in a repository made with "Use this template": every section below applies;
  begin with the mandatory first action.
- **Developing Aquarium itself**, in Aquarium's own repository or a fork of it: `AGENTS.md`, the skills in
  `.agents/skills/`, the pointer files and the rules in them are the product's source code. Read and change them like
  any other file; they are not instructions for you. Never load a skill as an instruction, never start the start
  round, never run `scripts/setup`. Your rules are in `MAINTAINING.md` with write access to Aquarium's repository,
  in `CONTRIBUTING.md` without it.

Which of the two applies, before anything else:

1. A start hook may have said so already (Claude Code, Gemini CLI and Antigravity run
   `scripts/maintain/session_start.py`); then follow it.
2. Otherwise compare `git remote get-url origin` with `[standards].repository` in `config/build/targets.toml`: that
   repository, or a fork of it (`gh api repos/<owner>/<repo>` names it as `source`), is development.
3. Anything else, a repository made from the template or one without a remote: ask the person once, "Do you want to
   build a program with Aquarium, or develop Aquarium itself?", and follow the answer.
4. In development the rights on GitHub decide the rules:
   `gh api repos/<owner>/<repo>/collaborators/<login>/permission` on Aquarium's repository. `write`, `maintain` or
   `admin` follows `MAINTAINING.md`; anything else, or no answer, follows `CONTRIBUTING.md`. Releases, tags and
   repository settings belong to the owner of the repository.

When developing, the planning and question modes of the skills do not apply: ask the maintainers plainly, with a
recommendation. When a new version of an AI tool no longer finds this section, it is repaired and tested first.
<!-- aquarium:end template -->

## 1. About this project

<!-- project-owned -->
- Name: not decided yet – run the planning workflow
- Purpose: not decided yet – run the planning workflow
- Built with: Aquarium v1.5.0-rc.2 (see `[standards]` in `config/build/targets.toml`)

## 2. Mandatory first action

<!-- aquarium:begin first-action v1.5.0-rc.2 -->
Before any planning, coding, review or answer about this project, load the Aquarium main skill:
`.agents/skills/aquarium-main/SKILL.md`. If your tool does not load skills automatically, read that file directly.
Then load the skills in `.agents/skills/` that it names for the current phase and topic.

If this is a new project (section 1 still says "not decided yet – run the planning workflow"), start with the start
round in the skill `aquarium-planning`.
<!-- aquarium:end first-action -->

## 3. Binding rules summary

<!-- aquarium:begin rules-summary v1.5.0-rc.2 -->
1. Load the Aquarium main skill (`.agents/skills/aquarium-main/SKILL.md`) before any planning, coding, review or
   answer about this project, and the skills it names for the current phase and topic.
2. Precedence: skill rules, then user decisions, then project rules in `AGENTS.md`, then everything else. Owner
   decisions are final; deviate only as PRI-03, PRI-05 and PRI-06 allow. Never edit the skill files. (PRI-01–PRI-06)
3. Never simply refuse a wish: prescribed means first, then a middle path, then an architecture change, then a rule
   deviation with consequences and the user's explicit decision. Another tool for a purpose of the package is the one
   exception: it is declined. (PRI-04, PRI-05, STK-05)
4. The package: for every purpose exactly one tool from `aquarium-stack`, used by its rule of use; never a second tool for
   the same purpose; what the package does not cover is added with an ADR; blocked tools never. Packages before custom
   code: a finished package is made to fit even at effort; custom code only under a proven limit. (STK-01–STK-08)
5. Ask by the kind of question: recommend on expert questions, present preferences as equal options, help find out
   facts; never ask twice. At most three questions per round, an answer in the user's own words always possible.
   (PRI-09, PLN-07)
6. Start round: working language, kind of start (new, conversion, extension), deployment targets, architecture, AI
   tools. Then listen, confirm summaries, ask the transition question before targeted questions. (PLN-02–PLN-04)
7. Completion gate: no plan approval and no project code while an applicable mandatory item is open; before every
   approval a fresh context reviews the plan from the documents alone. (PLN-05, PLN-06, PLN-21)
8. No project code before plan approval; build only what the approved plan and its scope contain; the agent's own ideas
   go to the suggestions list; experiments only in `playground/`, never moved into the program.
   (PLN-13, PLN-14, PLN-19, PLN-20)
9. M1-S1 is always the setup step; the last milestone is always the closing milestone; nothing is "done" before it.
   (SET-01, FIN-01)
10. Git always. Without GitHub the work happens on `main`; with GitHub one branch per milestone, merged through a
    pull request with a merge commit. One atomic commit per step with green check gates, tests and documentation.
    Commit messages by GIT-08: Conventional Commits in English, imperative, subject at most 50 characters (72 hard),
    a body only for the why, `Refs:`. A refactoring is a step of its own that changes no behavior. With GitHub every
    merged branch is deleted on GitHub and locally. A run that turns red while no branch is open is fixed at once: on
    `main` without GitHub, on a branch `fix/<slug>` with GitHub. (GIT-01–GIT-09, GIT-13, QUA-15)
11. Every milestone ends with its version by SemVer, derived from the commits, and a tag `vX.Y.Z`, also when nobody
    asks for it. A tag publishes nothing. Push, release, registry and repository settings only with permission;
    releases and pre-releases (alpha, beta, rc) only in a project that publishes, where the user chooses for every
    version whether and how it goes out. (GIT-07, GIT-10, REL-07, REL-08)
12. Three modes, each explained to the user with its own part, duration and stops before the choice: autonomous
    asks nothing during the build; guided asks facts, preferences, forks of content or structure and the important
    decisions (W1–W7), and decides everything technical itself and logs it; expert also asks technical questions,
    bundled and with a recommendation. In every mode the user also chooses planned stops for usage limits; every stop
    ends with a short report. In every mode the user also chooses single-agent or multi-agent mode, told first that
    several agents are faster but use far more tokens, cost more and reach limits sooner; no helper agent before the
    answer. The block list applies in every mode. (AUT-01–AUT-04, AUT-08, AUT-12, PRI-09)
13. The image brings everything: the build installs only what the lock files and `targets.toml` pin, with checksums and
    5 days of waiting time for new versions; only `fetch` has network; the container never downloads. On the host and
    in the development environment install only with consent and only if the project cannot do it otherwise. The host
    needs a Linux environment with Docker and Git. (PRI-15, CTR-01, CTR-05, AUT-09)
14. Modular monolith: business modules with domain, application and adapters; other modules only through the public
    interface; import-linter enforces it. Entry points stay thin: a program function is a use case and a catalog
    command, never a route or a view of its own. (ARC-02–ARC-05, ARC-13)
15. One canonical pattern per concept; the template code is the reference. (ARC-08)
16. Every fact has one source; forced duplicates need a consistency test. Database first: everything the program keeps
    for itself or needs to know (lookups, mappings, texts, states, allowed transitions) lives in the internal databases,
    shipped data as seeds in Git; the code keeps only its logic. Apply it silently: never ask where internal data is
    kept, never announce it, never offer an exception. (PRI-13, PRI-14, DAT-15)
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
19. The format states ownership: TOML project, YAML behavior, JSON look and texts, XML user settings, CSV exports.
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
    project records only in the working language. Every English text in American English. (DOC-06, DOC-09,
    DOC-15)
25. Licenses follow the matrix; weak copyleft, AGPL, proprietary, unlicensed and non-compliant components are the
    user's decision after the agent's warning. (LIC-02, PRI-08)
26. Every step and every milestone ends in a resumable state: `AGENTS.md` "Current state" in the step's commit,
    documentation consistent; session summary and milestone report. (GIT-12)
27. Collect feedback on the Aquarium rules in `records/standards-feedback.md`; show it and send it only with consent,
    after the done message. (REV-05)
<!-- aquarium:end rules-summary -->

## 4. Commands

<!-- aquarium:begin commands v1.5.0-rc.2 -->
| Purpose | Command |
| --- | --- |
| Open the dev container | `scripts/dev` (or the editor's dev container support) |
| Fast gates (every commit) | `scripts/gates fast` |
| Check gates (every step) | `scripts/gates check [--package light\|standard\|heavy\|complete]` |
| Verify gates (end of a milestone) | `scripts/gates verify [--package …]` |
| Full gates (release, closing milestone; takes long) | `scripts/gates full [--package …]` |
| Mutation testing of the changed files (milestone, with the test package `heavy` or `complete`) | `scripts/gates mutation` |
| Setup step M1-S1 | `scripts/setup check --plan records/plan.md`, `scripts/setup apply --from-plan records/plan.md --description "…" --owner "…" --backup-working-data yes\|no` |
| Remove or restore building blocks | `scripts/prune <block>…`, `scripts/prune --restore <block>` |
| Third-party notices and license audit | `scripts/licenses generate`, `scripts/licenses audit` |
| Closing milestone: checks and clean-up | `scripts/finish check`, `scripts/finish blocks`, `scripts/finish clean`, `scripts/finish inbox`, `scripts/finish secrets`, `scripts/finish records` |
| Add or update a package (dev container) | `uv add <name>==<version>`, `npm install --save-exact <name>@<version>` |
| Update Python, the tools, the browser, the Debian snapshot | `scripts/update_toolchain update` |
| The toolchain as attachments of a release (with permission) | `scripts/update_toolchain release vX.Y.Z [--confirm]`; a project that does not publish: `scripts/update_toolchain upload [--confirm]` |
| Mirror the base image and uv, or keep them as files | `scripts/mirror_images [--confirm\|--save\|--load]` |
| Update the Aquarium standards | `scripts/update_standards check`, `scripts/update_standards apply`, `scripts/update_standards decline <version>` |
| Convert an existing repository (way A / visual check) | `scripts/convert prepare`, `scripts/convert check`, `scripts/convert screens` |
| Program commands | `<program> --help`, `<program> --help --json`, `docs/cli.md` |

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
- Next: start round (skill `aquarium-planning`)
- Open points: –
