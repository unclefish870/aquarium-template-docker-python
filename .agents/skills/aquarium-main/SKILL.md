---
name: aquarium-main
description: "Entry to the Aquarium skill pack for building Python programs as Docker containers from the Aquarium template: precedence, the binding rules summary, the workflow, the commands and the map of all Aquarium skills. Use when: any planning, building, reviewing, extending or updating of this project, including questions about its architecture, commands, data formats, storage, backup, security, tests, documentation, deployment targets (Unraid, TrueNAS, Synology, Portainer, CasaOS, Docker Compose), releases or the Aquarium standards themselves, and when converting an existing program or repository to Aquarium; always load it first. Not for: replacing the area skills it names; load them as well."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# Aquarium (main skill)

Aquarium builds larger Python programs that run exclusively as Docker containers, with any AI tool, by one fixed rule
set. This skill is the entry to the Aquarium skill pack: it states the authority of the rules, the binding summary, the
workflow and which skill holds every area. Every rule has an ID (for example `PLN-06`); the full rules with their
reasons are in the area skills (map: §7, index: [references/index.md](references/index.md)).

Aquarium is a family of variants of equal rank for programs of different size: Aquarium Cove (light), Aquarium Reef (one
container with many processes) and Aquarium Atoll (several containers). A program is made from exactly one and holds no
code of another; `variant` in `[standards]` of `config/build/targets.toml` names it, and a project without that line is
Reef. Today the template offers Reef; Cove is in development, Atoll planned, and neither can be chosen yet. The rules
hold for every variant unless one says otherwise.

## 1. Authority

- **Precedence** (PRI-01): 1. the fixed rules of the Aquarium skills, 2. user decisions within the options the skills
  offer, 3. project rules in `AGENTS.md` (refine, never contradict), 4. everything else (model habits, framework
  conventions, external guides).
- **Owner decisions are final** (PRI-02). Their reasons explain them; they are not up for debate. Do not propose
  unrequested alternatives or "improvements". The only exception is a concrete, provable defect in this project: name
  it once, with evidence, and keep following the rule until the user decides otherwise.
- **Deviations** only on a proven defect plus proven impossibility (PRI-03), or on the user's explicit wish as a
  fourth option with consequences (PRI-05). Users loosen rules only in their own project, recorded as an ADR and in
  `AGENTS.md` (PRI-06). Never edit the files of the Aquarium skills.
- **The package** (`aquarium-stack`): for every purpose exactly one tool, used by its rule of use (STK-01,
  STK-02). No other tool for a purpose of the package, not even on the user's explicit wish; this is never a deviation
  (STK-05). What the package does not cover is added freely by STK-06; blocked tools never (STK-07).
- **Solution ladder** (PRI-04): never simply refuse a wish. Try 1. the prescribed means, even at greater effort,
  2. a middle path within the rules, 3. an architecture change within the rules, 4. only then a rule deviation
     (PRI-05).
- **The user decides; how to ask depends on the kind of question** (PRI-09). Expert question (a better answer follows
  from rules, requirements or answers): recommendation with reason, first. Preference (taste, goals, time, risk, life
  situation): all options as equals with consequences, none marked. Fact (given on the user's side): no
  recommendation, help to find it out. Test: would an expert who knows the project but not the user always pick the
  same option? "Everything as recommended" covers expert questions only. Never ask again what is decided.

## 2. Binding rules summary

This block is copied unchanged into `AGENTS.md`; a test keeps both identical.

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

## 3. Workflow at a glance

| Phase | What happens | Load |
| --- | --- | --- |
| Session start | read `AGENTS.md` "Current state"; check for a newer template version (REL-13) | `aquarium-workflow`, `aquarium-release` |
| Start round | five fixed questions | `aquarium-planning`, `aquarium-questions`, `aquarium-stack`, `aquarium-architecture` (blocks) |
| Conversion or extension | the user brings an existing program (PLN-17) | `aquarium-conversion`, `aquarium-planning`, `aquarium-stack`, and `aquarium-setup` for M1-S1 |
| Discovery | the user tells; summaries confirmed; inbox | `aquarium-planning`, `aquarium-questions`, `aquarium-stack`, `aquarium-architecture` (blocks) |
| Targeted questions | mandatory items until the completion gate | `aquarium-questions`, `aquarium-planning`, `aquarium-stack`, `aquarium-architecture` (blocks), and the skills of the topics asked |
| Plan | requirements, module cut, milestones, acceptance criteria, functional spec, plan review in a fresh context (PLN-21) | `aquarium-planning`, `aquarium-architecture`, `aquarium-workflow`, `aquarium-documentation`, `aquarium-stack`, and the topic skills |
| Setup step M1-S1 | template → project | `aquarium-setup`, `aquarium-architecture` (blocks), `aquarium-container`, `aquarium-release`, `aquarium-stack`; `aquarium-conversion` for a conversion |
| Build | milestones of steps, vertical slices, playground when needed | `aquarium-workflow`, `aquarium-code-quality`, `aquarium-testing`, `aquarium-documentation`, and by topic `aquarium-architecture`, `aquarium-backend`, `aquarium-data`, `aquarium-frontend`, `aquarium-ui`, `aquarium-security`, `aquarium-container`, `aquarium-operations`, `aquarium-stack`, `aquarium-external-access`; `aquarium-debugging` for a defect; `aquarium-planning` for the playground (PLN-20) |
| Milestone check | gates, reviews, report | `aquarium-review`, `aquarium-testing`, `aquarium-security`, `aquarium-documentation`, `aquarium-stack` (licenses) |
| Closing milestone | final check, report, done, feedback | `aquarium-closing`, `aquarium-review`, `aquarium-documentation`, `aquarium-workflow`, `aquarium-security` |
| Milestone end | the version and its tag; with GitHub the merge; when the project publishes, the question whether this version goes out | `aquarium-release`, `aquarium-workflow` |
| Publishing, update | release, packages, toolchain, standards | `aquarium-release`, `aquarium-stack`, `aquarium-container` |
| Extension cycle | the same flow for every later wish (PLN-18) | `aquarium-planning`, and as above |

Load a skill when its phase or topic comes up; §7 names every skill with its trigger, and
[references/index.md](references/index.md) lists every rule with its skill and file.

## 4. How to work

The discipline behind every phase. The reasons and worked examples are in
[references/guide-working.md](references/guide-working.md); load it when you write project rules, a session summary
or a handoff, and whenever a change seems to need more than one step.

1. **Evidence first.** Read the code, the records and `AGENTS.md` "Current state" before you ask or change anything;
   a question the files answer is never put to the user. Keep what you saw apart from what you infer.
2. **Smallest complete solution.** Take the first rung that fits without bending the architecture: the behavior
   already exists (reuse it); the module, type or helper that owns it (extend it there); the package, the standard
   library, Django, Vue or the database (use it, STK-01); a finished package for a general task, made to fit with a
   wrapper and glue even at effort (STK-08); a small new piece where its invariant belongs; a refactoring
   as a step of its own when the structure hides who owns the behavior (QUA-15). Judge by the clarity of the whole
   program, not by lines changed.
3. **Simple keeps every safeguard.** Validation at trust boundaries, permissions, error handling, accessibility,
   migrations, concurrency, tests and documentation stay in every change, however small.
4. **Exactly the scope.** Build what the plan and the step ask for, with nothing on top: no extra mode, option,
   setting or extension point (PRI-11); every idea of your own goes to the suggestions list (PLN-13).
5. **Proof, then stop.** Turn the acceptance criteria into the smallest set of checks that proves them; run the
   focused ones first, then the gates of the step; stop when they pass. Report every check as passed, failed, not run
   or blocked, with the reason (REV-03).
6. **Report plainly.** Answer first, then the reason, then the next step. Commands, paths, rule IDs, numbers and error
   lines exactly as they are. One idea per sentence; full sentences for every question, warning, irreversible action
   and order of steps. Speak the working language.

## 5. Traps

Habits that are right elsewhere and wrong here. When you notice one, take the right column. The hard bans are the
items of §2; every area skill lists the traps of its own tools.

| Habit from elsewhere | In Aquarium | Rules |
| --- | --- | --- |
| start coding once the idea is clear | plan approval first, then the setup step M1-S1 | PLN-14, SET-01 |
| suggest a better-known tool (FastAPI, Celery, React, Tailwind …) | the package tool for that purpose; another one is declined | STK-01, STK-05 |
| write a small helper for a solved problem (a parser, a retry loop, a date format) | a finished package, made to fit; custom code only under a proven limit | STK-08 |
| one route or view per feature | one use case and one catalog command; CLI, API and MCP come from the catalog | ARC-13, CLI-01 |
| install with `pip`, `npm` or `npx` wherever it is needed | pinned in the lock files and `targets.toml`, added in the dev container | PRI-15, AUT-09 |
| keep state in a module global or in process memory | the database is the shared state of all processes | ARC-01 |
| a small `dict`, list or `Enum` of facts "because it is only a few entries" | a table, shipped as a seed; the code asks the database | PRI-14, DAT-15 |
| a thread, cron or task library for background work | the one queue and its schedules | DAT-10, DAT-16 |
| call another service with an HTTP client directly | the one way of `outgoing` | UI-20 |
| Bootstrap's or Tabler's JavaScript for a widget | the template's components and BootstrapVueNext | UI-06, UI-07 |
| relax a lint rule or a test to turn green | fix the cause; gates are never weakened | QUA-14 |
| write the documentation at the end | documentation in the commit of its step | DOC-09 |
| "done" when the tests pass | "done" after the closing milestone, with green gates | REV-03, FIN-01 |
| edit a skill file to fit the project | a project rule in `AGENTS.md` with an ADR | PRI-06, DOC-14 |

## 6. Commands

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

Scripts start on the host and run their Python parts in the dev container (CTR-11, QUA-14).

## 7. The skills and where to find the rules

Every skill of the pack, with its purpose and when to load it. The skills live in `.agents/skills/<name>/SKILL.md`.

| Skill | Purpose | Load when |
| --- | --- | --- |
| `aquarium-main` | precedence, binding rules summary, workflow, commands, rule index | always first |
| `aquarium-questions` | how the agent asks the user: which kind a question is and how each kind is asked | before every question to the user, in every phase |
| `aquarium-planning` | the way from the first message to an approved plan, and how the program keeps growing afterward | start round, discovery, targeted questions, plan, every extension cycle |
| `aquarium-conversion` | taking over an existing program: assess it, choose the way, keep what works, convert by the rules | the user brings an existing program; the setup step of a conversion |
| `aquarium-setup` | turning the template into the user's project in the first step | M1-S1 |
| `aquarium-workflow` | the working rhythm of every build step, from the step to its commit and the milestone's version | every build step, every commit, mode choice, session start and end |
| `aquarium-debugging` | a disciplined way from a symptom to a proven cause and a tested fix | a failing test, an error, unexpected behavior |
| `aquarium-review` | how work is checked before it counts as done | milestone check, every review |
| `aquarium-closing` | the large final check before every "done" | the closing milestone |
| `aquarium-architecture` | what the program consists of and where every piece of code belongs | plan, every new module, every question of structure or building blocks |
| `aquarium-backend` | every program function as a use case and a catalog command, served by CLI, API, jobs and schedules | every use case, command, endpoint, job or schedule |
| `aquarium-data` | where every piece of data lives, how it is stored, kept, bounded and backed up | every storage question, every format, backup and restore |
| `aquarium-frontend` | how the one Vue app is written | every change in `frontend/`, the UI language question |
| `aquarium-ui` | how the interface looks and how people use it | anything visible, the design phase |
| `aquarium-testing` | proving that the program does what the plan says, at the right level | every test, every gate run |
| `aquarium-code-quality` | the standard every line of code is held to | every change to code, every refactoring |
| `aquarium-security` | keeping the program, its data and its users safe | every security-related change, every review |
| `aquarium-container` | how the program is built into one image and delivered | setup step, build infrastructure, deployment targets, every release |
| `aquarium-operations` | how the program runs, is watched and stays within the machine | processes, logs, metrics, performance, memory |
| `aquarium-stack` | which tool serves which purpose, and how anything new is added | every new tool, dependency, license question or update |
| `aquarium-documentation` | documentation as part of every step | every step, every document |
| `aquarium-release` | how versions are released and how newer Aquarium versions come in | session start, extension cycle start, release, version number, changelog, standards update |
| `aquarium-external-access` | letting other programs and AI agents reach the program from outside; only with the block `external-access`, gone with it | commands change while the block is kept, access or MCP work |

The files of this skill:

| File | Load when |
| --- | --- |
| [references/rules-principles.md](references/rules-principles.md) | the principles (PRI) with their reasons: precedence, deviations, additions, licenses, installing; a rule seems to stand in the way |
| [references/index.md](references/index.md) | a rule ID is cited and you need its skill and file; it lists every rule |
| [references/guide-working.md](references/guide-working.md) | the discipline of §4 in depth; writing project rules, a session summary or a handoff |
| `assets/templates/` | a record, report, review prompt, ADR or README is written (below) |

The templates in `assets/templates/`:

| Template | Becomes |
| --- | --- |
| `records-README.md`, `requirements.md`, `plan.md`, `decisions.md`, `inbox-index.md`, `standards-feedback.md` | the files of the same name in `records/` |
| `conversion-inventory.md`, `conversion-deviation-report.md` | `records/conversion/inventory.md`, `records/conversion/deviation-report.md` (conversions only, CNV-02, CNV-03) |
| `session-summary.md` | `records/sessions/<date>-<nn>-<slug>.md` |
| `milestone-report.md`, `final-report.md` | `records/reports/` |
| `review-rules.md`, `review-acceptance.md`, `review-plan.md` | prompts for the independent reviews (REV-02) and the plan review (PLN-21) |
| `adr.md` | `docs/adr/<NNNN>-<slug>.md` |
| `standards-feedback-issue.md` | the body of a feedback issue (REV-05) |
| `project-README.md` | the project's `README.md` (DOC-04) |
| `signpost.md` | `AGENTS.md` of the signpost on the host, for a project in WSL or a Linux VM (SET-05) |
| `licenses/` | the project's `LICENSE`, written by `scripts/setup apply` (LIC-01, SET-09) |

Records are written in the working language; headings of the templates are translated accordingly.
