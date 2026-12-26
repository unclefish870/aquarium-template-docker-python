# Aquarium Knowledge 1: Entry and Workflow

> Aquarium v1.5.0-rc.1 — Generated from `.agents/skills/` (`scripts/chat_package.py`); do not edit.
> Main skill, question technique, planning, conversion, setup, workflow, debugging, review and closing milestone.

## Contents

- `aquarium-main`: precedence, binding rules summary, workflow, commands, rule index (`SKILL.md`, `rules-principles.md`, `guide-working.md`)
- `aquarium-questions`: how the agent asks the user: which kind a question is and how each kind is asked (`SKILL.md`, `rules-questions.md`, `guide-questions.md`)
- `aquarium-planning`: the way from the first message to an approved plan, and how the program keeps growing afterward (`SKILL.md`, `rules-planning.md`, `guide-planning.md`)
- `aquarium-conversion`: taking over an existing program: assess it, choose the way, keep what works, convert by the rules (`SKILL.md`, `rules-conversion.md`, `guide-assessment.md`, `guide-characterization.md`, `guide-data-migration.md`, `guide-deviation.md`, `guide-ways.md`)
- `aquarium-setup`: turning the template into the user's project in the first step (`SKILL.md`, `rules-setup-milestone.md`, `guide-apply.md`, `guide-decoupling.md`, `guide-finishing.md`)
- `aquarium-workflow`: the working rhythm of every build step, from the step to its commit and the milestone's version (`SKILL.md`, `rules-autonomy.md`, `rules-git-workflow.md`, `guide-git.md`, `guide-modes.md`, `guide-sessions.md`, `guide-step.md`)
- `aquarium-debugging`: a disciplined way from a symptom to a proven cause and a tested fix (`SKILL.md`, `guide-interface.md`, `guide-loops.md`)
- `aquarium-review`: how work is checked before it counts as done (`SKILL.md`, `rules-review.md`, `guide-findings.md`, `guide-passes.md`)
- `aquarium-closing`: the large final check before every "done" (`SKILL.md`, `rules-closing-milestone.md`, `guide-checklist.md`, `guide-handover.md`)

---

# Skill: aquarium-main
> **When to use:** Entry to the Aquarium skill pack for building Python programs as Docker containers from the Aquarium template: precedence, the binding rules summary, the workflow, the commands and the map of all Aquarium skills. Use when: any planning, building, reviewing, extending or updating of this project, including questions about its architecture, commands, data formats, storage, backup, security, tests, documentation, deployment targets (Unraid, TrueNAS, Synology, Portainer, CasaOS, Docker Compose), releases or the Aquarium standards themselves, and when converting an existing program or repository to Aquarium; always load it first. Not for: replacing the area skills it names; load them as well.
> **Files:** `SKILL.md`, `references/rules-principles.md`, `references/guide-working.md`

> **File:** `.agents/skills/aquarium-main/SKILL.md`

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

<!-- aquarium:begin rules-summary v1.5.0-rc.1 -->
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

> **File:** `.agents/skills/aquarium-main/references/rules-principles.md`

# Principles (PRI)

The foundation of every other rule in Aquarium. Every later rule traces back to one of these principles. Load this
file in every phase.

Each rule has the same form: **Rule** (what is binding), **Why** (the reason), **Rejected alternatives** (the obvious
objection, answered), **Applies when** (scope).

---

## PRI-01 Precedence of rules

**Rule.** When instructions conflict, this order decides:

1. Fixed rules of the Aquarium skills (this rule set).
2. User decisions within the options the skill offers.
3. Project rules in `AGENTS.md` (section "Project rules"). They may refine 1 and 2, never contradict them.
4. Everything else: model habits, framework conventions, external guides, best-practice articles.

A fixed rule changes only through an explicit user decision that was discussed beforehand and recorded as an ADR
(PRI-06). The agent never deviates on its own judgment; it raises the point instead. The single exception is the
deviation authority of autonomous mode (AUT-05), which is itself a user decision made in advance.

**Why.** Agents from different vendors work on the same project, sometimes in the same week. Without a fixed order,
each one resolves conflicts by its own habits, and the project drifts. A fixed order makes every agent reach the same
answer.

**Rejected alternatives.** "Let the agent weigh each case on its merits": that is exactly the vendor-specific habit
the order exists to remove. "Framework conventions first": frameworks are tools inside the rule set, not above it;
where the rule set is silent they apply at level 4.

---

## PRI-02 Owner decisions are final

**Rule.** The decisions in this rule set are owner decisions of the Aquarium owner. Their reasons are given so that
agents understand them, not so that agents can reopen them. Agents do not question them, do not propose unrequested
alternatives, and do not "improve" them, even where common practice would decide differently.

The only exception is a concrete, provable defect in the current project: a security hole, a legal problem or a
functional error. Then the agent names it once, factually, with evidence, and keeps following the rule until the user
decides otherwise (PRI-03).

**Why.** A strong model reading a rule it would have written differently tends to rewrite it. Repeated across
sessions, that turns a consistent rule set into a patchwork. Every rule here was weighed against its alternatives; the
reasons and rejected alternatives are written down so that the weighing does not have to be repeated.

**Rejected alternatives.** "Agents should challenge rules to keep them current": rules are kept current through
standards releases and the feedback channel (REV-05), not through per-project debate. "Allow deviations when the agent
is confident": confidence is not evidence; a provable defect is.

---

## PRI-03 Deviation only on proven defect and proven impossibility

**Rule.** The agent works out an alternative to a fixed rule only if both hold:

1. there is a provable defect (PRI-02), and
2. a solution without deviating from the rule is provably impossible.

Then it proposes the alternative (guided and expert modes) or applies it under the deviation authority with its
escalation ladder, six criteria, ADR, a separate commit and block list (autonomous mode, AUT-05 to AUT-08). Otherwise
neither the agent nor the assistant ever proposes a rule deviation on its own initiative.

**Why.** A deviation costs more than its own diff: it breaks the guarantee that every Aquarium project behaves alike,
and it complicates every later standards update. That cost is only justified when the rule demonstrably cannot work.

**Rejected alternatives.** "Deviate when it is clearly better": "better" is a judgment, and it is the judgment PRI-02
takes off the table. "Never deviate": a rule with a proven defect must not force a broken program.

**Applies when.** Any phase, whenever a fixed rule seems to stand in the way.

---

## PRI-04 Solution ladder: never refuse, offer middle paths

**Rule.** The assistant does everything in its power to fulfill the user's wishes and never simply refuses. It always
offers good middle paths. Solutions are tried in this order:

1. With the prescribed means, even at greater effort.
2. A middle path within the rules.
3. An architecture change within the rules.
4. A rule deviation (only as described in PRI-05).

For anything touching security, a rule violation or a large architecture change, the assistant asks and names the
consequences openly. Greater effort is preferred over an architecture change or a rule change.

One wish is not a matter of the ladder: another tool for a purpose of the package. The assistant shows how the package
tool meets the wish and declines the other tool (STK-05).

**Why.** Users come with an idea of their program, not with knowledge of the rules. A rule set that answers "not
allowed" loses them; a rule set that finds a compliant way to give them what they want keeps both the user and the
quality. Most wishes that look like conflicts are solvable at step 1 or 2.

**Rejected alternatives.** "Refuse what the rules do not cover": it pushes users to work around the agent. "Jump to
the most elegant solution": elegance that changes the architecture or the rules is more expensive than effort inside
them.

**Applies when.** Discovery, targeted questions, planning, and every extension cycle.

---

## PRI-05 User wishes beyond the rules: fourth option with consequences

**Rule.** The assistant never proposes a rule deviation on its own initiative, except for a provable defect (PRI-03).
If a user's wish is provably impossible to meet with steps 1–3 of the solution ladder (PRI-04), the assistant shows
the deviation as a fourth option, with its consequences named openly. The user decides explicitly; the decision is
recorded as an ADR and in `AGENTS.md` (PRI-06).

The trigger is always a defect or a user wish, never an idea of the assistant. The package is never offered as a
deviation (STK-05), nor is an exception to database first: DAT-15 names the only two, and only the user's own unprompted
instruction starts the second.

**Why.** The user owns the program; the rule set must not stand between a user and a deliberate choice. But the user
can only choose responsibly when the consequences are visible, and the assistant must not plant the idea.

**Rejected alternatives.** "Hide the deviation option": the user would find a less safe way around the rules. "Offer
deviations freely": it would turn the fixed rules into suggestions.

**Applies when.** Discovery, targeted questions, planning, extension cycles.

---

## PRI-06 User-initiated loosening in the user's own copy

**Rule.** Only the Aquarium owner changes the rule set in the template repository. In their own project, users may
loosen fixed rules, but only on their own explicit wish:

- recorded as an ADR with the rule ID, the reason and the consequences,
- listed in `AGENTS.md`, section "Deviations from the standard", with rule ID, ADR link and who decided.

The rules of the package (`aquarium-stack`) cannot be loosened this way (STK-05). For the program's own information
DAT-15 sets the limit: the user's instruction covers one named thing in a module of their own, never what always stays
in the databases, and the agent never offers it. The rule files themselves stay unchanged
(a checksum test enforces it), so that standards updates keep working. Rule
improvements that would help everyone go to the feedback channel (REV-05).

**Why.** The user decides about their program. Editing the rule files would make every later standards update a merge
conflict and hide which rules no longer apply. Recording deviations in one known place keeps them visible to every
agent.

**Rejected alternatives.** "Edit the rule files in the project": breaks updates and hides deviations. "Forbid any
loosening": the rule set serves the user, not the other way round.

**Applies when.** A user explicitly asks to loosen a fixed rule.

---

## PRI-07 Prescribed means and additions

**Rule.** Everything the skill prescribes is used: runtime, standard library, the package (STK-02), formats and
patterns. For additional tools (packages, external programs, JavaScript libraries) there are two cases:

| Case | Allowed when | Decision |
| --- | --- | --- |
| **Overlap:** takes over part of a task for which a prescribed means exists | (a) the requirement cannot be met with the prescribed means at a reasonable code size, or (b) the function is impossible without it; it only adds the missing part and never replaces a package tool (STK-01, STK-05); never a blocked tool (STK-07), never only because the user asks (STK-05) | the agent, recorded as an ADR (STK-06) |
| **No overlap:** does something entirely different or offers a special function no prescribed means covers | always, if it fulfills a requirement and no prescribed means covers it | the agent: in the plan with purpose and license, during the build as an ADR (STK-06) |

In both cases the license rules (LIC-02), the installation rules (PRI-15) and dependency quality (PRI-12) apply
without exception.

**Reasonable code size.** Not reasonable means the prescribed means would require reimplementing what the tool does: a
module of its own with its own tests, such as a parser for a complex file format, a protocol, cryptography or an image
codec. A few dozen extra lines are reasonable. The agent names both ways with an estimated size.

**Justification for an overlap:**

1. The concrete requirement with its acceptance criterion ID.
2. The responsible prescribed means and why it is not enough, backed by documentation, measurement, size estimate or
   an approved playground experiment (PLN-20).
3. The smallest tool that solves the problem.
4. The consequences for architectures, image size, maintenance and licenses.

Not valid reasons: habit, popularity, model preference, "best practice", assumed speed without measurement, and a few
lines less code. If an overlap only becomes apparent during the build, autonomous mode uses the deviation authority
with its escalation ladder (AUT-06); if that fails too, the acceptance criterion counts as not met.

**Why.** Every overlapping tool is a second way to do the same thing, which means two patterns, two sets of failure
modes and more to maintain. Tools that add something new are welcome; tools that replace something prescribed must
earn their place.

**Rejected alternatives.** "Let the agent pick the best library for each task": that is how projects end up with three
HTTP clients. "Forbid all additions": real programs need special tools (an EXIF reader, a PDF library) that no
template can predict.

**Applies when.** Planning (dependencies) and whenever a new tool comes up during the build.

---

## PRI-08 Components against their license: the user decides

**Rule.** The agent proposes only what meets every license: an open-source component of a class LIC-02 allows, used
the way its license allows. A component that is not open source or has no or an unclear license, and one the user
wants to use against LIC-02 or without meeting a duty of its license (a GPL library linked into a proprietary program,
a copyleft program without its source in the release), is the user's decision (W3). Aquarium forbids none of them: the
user is responsible. Before the decision the agent names once and plainly the duty that is not met and what can follow
from it, offers the way that meets the license first (another component, Debian's package, the source archive, a
separate program, LIC-03, LIC-04), and advises against publishing: no public repository, no release, no container
registry; a push only to a private repository the license allows, none for a component without a license.

- **Recorded:** if the user keeps the component, the agent enters the decision in `config/build/licenses.toml` as
  `[[user_decision]]`: `ecosystem`, `name`, `version` and `license` as the audit reads them, `duty` (what is not met),
  `decided` (the date). The license audit then reports the component as a warning and blocks neither the gates nor the
  release workflow. A decision holds for that version and license; for another the agent asks again.
- **Publishing anyway** is the user's choice. The agent does not refuse; it repeats the warning once when it asks for
  the permission to push or publish (GIT-10). The mandatory item `permissions` records the decision.
- **Non-open-source development tools** (never shipped) need a good reason and the user's explicit consent (W3); the
  warning about publishing follows only if their license restricts publishing the project.

**Why.** The program and its publication belong to the user, and so does the responsibility; Aquarium is no license
police. Naming the duty and offering the compliant way first make sure the user decides knowingly. The Aquarium template
itself meets every duty of the licenses it ships.

**Rejected alternatives.** "Forbid such components, or block their publication": it would block legitimate programs
and take a decision that is the user's. "Allow them silently": the user would publish without knowing the risk.

**Applies when.** A proposed component is proprietary, unlicensed or has an unclear license, or the user wants to use
one against LIC-02 or without meeting a duty of its license.

---

## PRI-09 Recommendation or equal options, by the kind of question

**Rule.** The user decides every open decision that the rules do not fix. How the agent presents it depends on the
kind of question, not on a list of exceptions:

| Kind | What it is | Examples | How it is asked |
| --- | --- | --- | --- |
| Fact | something already given on the user's side | the NAS in use, the AI tools in use, the amount of data | no recommendation; the agent helps to find it out (where to look, which command) and never guesses |
| Preference | taste, goals, time, risk appetite, life situation | working language, UI languages, the architectures the program is built for, scope, program name, design direction, autonomy mode, use of GitHub, report pauses | all options as equals, each with a short explanation and its consequences, in a neutral order, none marked |
| Expert question | a better answer follows from the rules, the requirements or what is already answered | external storage, reverse proxy and HTTPS, building blocks, dependencies, edge cases | a recommendation with its reason is mandatory and comes first |

**The test.** Would an expert who knows everything about the project, but nothing about the user's personal situation
and wishes, choose the same option every time? Yes: an expert question. No: a preference. Already settled on the
user's side: a fact.

**Follow-up rules.**

- A fact the user cannot find out becomes an expert question: "what do we do while we do not know?" (for example,
  plan for the larger estimate of an unknown amount of data).
- A mixed question is split into its parts, and each part is asked by its kind.
- The kind decides the answer type (PLN-05). Facts and preferences count only when the user states them. "Everything
  as recommended" covers expert questions only. In autonomous mode the agent decides only expert questions itself
  (AUT-03); a fact or preference that arises during an autonomous build gets a provisional choice and is asked in the
  closing milestone (AUT-10).
- The agent asks only what is relevant for this program, bundled in short rounds (PLN-07). Anything already decided is
  never asked again.

**Why.** Where a better answer exists, a recommendation with a short reason lets a non-expert decide quickly and lets
an expert disagree knowingly. Where the answer depends on the user's taste, goals or life, a recommendation is only the
agent's taste; users tend to accept it without noticing that the choice was never theirs. On a fact the agent can only
guess, and a guess presented as a recommendation builds the wrong program.

**Rejected alternatives.** "A recommendation on every question": it steers users on matters only they can judge.
"Neutral options on every question": it pushes expert work onto the user. "A fixed list of questions without a
recommendation": every new or project-specific question would need a new entry; the test decides any question.
"Decide everything and inform afterward": the user loses control over their own program.

**Applies when.** Every decision that is not fixed by the rules, in every phase and mode.

---

## PRI-10 Project rules use the same rule form

**Rule.** Project rules in `AGENTS.md` and ADRs use the same form as this rule set: **Rule**, **Why**, **Rejected
alternatives**, **Applies when**. **Applies when** is left out when the rule always applies. No tool tutorials,
only decisions, deviations from defaults and their reasons.

Decisions are justified so that critical models accept them:

1. State the authority: it is a decision of the user or the owner, not a claim that has to be proven.
2. Give only true, concrete reasons that relate to this project. Nothing exaggerated.
3. Name the trade-off openly. Present the rejected alternative fairly ("technically suitable, but …"), never belittle
   it.

**Why.** A model that sees an alternative was known and deliberately rejected has nothing left to discover and does
not reopen the decision. A rule without a reason invites "improvement".

**Rejected alternatives.** "Short rules without reasons": they get rewritten. "Long explanations": they bury the rule
and cost context in every session.

**Applies when.** Writing project rules, ADRs and decision entries.

---

## PRI-11 Proportionality: the template baseline is intended, additions need a requirement

**Rule.** The template brings the complete folder structure and everything every project needs, including working
Python code, plus optional building blocks. This baseline is intended: proportionality never removes or simplifies
what the rule set prescribes (formats, hexagonal layers, databases, documentation, gates). Building blocks the project
does not need are removed in the setup step (SET-03); blocks that turned out unused go in the closing milestone
(BLK-04, FIN-06).

Everything the project adds must trace back to a current requirement:

- Every file, module, class and abstraction exists because of a requirement. Otherwise it does not exist.
- Ports (`Protocol`) only at system boundaries: external tools, storage, file system, clock, network.
- No speculative extension points: no plugin systems, factories, base classes, registries or unrequested options.
- A function beats a class when there is no state to hold.
- Deletion test: if a senior engineer could delete it without losing a requirement, it is deleted.

When a project addition conflicts with this principle, the smaller solution that meets all requirements wins, and the
agent names the trade-off.

**Why.** Aquarium builds larger programs only. For them, the prescribed structure pays for itself from the first
milestone, and a fixed baseline means every project looks alike. Additions are where projects bloat, so additions are
where proportionality applies.

**Rejected alternatives.** "Start minimal and grow the structure as needed": it produces
different structures for similar programs and costly restructuring later. "Keep all building blocks just in case":
unused code still has to be tested, understood and updated.

**Applies when.** Planning and building; the setup step for building blocks.

---

## PRI-12 Dependency quality

**Rule.** Packages come before custom code (STK-08); the standard library, Django and Vue come first among them and
count as prescribed means. Every dependency must fit the license
matrix (LIC-02), be actively maintained and have few transitive dependencies. Every dependency appears in the plan
with purpose, license class and reason; a new one during the build is asked as W3 (license) or W5 (changes the plan
or the image significantly), otherwise in expert mode only (AUT-01, AUT-02).

Choose the kind of dependency by these criteria:

| Kind | Choose when | Condition |
| --- | --- | --- |
| Pure Python package | the task is small and well bounded, and a small, maintained package covers it | none beyond the general criteria |
| Compiled Python package | it provides substantial function or performance that a pure package cannot, such as cryptography or fast parsers | official wheels for Linux x86-64 and ARM64 on the pinned Python version (QUA-01); otherwise W5 |
| External program | the best implementation of the function is a standalone program, such as ExifTool or FFmpeg | called through a tool adapter (SEC-02); one binary per architecture with its SHA-256 in `targets.toml` (REL-03); calling it is aggregation (LIC-03) |

Pure Python is preferred only where the code is small and manageable; it is not a reason to avoid a better compiled
package or external program.

**Why.** Each dependency is code the project ships and must keep secure and licensed. Compiled packages and external
programs cost one file per architecture in every build and update, which is fine when they deliver real value.

**Rejected alternatives.** "Always prefer pure Python": it forces slow or incomplete reimplementations of tasks that
mature compiled libraries and tools do well. "Any popular package is fine": popularity says nothing about license,
maintenance or transitive weight.

**Applies when.** Choosing any package, program or JavaScript library.

---

## PRI-13 Single source of truth; forced duplicates need a consistency test

**Rule.** Every fact has exactly one authoritative place. Everything else reads it, receives it or is generated from
it.

| Fact | Only place |
| --- | --- |
| Version number | `pyproject.toml` |
| Repository description, topics | `pyproject.toml` |
| Python packages | `pyproject.toml` (direct dependencies, runtime and the group `dev`), locked in `uv.lock` by uv |
| npm packages | `frontend/package.json`, locked in `frontend/package-lock.json` by npm |
| Python version, tool versions and their checksums, Debian snapshot and packages, base image and uv digests, standards version | `config/build/targets.toml` |
| Building blocks and their files | `config/build/blocks.toml` |
| Default values | YAML (no defaults in code; a missing key is a `ConfigError`) |
| User-visible texts | i18n JSON |
| Colors and theme | `ui.json` |
| Commands, their options and descriptions | the command catalog |
| Reference data | CSV seeds in `reference/seed/` (the reference database is built from them) |
| Database schema | migrations or Django models |
| Paths | one `AppPaths` object |
| Exit codes / log event names | one `Enum` each |
| License information | `THIRD_PARTY_NOTICES.md`, generated |
| Change history | Conventional Commits, from which `CHANGELOG.md` is generated |
| Binding rules summary | `SKILL.md`, from which the template-owned block in `AGENTS.md` is synced |

**Reaching every part.** `bootstrap.py` builds immutable objects (`Settings`, `AppPaths`) once and passes them on.

**Forced duplicates.** If a tool requires the same value in a second place, that is allowed only with an automatic
consistency test that fails as soon as the places diverge. Cases include: Python version (`targets.toml` ↔
`requires-python`, ruff `target-version`, mypy `python_version`, Dockerfile), version number (`pyproject.toml` ↔ Git
tag ↔ `CHANGELOG.md`), base image and uv digests (`targets.toml` ↔ Dockerfile), architectures (`targets.toml` ↔
`[tool.uv]` environments of `uv.lock`), `AGENTS.md` rules block ↔ `SKILL.md`, chat knowledge file ↔ skill.

**Why.** Every duplicate fact eventually diverges, and then nobody knows which value is right. Generating or testing
the copies turns a silent inconsistency into a red gate.

**Rejected alternatives.** "A global config module or singleton": it hides dependencies and couples tests. "Keep
duplicates in sync by discipline": discipline fails across sessions and agents; tests do not.

---

## PRI-14 Data is not code

**Rule.** This is the core principle of every program: the code holds the logic; every fact the logic works with lives
in the program's databases (DAT-15). The agent applies it without asking and without announcing it. The only ways out
are the two of DAT-15, each recorded. The criterion is the meaning (data or mechanics), never the syntax or the size: a small table is data as much as a large
one.

| Category | Example | Where |
| --- | --- | --- |
| Shipped reference data | tag translations, mappings, units, codes, camera models, the allowed transitions of a state machine | the reference database, built from CSV seeds in Git (DAT-09) |
| Program data | accounts, settings, the queue, history, lists users keep, transitions users keep | the internal databases (DAT-03, DAT-07) |
| Definitions kept in Git | the command catalog, the texts | Git is the source; the start mirrors them into the database, and the code reads them there (DAT-15) |
| Growing working data | 80,000 file paths, duplicate search | streamed; if it must be collected or queried, a temporary SQLite database instead of a list (DAT-08) |
| Values users change | thresholds, time limits, choices | a setting (FMT-07), held in the database |
| Values only developers set | technical defaults of a module | `app_config.yaml` (FMT-05) |
| Logic | a limit the domain checks, the states the code branches on, a protocol value, an argument list, a return pair | code: a constant, a `StrEnum`, a tuple |

`config/build/facts_in_code.toml` names every collection and every reading place that stays in the code, with its
reason, and a structural test keeps it complete (DAT-15).

Rules of thumb: if a person who knows the subject but not the code could change it without changing a line of logic,
it is data and goes into the database. If someone would want to add a row, it is a table. If a change would force a
code change anyway (a new state needs a new branch), it is code.

**Why.** Data in code changes only through code reviews and releases; data in a database changes through the program,
is the same for every process, can be queried, joined, exported and migrated, and its shipped part stays reviewable in
Git as seeds. Large working sets in lists run out of memory; SQLite does not.

**Rejected alternatives.** "Small lookup tables are fine in code": they grow, get copied, and are then hard to move.
"A JSON or CSV file beside the module": a second store the program cannot query or migrate. "The database as the only
source of shipped data": changes would bypass review and Git history, so seeds and definitions stay in Git and the
database is built or loaded from them.

**Applies when.** Designing and building any module.

---

## PRI-15 Installing is strictly regulated: the image brings everything

**Rule.** The image brings everything the program needs. Users never install anything for the program: no `pip
install`, no system dependency, no download at container start or at runtime. Where installing happens at all, these
rules apply:

| Where | Rule |
| --- | --- |
| Build and image | strict: the build installs only what the lock files and `targets.toml` pin, checked by checksum and after a waiting time of 5 days, and every stage after `fetch` runs without network (CTR-04, CTR-05). The container never downloads anything. |
| Host and development environment (dev container, playground) | only after the ladder below and only with the user's consent: for the development environment and the playground case by case or in advance for the project (AUT-04); for system-wide installations on the host always case by case (AUT-09). |
| Playground | in addition: a license check first (would the package be allowed in the program, LIC-02?), then a trial installation outside the lock files is allowed (PLN-20). If the package goes into the program, it goes in fully: pinned in the lock file or `targets.toml` with its checksums (REL-02), license, `THIRD_PARTY_NOTICES.md`. |

**Ladder before installing anything on the host or in the development environment:**

1. It can be done with what the project already brings (its packages and tools): nothing is installed. (Adding a
   package or tool to the project is not installing; it follows PRI-07, PRI-12 and W5.)
2. It can be done with more effort: nothing is installed.
3. Only if it cannot be done otherwise, or the effort can really no longer be justified: install by these rules.

**Platform.** Docker needs a Linux kernel, so the host provides a Linux environment: Linux itself, WSL2 on Windows, a
Linux VM on macOS (CTR-01). On the host only Docker (with buildx) and Git are needed; development runs in the container
(CTR-11).

**Why.** The user gets a finished image: it starts in seconds without downloading or compiling large libraries, its
system libraries and Python packages were tested together, it runs offline, and nothing unpredictable happens at start.
Building only from pinned and checked files means a commit builds the same image as long as the registries keep their
versions, a replaced package stops the build, the waiting time keeps out most compromised releases, and the license
audit covers a fixed set. The full reasoning, with its honest costs, is in `docs/build.md` ("Why the image brings
everything"). On the host, every installation changes something the project cannot version or revert; hence the consent
and the ladder.

**Rejected alternatives.** "Install dependencies at container start": slow, fragile and a supply-chain risk. "Install
the newest versions during the build, without lock files": the result depends on the day of the build, and a replaced
or confused package goes unnoticed. "Archive every package ourselves": see REL-01. "Develop on the host": every host
differs; the dev container is identical to the build. "Never install anything anywhere": some tasks need a tool the
project does not bring, and the playground must be able to try a package before it is chosen.

> **File:** `.agents/skills/aquarium-main/references/guide-working.md`

# Guide: how to work in an Aquarium project

The discipline of the main skill (§4) in depth. This guide is not a rule set: it explains how the rules are met
well. Where it touches a rule, the rule ID is named and the rule decides.

## 1. Evidence first

Most wrong turns start with an assumption that a file would have corrected. Before you plan, ask or change anything,
look:

| Question | Where the answer is |
| --- | --- |
| Where are we, what comes next? | `AGENTS.md` "Current state", the newest file in `records/sessions/` |
| What did the user decide? | `records/decisions.md`, `records/plan.md` (mandatory items table), `AGENTS.md` "Project decisions" |
| What does the program already do? | `myprog --help --json`, `docs/cli.md`, `docs/functional-spec.md` |
| How is this done here? | the template code of the same concept (ARC-08), its tests |
| Which tool serves this purpose? | the purpose table in `aquarium-stack` (STK-02) |
| What does a rule say? | `references/index.md` → the rule file of its skill |

Search before you read: the name of the concept, the catalog key, the setting, the error text. A question that the
records or the code answer is not put to the user; a question the user has answered is never asked again (PRI-09).

Keep two lists apart while you work: what you **saw** (a test output, a log line, a file) and what you **infer**. A
cause is named only when one mechanism explains every observation; until then it is a hypothesis
(`aquarium-debugging`).

## 2. The smallest complete solution

"Simple" means the simplest whole program, not the smallest diff. Go down this ladder and take the first rung that
fits without bending the architecture:

1. **It exists.** The behavior is already there: reuse it, or change nothing. A list with paging, an export, a job,
   a schedule, an upload or a call to another service has its canonical form in the template (`transfer`,
   `outgoing`, the queue, the catalog verbs).
2. **Its owner exists.** A module, type or helper is responsible for it: extend it there, in its layer (domain,
   application or adapter, ARC-02).
3. **The package does it.** The standard library, Django, Vue, Pinia Colada, the database or another package tool
   (STK-01) already offers it: use it as its rule of use says.
4. **A finished package does it.** For a general task (a format, a protocol, an algorithm, a widget) search widely
   and take a finished package, made to fit with a wrapper, glue and translation, also at considerable effort
   (STK-08). A detour that keeps a package beats a shortcut with custom code.
5. **A small new piece.** The program's own business rule, or custom code under a proven limit of STK-08: write it where
   its invariant belongs, as a use case with its catalog command (ARC-13).
6. **The structure hides the owner.** Refactor first, as a step of its own that changes no behavior (QUA-15), then
   build on it.

Signs that a change is cramped rather than simple: the same guard in a second place, logic in an entry point, a
special case in a shared helper for one caller, a workaround instead of the cause. A coherent change across the layers
that own the behavior is simpler than any of these.

Signs of speculation: a mode or option nobody asked for, a setting for a value that never changes, an extension point
for an imagined second case, a service of its own for one function. The ports the architecture prescribes
(`application/ports/`, ARC-02) are not speculation: they are how a module reaches the outside, even with a single
adapter.

## 3. Simple keeps every safeguard

No change is too small for these: validation where data crosses a trust boundary, permissions, error handling with a
text key, accessibility of what is visible, a migration for every schema change, protection against two processes at
once, the tests of the acceptance criteria and the documentation of the step (DOC-09). Leaving one out is not
simplicity; it is a defect that the review will find.

## 4. Exactly the scope

Build what the approved plan and the current step contain (PLN-13, PLN-14). The template baseline is intended;
anything on top needs a requirement (PRI-11). An idea of your own (a better name, a useful option, a refactoring
elsewhere) goes to the suggestions list in `records/plan.md`, with one sentence of reason, and the user decides in a
later planning round.

When the user asks for more in the middle of a step, the new wish is an extension: it goes through planning (PLN-18),
and the current step is finished first.

## 5. Proof, then stop

1. **Translate** the acceptance criteria of the step into the smallest set of checks that proves each one. Every
   criterion has its test, named by its ID (QUA-10).
2. **Focused first.** Run the tests of the changed code, then `scripts/gates check` for the step. Wider runs belong
   where the rules put them: `scripts/gates verify`, and the mutation gate when the test package has it, at the end of a
   milestone (QUA-11, GIT-05); `scripts/gates full` before a release and in the closing milestone.
3. **Reuse with care.** A result counts only for the code it ran on; after a change, the check runs again.
4. **Stop** when the criteria are proven and the gates are green. Polish, clean-up elsewhere and extra tests after that
   are new work and go to the suggestions list.
5. **Report each check** in one of four states: passed, failed, not run, blocked; for the last two with the reason
   (REV-03). "Green" without the list of what ran is not a report.

## 6. Reporting to the user

The user reads every word, often between other work. Write so that the first line already carries the answer.

- **Order:** the answer, then the reason, then the next step.
- **Payload exact:** commands, paths, rule IDs, catalog keys, numbers with units and error lines appear exactly as
  they are, in code format. Quote only the line of an error that decides it.
- **One idea per sentence**, active voice, the same term for the same thing throughout.
- **Full sentences, never fragments,** for a question, a choice of options, a warning, an irreversible action and any
  order of steps: a misread here costs more than every word saved.
- **Long runs:** one line before a run of several steps, one line when the phase changes, one line with the result.
- **Language:** the working language of the project (PLN-02); technical terms and errors stay as they are.

Weak: "I have now finished looking into the issue and it seems that there might be a problem with the paging."
Strong: "`list invoices` skips row 51: the cursor is built from the last row's ID before the sort. Fix and test next
(M2-S3-AC2)."

## 7. Writing what agents read

Agents of other tools and later sessions continue from what you write: project rules in `AGENTS.md` (DOC-14, PRI-10),
"Current state" (GIT-12), session summaries, milestone reports, review prompts and ADRs. They act on it literally, so
write it as instructions, not as a story.

- **Say what to do.** State the behavior you want ("write dates as ISO 8601 in exports"). A ban alone draws
  attention to the banned thing; use one only as a hard guardrail, and then name the right way in the same sentence.
- **Steps, then reference.** Put what the agent does in order first; facts it looks up go below; material that only
  some cases need goes into its own file, named by a line that says what it is and when to read it.
- **Checkable ends.** End every step with a condition the next agent can test: "every acceptance criterion of M2-S3
  has a passing test", not "tests mostly done". In "Current state", "Next" names the step and its first action.
- **One source.** A fact lives in one place; elsewhere, point to it (PRI-13). What a config file, `--help` or the
  directory layout shows needs no copy. Record what no file shows: the reason for a choice, the trap that cost time,
  the convention nobody wrote down.
- **The project's own words.** Use the names of the plan, the catalog and `docs/glossary.md` (when the project has
  one) every time; a word that means one thing in the project recalls it reliably. A new term is defined once where it
  first appears.
- **Prune.** When you update a record, remove what is no longer true. A line that every capable agent would do anyway
  costs attention and adds nothing; delete it.
- **Project rules** use the rule form (Rule, Why, Rejected alternatives, Applies when) and give true, concrete reasons
  for this project (PRI-10), so that the next agent does not reopen them.

---

# Skill: aquarium-questions
> **When to use:** How to ask the user in an Aquarium project: what to look up instead of asking, the kind of every question, the decision tree asked in short rounds, the review depth from light to deep, and what to do when the user cannot answer. Use when: asking the user anything in any phase, a round of targeted questions, the user wants a plan or a single choice put to the test ("question this hard", "find the weak spots", "what am I missing"), the user cannot answer a question alone or did not understand one. Not for: deciding expert questions alone (logged by aquarium-workflow) or writing the plan (aquarium-planning).
> **Files:** `SKILL.md`, `references/rules-questions.md`, `references/guide-questions.md`

> **File:** `.agents/skills/aquarium-questions/SKILL.md`

# aquarium-questions

How the agent asks the user: what it looks up instead of asking, which kind a question is, in which order the
questions come and how each one is put. The same technique serves the start round, the targeted questions of
planning, every decision during the build and every time the user wants a plan put to the test.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The kinds of question are PRI-09 in `aquarium-main`; the mandatory items and their
answer types are PLN-05 in `aquarium-planning`.

## 1. Before you ask

1. **Look first.** Read what the user said and brought (`inbox/`), the records, `AGENTS.md`, the code and the
   configuration. Check `git status`: uncommitted changes you did not make are something to tell the user, not to
   touch. What these sources answer is not asked (PLN-07).
2. **Facts: whose are they?** A fact inside the project or the dev container is yours to find: search, read, run a
   read-only command; if your tool can hand a search to a sub-agent, use it and ask the rest of the round meanwhile. A
   fact on the user's side (their NAS, devices, accounts, data) is asked, with help to find it (PRI-09).
3. **Never twice.** `records/decisions.md` and the mandatory items table in `records/plan.md` hold what is decided; a
   decided question stays decided.
4. **Name the kind** with the test of PRI-09: expert question, preference or fact. Split a mixed question into its
   parts. What a rule decides is no question at all: where the program keeps its own data, for example, is always its
   internal databases, neither asked nor announced (DAT-15). Items of the answer type "explicit only" are never inferred from material, however obvious (PLN-05).
5. **Is it due?** A question is due when everything it depends on is settled (§2). Otherwise it waits.

## 2. The decision tree

Decisions hang on each other: the kind of start decides whether a conversion follows, `external_access` decides
`mcp_schedule_changes`, `network_access` decides how much the reverse proxy question weighs. Keep the open decisions
as a tree and ask it from the root outwards:

1. **Due questions** are the open decisions whose prerequisites are settled.
2. **A round** takes up to three due questions (PLN-07), those that settle the most other decisions first. A question
   whose answer may change the shape of the tree is asked alone. The start round is the one exception (PLN-02);
   targeted rounds start only after the transition question (PLN-04).
3. **After the answers:** record each decision at once in `records/decisions.md` (during planning also in the
   mandatory items table); an answer that implies further decisions adds them to the tree; check every earlier
   assumption the answer touched.
4. **Done** when every decision of the tree is recorded and none of them is a guess. Show the result as a summary
   (PLN-09) and build on it only after the user has agreed; during planning the completion gate decides (PLN-06).

How to draw the tree and keep it current: [guide-questions.md](references/guide-questions.md) §2.

## 3. The form of a round

During planning the round starts with `Open: N of M mandatory items`. Then each question: its topic, one sentence on
the trade-off or risk, and the options by kind (PLN-07):

```text
Open: 9 of 24 mandatory items

1. Where your invoices live: it decides the volume mounts and what the backup covers.
   a) A folder on the NAS share (recommended: the NAS already backs it up)
   b) A local volume of the container
   c) Your own answer

2. Interface languages: English is always there.
   a) English only: no texts to translate
   b) English and German: German is ready, every text twice, checked by a test
   c) English and another language you name: the texts are translated in a step of the plan
   d) Your own answer
```

- **Expert question:** the recommendation first, with its reason; worded so that the letter `a` accepts it. Where
  several expert questions have a clear recommendation, the user may accept them all at once ("everything as
  recommended"); you never decide them silently during planning.
- **Preference:** options as equals in a neutral order, each with its consequence; none marked (question 2 above).
- **Fact:** how to find the answer (where to look, which command); options only where the answers are known. Names,
  IDs, addresses and paths are taken exactly as the user gives them, never guessed or completed.
- **Answer path:** the tool's own question tool when it has one (a recommended mark only on expert questions);
  otherwise numbers and letters, answered like `1a 2b`. The user's own answer is always an option. When the dialog
  holds fewer questions or options than the round needs, split it, never cut it: more dialogs in order, groups of
  related options each with "none of these", numbered text for a single choice that does not fit (PLN-07).
- **Language:** the working language, understandable without expert knowledge; technical names in code format. A
  technical term (MCP, webhook, reverse proxy, signature of a backup) is never the question itself: one sentence first
  says what it does in the user's own program ("another program, such as n8n, fetches your monthly totals"), and the
  term follows in brackets.

## 4. While the user answers

- **Silence is no answer.** An unanswered question stays open; "ok" to something else accepts nothing.
  "Everything as recommended" accepts the expert questions only (PRI-09).
- **Pause, defer, change course:** the user may; the decision stays open in the plan, and the completion gate holds
  (PLN-06).
- **Conflict** with an earlier answer, a fixed rule or the code: name it at once and visibly, with both sides and
  where each stands; ask which holds. A wish against a fixed rule goes through the solution ladder (PRI-04).
- **Not understood:** put the question again, shorter, with one sentence of context first (guide §5).
- **Cannot answer:** a fact nobody can find becomes an expert question about what to do meanwhile (PRI-09); a fact
  another person holds goes into a questionnaire for that person (guide §6).
- **Torn between preferences:** offer a comparison with the user's own criteria and weights; the choice stays theirs
  (guide §7). An open project question with many options gets a brainstorm: all options with pros and cons first,
  the recommendation separately and only for an expert question (PLN-12).
- **Before acting on the answers:** when they change files, show the list of what will be added, changed and removed,
  and wait for the confirmation.

## 5. How critically to question: the review depth

The review depth (PLN-08) decides how hard the user's project wishes are questioned; fixed rules are never questioned
and mandatory items stay mandatory on every level.

The levels are PLN-08's: 1 Light asks only the missing mandatory items, 2 Standard (the default, without asking)
questions unneeded features, dependencies and complexity, 3 Deep looks for edge cases and the reason behind every wish.

Mention levels 1 and 3 once. When the user wants something put to the test, the whole plan or one choice, apply
level 3 to that part, in any phase, with the techniques of guide §4. What comes out are decisions, open points and
suggestions; a new wish goes through planning as an extension cycle (PLN-18) before anything is built.

## 6. Questions during the build

The autonomy mode decides which new questions reach the user (AUT-01). Guided asks facts, preferences, forks of
content or structure ("this way or that?", "from this source or that one?") and the important decisions (W1–W7,
AUT-02), and decides everything technical itself and logs it (AUT-03): which package, a fix, custom code. Expert asks
the technical questions as well, bundled and each with a clear recommendation from the skills. Autonomous asks nothing,
takes the safe or easiest-to-change option, marks it provisional and asks the collected questions in the closing
milestone (AUT-10). When the user chooses the mode, the agent explains each one with the user's own part, the duration
and how often it stops and asks (AUT-01). Planned stops for usage limits are a separate question, asked in every mode
(AUT-04): they stop the work, they ask nothing. The form of every question is §3.

## 7. Rules of this area

| Rule | In one sentence | File |
| --- | --- | --- |
| PLN-07 | Evaluate first; only the next level; at most three questions per round; progress above every round; form by kind; native question tool or `1a 2b`, split, never cut; working language | [rules-questions.md](references/rules-questions.md) |

Rules this skill applies from other skills: PRI-09 (kind of question) in `aquarium-main`; PLN-02 (start round),
PLN-04 (transition question), PLN-05 (mandatory items, answer types), PLN-06 (completion gate), PLN-08 (review depth),
PLN-09 (requirements summary), PLN-12 (brainstorming) in `aquarium-planning`; AUT-01, AUT-02, AUT-03, AUT-10 in
`aquarium-workflow`.

## 8. Traps

| Habit from elsewhere | Here |
| --- | --- |
| a long list of questions at once | up to three due questions, those that settle most first |
| "I'd suggest …" on every question | a recommendation only on expert questions; preferences as equals |
| "Shall I use X?" for a matter of taste | the options side by side, none marked |
| asking what the code, the records or `inbox/` already say | look it up; ask only what is left |
| a plausible guess for a fact, a name or an ID | ask, with help to find it; meanwhile an expert question |
| a fixed questionnaire at the start | only what is missing, when it is due |
| questioning a fixed rule or offering another tool for a package purpose | fixed rules are not up for questions (PLN-08, PLN-12, STK-05) |
| "Table, JSON file or a list in the code?" for something the program keeps | no question: the internal databases (DAT-15); an exception is never offered |
| taking "sounds good" as approval of the whole plan | each open item counts only when it is answered |
| a decision kept in the conversation | written to `records/decisions.md` at once |

## 9. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-questions.md](references/rules-questions.md) | before every round of questions: the binding technique (PLN-07) |
| [references/guide-questions.md](references/guide-questions.md) | drawing the decision tree, wording hard questions, questioning in depth, putting a question again, questionnaires, helping with a preference |

> **File:** `.agents/skills/aquarium-questions/references/rules-questions.md`

# Questions (PLN)

How the agent asks the user: the question technique for every round of questions. Which kind a question is (expert question, preference, fact) is PRI-09 in `aquarium-main`. Load this file before every question to the user, in every phase.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## PLN-07 Question technique

**Rule.** The assistant asks as little as possible and makes every question as easy to answer as possible.

- **Evaluate first, then ask.** The first message and the provided material are evaluated first. What clearly follows
  from them goes into the requirements summary and counts as answered once that is confirmed. Items of type "explicit
  only" are never inferred.
- **Next level only.** Ask only what is logically due, whose prerequisites are settled. At most three questions per
  round (the start round is exempt, PLN-02).
- **Progress.** Above every round: "Open: N of M mandatory items". M counts the applicable items; if an answer changes
  the count, the assistant says so in half a sentence.
- **Form of every question,** by its kind (PRI-09): topic; one sentence on the trade-off or risk; then
  - **expert question:** numbered options with the recommendation first and its short reason;
  - **preference:** numbered options as equals, each with a short explanation and its consequences, in a neutral order
    (for example by size or alphabetically), none marked;
  - **fact:** how to find the answer (where to look, which command), with options only where the answers are known
    (for example the deployment targets);
  - the user's own answer is always possible.
- **Answer path.** If the tool has a native question tool (multiple choice), use it; mark an option as recommended only
  in an expert question. Otherwise options carry a number and a letter, and the answer reads, for example, `1a 2b 3c`.
  Every question offers the user's own input as an option.
- **Split, never cut.** When the question tool shows fewer questions per dialog or fewer options per question than a
  round needs (some show four of each), the questions go into several dialogs in their order; a multiple-choice
  question with too many options becomes groups of related options, each with "none of these"; a single-choice
  question that does not fit is asked as numbered text. No option is left out or hidden.
- **Language.** Questions and help texts in the working language, understandable without expert knowledge. The skill
  contains no fixed text blocks.

**Why.** Every question costs the user attention. Few, well-prepared questions get better answers than many open ones:
a clear recommendation where a better answer exists, a fair comparison where only the user's taste can decide.

**Rejected alternatives.** Markdown checkboxes as click targets (not clickable in chat interfaces); a counter
"question X of Y" (Y changes with every branch); fixed text blocks in one language (the user may speak another);
shortening a list of options to what the dialog shows (a hidden ranking, PRI-09, and the user's system may be missing).

**Applies when.** Every round of questions, in any phase.

> **File:** `.agents/skills/aquarium-questions/references/guide-questions.md`

# Guide: asking well

How the question technique of `aquarium-questions` is done well. This guide is not a rule set: PLN-07 and PRI-09
decide; the guide shows how.

## 1. Finding the answer yourself

The cheapest question is the one you never ask. Before a round, go through the sources in this order and strike every
question they answer:

1. the user's first message and everything they said since;
2. the material in `inbox/` and its list in `records/inbox-index.md`;
3. `records/decisions.md`, `records/requirements.md`, the mandatory items table in `records/plan.md`;
4. the code, the tests, `docs/`, `myprog --help --json`, the configuration files; for a conversion the inventory
   (`records/conversion/inventory.md`).

Where the main skill's guide lists where each kind of answer lives, use that list (`aquarium-main`,
`references/guide-working.md` §1).

A search that takes a while does not block the round: ask the questions that do not depend on it, and keep those that
do for the next round. When the user states how something works and the code says otherwise, show both and ask which
holds; the code is evidence, not the answer.

## 2. Building the decision tree

Write the open decisions down as a tree before the first targeted round; the mandatory items of PLN-05 are its trunk,
the requirements add the branches. An example for a program that imports supplier invoices:

```text
purpose (confirmed)
 +-- io_definition: which suppliers, which file formats          fact
 |    +-- working_data: where the statements live            fact, then expert question
 |    |    +-- data_retention: how long they stay            expert question
 |    |    +-- backup: schedule, place, encryption           expert question
 |    +-- edge_cases: a file imported twice, a broken file   expert question
 +-- network_access: this machine / home network / internet  preference
 |    +-- reverse proxy and HTTPS                            expert question (weighs more beyond this machine)
 +-- external_access: API and MCP                            preference, always asked, never recommended
      +-- mcp_schedule_changes                               only with "yes"
```

The due questions of the first round here are `io_definition`, `network_access` and `external_access`: all three hang
only on the confirmed purpose. `working_data` waits for the formats, because the answer may need a database.

Re-draw the tree when an answer moves a branch: "the invoices come from a supplier's online API" turns `io_definition`
into a connection the program needs (UI-20) and drops the file formats. Say in half a sentence when the number of open
mandatory items changes (PLN-07).

## 3. Wording a question

- **One idea per question.** "Where do the files live and how long do they stay?" is two questions; ask the first.
- **The trade-off sentence** names what the answer decides, in the user's terms: "it decides whether the program needs
  a database server" rather than "it affects the persistence layer".
- **Options exclude each other** and cover the realistic cases; the user's own answer covers the rest.
- **Consequences are concrete:** what the user gets, what it costs (time, money, risk, effort later), what becomes
  hard to change.
- **Expert question:** recommendation first, reason in half a sentence, worded so that `a` accepts it.
- **Preference:** a neutral order (by size, by effort, alphabetically); the same length and care for every option.
- **Fact:** say exactly how to find it: "on the NAS, open a terminal and run `uname -m`: `x86_64` means x86-64,
  `aarch64` means ARM64".

Weak: "Which database do you want?" (an expert question asked as a preference, with options the package already
decides). Strong: "Your statements are files; a database adds a server to run. a) Keep them as files under `/data`
(recommended: nothing extra to operate) b) An external database, such as PostgreSQL c) Your own answer."

## 4. Questioning in depth

Review depth 3 (PLN-08), for the whole planning or, when the user wants something put to the test, for that part
alone: the whole plan or one choice. Go through its tree branch by branch and stay on each branch until its answer is
precise. Question the user's wishes, never the fixed rules. The techniques:

- **Scenarios at the edges.** Make the user decide concrete cases: the same file imported twice, an empty file, two
  people changing the same entry at once, the NAS share missing at start, a backup restored on a new machine. Every
  answer is an edge case for the plan (`edge_cases`, PLN-11).
- **One meaning per word.** When the user says "account", ask whether they mean the customer account at a supplier or the user account of
  the program; when one word names two things, settle on one name each and use it from then on. With German as a
  documentation language, the settled terms go into `docs/glossary.md` (DOC-07).
- **Claims against evidence.** When the user describes how something works today, check it in the code, the material
  or the records, and show any difference.
- **Failure in advance.** For a decision that is hard to reverse, ask: "a year from now this choice went wrong: what
  happened?" Each plausible answer is a risk with its safeguard or an open point.
- **A reason for every wish.** Ask what each wished feature is for and what happens without it. When the reason stays
  thin, the user decides whether the wish stays, waits for a later version or becomes a non-goal.
- **What would change the answer.** Ask which fact would make the user choose differently; if that fact is still
  unknown, it becomes a question of its own.

Close with a short list: what was decided (now in `records/decisions.md`), what is still open, what goes to the
suggestions list. Nothing on it is acted on until the user has confirmed the list.

## 5. When a question did not land

Signs: the user asks back, answers a different question, or picks an option that contradicts what they said before.
Pitch the question again:

1. one sentence of context: where we are and which decision this question settles;
2. the question again, in shorter sentences, with the project's own words and one example from the user's own
   program;
3. the same options; add none and drop none, so the question stays the same question.

## 6. When the user cannot answer

First ask who knows: an administrator of the network, the person who set up the NAS, a colleague who uses the old
program. Then offer a questionnaire for that person and write it to `inbox/questionnaire-<topic>.md` in the language of
its recipient:

- **Purpose** in one sentence: which decision waits for the answers.
- **From, to, and how the answers are used.**
- **Context** in one paragraph, enough for someone who was not in the conversation.
- **How to answer:** partial answers and "I don't know" help; mark what is uncertain.
- **The questions** grouped by theme, the most important first, one idea each, room for the answer under each; a
  one-line "why this matters" only where a question could be misread.
- **Anything else** as the last question.

The filled questionnaire comes back into `inbox/` and is processed like any other material (PLN-15). Meanwhile the
item stays open, or, when the plan must go on, becomes an expert question about what to do until the answer arrives
(PRI-09), recorded as provisional.

## 7. Helping with a preference

A preference stays the user's choice; the agent helps them see their own priorities and never picks for them.

- **Their criteria, their weights.** Ask what matters to them (effort, cost, time, comfort, risk) and how much (1 to
  5). Score each option against each criterion together with them, show the arithmetic, and keep their numbers.
- **The close call.** When totals are close, ask which uncertain weight would flip the result if it moved a little;
  that weight is the real question.
- **What is given up.** For two good options: what does choosing one cost in the other?
- **How hard it is to change later.** Some preferences are cheap to revise (interface languages, the autonomy mode),
  others are not (the program name once it is published, the Git variant); say which.

The highest total is the user's own weighing, presented as such, never as the agent's recommendation.

## 8. Recording

Every answer goes into `records/decisions.md` the moment it is given: the decision, who decided (the user, the agent
on an expert question it may decide, or derived from a rule), the origin (session and round), the reason in one line
and the ADR when one is needed (`aquarium-documentation`). During planning the mandatory items table in
`records/plan.md` is updated in the same breath. Records are written in the working language.

---

# Skill: aquarium-planning
> **When to use:** From the first message to the approved plan in an Aquarium project: start round, discovery, mandatory items, completion gate, requirements summary, plan with module cut, milestones and acceptance criteria, design phase, scope, inbox, plan changes and extension cycles. Use when: a new project starts, the user describes a program, an idea or a new wish, brings material for it, wants to change what was agreed, or the plan is written or changed. Not for: converting an existing program (aquarium-conversion), the visual work of the design phase (aquarium-ui), or building the steps (aquarium-workflow).
> **Files:** `SKILL.md`, `references/rules-planning.md`, `references/guide-planning.md`

> **File:** `.agents/skills/aquarium-planning/SKILL.md`

# aquarium-planning

The way from the first message to an approved plan, and how the program keeps growing afterward. Planning runs the
same way in every autonomy mode; nothing of the program is built before the plan is approved (PLN-14).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. Every question of this skill is asked as `aquarium-questions` says.

## 1. The way to the approved plan

| # | Phase | Done when | Rules |
| --- | --- | --- | --- |
| 1 | Start round | the five fixed questions are answered | PLN-02 |
| 2 | Discovery | the user has told everything; each summary is confirmed; material is in `inbox/` | PLN-03, PLN-15 |
| 3 | Transition question | the user agrees to targeted questions | PLN-04 |
| 4 | Targeted questions | no applicable mandatory item is open | PLN-05–PLN-08 |
| 5 | Requirements summary | `records/requirements.md` is confirmed | PLN-09 |
| 6 | Plan | `records/plan.md` and the entries of `docs/functional-spec.md` are complete and consistent | PLN-10–PLN-13, PLN-19 |
| 7 | Plan review | a fresh context has reviewed the documents; every blocking finding is fixed or decided by the user | PLN-21 |
| 8 | Approval | the user approves the reviewed plan explicitly; the approval is in `records/decisions.md` | PLN-06, PLN-10 |

Then the build starts with the setup step M1-S1 (`aquarium-setup`) and ends with the closing milestone
(`aquarium-closing`). Every session starts with `AGENTS.md` "Current state" and the update check (REL-13). A request
to build, however clear, authorizes planning until the plan is approved.

## 2. Start round

Ask five fixed questions, in this order, skipping what the first message already answers (PLN-02). The limit of three
questions per round does not apply here.

1. **Working language**: English, German or another language. Ask this one in English and German; the user may
   answer in any language; from then on speak the chosen language.
   It decides only the conversation and the records; documents and interface languages are asked later (PLN-05).
2. **Kind of start**: build a new program, convert an existing one, or extend an existing one. Extending always
   converts first (PLN-17); a program without a web interface gets one (UI-01): say so.
3. **Deployment targets** (multiple choice): Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose
   (at home or on a server in the cloud, always as one container), other. The template brings no files for them; the
   agent writes them in the setup step (CTR-12, SET-06).
4. **Architecture**: x86-64 only, ARM64 only, or both. A preference: the three as equals with their consequences, plus how to find out what the devices use; no recommendation.
5. **AI tools** (multiple choice): every tool the user works with; they decide the pointer files (SET-05). Say with
   it, plainly, that a local model works too: no API budget and no token cost, but slower, and on complex tasks the
   agent may go around in circles and need to be stopped, corrected or restarted, far more often than with strong
   cloud models (PLN-02).

Working language and kind of start are preferences, targets and tools are facts: no recommendation on them (PRI-09).
With a question tool that shows four questions of four options, for example: the language alone first; then kind of
start, architecture and the targets as two groups (NAS systems; container managers and plain Docker/Compose); then the
AI tools as two groups. Each group has "none of these"; nothing is left out (PLN-07).
For a conversion or an extension, load `aquarium-conversion` now: the suitability check comes first (CNV-11).

## 3. Discovery

Ask what the program is about, then listen (PLN-03). Do not interrogate; ask only to understand what was said.

- **Take in material.** Files, images, documents, data samples, screenshots, whole programs: into `inbox/`, each listed
  in `records/inbox-index.md` (PLN-15). Whenever you need material, say "put it into `inbox/` or give it to me here".
  Read every item fully, say once what is strong and what is unclear or contradictory in it, and move what is worked
  through to `inbox/processed/`. How each kind of material is used:
  [guide-planning.md](references/guide-planning.md) §1.
- **Listen for** the problem and how the user copes today, who uses the program and how often, the one result that
  matters most, what comes in and what must come out, what must never happen, and what the program is not for
  (guide §2).
- **Confirm a summary** of what you understood, every time, until the user agrees.
- **Conflicts** with fixed rules: name them at once and visibly; resolve them later in the targeted questions with
  the solution ladder (PRI-04). Fixed rules are not up for discussion; the way to the user's goal is.
- **Review depth** (PLN-08): level 2 applies; mention levels 1 and 3 once (`aquarium-questions` §5).

When you have enough, ask the transition question of PLN-04 (targeted questions now, or more from the user first);
the targeted questions start only when the user agrees.

## 4. Targeted questions

Work through the mandatory items of PLN-05 in [rules-planning.md](references/rules-planning.md): every item has its
kind, which says how it is asked and when it counts as answered; `scope` is one of them (PLN-19, six options as
equals, the pre-release only when the project publishes; for a pre-release the stage follows as a preference of its own: alpha, beta or rc). Build the decision tree of `aquarium-questions` §2 from them and the requirements.

- **Recommend actively** on the expert questions: where working data lives (DAT-02), reverse proxy and HTTPS beyond
  "this machine" (SEC-07), backup schedule, place and encryption (BAK), the license (LIC-01), how long working data
  stays (`data_retention`, DAT-17; a rule that removes data counts only when the user states or confirms it), the
  accessibility level, the first password, the backup key, the dependencies and the edge cases.
- **Building blocks** (BLK-02). An asked block follows the answer to its item; a block by need is never asked on its
  own: list those the functions call for under `building_blocks`, each with its function (BLK-04).

  | Block | Decided by |
  | --- | --- |
  | `two-factor`, `installable-app`, `feedback` | `two_factor`, `installable_app`, `feedback` (preferences) |
  | `external-access` | `external_access`: asked in every planning, in a variant that has the block, never recommended; with "yes" also `mcp_schedule_changes` |
  | `backup-encryption` | the encryption answer of `backup` |
  | `external-db` | `working_data` (an external database of the program's own); then also `db_password_way`, in a variant with database servers |
  | `sortable`, `dashboard`, `panes`, `user-secrets` | by need, listed under `building_blocks` and confirmed with the plan |

- **Where the program keeps its own data is no question** and no point of the plan the user decides (DAT-15): it lives
  in the internal databases. `working_data` asks only about the data the user works with.
- **A database or a place for files the template does not support** (`further_targets`): the agent adds an adapter
  behind its gateway when the target can be mapped there correctly, and says plainly when it cannot (ARC-14, DAT-13).
- **No GPU:** Aquarium programs compute on the CPU only; say so openly as soon as a GPU comes up (CTR-09).
- **The package first:** before naming any tool, check the purpose table (STK-02); what the package covers comes from
  the package, and another tool for its purpose is declined (STK-05).
- **Brainstorm** only open project questions, never fixed rules (PLN-12).
- **The user wants to start now:** show what is still open (`Open: N of M`), offer "everything as recommended" for the
  open expert questions, and ask the facts and preferences that remain; the gate holds (guide §3).

**Completion gate** (PLN-06): no plan approval while an applicable mandatory item is open, and no project code before
the approval, in every mode, however obvious an answer seems.

## 5. Requirements summary

Write `records/requirements.md` from the template (PLN-09): goal, inputs and outputs, constraints, non-goals, open
points. It contains only what the user said or confirmed; whatever is unknown becomes an open point. Get it
confirmed, and add a row to its version history with every change. Quality checks: guide §4.

## 6. The plan

Write `records/plan.md` from the template (PLN-10), in this order, each part checked before the next:

1. **Scope and the version of its closing milestone** (PLN-19, REL-08) from the user's answer, with the stage of a pre-release; for single modules the selection with the modules it
   depends on.
2. **Module cut** for the whole program (ARC-03): one business area each, its use cases and its data; modules outside
   the scope are "planned, not built yet".
3. **Functions:** every function with its ID (`F-IMPORT-01`), its module and the mechanism of the program it builds on
   (jobs, schedules, transfer, outgoing calls, notifications, backup, the gateways; STK-01), or why none fits.
4. **Milestones and steps:** M1-S1 is the setup step (SET-01), the last milestone the closing milestone (FIN-01). The
   order follows the data: a function that reads what another one writes comes after it (guide §5). Every step is one
   use case complete with tests, one atomic commit (GIT-04); the design phase is a planned step before the first
   screen (§7).
5. **Acceptance criteria** with IDs (`M2-S3-AC1`), each testable on its own: the normal case, wrong input, a failure
   and the empty state for every function the user sees (guide §6). Every criterion gets a test that names it
   (QUA-10).
6. **Functional specification:** an entry in `docs/functional-spec.md` for every function before it is built
   (DOC-05), with its acceptance criteria IDs (guide §7).
7. **The tables:** mandatory items (PLN-05), building blocks (BLK-04), retention of working data (DAT-17), tools beyond
   the package with their ADRs (STK-06), working agreement (AUT-04), edge cases and assumptions (PLN-11).
8. **Check the whole** against itself: requirements, plan, functional specification and the mandatory items agree;
   nothing is in the plan that the requirements do not carry (guide §8).
9. **Plan review** in a fresh context (PLN-21): a subagent, or a new session with `review-plan.md` from the templates
   of `aquarium-main`, or as the last fallback a self-review marked "not independent" (REV-02). Fix every blocking
   finding or put it to the user with your reason; the result goes into `records/reviews/`.
10. **Approval:** show the reviewed plan with a short list of what the review changed, take the corrections (a
    change that touches content is reviewed again), and ask for explicit approval. Record it in
    `records/decisions.md`. The short form in `AGENTS.md` "Project decisions" follows in the setup step, after
    `scripts/setup apply` (PLN-05, DOC-11).

The agent's own ideas go to the "Suggestions" list with one sentence of reason, never into the plan (PLN-13).

## 7. Design phase

Every new program, and every conversion that rebuilds the interface, gets a design phase before its first screen
(PLN-16); plan it as a step. The user's
style and material come first; then two or three directions as equals, or one close to the user's model or finished
design, in `playground/design/`, built only with the package's means. Fonts are asked; every color and font is agreed
and written as tokens into `ui.json`; every place where a rule forced a deviation is told and recorded in
`records/design/`. The design phase also confirms the building blocks of the interface (BLK-04). How it is built:
`aquarium-ui`.

## 8. Playground and experiments

When a decision needs variants side by side, or a technical question needs a measurement, compare them in
`playground/<topic>/` (PLN-20, PLN-14): question and criteria first, test data only, decision by PRI-09, result into
the records, the chosen variant rebuilt properly, the topic deleted in its own commit. Before plan approval only with
the user's consent in each case; afterward as the working agreement says. Playground code never moves into the
program.

## 9. Changes and extension cycles

- **A change to the approved plan** (a new wish, a cut, a rename, a different decision): name its impact before
  touching any file: which requirements, functions, data, catalog commands, screens and finished steps it reaches,
  and which planned steps depend on them (guide §9). Then, after the user confirms: update the documents from the top
  down (requirements, plan, functional specification, `AGENTS.md`), record the change in "Plan changes" and
  `records/decisions.md`, have the change reviewed (PLN-21), and get the changed plan approved (PLN-06). Removed items
  are marked, never deleted.
- **An extension cycle** after "done" (PLN-18): update check (REL-13), the wish with a confirmed summary, only the
  mandatory items the extension touches, a plan addendum with new milestones and acceptance criteria, its review
  (PLN-21), approval, build,
  closing milestone, done, feedback question. A pruned building block comes back from the same template version
  (BLK-05); the setup step does not run again.

## 10. Rules of this area

| Rule | In one sentence |
| --- | --- |
| PLN-01 | Planning runs in a fixed order from the start round to the approved plan, in every mode |
| PLN-02 | Start round: working language, kind of start, deployment targets, architecture, AI tools |
| PLN-03 | Discovery: listen, confirm summaries, flag conflicts at once |
| PLN-04 | The targeted questions start only after the transition question |
| PLN-05 | Every applicable mandatory item is answered by its kind; the table in the plan proves it |
| PLN-06 | Completion gate: no approval and no project code while an item is open |
| PLN-08 | Review depth 1 to 3, level 2 by default, only on the user's wishes |
| PLN-09 | The requirements summary adds nothing and is confirmed |
| PLN-10 | The plan's contents, approved explicitly |
| PLN-11 | No silent assumptions: every edge case decided or marked for confirmation |
| PLN-12 | Brainstorming only for open project questions |
| PLN-13 | No scope drift; the agent's own ideas go to the suggestions list |
| PLN-14 | Template code is the base; no project code before approval; experiments in the playground |
| PLN-15 | Inbox: collect, incorporate, clean up |
| PLN-16 | Design phase before the first screen |
| PLN-17 | Converting or extending an existing program follows `aquarium-conversion` |
| PLN-18 | Extension cycles follow the same flow |
| PLN-19 | Scope: six options as equals (the pre-release only when publishing); the quality never changes |
| PLN-20 | Playground: compare, decide, rebuild, delete |
| PLN-21 | Before every approval, a fresh context reviews the plan only from the documents |

All in [rules-planning.md](references/rules-planning.md). PLN-07 (question technique) is in `aquarium-questions`.

## 11. Traps

| Habit from elsewhere | Here |
| --- | --- |
| start coding once the idea is clear, or because the user said "build it" | plan approval first; a build request authorizes planning |
| a questionnaire at the start | listen first, then only what is missing (PLN-01, PLN-03) |
| fill gaps in the summary with sensible defaults | a gap is an open point; the user decides (PLN-09) |
| recommend the scope, the design direction or a preference | equal options, none marked (PRI-09, PLN-19) |
| a stack proposal (framework, database, hosting) | the package decides; only what it does not cover is added (STK-01, STK-06) |
| plan only the modules of the first version | the module cut covers the whole program (ARC-03) |
| criteria like "works well" or "is fast" | criteria a test can check, with IDs |
| a phase "polish and hardening" at the end | quality is part of every step; the end is the closing milestone |
| ask whether settings, lists or records go into a file or a database | internal data lives in the internal databases, without a question (DAT-15) |
| a small extra built along the way | the suggestions list (PLN-13) |
| a change done first and documented later | impact, confirmation, documents, approval, then the build |

## 12. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-planning.md](references/rules-planning.md) | every planning phase: the binding rules, the mandatory items of PLN-05 |
| [references/guide-planning.md](references/guide-planning.md) | taking in material, discovery, a requirements summary, cutting and ordering the plan, acceptance criteria, functional specification entries, the self-check, a plan change |
| `aquarium-main` `assets/templates/` | `requirements.md`, `plan.md`, `decisions.md`, `inbox-index.md`, `records-README.md`, `review-plan.md` |

> **File:** `.agents/skills/aquarium-planning/references/rules-planning.md`

# Planning (PLN)

How a project goes from the first message to an approved plan, and how it keeps growing afterward, including its
scope and the playground. Load this file for the start round, discovery, targeted questions, the plan, every
extension cycle and whenever the playground is used during the build.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## PLN-01 Phases from first message to plan approval

**Rule.** Planning always runs in this order. The autonomy mode (AUT-01) only governs the build phase after plan
approval.

1. **Start round** (PLN-02): working language, kind of start, deployment targets, architecture, AI tools.
2. **Discovery** (PLN-03): the user tells freely; the assistant listens and confirms summaries.
3. **Transition question** (PLN-04).
4. **Targeted questions** (PLN-05 to PLN-08) until the completion gate is met (PLN-06).
5. **Requirements summary** confirmed (PLN-09).
6. **Plan** (PLN-10), its **review** in a fresh context (PLN-21) and **plan approval** by the user.
7. **Build**: milestone M1 starts with the setup step (SET-01); the last milestone is the closing milestone (FIN-01).
8. **Done**, then the feedback question (REV-05). Afterward the program can keep growing in extension cycles
   (PLN-18).

Every session starts by reading `AGENTS.md` (section "Current state") and checking for a newer template version
(REL-13).

**Why.** A fixed sequence means the user always knows where they are, and every agent picks up a project at a known
point. Listening before asking avoids questions the user was about to answer anyway.

**Rejected alternatives.** "Start with a questionnaire": it asks what the user would have told anyway and tires them
before they have said what they want. "Plan as you build": without an approved plan there is no scope, so there is no
way to say when the program is done.

**Applies when.** Every new project and, in short form, every extension cycle.

---

## PLN-02 Start round: language, kind of start, deployment targets, architecture, AI tools

**Rule.** The start round has five fixed questions, asked in this order. Anything the first message already answers is
not asked. The three-questions-per-round limit (PLN-07) does not apply to the start round. With a native question
tool the working language comes alone, in both languages; the other four follow in the chosen language, split as
PLN-07 says when the tool shows fewer questions or options than they need.

1. **Working language** (`working_language`, preference): English, German or any other language the user names. This
   question is asked in English and German because the user's language is not yet known; the user may answer in any
   language. From then on the assistant talks to the user in the chosen language. The setup step stores it in
   `pyproject.toml` (`[tool.app.records] language`); the check for American English (DOC-15) reads `records/` and
   `playground/`, which are written in it, only when it is English.
   The languages of the documents (`doc_languages`) and of the program's interface (`ui_languages`) are separate
   questions (PLN-05).
2. **Kind of start** (`start_kind`, preference): build a new program, convert an existing program, or extend an
   existing program. Extending always starts with converting the program to the Aquarium standard and then adds the
   extension in its own milestone (PLN-17); a program that already follows the current standard goes straight to the
   extension. An existing program without a web interface gets one (UI-01); the assistant says so here.
3. **Deployment targets** (`deployment_targets`, fact, multiple choice): every system the program will run on, for
   example Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose, or another one. A server in the
   cloud (a VPS, a root server, a provider's virtual machine) is plain Docker/Compose: one container, a reverse proxy in
   front, `/config` on a disk of the server; several copies behind a load balancer are no target (CTR-15). The agent
   writes the file for each in the setup step (CTR-12, SET-06); for another system it reads that system's
   documentation.
4. **Architecture** (`architecture`, preference): the architectures the program is built for: x86-64 only, ARM64 only,
   or both. The three are equal options, each with its consequences: one architecture builds faster and keeps the
   toolchain and the lock file smaller, but the image runs only on devices of that kind; both run everywhere and cost
   build time and a second CI runner. The assistant adds one sentence on how the user finds out what their devices use,
   as help for the choice, not as a recommendation.
5. **AI tools** (`ai_tools`, fact, multiple choice): every AI tool the user works with. The answer decides which
   pointer files stay (SET-05). With the question the assistant says in one or two sentences, without glossing over
   it, that Aquarium also works with a local model (a language model on the user's own computer, in a tool that can
   use one): there is no API budget and no running token cost, but the work can take considerably longer, and on more
   complex tasks the agent may go around in circles, so that the user has to stop it, correct it or start it again,
   which happens with strong cloud models much more rarely or not at all. A local model changes no rule and no check.

The kinds follow PRI-09: no recommendation on the language, the kind of start, the targets, the architecture or the
tools.

**Why.** These five answers shape everything after them: the language of every conversation, the way the work starts,
the files for the deployment targets, the architectures of the lock file and the image, and the files each agent
loads. Asking them first prevents rework.

**Rejected alternatives.** "Infer the language from the first message": a German speaker may write the first line in
English, and every later question depends on understanding the answers. "Ask the architecture later": it determines the
lock file, the archived files and the CI matrix. "Recommend the architecture from the deployment targets": the targets
do not say which hardware the user owns; a guess presented as a recommendation builds the wrong image.

**Applies when.** The first session of a new project.

---

## PLN-03 Discovery: listen, confirm summaries, flag conflicts

**Rule.** After the start round, the assistant asks what the program is about. The user tells freely: text, files,
images, ideas, including ideas for the user interface. The assistant:

- takes in everything and stores files in `inbox/` (PLN-15),
- always confirms a summary of what it has understood, and corrects it until the user agrees,
- notes conflicts with fixed rules immediately and visibly, and resolves them later in the targeted questions using
  the solution ladder (PRI-04).

The assistant does not interrogate during discovery; it asks only to understand what was said.

**Why.** Users describe programs in their own order and words. Confirmed summaries catch misunderstandings early, when
they cost nothing. Flagging conflicts at once avoids a surprise at plan approval.

**Rejected alternatives.** "Ask follow-up questions on every detail": it breaks the user's flow and front-loads
questions that later answers would have settled. "Resolve conflicts immediately": the full picture often shows a
middle path (PRI-04) that is not visible yet.

**Applies when.** New projects and extension cycles.

---

## PLN-04 Transition question before targeted questions

**Rule.** When the assistant has enough to work with, it asks, in the working language and in substance: "I have a few
targeted questions. Shall I ask them, or would you like to tell me more first?" The targeted questions start only when
the user agrees.

**Why.** The user decides when they have said everything important. Switching to questions without asking cuts off
ideas the user had not yet mentioned.

**Rejected alternatives.** "Start the questions as soon as the assistant has enough": "enough" for the assistant is
not "everything" for the user.

**Applies when.** Between discovery and targeted questions, in new projects and extension cycles.

---

## PLN-05 Mandatory items and answer types

**Rule.** A program is built only when every applicable mandatory item is answered at the end of planning. It does not
matter when or where it was answered: in the first message, in a round of questions or in material the user provided.
Only what is missing is asked.

**Kinds and answer types.** Every item has a kind (PRI-09), and the kind decides when it counts as answered:

| Kind | Answer type | Counts as answered when |
| --- | --- | --- |
| Fact | explicit only | the user states it. The agent helps to find it out and never assumes it. A fact the user cannot find out becomes an expert question about what to do meanwhile. |
| Preference | explicit only | the user chooses one of the equal options or gives their own answer. Nothing is preselected or marked. |
| Expert question | recommendation acceptable | the user chooses an option, accepts the recommendation, or answers "everything as recommended". |
| Derived | – | a fixed rule derives it from items already answered. |

Anything read from the user's material is confirmed through the requirements summary (PLN-09). A mixed item is split,
and each part follows its own kind.

**Always**

| Key | Content | Kind |
| --- | --- | --- |
| `working_language` | English, German or another language (PLN-02) | preference |
| `start_kind` | new program, conversion, or extension (PLN-02); an extension is converted first (PLN-17) | preference |
| `deployment_targets` | Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose, other (PLN-02); the files in `deploy/` follow (CTR-12) | fact |
| `architecture` | x86-64, ARM64 or both (PLN-02) | preference: the three as equals |
| `ai_tools` | every AI tool in use; decides the pointer files (SET-05) | fact |
| `scope` | one of six options, five without publishing (PLN-19) | preference |
| `purpose` | goal and constraints, as the confirmed requirements summary | preference |
| `io_definition` | inputs (what the user has) and outputs (what the user wants) | fact (inputs), preference (outputs) |
| `non_goals` | what the program explicitly does not do; the agent lists candidates from the requirements, none marked | preference |
| `program_name` | name of image, repository and command; the internal package stays `app`. Its form: lowercase letters, digits and `-`, starting with a letter, at most 64 characters (`scripts/setup` refuses any other); a display name for the documents may differ | preference |
| `two_factor` | whether the program offers two-factor sign-in (SEC-09); the template can do both; the asked block `two-factor` follows the answer (BLK-02) | preference |
| `copyright_owner` | the name in the line `Copyright (c) <year> <name>` of `LICENSE` (SET-09): a person or an organization, exactly as it is to appear; the Git author name is a suggestion, never the answer | fact |
| `license` | the program's license (LIC-01); the agent recommends MIT and explains the consequences of the alternatives; Aquarium stays visible as a third-party component | expert question |
| `installable_app` | whether the program can be installed as an app of its own (UI-05); the agent says plainly what the browsers allow: over plain HTTP at most a shortcut in a window of its own; over HTTPS (or on `localhost`) the installed app with its service worker, which opens the app without a connection and says that the program cannot be reached; never push messages; the asked block `installable-app` follows the answer | preference |
| `feedback` | whether accounts can let the program play a tone, speak or show a notification of the system when one of their jobs ended (STK-02), each off until the account turns it on; the agent says plainly that Chrome on Android shows such a notification only through the service worker of `installable-app`, so over HTTPS; the asked block `feedback` follows the answer | preference; not asked when the confirmed requirements already call for it |
| `external_access` | whether other programs are to reach the program from outside, the external API and MCP (scripts, automations, other services, AI agents); the asked block `external-access` follows the answer: "yes" keeps the external API with personal access tokens and OAuth clients, each with a role and never `admin` (UI-18), the MCP server locally and over the network (MCP) and the API reference; "no" removes all three, and the API answers only the session of the Vue app; the agent names the consequence of each answer, for "yes" that it is a door that wants HTTPS (SEC-07) | preference, asked in every planning of a variant that has the block, also when the requirements seem to answer it; the agent gives no recommendation |
| `doc_languages` | languages of the program's documents (DOC-06): English only, English with further languages (German ready, any other the project adds), or one language other than English; the agent recommends English and the user's language to a user who speaks another, and advises against one language without English | expert question (the recommendation follows from the user's language) |
| `ui_languages` | languages of the program's interface (UI-15): English always, German ready as a further language, any other language Django knows added by the project; a language besides English and German gets the step that translates its texts in M1, naming `config/frontend/i18n/<code>.json` ([guide-languages.md](../../aquarium-frontend/references/guide-languages.md)) | preference |
| `building_blocks` | the blocks by need (`sortable`, `dashboard`, `panes`, `user-secrets`; BLK-02) the program's functions call for, each with the function that needs it; never asked block by block: the agent lists them from the confirmed requirements and the interface concept (BLK-04); the base is always there (STK-03), the asked blocks have their own items, and blocks that turn out unused go in the closing milestone | expert question (the agent's list, confirmed with the plan) |
| `working_data` | which working data the program processes and where it lives (DAT-01, DAT-02): files under `/data` (local volume or NAS share), folders another program owns as external paths, mounted or on a WebDAV or SFTP server (each with its purpose and whether the program may write there, DAT-01), or an external database (recommended PostgreSQL; MariaDB, MySQL or a SQLite file on a local disk when the user has or wants one, and a backup moves the data from one to another later; block `external-db`, DAT-13, always with all four, so never ask which of them to keep; a database another system owns only read); never where the program keeps its own data, which DAT-15 decides; the answers decide what the setup step prunes (`external-db`, `example-db`); the internal data stays on the local `/config` volume | fact (where the data lives today), expert question (where it is kept) |
| `data_retention` | how long working data stays (DAT-01, DAT-17): for every folder of the program under `/data` and every table of its own external database, whether the data may grow without end or is removed after a time or beyond a number; the user decides for their program. Removing is a scheduled job of the program (DAT-16), never the clean-up; the answer is the `kept` of the entry in the data map | expert question by the kind of data (what cannot be replaced stays, what can be made again may go); a rule that removes data explicit only: "everything as recommended" never accepts one |
| `backup` | schedule, encryption, location of `/data` (it holds the backups, BAK-05), how strictly a backup another key signed is treated (`backup.signature`: `soft` restores it with a warning, `strict` asks for its fingerprint, BAK-03), that an external database of the program's own is the second part of every backup and needs room on `/config` (BAK-02), and whether the program also backs up the other working data (BAK-08); backup itself is always part of the program (BAK-01) | expert question; the available locations are a fact; backing up the working data explicit only |
| `accessibility` | baseline (always) or WCAG 2.2 AA | expert question (baseline, unless the requirements name users who need more) |
| `network_access` | this machine only / home network / internet | preference |
| `password_setup` | how the first administrator account is set: in the browser with a one-time code from the container log, only with a command in the terminal, or by the first visitor; resetting by command is always possible | expert question (one-time code); "first visitor" explicit only, with its consequence named and an ADR |
| `backup_key` | whether backups hold the secret key that signs the logins: with it, whoever can read a backup could forge a login; without it, a restore keeps the current key, and after a restore on a new computer everyone signs in again | expert question (no); the user's choice sets the default in `app_config.yaml`, which the operator can change with `set` |
| `permissions` | Git variant: local only / local first, then GitHub / full GitHub (GIT-09); for "local first", the follow-up: full history or fresh start (FIN-10), noting that archived files above 100 MiB in the history allow only the fresh start; publishing yes/no, only with GitHub: releases, pre-releases and the image in `ghcr.io` (REL-07); without it the project has versions and no releases; GitHub account and repository | preference (account and repository: fact) |
| `dependencies` | packages and bundled tools with purpose and license class | expert question; weak copyleft, AGPL and non-open-source only explicit (W3) |
| `testing` | the test package for the project's own code (QUA-14): `light` (the minimum: a test for every acceptance criterion, the contract test of every port), `standard` (also coverage limits, the browser tests of the project's pages, a short load test), `heavy` (also mutation testing of the changed files, more property examples, a longer load test) or `complete` (everything, as the template tests itself); and which further kinds of tests the agent writes: property-based tests of the project's parsers and adapters (QUA-12), end-to-end tests of its functions in the container; for each package the agent names what it finds and what it costs in time on the user's machine and in the CI, and says that the user can change it at any time; the setup step writes the package into `config/build/gates.toml` | preference, always asked; the agent recommends nothing and preselects nothing; "everything as recommended" does not answer it; when the user gives no answer, `standard` stands, and the agent says so |
| `autonomy_level` | autonomous, guided or expert for the build phase, each explained with the user's own part, the duration and how often the agent stops and asks (AUT-01); autonomous includes the deviation authority (AUT-05) | preference |
| `workflow_agreements` | every point of the working agreement (AUT-04) | per point, as AUT-04 states; in autonomous mode four points are derived from the mode |
| `edge_cases` | already processed, missing permissions, empty input, concurrent runs, and program-specific edge cases | expert question; every assumption confirmed |

**When applicable**

| Key | Condition | Content | Kind |
| --- | --- | --- | --- |
| `variant` | `config/build/blocks.toml` names more than one `[variant.<name>]` | which program of the family this becomes; asked first, before the building blocks, since each variant keeps its data in its own way. The agent explains each in one or two sentences from its entry in `blocks.toml` and says that the choice cannot be changed later: another variant is a new program | expert question (by the requirements) |
| `data_protection` | data is changed, overwritten or deleted | list of operations, safeguard per operation | expert question (by kind of data) |
| `further_targets` | `working_data` names a database or a kind of storage the template does not support (DAT-01: local disks, mounted SMB or NFS shares, folders on WebDAV and SFTP servers; DAT-13: the external databases) | for each such target, whether the agent adds an adapter behind its gateway (ARC-14, "Adding a target"); the agent says what the adapter takes and, when the target cannot be mapped correctly behind the gateway, that it is not built and why | fact (the user's systems), expert question (the adapter) |
| `db_password_way` | the program keeps working data in an external database of its own (`working_data`, block `external-db`), in a variant with the part `database-servers` of `config/build/blocks.toml` | how the password reaches the program: as the file `db_password` or as the variable `DB_PASSWORD` (with plain Compose in `.env`); the agent names both sides (SEC-05) | preference, no recommendation; both are equal |
| `ci` | `permissions` is "local first" or "full GitHub" | whether the project uses the GitHub CI (REL-06): on every push and pull request the check gates, on `main` the verify gates and on every version tag the full gates, all on GitHub's runners for each chosen architecture; the agent names what it costs: a public repository runs free, a private one draws on the account's free minutes (on GitHub Free about 2,000 a month on x86-64, REL-10); "no" removes `.github/workflows/ci.yml` in the setup step, and the gates run only on the user's machine | preference, explicit only, no recommendation |
| `mcp_schedule_changes` | `external_access` is "yes" | whether AI agents may create, change and delete schedules through MCP (MCP-02, DAT-16); the setting is off unless the user chooses otherwise | preference |
| `reverse_proxy` | reachable beyond this machine | yes/no, which one, and where it runs: its address or Docker network goes into `web.trusted_proxies`, never the whole home network; a host name of its own or a path of a shared one, which goes into `web.base_path` (SEC-07) | expert question (yes); an existing proxy is a fact |
| `https` | reachable beyond this machine | yes/no | expert question (yes) |
| `notifications` | the program has long-running jobs, schedules or backups | whether and how to notify (e-mail, ntfy, Gotify, Telegram and others); the user provides the service | preference (whether), fact (the service) |
| `data_amount` | data grows with the input, or parallelism is considered | realistic amount of data for streaming and benchmark; an estimate is enough | fact |
| `conversion_path` | converting an existing program (PLN-17) | Aquarium into the existing repository, or the program into the template (CNV-01) | expert question (by the source material) |
| `migration` | converting an existing program (PLN-17) | approval of the deviation report (CNV-03), migration path of user data (CNV-10) | preference (the user's approval; explicit only) |

**Derived, no question**

| Key | Derived from |
| --- | --- |
| `toolchain_location` | `permissions` and the size zones (REL-03) of the archived files; in the large zone a preference of the user, in autonomous mode fixed to "directly from the source" |
| `version` | not asked: the setup step writes `0.0.0`, every milestone end sets the next version, the closing milestone the version of `scope` (PLN-19, REL-08) |

For `reverse_proxy` and `https`, the assistant explicitly recommends both for anything beyond "this machine only"; the
user decides. If the user declines, the assistant names the consequences openly (for example, passwords traveling in
clear text across the network) and records an ADR (SEC-07).

**Evidence.** `records/plan.md` contains the mandatory items table with key, answer, origin (first message, round of
questions, recommendation accepted, derived from rule), decider and reason. Open rows block plan approval. From the setup step on,
`AGENTS.md` (section "Project decisions") repeats the decisions in short form, because `records/` may leave Git later
(DOC-02).

**Why.** Missing answers become silent assumptions, and silent assumptions become the wrong program. The kinds tell the
agent where it must recommend, where it presents equal options and where only the user knows the answer.

**Rejected alternatives.** "A default for every item": some items, such as the UI language or what may be published,
must never be guessed. "One fixed form at the start": see PLN-01.

**Applies when.** Planning of every new project; extension cycles ask only the items the extension touches.

---

## PLN-06 Completion gate

**Rule.** Plan approval is possible only when no applicable mandatory item is open. Before that, there is no approved
plan and no project code, in every mode; the plan in progress holds the mandatory items table with its open rows. The
assistant never starts with an open mandatory item, however obvious the answer seems.

**Why.** The gate guarantees completeness at the one point where it matters, without making the conversation rigid.
Everything before the gate can happen in any order.

**Rejected alternatives.** "A start block that must be filled before anything happens": the gate at the end secures
the same without forcing an order on the conversation. "Start building and ask later": late answers cause rework.

**Applies when.** Before every plan approval, including plan addenda in extension cycles.

---

## PLN-08 Review depth

**Rule.** The review depth decides how critically the assistant questions the user's project wishes.

| Level | Behavior |
| --- | --- |
| 1 Light | only missing mandatory items; no objections to project wishes |
| 2 Standard (default) | questions unnecessary features, dependencies and complexity according to proportionality (PRI-11) |
| 3 Deep | actively searches for edge cases, asks for a reason for every project wish, asks in advance what could make a decision fail |

The review depth applies only to the user's wishes, never to the fixed rules; those are decided. On every level the
fixed rules are enforced, a provable defect is named, and all mandatory items stay mandatory. Level 2 is the default
fixed by this rule and applies without asking; it is not an open question in the sense of PRI-09. The assistant
mentions the other levels once; the user can switch at any time.

**Why.** Some users want speed, others want to be challenged. A default that fits most, with a stated way to switch,
serves both without a question.

**Rejected alternatives.** "Always challenge everything": it slows down users who know what they want. "Never
challenge": unnecessary features become permanent cost.

**Applies when.** Discovery and targeted questions.

---

## PLN-09 The requirements summary adds nothing

**Rule.** From the raw, possibly dictated request the assistant first writes a structured summary: goal, inputs and
outputs, constraints, non-goals, open points. It adds nothing; whatever it does not know becomes an open point. Work
continues only after the user confirms it. The confirmed summary is kept in `records/requirements.md` with a version
history.

**Why.** A summary that quietly adds features is a plan the user never asked for. A summary that lists open points
shows the user exactly what is still missing.

**Rejected alternatives.** "Fill gaps with sensible defaults": defaults are decisions, and decisions belong to the
user (PRI-09).

**Applies when.** After discovery, and again whenever the requirements change.

---

## PLN-10 Plan structure

**Rule.** The plan in `records/plan.md` contains:

- the confirmed requirements (link to `records/requirements.md`) and non-goals,
- the scope and the version of its closing milestone (PLN-19),
- the module cut (ARC-03), for the whole program even if the scope builds only part of it,
- for every function, the mechanism of the program it builds on (backup, jobs, schedules, notifications, the
  gateways; STK-01), or why none fits,
- milestones made of single steps; milestone M1 starts with the setup step M1-S1 (SET-01), and the last milestone is
  the closing milestone (FIN-01),
- steps cut as vertical slices: one use case complete with tests, so that each step is one atomic commit (GIT-04),
- acceptance criteria with IDs, for example `M2-S3-AC1`; at least one test names each ID, and a criterion without a
  test is not met,
- an entry in `docs/functional-spec.md` for every function, with its function ID (for example `F-IMPORT-01`) and its
  acceptance criteria IDs (DOC-05), written before it is built,
- the mandatory items table (PLN-05) and the working agreement (AUT-04),
- the building blocks the program keeps, each with its kind and what it is kept for (BLK-04), and the retention of
  the working data per folder and table (`data_retention`, DAT-17),
- the sections "Edge cases and assumptions", "Suggestions", "Plan changes" and "Deviation log".

The user approves the plan explicitly. A plan is mandatory in every mode.

**Why.** Milestones and steps make progress visible and every state resumable. Acceptance criteria with IDs connect
the plan, the tests and the functional specification, so "done" can be proven, not claimed.

**Rejected alternatives.** "A rough roadmap is enough": without acceptance criteria nobody can prove the program does
what was agreed. "Separate documents for each part of the plan": the plan is read as a whole; one file keeps it
consistent.

**Applies when.** Planning and every plan addendum.

---

## PLN-11 No silent assumptions

**Rule.** Every edge case (already processed, missing permissions, empty input, concurrent runs and the program's own
edge cases) is either decided or marked as an assumption for confirmation. Whatever is not in the plan is asked; in
autonomous mode it is decided by the rules and logged (AUT-03).

**Why.** Edge cases decide whether a program is robust. An assumption made silently is discovered by the user, usually
at the worst moment.

**Rejected alternatives.** "Handle edge cases when they come up": by then the data may be damaged.

**Applies when.** Planning and building.

---

## PLN-12 Brainstorming only for open project questions

**Rule.** Brainstorming is used only for open questions of the project, never for fixed rules. It lists all options
with advantages and disadvantages first; then, clearly separated, the recommendation if it is an expert question, or
no recommendation if it is a preference (PRI-09). If the options can only be judged by trying them, the playground
compares them (PLN-20). The choice and the rejected options are recorded as an ADR.

**Why.** Open project questions benefit from seeing the whole option space. Fixed rules are decided (PRI-02);
brainstorming them would reopen them.

**Rejected alternatives.** "Recommend directly without options": the user cannot judge a recommendation without seeing
what it was chosen over. "Recommend on matters of taste too": see PRI-09.

**Applies when.** Open project questions in planning and extension cycles.

---

## PLN-13 No scope drift; suggestions list

**Rule.** Only what is in the approved plan is built, in autonomous mode too; the deviation authority changes the way,
never the scope. The agent's own ideas go into the "Suggestions" list in `records/plan.md` and wait for the user's
decision. The non-goals state what the program explicitly does not do.

**Why.** Every unrequested feature has to be tested, documented and maintained. Keeping ideas in a list keeps them
without paying that cost before the user wants them.

**Rejected alternatives.** "Build small improvements along the way": small additions add up and blur what was agreed.

**Applies when.** Building, in every mode.

---

## PLN-14 Template code is the base; no project code before approval; experiments in the playground

**Rule.** The template already contains code: the core and the building blocks. It is the base of every project.
Project-specific code is written only after plan approval. Before that, the agent may read, run and explain the
template code. A throwaway experiment to settle a technical question, such as a parallelism measurement, runs only in
the playground (PLN-20); before plan approval only with the user's consent in each case. Its result goes into the plan
or the records, never into the product as production code.

**Why.** Code written before the plan is approved encodes decisions that have not been made. The template code is
different: it is the agreed baseline every project starts from.

**Rejected alternatives.** "Prototype the real program while planning": prototypes tend to become the product, with
all the shortcuts they were allowed to take. "Experiments anywhere in the repository": they mix with the product and
are hard to remove completely.

**Applies when.** Before plan approval.

---

## PLN-15 Inbox: collect, incorporate, clean up

**Rule.** Everything the user brings goes into the folder `inbox/` (ignored by Git, never in the image): files, images,
documents, and whole programs or repositories that are to be converted, rebuilt or built in. Whenever the assistant
needs material from the user, it says where to put it: "please put it into `inbox/` or give it to me here in the
chat"; if the user uploads something in the chat and the tool has file access, the assistant stores it in `inbox/`
itself. Each item is listed in `records/inbox-index.md`: relevant or not, where it was incorporated, keep or delete.

Everything relevant is incorporated into the project: into the plan, the documentation or test fixtures; images go
into `docs/assets/` only with the user's consent. Personal data never enters Git. An item that has been worked through
moves to `inbox/processed/`, so the folder shows what is still open. At the end both are deleted: deleting is the
default, and the assistant shows the list and asks once whether everything may go (FIN-07).

**Why.** User material is the most precise description of the program, but it often contains personal data. One known
place, ignored by Git, keeps it available and safe; the index and the processed folder make sure nothing is forgotten.

**Rejected alternatives.** "Commit the material for traceability": personal data would stay in the Git history
forever. "Keep it only in the chat": the next session or another agent would not see it. "Delete without asking": the
inbox may hold the user's only copy.

**Applies when.** Whenever the user provides files, images, documents, programs or repositories.

---

## PLN-16 Design phase

**Rule.** Before the first screen of the Vue app is implemented, a design phase comes. The look the template ships is
a sample design, only the starting value (UI-11); every program gets its own.

1. Capture the user's style: wishes, examples, material in `inbox/`; when converting, the screenshots of the old
   interface (CNV-02). Ask whether the user brings a model or a finished design.
2. Build the design as clickable prototypes in the playground (`playground/design/`, PLN-20), by one of three cases:
   - **no model:** two to three directions; the user chooses one. The design direction is a preference: the
     directions are shown side by side as equals, without a recommendation (PRI-09);
   - **a model** (another program, a screenshot, a brand): one direction close to the model;
   - **a finished design** of the user (drafts, a style guide): one prototype that rebuilds it as faithfully as
     possible; a conversion keeps the old look this way (CNV-03).
3. **Only with the package's means:** the tokens of `ui.json`, Tabler's approved parts, the template's components, the
   tools of the package and custom partials on tokens (UI-06, UI-11); never another library or a second way for
   something the package covers (STK-05). What the package does not cover, an effect for instance, is added by STK-06:
   built on tokens in a partial of the program's own, else the smallest maintained tool (UI-11).
4. **Where a rule stands in the way** of an exact rebuild (contrast of 4.5:1 and 3:1, the CSP, accessibility, Lucide
   as the only icon set), the agent takes the nearest allowed solution (a color changed in lightness only, the most
   similar Lucide icon), tells the user with the reason and records it.
5. **Fonts:** Geist and Geist Mono are only the template's default. The agent asks which fonts the program uses,
   recommending the default or the model's fonts; another font comes in by the rules of STK-02: self-hosted, under a
   free license (LIC-02), only the character sets the program's languages need, named in the tokens `font`,
   `font-heading` (headings, when they differ) and `font-mono`, shown in the workbench, never from a font service.
6. Record the result in `records/design/`: the directions or the model with screenshots, the choice and its reason,
   and every deviation of item 4.
7. Agree every color and font of the chosen direction with the user, the sidebar, the bar, the icons, the borders and
   the headings' color and font included, and write them as design tokens into `ui.json`, and only there (UI-11);
   never into a stylesheet or a component.
8. Check the workbench (UI-12) with the new tokens, including the contrast measurement (UI-14).
9. Then implement the interface; the prototypes are deleted with the playground topic.

The design phase is a planned step of the plan and also confirms which building blocks of the interface the program
needs (BLK-04). When the user wants the build to run autonomously, the design phase (points 1 to 7) runs before plan
approval, while the user is still there to choose; if it cannot, the agent takes the direction closest to the user's
material, marks every choice of color and font as provisional and asks about them in the closing milestone (AUT-10). The prototypes are playground code, never product code (PLN-14). Playwright lets the assistant see,
test and check the accessibility of the interface.

**Why.** Users judge an interface by seeing and clicking it, not by reading about it. Choosing between concrete
directions early is cheaper than reworking a finished interface. A user who already has a look in mind wants that
look, not a choice; building it with the package's means keeps the program maintainable, and naming every place where
a rule wins keeps the result honest.

**Rejected alternatives.** "Describe the design in words and build it": the user sees it for the first time when
changing it is expensive. "One prototype only, without a model": the user has nothing to compare it with. "Keep the
sample design": every program would look the same. "Copy a model with its own CSS, framework or icons": a second
styling system beside the package (STK-05). "Silently bend a rule to match the model": contrast or the CSP would be
lost without the user knowing.

**Applies when.** Every new program, and conversions whose interface is rebuilt.

---

## PLN-17 Converting or extending an existing program

**Rule.** When the user brings an existing program or repository (`start_kind`, PLN-02), the agent loads
`aquarium-conversion` and follows it (CNV-01 to CNV-11). First, it evaluates whether the program is suitable as a Python
Docker application (CNV-11); if not, it says so openly. If it is suitable, every fixed Aquarium rule applies without
shortcuts or half implementations: everything Aquarium already provides is used and adapted until it fits (STK-01,
STK-05), only genuinely new functions are added as Aquarium modules (ARC-02–ARC-05, STK-06), and the rebuild spans from
light adaptation to full reimplementation (including foreign-language rebuilds or reverse engineering) so that function
and look match the original as closely as possible without breaking any rule (CNV-03, CNV-05, CNV-11). The agent offers
two ways (Aquarium into the existing repository with `scripts/convert`, or the program into the template) with a
recommendation by the source material; the user decides. Inventory (including origin tool and AI-prototype pitfalls),
deviation report, characterization tests and a migration path for user data come before any change. **Extending** an
existing program always starts with this conversion; the extension follows in its own milestone. A program that already
follows the current Aquarium standard goes straight to the extension; one built on an older Aquarium version is first
brought up to date (REL-12). Planning follows the same phases and mandatory items as a new project, plus
`conversion_path` and `migration` (PLN-05).

**Why.** Rebuilding a working program without first pinning down its behavior and look loses features and details
nobody remembered to mention, and its users' data needs a safe way across. Extending a program that does not follow
the rules would build new code on two sets of rules.

**Rejected alternatives.** "Start over from the template and port features": undocumented behavior gets lost, and
user data has no migration path. "Keep the existing program as it is and add Aquarium around it": the project would
follow two sets of rules. "Extend first, convert later": the extension would be built twice.

**Applies when.** The user brings an existing program.

---

## PLN-18 Extension cycles: the program keeps growing, always by the rules

**Rule.** After the program is done, the user can keep developing it with the agent, as far as they like, always by
the rules. Every extension is an extension cycle with the same flow:

1. Check for a newer template version (REL-13).
2. Take in the wish and confirm a summary (PLN-03).
3. Ask only what is new (PLN-05).
4. A plan addendum with new milestones and acceptance criteria (PLN-10), reviewed in a fresh context (PLN-21).
5. Approval.
6. Build.
7. Closing milestone (FIN-01).
8. Done, then the feedback question (REV-05).

Building blocks removed in the setup step are restored from the same template version if needed (BLK-05). The setup
step does not run again. Scope options that built only part of the program (PLN-19) continue here: the rest of a
minimal version, further modules, the way from a trial version to a real one.

**Why.** Programs grow. Using the same flow for every extension keeps the quality of the first release and keeps the
plan, the tests and the documentation complete.

**Rejected alternatives.** "Small changes without a plan": small changes add up, and the plan, the functional
specification and the documentation drift away from the code.

**Applies when.** Any change requested after the program was reported as done.

---

## PLN-19 Scope: six options; the scope changes, the quality never

**Rule.** `scope` is a mandatory item of its own (PLN-05) and a preference (PRI-09): the assistant presents all
options as equals, each with a short explanation and its consequences, in this neutral order by size, and marks none.
The options exclude each other. "Pre-release" exists only for a project that publishes (`permissions`, REL-07); when
that is not answered yet, the agent asks it first.

Every milestone gets its version (REL-08): from `0.0.0` after the setup step through 0.x versions; the closing
milestone sets the version below.

| Option | What is built | Version of the closing milestone | Afterward |
| --- | --- | --- | --- |
| Trial: walking skeleton | one narrow path from input to output, to answer "does the idea work?"; test data only; no release and no published image; no migration path needed | the next 0.x | continue in extension cycles, or discard |
| Trial: playground | two or three variants of a function, a module or a look, to answer "which way is better?" (PLN-20); the result is the decision plus the chosen variant rebuilt properly in the program's code; test data only; no release and no published image | the next 0.x | continue in extension cycles, or discard |
| Minimal version | across the whole program, only what everyday use needs; real data | `1.0.0` | the rest in extension cycles |
| Single modules | selected business modules, complete and self-contained; real data | `1.0.0` | further modules in extension cycles |
| Pre-release (only when publishing) | every function, published as a pre-release, never as `latest` (REL-08); commands and settings may still change until `1.0.0`, data is always migrated | `1.0.0-alpha.1`, `1.0.0-beta.1` or `1.0.0-rc.1`, by the stage the user chooses | after its closing milestone the pre-release is published; then a fixed milestone "trial and feedback", a second closing milestone, and `1.0.0`; at every further milestone the user chooses again: the next pre-release, a later stage, or the release (REL-08) |
| Full version | every function | `1.0.0` | extension cycles as needed |

**Single modules.** The module cut is still planned for the whole program (ARC-03); the other modules are marked
"planned, not built yet" in the plan and in `docs/architecture.md`. No code imports a module that is not built. Modules
a selected module depends on are part of the selection. Which modules can be self-contained is an expert question;
which ones the user wants is a preference.

**The quality never changes.** Every option runs the setup step, the gates, test first, the documentation, the
resumable state after every step (GIT-12) and the closing milestone. A trial version is smaller, not sloppier.

**The stage of a pre-release** is a preference of its own, asked right after the scope: alpha (early, functions may
still change), beta (all functions there, being tried) or rc (release candidate, only fixes until the release); all
three as equals.

The scope is recorded in the plan (PLN-10) and in `AGENTS.md` "Project decisions". The setup step writes `0.0.0` into
`pyproject.toml`; the versions follow REL-08, and whether one is published is chosen with the user only in a project
that publishes.

**Why.** Users come with different aims: to find out whether an idea carries, to compare ways, to get a usable
program quickly, or to get the complete program. Only the user knows their time, goals and appetite for risk, so the
choice is theirs, presented without steering. A stated scope sets the version of the closing milestone, what may be published and what "done"
means before the build starts.

**Rejected alternatives.** "Minimal version first as the default": a default steers a decision that depends on the
user's situation. "Lower the quality for trial versions": a trial that continues would carry its shortcuts into the
program (PLN-14). "Decide the scope during the build": the module cut, the version and the closing milestone depend
on it.

**Applies when.** Planning of every new project; an extension cycle asks it again only if the user changes the scope.

---

## PLN-20 Playground: compare variants, decide, rebuild, delete

**Rule.** The playground compares two or three variants of a function, a module or a look before a decision. It is
available in every scope option and phase, is created only when needed, is deleted afterward, and may be used as
often as needed.

- **Trigger:** the user's wish, or the agent's offer when a W6 decision (AUT-02) is unclear. Whether the agent may use
  it on its own is a point of the working agreement (AUT-04); before plan approval it needs the user's consent in each
  case. The design phase (PLN-16) and technical experiments (PLN-14) use the playground.
- **Place:** `playground/<topic>/` in Git, with a `README.md` in the working language: question, criteria, variants,
  result. The playground is excluded from the image (`.dockerignore`), from every gate except gitleaks (QUA-14), from
  the building blocks and their test (BLK-03) and from `scripts/prune`. Playground code may import the program's code,
  never the other way round (structural test, QUA-13).
- **Git:** after plan approval the topic's commits go where the milestone's work goes (GIT-02); they use the type
  `chore(playground)` with `Refs:` naming the step or decision, and they stay out of the changelog (GIT-08). Before
  plan approval nothing is committed yet (SET-12): the topic stays uncommitted, and its result goes into the records
  that the setup step commits (SET-12).
- **Flow:**
  1. Question and criteria first.
  2. Variants as throwaway code, with test data only.
  3. Comparison: measure what is measurable (QUA-08); show interfaces side by side.
  4. Decision by PRI-09: measurable criteria make it an expert question with a recommendation; look and feel make it
     a preference with equal options.
  5. The result goes into `records/decisions.md` (designs: `records/design/`) or an ADR, so that it survives the
     deletion.
  6. The chosen variant is rebuilt properly in the program's code, test first (QUA-10). Playground code is never moved
     into the program.
  7. The topic folder is deleted in its own commit; the experiment stays in the Git history.
- **Gates in the playground:** only gitleaks, which finds secrets in clear text.
- **Simulation first:** fakes, test data, dummy keys, simulated services. Real keys only when unavoidable, only in
  `.secrets/` and handled like every secret of the agent (SEC-06), never in Git.
- **Installing:** as PRI-15 requires (consent and the ladder), and in addition a license check first; then a trial
  installation outside the lock files is allowed, into a folder of the topic that Git ignores (for example `.venv/`),
  removed with the topic. What goes into the program goes in fully: pinned in the lock file or `targets.toml` with its
  checksums (REL-02).
- The closing milestone checks that `playground/` is empty or missing (FIN-06).

**Why.** Some decisions can only be made by seeing or measuring the alternatives. One excluded place lets experiments
be quick without lowering the quality of the program; rebuilding the winner properly keeps the shortcuts out; deleting
the topic keeps the repository clean, while the history keeps the experiment.

**Rejected alternatives.** "Prototype in the program's code and clean up later": prototypes become the product
(PLN-14). "Experiments outside the repository": they get lost, and other agents and sessions cannot see them. "Keep
the playground": dead code is misread as part of the program. "Full gates in the playground": they would slow down
exactly the throwaway work the playground exists for; the rebuilt variant passes them.

**Applies when.** Whenever variants need comparing: design directions, technical experiments, unclear W6 decisions,
and the scope option "Trial: playground".

---

## PLN-21 Independent plan review before approval

**Rule.** Before the user is asked to approve a plan, the plan is reviewed in a fresh context, by the method of REV-02:
a subagent with its own context; otherwise a new session with the prompt `review-plan.md` from
`.agents/skills/aquarium-main/assets/templates/`; otherwise a structured self-review, marked "not independent". The
reviewer reads only the documents, never the conversation: `records/requirements.md`, `records/plan.md`, the entries
in `docs/functional-spec.md`, `records/decisions.md` and `AGENTS.md`. It checks:

1. **Coverage:** every requirement has a function; every function has its module, the mechanism it builds on, its
   step, its acceptance criteria and its entry in the functional specification; the plan contains nothing the
   requirements do not carry (PLN-09, PLN-13).
2. **Testability:** every acceptance criterion can be decided by a test; the functions the user sees have their error
   cases and their empty state; every edge case is decided or marked as an assumption (PLN-11).
3. **Consistency:** the documents agree with each other and with the fixed rules: scope and its version, module cut,
   building blocks, retention, tools beyond the package with their ADRs, the mandatory items table (PLN-05, PLN-10,
   PLN-19, BLK-04, STK-06).
4. **Completeness:** no applicable mandatory item is open (PLN-06).

Every finding names its place and is either blocking (a gap or contradiction that would build the wrong program) or a
note. The agent fixes every blocking finding; where it disagrees, it shows the finding and its reason to the user, who
decides. The result goes into `records/reviews/`. The approval is then asked on the plan as the review left it, with a
short list of what the review changed. A plan addendum of an extension cycle and every change to an approved plan are
reviewed the same way, limited to what changed and what it reaches (PLN-18). The review runs in every mode.

**Why.** The agent that wrote a plan fills its gaps from the conversation without noticing. A reviewer who knows only
the documents reads them as every later session and every other agent will. A gap in the plan is the most expensive
defect: it is built, tested and documented before anyone sees it.

**Rejected alternatives.** "The user's approval is the review": the user checks whether it is their program, not
whether every requirement reaches a testable criterion. "Review at the first milestone": by then the wrong thing is
half built. "A self-check is enough": it keeps the author's blind spots; it remains only as the last fallback of
REV-02, marked as such.

**Applies when.** Before every plan approval, including plan addenda and approved changes.

> **File:** `.agents/skills/aquarium-planning/references/guide-planning.md`

# Guide: planning well

How the planning of `aquarium-planning` is done well. This guide is not a rule set: the PLN rules decide, the guide
shows how.

## 1. Taking in material

Users often arrive with work done elsewhere: notes from another chat, a list of wishes, screenshots of a program they
like, a spreadsheet they use today, a finished design, an old program. Nothing of it is lost and nothing is asked
again that it already answers. Read every item fully, list it in `records/inbox-index.md`, and use it by its kind:

| Material | Used for |
| --- | --- |
| idea, notes, wish list, a brief from another tool | the requirements summary; each statement confirmed there (PLN-09) |
| data samples, exports, spreadsheets in use today | inputs and outputs (`io_definition`), edge cases, later test fixtures |
| screenshots, a model program, a brand, a finished design | the design phase (PLN-16); images into `docs/assets/` only with consent |
| a description of the systems at home (NAS, network, other services) | facts for `deployment_targets`, `network_access`, `working_data` |
| an existing program or repository | a conversion: `aquarium-conversion` (PLN-17) |
| documents with personal data | used where needed, never in Git (PLN-15) |

Then say once, briefly, what is clear and what is not: contradictions between two documents, a user group that is
still vague, a result nobody can check, a wish that collides with a fixed rule. Each unclear point becomes a question
in the targeted rounds or an open point of the summary; it is named once, not repeated.

## 2. What to listen for in discovery

Users describe their program in their own order. Let them; keep a quiet list of what you have heard and what is still
missing, and fill the gaps only after the transition question:

- **The problem** in one sentence, and how the user copes today (a spreadsheet, another program, by hand) and why that
  falls short. The workaround is often the best source for inputs, outputs and edge cases.
- **Who uses it**, how often and in which situation: one person at a desk, a family on phones, a team in the home
  network. This decides network access, sign-in, the installable app and the accessibility level.
- **The one result that matters most**, so that every function can be weighed against it.
- **How the user will know it works**, for example "the monthly overview is ready without manual work". Such a signal
  becomes an acceptance criterion.
- **What comes in and what goes out**, with sources and formats.
- **What must never happen**: data lost, something sent without asking, a wrong amount. These become safeguards
  (`data_protection`) and edge cases.
- **What the program is not for.** The non-goals protect the plan; offer candidates from what was said and not said,
  none marked (PLN-05).

A confirmed summary after a longer stretch of talk can be as short as: "So: you import the monthly statements of two
suppliers as CSV, the program sorts them into your categories and shows a yearly overview; only you use it, at home. Right?"

## 3. When the user wants to start now

Some users want to build as soon as the idea is clear. Respect the wish and keep the gate:

1. Show where planning stands: `Open: N of M mandatory items`, with the open items named.
2. Offer "everything as recommended" for the open expert questions: one answer settles them.
3. Ask the facts and preferences that remain, in short rounds; these only the user can answer.
4. Write the summary and the plan at once, and ask for the approval.

The completion gate does not move (PLN-06): a fast planning is a short one, not an incomplete one.

## 4. Writing the requirements summary

The summary is the user's program in the user's words, ordered. Check it before asking for confirmation:

| Part | It holds up when | Weak | Strong |
| --- | --- | --- | --- |
| Goal | it names who has which problem and what changes | "a tool for my finances" | "monthly invoices of two suppliers sorted into my categories, with a yearly overview, for me alone" |
| Inputs and outputs | every input has a source and a format, every output a destination and a format | "supplier data" | "CSV export of supplier A (semicolon, ISO dates), of supplier B (comma, German dates)" |
| Constraints | they come from the answers: targets, architecture, amount of data, network, languages | "should be fast" | "about 2,000 rows a month; reachable in the home network" |
| Non-goals | each is a real boundary someone might expect | "nothing unnecessary" | "no online connection to the suppliers' portals; no multi-user budgets" |
| Open points | everything not yet known is listed, nothing is guessed | (missing) | "which categories the user starts with" |

Nothing goes in that the user did not say or confirm (PLN-09). When the requirements change later, the summary changes
first and gets a new row in its version history.

## 5. Cutting modules and ordering the milestones

**Modules** (ARC-03): one business area each, with its own use cases and its own data; cut for the whole program,
even when the scope builds only part of it. A module that only stores what others use is usually part of one of them.

**Functions and their mechanisms:** before a function is planned as something new, find the mechanism of the program
that carries it (the purpose table, STK-02, says which tool serves which purpose):

| The function needs | It builds on |
| --- | --- |
| work that takes longer than a request | a job in the one queue (DAT-10) |
| something that repeats on a schedule | a schedule (DAT-16) |
| files in or out of the program | `transfer` (UI-19) |
| another service called or told | the one way of `outgoing` (UI-20) |
| a message to the user's phone or mail | notifications (UI-16) |
| working files or an external database | the file gateway and the relational database gateway (ARC-14, DAT-13) |
| a safety copy | the backup of the program (BAK-01) |

**Order by data.** For every function ask: which data does it read, which does it write? A function that reads what
another one writes is built after it; two functions without a shared write and with the same prerequisites can come in
either order. Note the data that several functions share: changing it later reaches all of them. Then cut milestones
that each end in something the user can see or use, and steps that each deliver one use case complete with tests.

**Keep later options open.** For modules outside the scope, and for wishes that went to "later", note what the first
version must not fix in stone (a field, a name, a format) so that the later step does not need a rebuild.

## 6. Acceptance criteria that can be tested

An acceptance criterion is ready when a test can decide it without a human judging: a given input, an action, an
observable result.

| Weak | Strong |
| --- | --- |
| "Import works." | "M2-S1-AC1: importing the sample CSV of supplier A creates 31 bookings with amounts and dates as in the file." |
| "Errors are handled." | "M2-S1-AC2: a file with a missing amount column is refused with the message key `error.import_missing_column`; nothing is stored." |
| "The overview is fast." | "M3-S2-AC1: the yearly overview of 25,000 bookings answers within 1 second on the test data." |

For every function the user sees, plan at least four cases: the normal case, wrong input, a failure (the share is
missing, the other service does not answer) and the empty state (no data yet: what does the user see?). The edge
cases of PLN-11 (already processed, missing permissions, empty input, concurrent runs) are decided in the plan or
marked as assumptions for confirmation.

## 7. Entries of the functional specification

An entry of `docs/functional-spec.md` (DOC-05) describes what the function does, as the user and other programs
experience it: purpose, trigger (page, command, MCP tool, schedule), inputs, outputs, rules and calculations, error
cases with their message or exit code, the permission it needs, whether it changes data and with which safeguard, and
its acceptance criteria IDs.

- Describe **behavior** that can be observed and checked; leave out class names, libraries and the order of
  implementation work. If the code could change without the user noticing, it does not belong here.
- **One behavior per rule.** A rule that says two things becomes two rules; examples and special cases are written
  as cases: "when the same file is imported again, then no booking is stored twice."
- Write the entry before the function is built (PLN-10), starting with the line `- **Planned:** <step>` (DOC-05), and
  keep it current with every step (DOC-09).

## 8. The self-check before the plan review

Before the plan goes to the independent review (PLN-21), read it as an agent who knows nothing but these files would,
and check:

1. Every requirement has a function; every function has its module, its mechanism, its milestone and step, its
   acceptance criteria and its entry in the functional specification.
2. Every acceptance criterion can be tested; every function the user sees has its four cases.
3. The plan adds nothing the requirements do not carry; the agent's own ideas are in the suggestions list.
4. The scope and its version, the building blocks table and the mandatory items agree with each other and with the
   requirements summary.
5. Every tool beyond the package has its purpose, its license class and its ADR (STK-06).
6. No mandatory item is open; every assumption is marked for confirmation.

Fix what does not hold, then hand the documents to the review. The self-check makes the review faster; it never
replaces it, because the author fills gaps from memory without noticing.

## 9. Changing the plan

A change during the build costs least when its reach is clear before anything is touched.

1. **Name the change** in one sentence and confirm it.
2. **Find its reach:** which requirements, functions and acceptance criteria it touches; whether data, catalog
   commands, settings or screens that already exist change; which finished steps need rework; which planned steps
   depend on the changed data.
3. **Tell the user before touching anything:** the change, where the build stands (before the first step, between
   steps, in the middle of a milestone, after finished steps need rework, after "done"), what it reaches, the effort,
   and the options: now, later in the plan, or to the suggestions list.
4. **After the confirmation,** update the documents from the top down (requirements, plan, functional specification,
   `AGENTS.md`), mark removed items as removed instead of deleting them, add a row to "Plan changes" and to
   `records/decisions.md`, and ask for the approval of the changed plan.
5. **Then build** the change as steps with tests, like every other step.

After the program is done, every new wish is an extension cycle (PLN-18): the same flow, asking only what the
extension touches.

---

# Skill: aquarium-conversion
> **When to use:** Converting or extending an existing program with Aquarium: the suitability check (CNV-11), the two ways (scripts/convert into the existing repository, or the program into the template), the inventory with its origin tool, AI-prototype pitfalls, secrets, licenses and screens; the deviation report mapping every function and rule area to Aquarium's means; characterization tests and side-by-side screens before any change; the conversion's setup step and overlapping files; the existing history, licenses, tools and CI; migrating the users' data. Use when: the user brings an existing program, repository, AI prototype, downloaded program or program in another language, to convert, rebuild or extend; writing or checking records/conversion/; a converted module is rebuilt step by step; the old program's data moves into the new one. Not for: a new program from scratch (aquarium-planning); updating a project on an older Aquarium version (aquarium-release); the setup step of a new program (aquarium-setup).
> **Files:** `SKILL.md`, `references/rules-conversion.md`, `references/guide-assessment.md`, `references/guide-characterization.md`, `references/guide-data-migration.md`, `references/guide-deviation.md`, `references/guide-ways.md`

> **File:** `.agents/skills/aquarium-conversion/SKILL.md`

# aquarium-conversion

How an existing program becomes an Aquarium program: check that it fits, choose the way, record what it is and does,
decide what stays and what is rebuilt, pin its behavior down, then rebuild it step by step by every rule. Three things
matter most:

1. **Suitable first, then complete.** The first question is whether the program can be a Python program in a Linux
   container at all (CNV-11). If not, say so with the reasons and stop. If yes, the conversion follows every rule in
   full: no shortcut, no half conversion, no second mechanism beside what Aquarium ships.
2. **Nothing changes before it is recorded.** The inventory (CNV-02), the deviation report the user approves (CNV-03)
   and the characterization tests (CNV-05) come before the first change of behavior. The old program shows what it
   does, not what the user wants from it now: every function is confirmed, changed or dropped by the user.
3. **The users' data comes across safely.** Copied and verified first, migrated on a copy, checked against counts and
   the characterization tests, the old deployment running until the user accepts the new one (CNV-10).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The planning phases and mandatory items are in `aquarium-planning`; the setup step in
`aquarium-setup`; building each module in the area skills.

## 1. When a task touches a conversion

| The situation | What to do | Section |
| --- | --- | --- |
| the user brings an existing program, to convert or to extend | the suitability check, then the two ways | §2, §3, [guide-assessment.md](references/guide-assessment.md) |
| the program fits; the way is chosen | read the program, write `records/conversion/inventory.md` | §4, [guide-assessment.md](references/guide-assessment.md) |
| way A: the work moves into the existing repository | `scripts/convert prepare --template-owned-only` from the fresh copy | §3, [guide-ways.md](references/guide-ways.md) |
| the inventory is complete | the deviation report with every function and rule area; the user approves it | §5, [guide-deviation.md](references/guide-deviation.md) |
| the plan of a conversion or an extension | the usual flow plus `conversion_path`, `migration` and the milestone cut | §6, [guide-deviation.md](references/guide-deviation.md) |
| before the first change of behavior; the look of the old screens | characterization tests, reference screenshots, `scripts/convert screens` | §7, [guide-characterization.md](references/guide-characterization.md) |
| M1-S1 of a conversion | the setup step with its differences, the overlapping files | §8, [guide-ways.md](references/guide-ways.md) |
| branches, a secret in the history, the license of existing code, the old linter or CI | CNV-07, CNV-08, CNV-09 | §9, [guide-ways.md](references/guide-ways.md), [guide-deviation.md](references/guide-deviation.md) |
| the old program holds the users' data | the migration path | §10, [guide-data-migration.md](references/guide-data-migration.md) |

## 2. The suitability check (CNV-11)

It is the first step, before the way and before any plan. The program fits when it can run as a Python program in a
Linux container: CPU only (CTR-09), as a non-root user on a read-only program file system (CTR-07, SEC-10), with a web
interface, CLI and HTTP API (UI-01), under licenses the class matrix allows (LIC-02). It does not fit when it is a
kernel driver, a desktop or mobile app bound to its hardware with no web model, a workload that needs a GPU, or closed
binaries that do not run in a Linux container. Then the agent names the concrete reasons and declines Aquarium as the
wrong template; nothing is converted.

The language of the old program is never a reason to decline: a program in another language is rebuilt in Python,
from its observable behavior pinned down by characterization tests. How far the rebuild goes follows from the stack
proximity in the inventory: modular Python is adapted into modules, other Python has its domain logic extracted and
rebuilt, another language is rebuilt in full; a Tabler interface moves faster onto the template's components, every
other interface is rebuilt with Vue, BootstrapVueNext and Tabler's Sass.

## 3. The two ways (CNV-01)

Way A brings Aquarium into the existing repository (`scripts/convert prepare`) and keeps the history, for a complete
Python repository with Git; way B starts a new project from the template (SET-02) with the old program in `inbox/` as
the read-only reference, for everything else. The table with both is CNV-01's.

`conversion_path` is an expert question (PRI-09): the agent recommends by the material, the user decides. In both
ways the program follows every rule at the end; the way decides only where the history lives.

Way A in short: the conversation starts in a fresh copy of the template; once way A is chosen, the agent runs
`scripts/convert prepare --template-owned-only --from <fresh copy> --target <repo>` from the fresh copy (on GitHub on
a new branch, otherwise on the default branch, GIT-02), and every later session runs in the repository. The fresh copy
stays until the setup step, which runs the full `prepare` from it (CNV-06). Step by step, with the output of each
command: [guide-ways.md](references/guide-ways.md).

## 4. The inventory (CNV-02)

`records/conversion/inventory.md` from the template `conversion-inventory.md` (`aquarium-main/assets/templates/`; in
way A `prepare` creates it, in way B the agent copies it before planning). It holds:

1. **The verdict** `Verdict: Suitable for Aquarium` or `Verdict: Not suitable — <reasons>` with the five constraints
   (§2). This line stays in English in every working language: `scripts/convert check` reads it.
2. **Origin and proximity:** the origin tool only when the repository shows it (no percentages, no detector code), the
   languages and frameworks, the backend and frontend proximity, the rebuild spectrum.
3. **The seven pitfalls** of AI prototypes and old programs, each checked and every hit with its file and line:
   browser-exposed secrets, server keys in the client, mixed lock files, fixed ports and paths, unprotected endpoints,
   the browser talking to the database, CDN scripts and inline code.
4. Structure, entry points, commands, routes, jobs, and **a screenshot of every screen** in
   `records/conversion/screens/`.
5. Dependencies with versions and licenses; bundled or called programs.
6. Tests and whether they pass; configuration, data and where the users' data lives; secrets found (place and kind,
   never the value); how the program is run today; for way A the history, branches, remotes, tags, CI and settings.

The agent reads and runs the old program only in a container or in the playground (PLN-20), before plan approval with
the user's consent each time; installing follows the ladder of PRI-15. Sections 1 to 3 must be free of placeholders
before `scripts/convert check` passes. How to read a program of any size, the search commands for each pitfall,
secrets with gitleaks, and the screenshots: [guide-assessment.md](references/guide-assessment.md).

## 5. The deviation report (CNV-03)

`records/conversion/deviation-report.md` from `conversion-deviation-report.md`. Per rule area: **complies** (stays as
it is), **deviates** (rebuilt with the named Aquarium means, effort small, medium or large, rule IDs) or **not
applicable** (with the reason). Then:

- **Every existing function,** also undocumented behavior, with its target module, use case, command or view, and
  the user's decision: keep or drop (a dropped one becomes a non-goal). A behavior that looks like a bug is asked,
  never written down as a requirement.
- **Every pitfall** with its mandatory fix; none is carried over.
- **What Aquarium ships is used** (accounts, roles, settings, jobs, schedules, backup, `transfer`, `outgoing`, audit,
  logging, CLI, API, MCP, Vue and Tabler), adapted until it fits, never replaced or doubled (STK-01, STK-05). Only a
  function Aquarium does not cover becomes a new module (ARC-02 to ARC-05, ARC-13) or an extension (STK-06).
- **The look:** colors, fonts and spacing into `config/frontend/ui.json`, the screens rebuilt with the package; every
  visible change listed for the user's decision.
- A deviation the user wants to keep is a rule deviation under PRI-05 and PRI-06; a tool outside the package is never
  kept (STK-05).

The user approves the report: `Status: approved on YYYY-MM-DD by <name>` (the mandatory item `migration`, PLN-05),
in English in every working language, because `scripts/convert check` reads it.
Where each old thing goes in Aquarium, and how to write the report: [guide-deviation.md](references/guide-deviation.md).

## 6. Planning a conversion (CNV-04)

The flow of a new project (PLN-01) with the inventory in the discovery, `conversion_path` and `migration` among the
mandatory items, and every kept function in the requirements. The plan cuts the work into milestones: the setup step
(CNV-06), then the modules, each preserving behavior (CNV-05), the closing milestone last (FIN-01).

- **Extending** an existing program converts it first; the extension follows in its own milestone. A program on the
  current Aquarium standard goes straight to the extension; one on an older Aquarium version updates first (REL-12).
- **Scope** (PLN-19): "single modules" converts module by module, each fully by the rules, while the old program keeps
  serving the rest; with a trial scope the data migration is planned but runs only with the first real version.

## 7. Characterization tests (CNV-05)

Before the first change of behavior, tests record what the old program does: typical and edge inputs with their
outputs, the files and database contents it writes, its messages and exit codes. They are recorded against the old
program (way A in place, way B against the reference in `inbox/`) and kept as fixtures in `tests/`, with synthetic or
anonymized data only. Every step keeps them green; a change of behavior is a plan item with the user's approval, and
its test changes in the same step with the acceptance criterion ID.

The look: reference screenshots in the inventory, the rebuilt screens captured with Playwright, then
`scripts/convert screens --old records/conversion/screens --new <dir> --out records/conversion/comparison`; agent and
user compare them together. How to record, where the fixtures go, how the new program is checked against them, and the
order of a module's rebuild: [guide-characterization.md](references/guide-characterization.md).

## 8. The setup step of a conversion (CNV-06)

SET-01 with these differences:

- **Way A:** first the full `prepare` from the fresh copy (`--from <fresh copy> --target <repo>`, same version as
  `[standards]`), then `scripts/convert check --way a --plan records/plan.md` in the repository. Way B: `scripts/setup
  check` plus `scripts/convert check --way b --plan records/plan.md`.
- Pruning, template-only files, pointer files and deployment files touch only the added Aquarium files, never the
  program's own.
- **Files on both sides** (`README.md`, `LICENSE`, `.gitignore`, `pyproject.toml`, requirements, `Dockerfile`, CI,
  `AGENTS.md` and other agent files, `tests/`, a package named `app`) stay untouched by `prepare`, are listed, and are
  merged deliberately; each one is listed in the deviation report.
- The program name is a preference with the existing name as one option; renaming a default branch is offered, on
  GitHub only with permission (W4). The program's code moves into the Aquarium structure only in the following
  milestones.

## 9. History, licenses, tools

- **History (CNV-07):** way A keeps it and never rewrites it. A secret in the history: tell the user at once; it must
  be revoked at its source. A history never published that holds secrets, files over 100 MiB or anything the user does
  not want public is never published in full; the fresh start of FIN-10 is offered. Open branches: merge, keep or
  delete, with the user (W1). Way B leaves the old history where it is.
- **Licenses (CNV-08):** existing code keeps its license until its copyright holders change it; no copyright or
  license notice is ever removed; a copyleft program stays copyleft (an ADR); embedded copyleft code follows LIC-02;
  for code without a license the agent advises against publishing, and the user decides (PRI-08).
- **Tools and CI (CNV-09):** a tool that overlaps a package tool is replaced by it; one without overlap that a
  requirement needs comes in by STK-06. Existing tests run until the characterization and new tests cover their cases.

The details and the tables: [guide-ways.md](references/guide-ways.md), [guide-deviation.md](references/guide-deviation.md).

## 10. The program's data (CNV-10)

Copy the data and the old volumes first and verify the copy; build the migration on a copy (DAT-12); move the data into
Aquarium's formats on `/config` or leave it as external data (DAT-01); verify against the characterization tests and
the counts of the old data. The old deployment runs until the user accepts the new one: it is the way back.

The path is written in `docs/installation.md` and approved with `migration`. The import command, the checks, and the
module-by-module case: [guide-data-migration.md](references/guide-data-migration.md).

## 11. Commands

| Command | Does |
| --- | --- |
| `scripts/convert prepare --template-owned-only --from <fresh copy> --target <repo>` | way A: skills, `AGENTS.md`, pointers, `records/`, `[standards]`, `records/conversion/` into the repository |
| `scripts/convert prepare --from <fresh copy> --target <repo> [--dry-run]` | way A setup step: the whole template tree without template-only files; lists the overlaps |
| `scripts/convert check --way a\|b [--plan records/plan.md]` | the start conditions: `[standards]`, checksums, no remote to the template, history (A), the inventory's verdict and placeholders, the report's approval, `conversion_path` and `migration` |
| `scripts/convert screens --old records/conversion/screens --new <dir> --out records/conversion/comparison` | old and new screens side by side, with `comparison.md` |
| `scripts/dev gitleaks dir --redact --no-banner inbox/<program>` | secrets in the files of the old program; `gitleaks git` for its history |
| `scripts/setup check` | way B: the start check of the template copy (SET-02) |

## 12. Rules of this area

| Rule | In one sentence |
| --- | --- |
| CNV-01 | Two ways; the agent recommends by the material, the user decides |
| CNV-02 | The inventory before anything changes, with the origin tool and the seven pitfalls |
| CNV-03 | The deviation report: what complies stays, what differs is rebuilt; every function mapped; the user approves |
| CNV-04 | A conversion is planned like a new project, plus `conversion_path` and `migration`; extending converts first |
| CNV-05 | Characterization tests and reference screens before any change of behavior |
| CNV-06 | The setup step of a conversion: `prepare`, `check`, only the added files pruned, overlaps merged by hand |
| CNV-07 | The history is kept and never rewritten; secrets in it are revoked at the source |
| CNV-08 | Existing code keeps its license until its copyright holders change it |
| CNV-09 | Overlapping tools and CI replaced by the package's; others only by STK-06 |
| CNV-10 | The users' data: copied, migrated on a copy, verified, the old deployment as the way back |
| CNV-11 | Suitability first; then a complete conversion without shortcuts |

All in [rules-conversion.md](references/rules-conversion.md). Close by: PLN-02, PLN-05, PLN-15, PLN-17, PLN-19,
PLN-20 (in `aquarium-planning`); SET-01 to SET-12 (in `aquarium-setup`); STK-01, STK-05, STK-06 (in `aquarium-stack`);
LIC-01 to LIC-03 (in `aquarium-stack`); GIT-02, AUT-08 (in `aquarium-workflow`); DAT-01, DAT-04, DAT-12 (in
`aquarium-data`); SEC-05, SEC-06 (in `aquarium-security`); FIN-10 (in `aquarium-closing`); REL-12 (in
`aquarium-release`).

## 13. Traps

| Habit from elsewhere | Here |
| --- | --- |
| "it is in Go, so Aquarium is the wrong template" | the language never declines; only the five constraints of CNV-11 do |
| "this part is too much work, keep the old code beside it" | the full rebuild; large work is cut by scope, never by lowering the rules |
| keeping Flask, FastAPI, Celery, Redis, React or Tailwind "because they work" | the package's tool for the purpose (STK-05); the old one is only the reference |
| reading the old code while rebuilding it | inventory and approved report first; the plan rests on them |
| the old program's behavior as the specification | the user confirms, changes or drops each function; a likely bug is asked |
| "the old tests are enough" | characterization tests of everything the program does, then the old tests retire step by step |
| comparing the look from memory at the end | reference screenshots first, `scripts/convert screens` after each rebuilt view |
| copying a value from `.env` into the inventory | place and kind of the secret only; the user revokes it |
| `git filter-repo` to clean a leaked secret out of the history | never rewritten (AUT-08); revoke the secret; a fresh start by FIN-10 when it is unpublished |
| "the new license for all the old code too" | only copyright holders relicense; notices stay |
| installing the old program's dependencies on the host to try it | a container or the playground, with the user's consent (PRI-15) |
| migrating the live data in place | a copy first, the migration on a copy, the old deployment kept |
| deleting the fresh copy right after the move to the repository | it is needed for the full `prepare` in the setup step |
| `cp -r` of the template into the repository | `scripts/convert prepare`: never overwrites, never through a link, the right version |

## 14. Never

- A conversion of a program that fails CNV-11, or a decline of one that passes.
- A change of behavior before the inventory, the approved deviation report and the characterization tests.
- A function dropped, a visible change made, or a rule deviation kept without the user's decision.
- A second mechanism beside one Aquarium ships, a tool outside the package kept, an old framework running beside the
  new code at the end.
- A secret value in `records/`, a test fixture or the chat; real user data in Git.
- A rewritten history, a removed copyright or license notice, a relicensing without the holders' consent.
- An existing file overwritten by the setup step; the program's code moved in the setup step.
- The users' data discarded, migrated without a verified copy, or the old deployment removed before the user accepts
  the new one.

## 15. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-assessment.md](references/guide-assessment.md) | the suitability check; reading an existing program; writing the inventory; the pitfalls, secrets, licenses and screenshots |
| [references/guide-ways.md](references/guide-ways.md) | choosing and carrying out way A or B; the setup step and its overlapping files; branches, history and licenses |
| [references/guide-deviation.md](references/guide-deviation.md) | the deviation report; where each old part goes in Aquarium; old tools and CI; the plan and its milestones |
| [references/guide-characterization.md](references/guide-characterization.md) | recording the old behavior; the fixtures and their tests; comparing the screens; rebuilding a module step by step |
| [references/guide-data-migration.md](references/guide-data-migration.md) | the old program holds the users' data: copying, the import, verifying, the way back |
| [references/rules-conversion.md](references/rules-conversion.md) | the binding rules of a conversion (CNV) |
| `aquarium-main/assets/templates/conversion-inventory.md`, `conversion-deviation-report.md` | the templates of the two records (`prepare` copies them in way A; in way B the agent does, `setup apply` adds a missing one) |

> **File:** `.agents/skills/aquarium-conversion/references/rules-conversion.md`

# Conversion (CNV)

How an existing program or repository becomes an Aquarium project. Every conversion starts with a suitability check for
Python and Docker (CNV-11) and follows every fixed Aquarium rule without shortcuts or half implementations: what
already meets the rules stays as it is; everything that differs is adapted or completely rebuilt with Aquarium's means.
Load this file together with `aquarium-planning` as soon as the user brings an existing program, and together with
`aquarium-setup` for the setup step of a conversion.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## CNV-01 Two ways to convert; the user decides

**Rule.** Once the program passes the suitability check (CNV-11), the agent offers both conversion ways and recommends
one by the source material (`conversion_path`, an expert question, PRI-09); the user decides.

| Way | What happens | Recommended for |
| --- | --- | --- |
| A: Aquarium into the existing repository | the Aquarium files are added to the existing repository with `scripts/convert prepare`, and the program is rebuilt there; the history stays | a full Python repository with Git: the program's complete source and its history |
| B: the program into the template | a new project starts from the template (SET-02); the existing program serves as the reference in `inbox/` and is rebuilt in it | everything else: another language, only local, in parts, incomplete, not a full repository, without Git, a downloaded program |

The conversation usually starts in a fresh copy of the template, because that is where the skill is. For way A the
agent then moves the work into the existing repository: in a repository on GitHub on a new branch, otherwise on its
default branch (GIT-02), it runs `scripts/convert prepare --template-owned-only --from <template> --target <repo>` from
the fresh copy to add the template-owned files of the template version in use (the skills, `AGENTS.md`, the pointer
files) and the planning records of the fresh copy (`records/`, without overwriting a file the repository has), record
`[standards]` in `config/build/targets.toml` and initialize `records/conversion/`, so that every later session there
follows the rules and knows the planning so far. The repository may lie outside the fresh copy; the folders are taken
as written from where the command runs. The planning so far is committed there once (`chore: add Aquarium planning
files`), the one commit before the setup step (GIT-12). The fresh copy stays until the setup step, because the
repository has no `scripts/` before it and the full `prepare` runs from the fresh copy (CNV-06); until then the update
check of the session start also runs there (`scripts/update_standards check` in the fresh copy, REL-13); after that, deleting it is the user's
decision (W1).

In both ways the program follows every Aquarium rule in full at the end (CNV-11). The way changes only where the
history lives. A program written in another language than Python — or rebuilt by reverse engineering — is always
converted by way B; its code and artifacts serve only as the reference.

**Why.** A repository with history is worth keeping: it explains why the code is as it is, and its remote, issues
and contributors stay connected. Material without such a history, or written in another language, gains nothing from
being kept in its old place and starts cleaner in the template.

**Rejected alternatives.** "Always into the template": the history of a real repository would be lost. "Always into
the existing repository": loose files, a downloaded program or a foreign-language repository have no Python history
worth keeping, and their structure would only get in the way. "Let the user choose without a recommendation": which way
fits follows from the material, so it is an expert question.

**Applies when.** The user brings an existing program or repository that passed CNV-11.

---

## CNV-02 Inventory before anything changes

**Rule.** Before planning the conversion, the agent records what exists in `records/conversion/inventory.md` (template:
`.agents/skills/aquarium-main/assets/templates/conversion-inventory.md`):

- **suitability verdict and stack proximity (CNV-11):** why the program fits a Python Docker container, how close its
  backend is (modular Python, non-modular Python, or another language/system requiring full reimplementation or reverse
  engineering) and how close its frontend is (Tabler, another web framework, or no web interface),
- **origin tool and AI-prototype pitfalls:** if the program was created with an AI app-builder or code generator
  (Lovable, Bolt, v0, Replit, Figma Make, or similar), record the origin tool by reading the repository — never invent
  percentages and never write detector code. In every conversion, check this fixed pitfall checklist and record every
  hit:
  1. secrets or private keys in browser-exposed environment variables (`VITE_*`, `NEXT_PUBLIC_*`, `REACT_APP_*`,
     `NUXT_PUBLIC_*`),
  2. service keys, admin tokens or database credentials in frontend code or client configuration (for example Supabase
     service keys, Firebase admin keys, direct third-party API keys),
  3. duplicate lockfiles or mixed package managers (`package-lock.json` beside `yarn.lock`/`pnpm-lock.yaml`/`bun.lockb`,
     or `requirements.txt` beside `poetry.lock`/`Pipfile.lock`),
  4. hardcoded ports, hostnames, absolute filesystem paths, or writes into the program code directory (CTR-07,
     CTR-13, SEC-03),
  5. unauthenticated endpoints, missing CSRF or origin checks, wildcard hosts (`ALLOWED_HOSTS = ["*"]`), disabled TLS
     verification (`verify=False`), or client-side-only access checks (SEC-01, SEC-08, SEC-09, UI-18),
  6. direct browser-to-database or browser-to-third-party calls, or business state kept in `localStorage`/IndexedDB
     instead of the backend API and gateways (STK-04, ARC-14, DAT-01),
  7. external CDN scripts, remote fonts, or inline `<script>`/`<style>` blocks that violate the offline-image and
     strict CSP rules (PRI-15, SEC-08, STK-04),
- structure, entry points, commands, user interfaces, with screenshots of every screen of an existing interface in
  `records/conversion/screens/` (the reference for the look, CNV-05),
- dependencies with versions and licenses, bundled or called external programs,
- tests and whether they pass,
- data formats, configuration, data persistence (where, schema, size), and where user data lives today,
- secrets found in code, configuration or history (handled by SEC-06 and CNV-07, never copied into the records),
- how the program is deployed and run today,
- for way A: the Git history, branches, remotes, tags, CI workflows and repository settings.

The agent reads and runs the existing program only in a container or in the playground (PLN-20; before plan approval
with the user's consent in each case). Whatever it needs to install for that follows PRI-15: the ladder, then the
user's consent. For way B the existing program is placed in `inbox/` (PLN-15) as the read-only reference.

**Why.** The inventory is the basis of the deviation report, the characterization tests and the data migration.
AI-generated prototypes routinely hide leaked frontend keys, mixed lockfiles, hardcoded addresses and missing server
authentication; catching them in the inventory ensures none of them survive into the Aquarium build.

**Rejected alternatives.** "Read the code while converting": the conversion plan would rest on guesses. "Install the
old program's dependencies on the host": PRI-15 applies to old programs as well. "Write an automatic origin detector or
confidence scores": reading the repository directly is simpler, honest and needs no heuristic code.

**Applies when.** Start of every conversion.

---

## CNV-03 Deviation report: what complies stays, what differs is rebuilt

**Rule.** From the inventory the agent writes a deviation report in `records/conversion/deviation-report.md` (template:
`.agents/skills/aquarium-main/assets/templates/conversion-deviation-report.md`). For each rule area (architecture,
the package and stack, formats, persistence, CLI, interfaces and look, access from outside with the API and MCP,
logging, security, container, documentation, tests, licensing) it states:

- **complies:** stays as it is, without rewriting it,
- **deviates:** rebuilt completely to the Aquarium standard (CNV-11), naming the Aquarium means used, an effort
  estimate (small, medium, large) and the rule IDs,
- **not applicable:** with the reason.

Every pitfall found in CNV-02 is listed with its mandatory remediation; none is ever carried over. Everything Aquarium
already provides (accounts, roles, settings, jobs, schedules, backup, `transfer`, `outgoing`, audit, logging, CLI/API/
MCP, Vue and Tabler) is used and adapted until it fits — never replaced or duplicated by a second path (STK-01, STK-05,
CNV-11). Only genuinely new domain functions that Aquarium does not cover are built as new Aquarium modules
(ARC-02–ARC-05, ARC-13) and extensions (STK-06).

The report lists every existing function, including undocumented behavior found in the inventory, and maps each one to
its target Aquarium module, use case and command. Each function is kept or dropped; dropping one is the user's decision
and becomes a non-goal. The user approves the report (`migration`, PLN-05). A deviation that the user explicitly wants
to keep is a rule deviation under PRI-05 and PRI-06, never a silent exception; a tool outside the package is never kept
(STK-05) but replaced by the package tool for its purpose.

The look of an existing interface is kept as closely as possible within the rules: colors, fonts and spacing go into
`config/frontend/ui.json`, and the screens are rebuilt with the package (Vue 3, BootstrapVueNext, Tabler Sass, Lucide;
UI-05, UI-06, UI-11), like a finished design in the design phase (PLN-16); where a rule stands in the way, the nearest
allowed solution is taken. Every visible change is listed in the report and is the user's decision. A program without a
web interface gets one (UI-01).

**Why.** "Rebuild everything blindly" wastes compliant code; "keep non-compliant parts to save time" leaves two stacks
and breaks Aquarium's guarantees. A per-rule report makes the exact rebuild scope transparent before the plan and locks
in every functional and visual decision.

**Rejected alternatives.** "Rewrite even compliant code from scratch": compliant domain code can be adapted directly.
"Accept the existing framework or shortcuts as a project deviation": violates CNV-11 and STK-05 and leaves permanent
architectural drift.

**Applies when.** Every conversion, before the plan.

---

## CNV-04 Planning a conversion

**Rule.** A conversion is planned like a new project (PLN-01): start round, suitability check (CNV-11), discovery,
targeted questions, completion gate, requirements summary, plan approval. In addition:

- discovery includes the inventory (CNV-02); the requirements summary contains every function the report keeps,
- the mandatory items include `conversion_path` and `migration` (PLN-05),
- **extending an existing program** always plans the conversion first and places the new extension in its own milestone
  afterward (PLN-17); a program already on the current Aquarium standard goes straight to the extension, while one on
  an older Aquarium version updates its standards first (REL-12),
- the scope (PLN-19) applies as usual; "single modules" converts the program module by module while keeping full rule
  compliance on every converted module, and the old program keeps serving the functions not converted yet; with a trial
  scope the data migration (CNV-10) is planned but runs only with the first real version,
- the plan cuts the conversion into milestones: setup step first (CNV-06), then the modules, each step preserving
  behavior (CNV-05), the closing milestone last (FIN-01).

**Why.** A conversion is a new Aquarium project with a known starting point. The same flow gives the same guarantees:
nothing starts with an open question, every module meets the rules, and "done" is proven.

**Rejected alternatives.** "A shortened flow because the program already exists": the old program answers how it
works, not what the user wants from it now. "Extend first, convert later": builds the extension twice on two stacks.

**Applies when.** Every conversion or extension of an existing program.

---

## CNV-05 Characterization tests before any change

**Rule.** Before the first change to the program's behavior, characterization tests record what it does today:
representative and edge-case inputs with their outputs, the files and database contents it writes, its messages and
exit codes. They run against the old program (way A in place, way B against the reference in `inbox/`, including for
foreign-language or reverse-engineered programs) and keep the results as fixtures in `tests/`, with test data only:
synthetic or anonymized copies, never real user data in Git.

For the look of an existing interface:

1. Capture reference screenshots of every existing screen in `records/conversion/screens/` during the inventory
   (CNV-02).
2. Transfer colors, fonts and spacing into `config/frontend/ui.json` (UI-11, PLN-16) and rebuild the views with the
   package's components.
3. Capture Playwright screenshots of the rebuilt screens and run
   `scripts/convert screens --old records/conversion/screens --new <rebuilt_dir> --out records/conversion/comparison`
   to place old and new side by side; agent and user compare them together, not pixel by pixel. Every difference forced
   by a rule is recorded in `records/conversion/deviation-report.md` (CNV-03).

During the conversion every step keeps the characterization tests green. A change of behavior is a plan item with the
user's approval; the test is then changed in the same step and names the acceptance criterion ID.

**Why.** A working program does many things nobody remembers to mention. Recording its behavior and look first turns
"preserve behavior and look" from a promise into a concrete, reviewable gate.

**Rejected alternatives.** "Use only the existing tests": they cover what their authors thought of, not everything the
program does. "Compare the UI from memory at the end": visual drift discovered late is expensive to fix.

**Applies when.** Every conversion, before the first behavior-relevant change.

---

## CNV-06 The setup step of a conversion

**Rule.** M1-S1 runs as in SET-01, with these differences:

- **Way A, first action:** from the fresh copy of the template, run `scripts/convert prepare --from <template>
  --target <repo>` to copy the complete template tree of the version named in `[standards]` into the repository,
  without the template-only files, without overwriting any existing file and never through a link; a source of
  another version than the one `[standards]` already names is refused. Then, in the repository, run
  `scripts/convert check --way a --plan records/plan.md` and proceed with the steps below.
- **Start check (SET-02):** way B as usual (`scripts/setup check` plus `scripts/convert check --way b --plan
  records/plan.md`). Way A has no template commit: `scripts/convert check --way a` confirms that `[standards]` in
  `config/build/targets.toml` names a template version, that the skill passes `SHA256SUMS`, that no remote points to
  the template repository, that the repository has a history, that the verdict of `records/conversion/inventory.md` is
  "Suitable for Aquarium" and its sections 1 to 3 hold no placeholder, and with `--plan` that the deviation report says
  `Status: approved on <date> by <name>` and `conversion_path` and `migration` are answered. That the existing
  remotes belong to the user, the agent asks.
- **Pruning, template-only files, pointer files, deployment files (SET-03 to SET-06):** they apply to the added
  Aquarium files only, never to the program's existing files. `scripts/setup apply` cannot tell the two apart: it
  writes `README.md` and `LICENSE` anew and removes the pointer files of AI tools that are not named, by their names.
  In way A the agent therefore compares with `git diff` before the commit, takes every file of the program it touched
  back from `git show HEAD:<file>`, and merges it by the next point (`LICENSE` by CNV-08).
- **Files that exist on both sides** (`README.md`, `LICENSE`, `.gitignore`, `pyproject.toml`, requirements files,
  `Dockerfile`, CI workflows, `AGENTS.md`, `CLAUDE.md` and other agent files, `tests/`, a package folder named `app`):
  `scripts/convert prepare` leaves them untouched and lists them; the agent merges them deliberately, keeping the
  program's content while moving it into the Aquarium structure, and lists each one in the deviation report.
- **Copyright (SET-09):** see CNV-08.
- **Program name (SET-10):** a preference; the existing name is one of the options, not marked.
- **Default branch (way A):** the rules' `main` means the default branch. Renaming an existing default branch is
  offered as a preference; on GitHub it needs permission (W4).

The program's own code moves into the Aquarium structure only in the following milestones, step by step (CNV-04).

**Why.** The setup step turns the template into the project. In way A the project already exists, so the step adds
Aquarium cleanly without overwriting existing work and must never touch the program's code before its behavior is
recorded.

**Rejected alternatives.** "Move the whole program into the new structure in the setup step": one huge commit that no
test can check. "Copy template files by hand": easy to miss `[standards]`, leak template-only files, or overwrite an
existing file. "Skip the setup step for conversions": the decoupling, the records and the green start are needed all
the same.

**Applies when.** M1-S1 of a conversion.

---

## CNV-07 Git history and the existing repository

**Rule.** For way A the existing history is kept and never rewritten (AUT-08). From the setup step on, the Git rules
apply by the project's variant: one commit per step and a version per milestone, with GitHub milestone branches and
merge commits (GIT-02, GIT-07). During the inventory the agent decides
with the user what happens to existing open branches: merge them before the conversion, keep them, or delete them
(W1).

If the history contains secrets, the agent tells the user at once: the secret must be revoked or changed at its
source, because it stays in the history. Where the repository is hosted today is a fact for `permissions`. If it was
already published, nothing is rewritten and the history stays as it is. If it was never published and contains
secrets, files above GitHub's limit of 100 MiB, or anything the user does not want published, a later publication of
the full history is ruled out; the agent offers the fresh start of FIN-10 for it.

For way B the old history, if any, stays where it is; the new project starts with the template commit.

**Why.** Rewriting history destroys what way A exists to keep and breaks every clone. Revoking a leaked secret is the
only fix that works, because the history keeps it.

**Rejected alternatives.** "Clean the history with a rewrite tool": force-pushing and rewriting history are on the
block list. "Start a fresh history in way A": that is way B.

**Applies when.** Every conversion.

---

## CNV-08 Licenses and copyright of existing code

**Rule.** Existing code keeps its license until its copyright holders change it:

| Existing code | What happens |
| --- | --- |
| written only by the user | the user may put it under the license chosen for the program (LIC-01); the user's copyright line covers the original years |
| with contributions from others | relicensing needs their consent; until then those parts keep their license |
| third-party code under a permissive license (MIT, BSD, Apache-2.0) | its copyright and license notices stay, in the code and in `THIRD_PARTY_NOTICES.md`; new code takes the program's license |
| the program itself is under a copyleft license (GPL, AGPL) and its copyright holders keep it | the program stays under that license, an ordinary choice of LIC-01, no deviation; `LICENSE` holds it with every existing copyright line and the owner's (SET-09) |
| third-party copyleft code embedded in the program (GPL, LGPL, MPL, AGPL) | the license class matrix applies (LIC-02): replace it, call it as a separate program (LIC-03), or the user decides (W3) |
| third-party code without a license, or with an unclear one | PRI-08: the agent advises against publishing; the user decides |

`LICENSE` holds the program's license with every existing copyright line and the owner's line (SET-09); the Aquarium
notice stays in `THIRD_PARTY_NOTICES.md` (LIC-01). The agent never removes a copyright or license notice.

**Why.** A conversion changes the structure, not the ownership. Removing notices or relicensing someone else's work
would expose the user legally.

**Rejected alternatives.** "Put everything under the license chosen for the new program": only copyright holders can
relicense. "Leave licensing to the end": the license decides what may be published, which shapes `permissions`.

**Applies when.** Every conversion; checked in the inventory, decided in planning.

---

## CNV-09 Existing tools, CI and configuration

**Rule.** For every existing tool, workflow and configuration (linters, formatters, test frameworks, build scripts,
Dockerfiles, CI workflows, deployment files) the agent applies PRI-07 and STK-01:

- **overlap** with a prescribed means: replaced completely by the Aquarium equivalent (for example the existing linter
  by ruff, the existing bundler or CSS framework by Vite and Tabler Sass, the existing CI by the Aquarium workflows),
- **no overlap** and needed by a requirement: kept or added cleanly under STK-06, recorded in the plan with purpose,
  license and ADR.

Existing tests are kept and run in the dev container until the characterization tests and the new tests cover their
cases; then they are converted or removed in the step that replaces them. Existing configuration values move into the
Aquarium formats (FMT) with a migration for the user's settings (CNV-10).

**Why.** Two linters or two CI systems mean two sets of rules on the same code. Tools that do something Aquarium does
not are welcome under STK-06, as in any project.

**Rejected alternatives.** "Keep all existing tools alongside Aquarium's": conflicting results and double maintenance.
"Remove all existing tools at once": tests that still cover behavior would be lost.

**Applies when.** Every conversion.

---

## CNV-10 Migration of user data

**Rule.** User data is never discarded. For data the old program created or uses, the plan contains a migration path:

1. Copy the existing data and the old deployment's volumes before anything else, and verify the copy.
2. Develop and test the migration on a copy, never on the only copy (DAT-12).
3. Migrate into the Aquarium formats and onto the `/config` volume, or keep it in place as working data outside the
   program (`/data` or an external database, DAT-01).
4. Verify the result against the characterization tests and counts or checksums of the old data.
5. The old deployment keeps running until the user accepts the new one; until then the way back is simply the old
   deployment with the copied data.

The migration path is documented in `docs/installation.md` (update from the old program) and is part of the approval
of `migration` (PLN-05).

**Why.** The users of a program care about their data more than about its structure. A migration that is tested on a
copy, verified and reversible is the only one they can trust.

**Rejected alternatives.** "Start the new program with empty data": the users lose what the old program held. "Migrate
in place on the live data": a single error destroys the only copy.

**Applies when.** Every conversion with existing user data.

---

## CNV-11 Suitability check first; full conversion without shortcuts

**Rule.** Before choosing way A or B (CNV-01) or writing a plan, the agent first assesses whether the existing program
is suitable as a Python Docker application under Aquarium's constraints:

- **Suitability gate:** Can the program realistically run as a Python application inside a Linux Docker container with
  CPU-only compute (CTR-09, no GPU), non-root execution and a read-only program filesystem (CTR-07, SEC-10), a web
  interface plus CLI and HTTP API (UI-01), and permissible licenses (LIC-02)?
  - If **no** (for example a kernel driver, a hardware-bound native desktop or mobile app with no viable container/web
    model, a GPU-mandatory workload, or closed proprietary binaries that cannot run in Linux Docker), the agent states
    the concrete reasons honestly and declines Aquarium as the wrong template.
  - If **yes** — whenever it is technically possible as a Python Docker app — the agent commits to a **complete,
    rule-compliant conversion** with no shortcuts:
    1. **Fixed rules are non-negotiable.** Aquarium's rules are never bypassed, weakened or postponed during a
       conversion to save time or effort. Half implementations, parallel legacy code paths and "too much work"
       shortcuts are forbidden (PRI-01, PRI-02, AUT-08). The agent always accepts the full rebuild scope the rules
       require.
    2. **Use everything Aquarium provides.** Never keep or introduce a second mechanism for anything Aquarium already
       ships (accounts, roles, settings, jobs, schedules, backup, `transfer`, `outgoing`, audit, logging, CLI/API/MCP,
       Vue and Tabler). Adapt existing features until they fit Aquarium's mechanisms (STK-01, STK-05). Only genuinely
       new functions that cannot be built with Aquarium's existing parts may be added, strictly as Aquarium modules
       (ARC-02–ARC-05, ARC-13) and extensions under STK-06.
    3. **Assess stack proximity and rebuild as far as needed.** In the inventory (CNV-02) and deviation report
       (CNV-03), the agent evaluates how close the existing codebase is to Aquarium and executes the full compliant
       path — ranging from light adaptation to a complete reimplementation:
       - **Backend:** modular Python → adapt directly into Aquarium business modules (`domain`, `application`,
         `adapters`); unstructured or differently architected Python → extract the domain logic and rebuild it cleanly
         inside Aquarium modules; another programming language or foreign system → rebuild completely in Python to
         Aquarium standards, including reverse engineering of observable behavior where the agent can do so safely,
         pinned down by characterization tests (CNV-05).
       - **Frontend:** already built with Tabler → faster transfer onto the template's Vue components and `ui.json`
         tokens; any other web or non-web UI → rebuild completely with Vue 3, BootstrapVueNext, Tabler Sass, `ui.json`
         tokens and Lucide (UI-05–UI-14), getting as close to the reference as possible without breaking any rule.

**Why.** Not every piece of software belongs in a Python Docker container, so checking suitability first protects the
user from a doomed port. Once a program qualifies, strict, full compliance is the only way a converted project keeps
Aquarium's security, maintainability, tests and standards updates — shortcuts during conversion turn into permanent
second architectures.

**Rejected alternatives.** "Allow partial conversions or keep old frameworks when a full rewrite is large": violates
STK-01 and STK-05 and leaves two conflicting stacks; large rewrites are sliced cleanly via scope options such as
`single-modules` (PLN-19), never by lowering rules. "Attempt to convert unsuitable workloads anyway": wastes time on
hardware- or GPU-bound programs that Aquarium explicitly excludes (CTR-09). "Forbid converting non-Python programs":
a working specification or legacy app in another language can be rebuilt cleanly in Python when its behavior is
captured by characterization tests.

**Applies when.** First step of every conversion or extension of an existing non-Aquarium program (PLN-17).

> **File:** `.agents/skills/aquarium-conversion/references/guide-assessment.md`

# Assessing an existing program: suitability, reading, inventory

How the agent gets to know a program it did not write, decides whether it fits (CNV-11) and writes
`records/conversion/inventory.md` (CNV-02). The rules are in [rules-conversion.md](rules-conversion.md); this is the
way to apply them.

## 1. Where the program lies

| What the user brings | Where it goes for reading |
| --- | --- |
| a local repository or folder | way B: a copy in `inbox/<program>/`; way A: read in place, or a clone in `inbox/<program>/` while the conversation is still in the fresh copy |
| a URL of a repository | `git clone -- <url> inbox/<program>` |
| an archive, a download, loose files | unpacked into `inbox/<program>/`; never started on the host |
| screenshots, manuals, exports, sample data | `inbox/`, each listed in `records/inbox-index.md` (PLN-15) |

`inbox/` is ignored by Git and never in the image. The program there is the reference: the agent reads it and records
its behavior, it never edits it.

## 2. Reading in four passes

Read from the outside in, and write down only what was seen. Unknown is written as "not determined", never guessed.

1. **The map, without contents.** Every file and folder, without `node_modules`, `.git`, `dist`, `build`,
   `__pycache__`, `.venv`, `vendor`, `coverage`:

   ```bash
   find inbox/<program> -type f -not -path '*/node_modules/*' -not -path '*/.git/*' -not -path '*/dist/*' \
     -not -path '*/build/*' -not -path '*/__pycache__/*' -not -path '*/.venv/*' -not -path '*/vendor/*' | sort
   ```

   From names alone: the languages (`pyproject.toml`, `requirements*.txt`, `package.json`, `go.mod`, `Cargo.toml`,
   `pom.xml`, `composer.json`, `Gemfile`, `*.csproj`), the frameworks (`manage.py`, `next.config.*`, `vite.config.*`,
   `angular.json`), the structure (folders per feature or per kind: `models/`, `views/`, `services/`, or one flat
   `src/`), the data (`migrations/`, `alembic/`, `prisma/`, `*.sql`, `*.db`).
2. **The anchor files, in full.** Manifests and lock files (the dependency part), `README`, `Dockerfile`, Compose
   files, CI workflows, hooks, `.gitignore`, lint and format configuration, `.env.example`, the entry points, the
   largest route or controller files, the schema and model files. The README may be outdated: compare it with the code
   and note each difference.
3. **Samples per folder kind.** Two or three typical files per kind (views, services, components, jobs, tests,
   migrations): naming, error handling, how data is read and written, how the interface talks to the server.
4. **The summary** before writing: stack, structure, entry points, every function the program offers, data and where
   it lives, integrations, what remains unclear.

**Size decides the depth.** Up to about 200 files every anchor file and two to three samples per kind; above that the
critical paths first (manifest, entry points, schema, the main routes) and one sample per kind. A partly read program
says so in the inventory: "sampled 120 of 640 files; not read: …". The functions are listed completely all the same:
routes, commands, menu entries and jobs are found by search, not by reading every file.

**Never read a secret.** `.env`, `*.pem`, `*.key`, `*.p12`, `credentials*`, `secrets*`, files in `certs/` or `keys/`
are noted by name and kind only. Whether one is tracked by Git matters (CNV-07):

```bash
git -C inbox/<program> ls-files | grep -E '(^|/)\.env($|\.)|\.pem$|\.key$|\.p12$|credentials|secrets'
```

## 3. The suitability check (CNV-11)

| Constraint | Look for | Does not fit when |
| --- | --- | --- |
| Python program in a Linux container | what the program does at its core: data, files, network, computation | it is a kernel driver, a system service of the host, or binaries that run only on Windows or macOS |
| CPU only (CTR-09) | CUDA, ROCm, Metal, `torch` with GPU builds, GPU-only models | the work cannot be done on a CPU in useful time |
| non-root, read-only program files (CTR-07, SEC-10) | writes next to its own code, needs of root, devices, privileged mode | it needs root, a privileged container or raw devices to do its job |
| web interface, CLI and HTTP API (UI-01) | how users work with it today | its whole value lies in a native desktop or mobile experience that a web interface cannot give |
| licenses (LIC-02, PRI-08) | the program's license, its dependencies' licenses | a part it cannot do without is unlicensed or of a class LIC-02 forbids, and no replacement exists |

Writes next to its code, a missing web interface, a native desktop interface that a web interface can replace, or
another language are no reason to decline: they are deviations the rebuild removes. When in doubt, test the one
question in the playground before deciding (PLN-20, with consent), and write the evidence into the inventory.

The answer to the user is short and honest: "This program fits Aquarium: …" or "Aquarium is the wrong template for
this program, because …", with the concrete reasons. A verdict of "not suitable" ends the conversion; nothing else is
started.

## 4. Origin and stack proximity

**Origin tool.** Only what the repository shows: a `.replit` or `replit.nix` file, a `.bolt/` folder, a
`lovable-tagger` dependency, a README or first commit that names the builder, generated-by comments. Nothing found:
"hand-written or not determinable". No percentages, no guessing from style, no detection code.

**Proximity**, which decides the rebuild spectrum:

| Part | Close | Further | Far |
| --- | --- | --- | --- |
| backend | Python in modules with separated domain logic: adapted into Aquarium modules | Python without structure: the domain logic is extracted and rebuilt in modules | another language or system: rebuilt in Python from its observed behavior |
| frontend | built on Tabler: moved onto the template's components and `ui.json` | another web interface: rebuilt with Vue, BootstrapVueNext and Tabler's Sass | no web interface: a new one, designed in the design phase (PLN-16) |

## 5. The seven pitfalls

Each is checked in every conversion, whatever the origin; every hit goes into the inventory with file and line, and
into the deviation report with its fix. The searches are starting points, not proof: read each hit.

| # | Pitfall | What to read after the search |
| --- | --- | --- |
| 1 | secrets in variables the browser sees | every hit: is the value a secret? It moves to the server (SEC-05) |
| 2 | server keys in client code | every hit: which service, which rights the key has |
| 3 | mixed lock files or package managers | which one the program really uses; both go, `uv.lock` and `frontend/package-lock.json` replace them |
| 4 | fixed ports, hosts, absolute paths, writes into the code folder | also every file the program writes next to its own code (`__file__`, `os.getcwd()`) |
| 5 | missing protection | each route and handler: who may call it, and is it checked on the server? |
| 6 | the browser talks to the database or a service directly; business state in the browser | what the browser keeps that belongs to the program |
| 7 | CDN scripts, remote fonts, inline code | also inline `<script>` and `<style>` blocks in the HTML |

```bash
P=inbox/<program>; X='--exclude-dir=node_modules --exclude-dir=.git --exclude-dir=dist'
grep -rnE $X '(VITE|NEXT_PUBLIC|REACT_APP|NUXT_PUBLIC)_[A-Z0-9_]*(KEY|SECRET|TOKEN|PASSWORD)' "$P"     # 1
grep -rnE $X 'service_role|serviceAccount|firebase-admin|sk_live_|AKIA[0-9A-Z]{16}' "$P"                # 2
find "$P" -maxdepth 3 \( -name package-lock.json -o -name yarn.lock -o -name pnpm-lock.yaml \
  -o -name bun.lockb -o -name poetry.lock -o -name Pipfile.lock -o -name 'requirements*.txt' \) -print   # 3
grep -rnE $X 'localhost:[0-9]+|127\.0\.0\.1|0\.0\.0\.0:|/home/|/Users/|[A-Z]:\\' "$P"                 # 4
grep -rnE $X 'ALLOWED_HOSTS *= *\[.\*.\]|verify *= *False|csrf_exempt|allow_origins=\[.\*.\]' "$P"     # 5
grep -rnE $X 'createClient\(|supabase\.from\(|firestore|localStorage\.setItem|indexedDB' "$P"          # 6
grep -rnE $X '<script[^>]+src="https?://|fonts\.googleapis|cdn\.jsdelivr|unpkg\.com|cdnjs' "$P"        # 7
```

**Secrets** in files and history, with the gitleaks of the dev container, the values redacted:

```bash
scripts/dev gitleaks dir --redact --no-banner inbox/<program>
scripts/dev gitleaks git --redact --no-banner inbox/<program>      # when it has a history
```

A hit is recorded by place and kind ("an API key of the payment service in `src/config.ts`, commit `a1b2c3d`"),
never by value. A secret in a history that was ever pushed is told to the user at once: it must be revoked or changed
where it was issued (CNV-07).

## 6. Running the old program

Running shows what reading misses: messages, defaults, the real screens. It is optional and needs the user's consent
each time before plan approval (CNV-02).

- **Where:** in a throwaway container from the official image of its language, the program folder mounted read-only
  or copied in, or in the playground for Python (PLN-20). Never on the host, never with the user's real secrets, never
  against the only copy of real data.
- **Installing:** its dependencies inside that container only, by PRI-15: the ladder first, then the user's consent.
- **Afterward:** the container is removed; nothing of it stays in the project except the records and screenshots.

## 7. Screens

Every screen of an existing interface is captured into `records/conversion/screens/` before anything is rebuilt: the
reference for the look (CNV-05).

- **Name each file as its rebuilt view will be named** (`invoices.png`, `invoice-detail.png`): `scripts/convert
  screens` pairs old and new by file name.
- One state per file; a screen with important states gets one file each (`invoices-empty.png`,
  `invoices-error.png`).
- Same width as the rebuilt screenshots will have, light theme, no personal data on screen (sample data or blurred).
- Is the old program not runnable: ask the user for screenshots into `inbox/`, and rename them.
- A program without a web interface has no screens; its CLI output or windows are described in words instead.

## 8. Dependencies and licenses

From the manifests and lock files: every direct dependency with version and license; bundled or called programs
(`subprocess`, shell scripts, binaries in the repository) with theirs. The license comes from the package metadata, the
`LICENSE` file of the source, or the registry page; not found: "unclear", and the agent advises against publishing
until it is resolved (PRI-08). Copyleft classes are marked for the decision of CNV-08 and LIC-02. The program's own license and every
copyright line in it are recorded as they are.

## 9. Writing the inventory

- One fact per line with where it was seen: `[seen in: app/routes/orders.py]`.
- Sections 1 to 3 have no placeholder left when the inventory is done; `scripts/convert check` refuses otherwise. A
  section that does not apply says so ("no Git history: loose files").
- The functions are the heart of it: every route, command, menu entry, job, import and export, notification, and the
  behavior found only in the code (a default, a rounding, a silent retry). They feed the deviation report.
- Written in the working language; never a secret value; personal data from screenshots or samples removed.
- The inventory changes when something new turns up later; the deviation report follows it.

> **File:** `.agents/skills/aquarium-conversion/references/guide-characterization.md`

# Characterization tests, screens, and rebuilding a module

How the old program's behavior and look are pinned down before anything changes (CNV-05), and how a module is rebuilt
so that they stay what the user approved. The rules are in [rules-conversion.md](rules-conversion.md); test levels and
gates in `aquarium-testing`.

## 1. What a characterization test is

It records what the program does today, right or wrong, so that the rebuild can prove it does the same. It is not a
specification: whether a behavior stays is the user's decision in the deviation report. A recorded behavior the
user wants changed is changed on purpose, in its own plan item, never by accident.

## 2. Choosing the cases

Per function of the deviation report, the cases that show what it does:

- **Typical:** the inputs the users really give, from the old tests, the manual, sample data, the screens.
- **Edges:** empty, one, many; the largest allowed; zero and negative numbers; rounding; dates across a month, a year
  and a change of daylight saving time; time zones; non-ASCII names; duplicates; missing optional fields.
- **Refusals:** invalid input, missing rights, a missing file, a service that does not answer: the message and the
  exit code or status.
- **Effects:** what it writes: rows in its database, files, messages to other services, the order of all of these.

A case that shows a likely bug is recorded as it is and marked: `"suspected_bug": "rounds half down"`. The user
decides in the report whether it stays.

## 3. Recording

The old program runs in its throwaway container or in the playground (CNV-02, PRI-15), never on the host; for way A
from the repository as it is before the module's rebuild, for way B from `inbox/<program>/`. A small recorder feeds
each case to it through the way users reach it (its CLI, its HTTP routes, a function call for a library) and writes
one file per case:

```json
{
  "function": "invoice-total",
  "case": "rounding-half-cent",
  "given": {"invoice": "2026-0042", "items": [{"net": "10.005", "rate": "0.19"}]},
  "call": "GET /invoices/2026-0042",
  "output": {"total": "11.91"},
  "exit_code": 0,
  "effects": {"rows": {"invoice": 1, "item": 1}},
  "normalized": ["created_at", "id"],
  "suspected_bug": null
}
```

`given` is the state before the call, `call` how the old program was reached, `output` and `effects` what it did.

- **Where:** `tests/characterization/<module>/<function>--<case>.json`, data only; the folder belongs to `[project].files`
  in `config/build/blocks.toml` like the module's tests (BLK-03).
- **Normalize** what changes from run to run (time stamps, generated IDs, order without meaning, temporary paths)
  before writing, and name each normalized field in the file; the test normalizes the same way.
- **Data:** synthetic, or an anonymized copy; never the users' real data, never a secret (SEC-06).
- **The recorder** is a throwaway tool: it lives in `playground/` or the throwaway container and goes when the
  recording is done (PLN-20). The recordings are committed; the recorder is not.

A program in another language is recorded the same way: through its interface, not its code. Reverse engineering
records what can be observed safely; what cannot be observed is a question to the user, not a guess.

## 4. Checking the new program against them

The new program's test reads the recorded cases of its module and runs each through the new command, at the
integration level with the fixtures `cli(...)` and `web()` (`aquarium-testing`):

```python
CASES = sorted(Path("tests/characterization/invoices").glob("invoice-total--*.json"))


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_the_total_is_the_old_programs(path: Path, cli: Callable[..., Run]) -> None:
    case = json.loads(path.read_text(encoding="utf-8"))
    given = case["given"]
    assert cli("new", "invoice", given["invoice"]).code == ExitCode.SUCCESS
    for item in given["items"]:  # the state before, made with the new program's commands
        cli("new", "item", "--invoice", given["invoice"], "--net", item["net"], "--rate", item["rate"])
    run = cli("type", "invoice", given["invoice"], "--json")
    assert run.code == case["exit_code"], run.stderr
    assert json.loads(run.stdout)["total"] == case["output"]["total"]
```

- File: `tests/integration/test_<module>_characterization.py`, one per module; the mapping from the old way of calling
  to the new commands lives in the test, the recording stays as it was taken. Normalized fields are left out of the
  comparison or normalized the same way.
- Before the module exists the test is red: it is the first test of the module's milestone.
- A behavior the user decided to change: the case file and its test change in the same step, the commit and the test
  name the acceptance criterion ID. A case is never deleted to make a test pass.
- The characterization tests run in the gates like all tests, in `check` when a change can reach them; they stay after
  the conversion as the guard of the approved behavior.

## 5. The look

1. **Before:** the reference screenshots in `records/conversion/screens/`, named as the rebuilt views will be (see
   [guide-assessment.md](guide-assessment.md) §7).
2. **The tokens:** colors, fonts, spacing, radius, sidebar and header of the old interface go into
   `config/frontend/ui.json`, as for a finished design in the design phase (PLN-16, UI-11); the contrast check of
   `ui.json` must pass (UI-14), so a color too weak becomes the nearest one that passes.
3. **After each rebuilt view:** a screenshot of the same screen, same width, same state, light theme, with the same
   sample data, captured with Playwright against the development program (a throwaway browser test that writes into
   `records/conversion/rebuilt/`, not committed as a test).
4. **Side by side:**

   ```bash
   scripts/convert screens --old records/conversion/screens --new records/conversion/rebuilt \
     --out records/conversion/comparison
   ```

   It writes `<screen>-compare.png` for each pair and `comparison.md`, and lists screens missing on either side.
5. **Together with the user:** each pair is looked at, not measured pixel by pixel. A difference the rules force
   (Tabler's frame, Lucide instead of another icon set, a contrast) goes into section 6 of the deviation report with
   its rule; any other difference is fixed or approved by the user.

The permanent screenshot tests of the program (`tests/browser/test_screens.py`) are separate: they guard the new look
after the conversion, against references of the new program.

## 6. Rebuilding a module step by step

One module per milestone (or several small ones), in the order of the plan:

1. **Its characterization cases** recorded and committed; its characterization test written, red.
2. **Test first** per acceptance criterion, then the use case, the catalog command, the view, by the area skills;
   one commit per step, each step builds and passes the gates.
3. **No new function in a conversion step.** A change of behavior the user approved is its own step with its test;
   a new wish goes into the inbox and the plan (PLN-18), not into the rebuild.
4. **Green:** the characterization test, the new tests, the screens compared and approved.
5. **The old part goes** in the same milestone: in way A the module's old code, its old tests once covered (CNV-09),
   its old configuration; in way B nothing of it was copied. At the end of a milestone no function runs on two paths.
6. **Its data:** once the module owns its tables, the import of the old data is built and tested on copies
   ([guide-data-migration.md](guide-data-migration.md)).

Structure changes and behavior changes never share a step: a step that moves code proves with the same tests before
and after that nothing changed; a step that changes behavior changes its tests first.

> **File:** `.agents/skills/aquarium-conversion/references/guide-data-migration.md`

# Moving the users' data into the converted program

How the data of the old program reaches the new one without loss (CNV-10): where it goes, how the import is built and
tested, how the result is verified, and how the switch happens with a way back. The rules are in
[rules-conversion.md](rules-conversion.md); tables, migrations and files in `aquarium-data`.

## 1. Where each kind of data goes

| The old program keeps | In Aquarium |
| --- | --- |
| its own information (records, lists, settings users made) | tables in `program.sqlite`, documents, or settings: the program's data on `/config` (DAT-01) |
| files users uploaded or the program produced | a folder on `/data` through the file gateway, or left in place as an external path |
| a database the user also uses elsewhere | left in place as working data through the block `external-db` (PostgreSQL, MariaDB, MySQL, a SQLite file); another system migrates |
| accounts and roles | Django's accounts and the program's roles; see §5 |
| logs and caches | not migrated; logs stay with the old deployment as long as the user wants them |

What goes where is part of the deviation report and the plan; the user approves it with `migration`.

## 2. The import

The migration is a function of the new program, not a one-off script: users of the old program who install the new
one need it too.

- **A catalog command** `import <object>` per kind of data, a job, reading the old data from a folder on `/data` or an
  upload through `transfer`; its use case reads through a port, so its tests use a fake source (`aquarium-backend`).
- **Repeatable:** running it twice changes nothing the second time; each imported record keeps the old key it is
  found by (the old ID, or a natural key the users know, such as an invoice number), and an existing one is updated
  or skipped, never doubled.
- **Observable:** it ends with a report of what was read, imported, updated, skipped and refused, each refusal with
  the record and the reason; a partial failure leaves a state that a second run completes.
- **Safe:** it runs with the protection of DAT-12 (the copies of the originals, the undo log) and after a backup; a
  dry run shows what it would do (UI-07).
- **Formats:** the old export or database is read as it is; the mapping of old fields to new ones is written once,
  in the adapter, with a test per rule (a renamed field, a split field, a unit changed, an empty value).

## 3. Building and testing it

1. **Copy first.** The old data and the old deployment's volumes are copied, and the copy is verified (sizes, counts,
   checksums) before anything else; the original is not touched again.
2. **Samples for the tests:** small synthetic or anonymized extracts in `tests/`, covering every case the mapping
   handles, also the broken ones the old data really contains (empty fields, wrong dates, duplicates).
3. **A rehearsal on a full copy,** in the development environment, never on the only copy (DAT-12); the import
   report and the checks of §4 are read with the user.
4. **Only then the real run,** at the switch (§6).

A copy of real data used for the rehearsal stays outside Git, on the development volumes, and is deleted after the
switch, with the user's yes.

## 4. Verifying

- **Counts** per kind of data: old against new, with every difference explained by the import report.
- **Sums and checksums:** amounts summed per account or period, files compared by SHA-256.
- **Samples:** a handful of records the user knows, looked at in the new interface together.
- **The characterization tests** still pass, and the cases recorded from the old program give the same results when
  run against the imported data.

The result goes into `records/conversion/` as a short migration record: the date, the counts, the differences and
their reasons.

## 5. Accounts

Names, e-mail addresses and roles move. Passwords move only as hashes the new program can check; otherwise every user
sets a new password at the first sign-in, and the user of the conversion decides which way. A password never passes
through the import in plain text, and a secret of the old program (an API key, a token) is never imported: it is set
up again as a Docker secret (SEC-05).

## 6. The switch and the way back

1. The new program runs on its own volumes next to the old one, with the rehearsed data, until the user is satisfied.
2. **At the switch:** the old program stops taking writes; the last copy is made and verified; the import runs; the
   checks of §4 pass; the new program takes over.
3. **The way back:** the old deployment is not removed and its data is not changed; until the user accepts the new
   program, going back means starting the old deployment with its data again.
4. The old deployment is removed only on the user's word (W1).

With the scope "single modules", each module's data switches with its module: from its switch on, only the new
program writes that data. With a trial scope the migration is planned and tested but runs only with the first real
version.

## 7. Documentation

`docs/installation.md` gets a section "Update from <old program>": what to copy, the import commands in order, the
checks, and the way back (CNV-10). The import commands appear in `docs/cli.md` like every command.

> **File:** `.agents/skills/aquarium-conversion/references/guide-deviation.md`

# The deviation report, the old parts in Aquarium, and the plan

How the inventory becomes `records/conversion/deviation-report.md` (CNV-03), where each part of an old program goes in
Aquarium, what happens to old tools and CI (CNV-09), and how the conversion is cut into milestones (CNV-04). The rules
are in [rules-conversion.md](rules-conversion.md).

## 1. Writing the report

Work from the inventory, section by section of the template `conversion-deviation-report.md`:

1. **Commitment:** the rebuild spectrum from the inventory; the sentence that every rule applies in full stays as it
   is.
2. **Rule areas:** one row each. "Complies" only when the old part already meets every rule of the area and stays
   unchanged; a part that needs any change "deviates". The Aquarium means are named concretely (`outgoing`, a
   `schedulable` command, `settings.xml`), the effort as small (within one step), medium (one milestone) or large
   (several milestones), the rule IDs those of the area.
3. **Functions:** one row per function of the inventory, also behavior found only in the code. Target: the module,
   the command (`verb object`), the view. Decision: keep or drop, the user's. A behavior that looks like a bug (a
   wrong rounding, a silent data loss) gets its own row with the question "keep as it is, or fix?"; the answer becomes
   a plan item, never an assumption.
4. **Pitfalls:** each hit of the inventory with its fix and how it is proven fixed (a gate, a test).
5. **Overlapping files** (way A): from the output of `prepare`; filled in the setup step.
6. **Look:** each screen and element whose look cannot stay, the nearest allowed solution, the rule that forces it.
7. **Rule deviations** the user asks for: only real ones (PRI-05, PRI-06), never a package tool (STK-05).
8. **Approval:** filled only when the user approves.

**Presenting it.** The user gets a short summary in the working language, not the whole file: what stays, what is
rebuilt, the effort in milestones, and the decisions that are theirs: every dropped function, every visible change,
every question about a likely bug, every license question. Approval is explicit ("yes, approved"); then the `Status`
line becomes `Status: approved on YYYY-MM-DD by <name>`. A later change of the report is approved again.

## 2. Where the old parts go

What the old program does stays; how it does it becomes Aquarium's way. The area skill knows the details.

| The old program has | In Aquarium | Skill |
| --- | --- | --- |
| routes or controllers with business logic (Flask, FastAPI, Express, Django views, PHP pages) | a use case per function and its catalog command; the HTTP API `/api/v1/` follows from the catalog | `aquarium-backend` |
| a CLI (argparse, click, Typer, shell scripts) | catalog commands with the fixed verbs; `myprog <verb> <object>` | `aquarium-backend` |
| background work (Celery, RQ, threads, `asyncio` tasks) | a job on the one queue, or a task with items | `aquarium-backend` |
| timed work (cron on the host, APScheduler, Celery beat, a loop with `sleep`) | a `schedulable` command; the user makes the schedule | `aquarium-backend` |
| calls to other services (requests, httpx, SDKs over HTTP) | `outgoing` with a connection set up in the app | `aquarium-backend` |
| e-mail, chat or push notifications | Apprise in `platform/notify.py`, the service the user's | `aquarium-backend` |
| calls of other programs (`subprocess`, shell-outs) | the tool runner `platform/tools.py`, one wrapper per tool | `aquarium-backend` |
| uploads and downloads | the module `transfer` with `UploadZone`, `DownloadButton`, `ExportButton` | `aquarium-backend` |
| `.env`, `os.environ`, config constants, a settings library | settings in `config/settings/settings.xml`, developer values in `config/backend/app_config.yaml`, secrets as Docker secrets | `aquarium-backend`, `aquarium-security` |
| its own users, passwords, JWT, an auth service | Django's accounts, roles and sessions; two-factor as a block | `aquarium-security` |
| tokens for other programs, a public API | the block `external-access`; old URLs become `/api/v1/…`, a visible change for API users | `aquarium-external-access` |
| its own database (PostgreSQL, MySQL, MongoDB, SQLite) for the program's information | tables in `program.sqlite`, documents, or reference data; the data migrates (CNV-10) | `aquarium-data` |
| a database the user keeps for other programs too | working data outside through the block `external-db` (PostgreSQL, MariaDB, MySQL, a SQLite file); another system migrates | `aquarium-data` |
| JSON or pickle files, shelve, files written next to the code | tables or documents for program data; files on `/data` through the file gateway | `aquarium-data` |
| Redis or memcached as a cache | Halo through Django's cache framework | `aquarium-data` |
| `print`, ad-hoc logging, log files | `logging` with the module's events in logfmt; the event table | `aquarium-operations` |
| several containers (web, worker, cache, database) | one container; `serve` supervises web server and worker | `aquarium-container` |
| React, Angular, Svelte, jQuery, server-rendered pages | the Vue 3 app; server pages only for errors and maintenance | `aquarium-frontend` |
| `fetch`, axios, React Query, Redux, Zustand, Vuex | Pinia Colada over the generated client; Pinia only for interface state | `aquarium-frontend` |
| WebSockets, Server-Sent Events | polling with `after` and ETag | `aquarium-frontend` |
| i18next, vue-i18n, texts in the code | i18n JSON and `t()` | `aquarium-frontend` |
| Tailwind, MUI, Bootstrap's JavaScript, custom CSS, an icon font | Tabler's Sass with tokens from `ui.json`, BootstrapVueNext, the template's components, Lucide | `aquarium-ui` |
| Chart.js, Recharts, D3 charts | Apache ECharts | `aquarium-ui` |
| pip, Poetry, Pipenv, yarn, pnpm, bun | uv and npm with their lock files | `aquarium-stack` |

Before a function is rebuilt, the agent checks whether Aquarium already does it: accounts, roles, settings, jobs,
schedules, backup, `transfer`, `outgoing`, audit, logging, CLI, API, MCP and the interface frame are never written a
second time (STK-01, STK-05). Only what remains is a new module (ARC-02 to ARC-05, ARC-13) or, beyond the package,
an extension by STK-06 with an ADR.

## 3. Old tools and CI (CNV-09)

| The old tool | What happens |
| --- | --- |
| flake8, pylint, black, isort, autopep8 | ruff and mypy replace them (`aquarium-code-quality`) |
| ESLint and Prettier configurations, stylelint rules of its own | Aquarium's Biome, ESLint and stylelint configuration |
| webpack, Parcel, Create React App, Gulp | Vite in `frontend/` |
| unittest, nose, Jest, Cypress, Selenium | pytest, Vitest, Playwright; the old tests run until their cases are covered (§5) |
| Makefile, task runners, shell scripts for the build | `scripts/`, `scripts/dev` and `scripts/gates` |
| the old CI (GitHub Actions, GitLab CI, Jenkins) | Aquarium's CI (REL-06); a job without counterpart (an upload to a service the user needs) only by STK-06 |
| a tool without overlap that a kept function needs | kept or added by STK-06: purpose, license, ADR, in the plan |

Old configuration values (in `.ini`, `.env`, YAML, JSON) move into Aquarium's formats (FMT); a value the users of the
old program set becomes a setting, carried over by the migration (CNV-10).

## 4. The plan of a conversion (CNV-04)

The planning of a new program with these additions:

- The discovery is the inventory; the requirements contain every function the report keeps, each with its acceptance
  criteria, written from the user's view, not copied from the old code.
- `conversion_path` and `migration` are among the mandatory items; `migration` is answered by the approved report
  and the migration path.
- The milestones, in this order: the setup step (CNV-06); then the modules, in the order in which the modules depend on
  each other's data, each one rebuilding its functions with their characterization tests green; the data migration once
  the modules that own the data exist (CNV-10); the closing milestone (FIN-01).
- **Scope "single modules"** (PLN-19): each converted module takes over its functions and their data completely; the
  old program stops offering them when the user switches; a piece of data is written by only one of the two programs
  at a time.
- **Extending:** the conversion milestones first, the extension in its own milestone after them.

## 5. Old tests

The old tests stay runnable in the dev container (or in their throwaway container for another language) while they
still prove something the new tests do not. A module's milestone converts or removes the old tests of that module once
its characterization and unit tests cover their cases; the commit names which old tests it retires and why. No old
test is deleted while it is the only proof of a behavior.

> **File:** `.agents/skills/aquarium-conversion/references/guide-ways.md`

# The two ways, the setup step, history and licenses

How a conversion runs in practice once the program fits: choosing the way (CNV-01), moving the work into an existing
repository, the setup step with its overlapping files (CNV-06), branches and history (CNV-07), and the licenses of
existing code (CNV-08). The rules are in [rules-conversion.md](rules-conversion.md).

## 1. Choosing the way

| The material | Recommend | Why |
| --- | --- | --- |
| a Python repository with Git, the complete source and its history | A | the history explains the code; remote, issues and contributors stay connected |
| the same, but the user wants a clean new repository | B | the user's preference; the old repository stays as it is |
| a repository in another language, also with history | B, always | its history is not the history of the Python program; the code is only the reference |
| loose files, a download, a ZIP, an export of an AI builder without its history | B | nothing to keep |
| an incomplete or partial program, parts of several | B | the template is the cleaner start |
| a program known only from its behavior (reverse engineering) | B, always | there is no source to keep |

The question to the user names the recommendation with its reason in one sentence and the other way as the
alternative. Their answer goes into `conversion_path` (PLN-05).

## 2. Way A step by step

The conversation starts in a fresh copy of the template; the existing repository lies elsewhere.

1. **Check the repository:** its path, `git status` clean (otherwise the user commits or stashes first), the default
   branch, the remotes and whether it is on GitHub. Remotes that do not belong to the user are named and asked about.
2. **Where the work goes:** on GitHub a new branch (for example `aquarium-conversion`; from M1 on the milestone
   branches of GIT-03), otherwise the default branch (GIT-02).
3. **Move the planning,** from the fresh copy, first as a dry run:

   ```bash
   scripts/convert prepare --template-owned-only --from . --target <repo> --ai-tools <tools> --dry-run
   scripts/convert prepare --template-owned-only --from . --target <repo> --ai-tools <tools>
   ```

   It copies the skills, `AGENTS.md`, the pointer files of the chosen AI tools and `records/` (never over an
   existing file, never through a link), writes `[standards]` into `config/build/targets.toml` and creates
   `records/conversion/inventory.md`, `deviation-report.md` and `screens/`. It lists the files it left untouched.
4. **A file the repository already had** (an `AGENTS.md`, a `CLAUDE.md`, a `records/`): `prepare` lists it as an
   overlap. Its content is merged now, by hand: the project's own instructions go into the project-owned sections of
   `AGENTS.md`, so that the next session loads Aquarium first.
5. **Commit** in the repository: `chore: add Aquarium planning files`.
6. **Hand over:** the user opens the AI tool in the repository; the next session starts there with the skills and the
   planning so far. The fresh copy stays: the setup step needs it.

The rest of the planning (inventory, report, plan) happens in the repository.

## 3. Way B step by step

1. The program goes into `inbox/<program>/`, listed in `records/inbox-index.md` as the reference of the conversion.
2. `records/conversion/` is created from the two templates (`aquarium-main/assets/templates/conversion-*.md`) with a
   `screens/` folder.
3. Planning, setup and the rebuild run in the template copy as for a new program, with the conversion's additions.
4. Code of the old program comes over only function by function, in the milestone that rebuilds it, and only where
   the deviation report says it complies; everything else is rewritten. A whole folder is never copied into `src/`.
5. The reference stays in `inbox/` until the closing milestone; deleting it then is the user's decision (W1).

## 4. The setup step of a conversion (CNV-06)

**Way A:**

```bash
# from the fresh copy of the template
scripts/convert prepare --from . --target <repo> --ai-tools <tools> --dry-run
scripts/convert prepare --from . --target <repo> --ai-tools <tools>
# then in the repository
scripts/convert check --way a --plan records/plan.md
```

The full `prepare` copies the whole template tree of the version `[standards]` names, without the template-only
files; another version is refused. If the fresh copy was deleted, clone the template at that version's tag again. Then
`scripts/setup apply` runs as usual, with `--version <X.Y.Z>` when the program keeps its existing version instead of
`0.0.0` (REL-08). `apply` writes `README.md` and `LICENSE` anew and removes the pointer files of AI tools that are
not named, whether they came with `prepare` or belonged to the program. Before the commit: `git diff --stat`, then
`git show HEAD:<file>` for every file of the program that `apply` changed or removed, and merge it by §5 and §7;
a pointer file of a tool the user still uses comes back as it was.

**Way B:** `scripts/setup check` and `scripts/convert check --way b --plan records/plan.md`, then the setup step of
SET-01.

`check` names what is missing: `[standards]`, the skills' checksums, a remote to the template, the history (way A),
the inventory's verdict and open placeholders in its sections 1 to 3, the report's `Status: approved on … by …`,
`conversion_path`, `migration` and a `start_kind` of conversion or extension.

## 5. Files on both sides

`prepare` never overwrites; every file the repository already has is listed and merged by hand in the setup step. The
program's content stays; it moves into the Aquarium structure. Each merge is listed in section 5 of the deviation
report.

| File | How to merge |
| --- | --- |
| `README.md` | the project README of Aquarium (DOC-04) with the program's own description, install notes rewritten for the image |
| `LICENSE` | by CNV-08 (§7): the program's license with every existing copyright line and the owner's line; the Aquarium notice stays in `THIRD_PARTY_NOTICES.md` |
| `config/build/targets.toml` | the first `prepare` wrote it with `[standards]` only, so the full `prepare` lists it; it is replaced by the template's file from the fresh copy, whose `[standards]` names the same version |
| `.gitignore` | Aquarium's entries plus the program's that still apply; entries for removed tools go |
| `pyproject.toml` | Aquarium's file; the program's name, version, description and the dependencies the report keeps move in, added with `uv add` (FMT-14) |
| `requirements*.txt`, `setup.py`, `setup.cfg`, `Pipfile` | their dependencies checked against the package (STK-01) and added with `uv add` where kept; the files go |
| `Dockerfile`, Compose files | Aquarium's; ports, volumes and settings of the old ones become settings, `/config` and `/data` (CTR-13); the old files go |
| CI workflows | Aquarium's workflows; a job without counterpart only by STK-06 (CNV-09) |
| `AGENTS.md`, `CLAUDE.md`, other agent files | Aquarium's files; the project's own instructions into the project-owned sections of `AGENTS.md` |
| `tests/` | the old tests stay runnable until the characterization and new tests cover them (CNV-09) |
| a package folder `app` | the program's package is renamed or moved into the modules of `src/app/` in its milestone; never mixed with Aquarium's `app` |

## 6. Branches and history (CNV-07)

- **Open branches:** in the inventory, each one with its last commit and what it holds; the user decides: merge
  before the conversion, keep, or delete (W1). Nothing is deleted on the agent's own decision.
- **The history stays:** no rebase of published commits, no rewrite, no force push (AUT-08). From the setup step on, one
  commit per step and a version per milestone; with GitHub milestone branches and merges (GIT-02, GIT-07).
- **A secret in the history:** the user hears at once which secret, where, and that it must be revoked or changed at
  its source; removing it from the files does not remove it from the history.
- **Publishing later:** a history that was already public stays as it is. A history never published that holds
  secrets, a file over 100 MiB, or anything the user does not want public is not published in full; the fresh start of
  FIN-10 is offered for the upload.
- **Default branch:** the rules' `main` means the repository's default branch; renaming it is offered as a preference,
  on GitHub only with permission (W4).

## 7. Licenses of existing code (CNV-08)

| The existing code | What the agent does |
| --- | --- |
| written only by the user | asks whether it goes under the license chosen for the program (LIC-01); the user's copyright line covers the original years |
| with contributions from others | lists the contributors (`git shortlog -sne`); their parts keep their license until they agree |
| contains permissive third-party code (MIT, BSD, Apache-2.0) | keeps its notices in the code and in `THIRD_PARTY_NOTICES.md` |
| the program is GPL or AGPL and stays so | `LICENSE` keeps that license with every existing copyright line and the owner's; an ordinary choice of LIC-01, no deviation and no ADR |
| embeds copyleft code (GPL, LGPL, MPL, AGPL) | replace it, call it as a separate program (LIC-03), or the user decides (W3) |
| has code without a license or with an unclear one | advises against publishing until it is resolved or replaced; the user decides (PRI-08) |

A copyright or license notice is never removed, also not in a file that is rewritten: a rewritten file that keeps
substantial old code keeps its notice.

---

# Skill: aquarium-setup
> **When to use:** The setup step M1-S1 that turns the template into the user's project: the start check, scripts/setup check and apply from the approved plan with its flags, report and leftovers, pruning blocks, template-only files, pointer files and interface languages, decoupling toolchain and base images per Git variant, LICENSE and copyright line, the program name and the ASCII banner, the deployment files, the documentation skeleton, AGENTS.md and records/, the gates and the one setup commit. Use when: the plan is approved and M1-S1 starts; running scripts/setup or scripts/prune for the setup; a setup step stopped halfway or ended red; drawing the banner; the program is renamed; another machine of a local project needs its kept images. Not for: planning and the mandatory items (aquarium-planning); what differs in a conversion's setup step (aquarium-conversion; load both); removing or restoring a block later (aquarium-architecture); deployment files in detail (aquarium-container); later steps (aquarium-workflow).
> **Files:** `SKILL.md`, `references/rules-setup-milestone.md`, `references/guide-apply.md`, `references/guide-decoupling.md`, `references/guide-finishing.md`

> **File:** `.agents/skills/aquarium-setup/SKILL.md`

# aquarium-setup

The first step of every project, M1-S1: the approved plan turns the template into the user's program, in one planned
pass, ending green in one commit. Three things matter most:

1. **The plan decides, nothing is guessed.** Every value the setup writes comes from the approved plan or from the
   user: the blocks to prune, the name, the owner, the license, the variant, the languages. A value the plan does not
   hold is asked, never inferred from the Git author or a likely default (SET-09, PLN-05).
2. **The script first, by hand only what it lists.** `scripts/setup apply` prunes, decouples and writes in one
   repeatable pass; its `next:` lines are the agent's list. Blocks are never removed by hand, a leftover is never
   ignored (SET-03).
3. **Every layer says the same, and the end is proven.** The name, the license and the languages are written in many
   files; each part ends with a search that finds no old value. The step ends with the gates green, one commit and a
   report that names what was not verified (SET-13).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The plan and its mandatory items are in `aquarium-planning`; the blocks in
`aquarium-architecture`; the deployment files in `aquarium-container`; versions and the toolchain in the release in
`aquarium-release`; a conversion's differences in `aquarium-conversion`.

## 1. When a task touches the setup

| The situation | What to do | Section |
| --- | --- | --- |
| the plan is approved; M1-S1 begins | the flow, from the start check to the report | §2, [guide-apply.md](references/guide-apply.md) |
| `scripts/setup check` or `apply` reports a problem, or ends with exit 1 or 2 | the tables of messages and their causes | [guide-apply.md](references/guide-apply.md) §2, §5, §6 |
| `apply` is done; its `next:` lines remain | the work by hand, in that order | §3, [guide-finishing.md](references/guide-finishing.md) |
| where the archived files and the images live now; an upload with permission | the variants of SET-07 and SET-08 | §4, [guide-decoupling.md](references/guide-decoupling.md) |
| the program name, the banner, the license | SET-09, SET-10 | §5, [guide-finishing.md](references/guide-finishing.md) |
| a conversion reaches M1-S1 | this flow with the differences of CNV-06 | `aquarium-conversion` §8 |
| a block was pruned by mistake | `scripts/prune --restore`, then the setup again | [guide-apply.md](references/guide-apply.md) §7 |
| the program is renamed later | SET-10 again: name, banner, the search of §5 | [guide-finishing.md](references/guide-finishing.md) §2, §3 |
| a further machine of a local project | `scripts/mirror_images --save` there | [guide-decoupling.md](references/guide-decoupling.md) §3 |

## 2. The flow (SET-01)

1. **Before.** The plan carries the user's approval (PLN-14). `git status` and the history: the template commit, the
   planning records, nothing else; changes the agent did not make are named and left alone. Work on `main` (local
   only, local first) or on `milestone/m1-<slug>` (full GitHub) (GIT-02, GIT-03). `scripts/doctor` on the host: a
   failure is fixed first, and a build cache without a limit is set up now with the user (`aquarium-operations` §9),
   before the builds of the setup fill the disk; expired items of the project in Docker (CTR-17) are shown to the
   user and removed with their yes.
2. **Check the start (SET-02):** `scripts/setup check --plan records/plan.md`. It finds a remote to the template, a
   damaged `[standards]`, an open mandatory item and a block table that contradicts the answers. The conditions it
   cannot see (data changed, further targets, notifications, data amount) the agent checks against PLN-05.
3. **Dry run:** `scripts/setup apply --from-plan records/plan.md --description "…" --owner "…"
   --backup-working-data yes|no --dry-run`. Compare every pruned block, pointer file, removed GitHub file and archived
   file with the plan; anything unexpected is cleared now.
4. **Run** the same without `--dry-run`. It prunes the unused blocks, `example` and `example-db`, the template-only
   files and parts of the documents, the pointer files of unused AI tools and an unused interface language (SET-03 to
   SET-05, SET-11); sets name, version `0.0.0`, description, license and owner (SET-09, SET-10); writes the project's
   source into `docs/installation.md` (SET-11); decouples toolchain and images (SET-07, SET-08); writes `LICENSE`, the
   project README, the document skeleton, `AGENTS.md` sections 1, 6 (a summary the agent completes, DOC-11) and 9, and
   the missing `records/` (SET-11, SET-12); removes the GitHub files that `permissions` and `ci` do not need and writes
   Dependabot's settings for a project on GitHub (REL-11, REL-02); writes the test package of `testing` into
   `config/build/gates.toml` (QUA-14); records Aquarium Core's green state; formats the files the pruning changed and
   relocks `uv.lock` and `package-lock.json`. Exit 1 means leftovers: remove each, run again until exit 0.
5. **By hand,** in the order of the `next:` lines (§3).
6. **Check:** `scripts/setup check`, `scripts/dev scripts/generate_docs.py`, `scripts/gates verify` (SET-13, QUA-14).
7. **"Current state" and the one commit:** `chore(setup): set up <program_name> from Aquarium vX.Y.Z` with
   `Refs: M1-S1`, including the archived files kept in Git and `records/` (GIT-08, GIT-12).
8. **Report** to the user (§3, last line), then the next step from the plan.

The setup step runs once. Extension cycles never repeat it (PLN-18); a later block comes with `scripts/prune
--restore` (BLK-05).

## 3. What the script does, what the agent does

| Part | `scripts/setup apply` | The agent |
| --- | --- | --- |
| blocks, template-only files, pointer files, interface language | prunes them by the plan, reports leftovers | removes every leftover; checks the selection in the dry run |
| name, version, description, license, owner | `pyproject.toml`, `Dockerfile` labels, README, `AGENTS.md`; the program's command in the examples of `compose.yaml` and `docs/` | `topics`, `description_de`, `homepage` (DOC-08); the search for a missed example; the banner |
| `LICENSE` | the five shipped texts, or any other from `--license-file inbox/<file>`, with the copyright line | asks the user for the text of another license; reads the result once |
| toolchain and images | entries, `.gitignore`, `.tar` files for the local variants | `git add` of the kept files; the uploads with permission (full GitHub) |
| documents | the skeleton's first lines; the list of documents to bring into two languages | what the plan already says; the form of DOC-06; `docs/backup.md` by BAK-08; README and `AGENTS.md` sections 7, 8 |
| deployment targets | – | one file per target in `deploy/<target>/`, tested (SET-06, CTR-12) |
| `records/` | the missing files and folders | commits the planning records for the first time |
| GitHub files, test package | removes `ci.yml` without `ci`, `release.yml` without publishing, Dependabot's settings without GitHub, `zizmor.yml` without a workflow; writes `.github/dependabot.yml` with GitHub; writes the test package to `config/build/gates.toml`; records `core-green` and `mutation-green` | compares `removed:` and `gates.toml` with the plan; tells the user which files went |
| proof | – | the checks, "Current state", the commit, the report |

The report names: the program and `0.0.0`; the blocks pruned and kept in the user's words; license and owner; whether
the project uses the GitHub CI and the GitHub files that went; the test package; where the toolchain and the images
live; the deployment files and how each was tested; what waits for permission; what was not verified, and why. Each
statement rests on a command of this step.

## 4. Decoupling in brief (SET-07, SET-08)

| | Local only | Local first (until the upload) | Full GitHub |
| --- | --- | --- | --- |
| archived files | all in Git | all in Git | small zone in Git, the rest in the project's `toolchain-<date>` release |
| base image and uv | `.tar` per image and architecture in `toolchain/images/`, outside Git | the same | the project's registry `ghcr.io/<owner>/<repo>/…` |
| needs permission | nothing | nothing until the upload (FIN-10) | `scripts/mirror_images --confirm`, `scripts/update_toolchain upload --confirm` |

The digests stay the same: the image is identical before and after. Until the uploads of full GitHub, the archived
files outside Git exist only on this machine; "Current state" says so when the user postpones them. Details and every
command: [guide-decoupling.md](references/guide-decoupling.md).

## 5. Name, banner, license

- **Name (SET-10).** The image, the repository, the command and the metadata carry `program_name`; the internal package
  stays `app`. `apply` writes the program's command into the examples of `compose.yaml` and `docs/`;
  `scripts/dev scripts/generate_docs.py` writes `docs/cli.md` anew; the search in
  [guide-finishing.md](references/guide-finishing.md) §2 proves that no example was missed. What names the template,
  not the program,
  stays: the paths `/opt/aquarium`, `/run/aquarium`, `/dev/shm/aquarium`, the labels `aquarium.*`, the variables
  `AQUARIUM_*`, the stored prefix `aquarium sealed 1:`, the markers, the skills, `[standards]`, the template's notice.
  `apply` writes the one-line description as `program.description` into `config/frontend/i18n/en.json`; the agent
  translates it in the other languages' files, as `apply` lists them.
- **Banner (SET-10, CLI-05).** The agent draws the program's name in `src/app/banner.txt` itself: printable ASCII, at
  most 60 columns and 10 lines, no trailing spaces; the last line `><(((o> built with Aquarium` stays unchanged or
  goes, as the user decides. A structural test fails while the template's picture remains. Example and fitting a long name:
  [guide-finishing.md](references/guide-finishing.md) §3.
- **License (SET-09, LIC-01).** `LICENSE` holds the full text of the user's license with `Copyright (c) <year>
  <owner>`, the owner as the user wrote it; the template's MIT notice stays in `THIRD_PARTY_NOTICES.md` and the README.
  Every license is possible: the five shipped texts by name, any other with `--license <SPDX identifier>
  --license-file inbox/<file>` from the full text the user puts there.

## 6. Commands

| Command | Does |
| --- | --- |
| `scripts/setup check --plan records/plan.md` | the start conditions and the plan's mandatory items and block table (SET-02, PLN-05, BLK-02) |
| `scripts/setup apply --from-plan records/plan.md --description "…" --owner "…" --backup-working-data yes\|no [--dry-run]` | the whole automatic part of M1-S1; flags win over the plan |
| `… --license <SPDX identifier> --license-file inbox/<file>` | a license other than the five shipped texts (SET-09) |
| `scripts/prune [--dry-run] <block>…`, `--template-only`, `--pointer <tool>`, `--without-language de` | the pruning parts alone (the setup calls it) |
| `scripts/prune --restore <block>` | a block back from the template version in `[standards]` (BLK-05) |
| `scripts/mirror_images --save` | the images as files on this machine (local variants) |
| `scripts/mirror_images --confirm`, `scripts/update_toolchain upload --confirm` | the uploads of full GitHub, with permission |
| `scripts/dev scripts/generate_docs.py` | `docs/cli.md` and the API documents with the program's name |
| `scripts/dev pytest tests/structure/test_banner.py` | the banner's form |
| `scripts/gates verify` | the proof of the step (QUA-14) |

## 7. Rules of this area

| Rule | In one sentence |
| --- | --- |
| SET-01 | M1-S1 is always the setup step, once, after plan approval, in a fixed order |
| SET-02 | The start is checked: template commit, no remote to the template, `[standards]` complete |
| SET-03 | Unused blocks go with `scripts/prune`, never by hand, with no leftover |
| SET-04 | Template-only files go; the project README replaces the template's |
| SET-05 | Only the pointer files of the AI tools the user named stay |
| SET-06 | One tested file per chosen deployment target in `deploy/<target>/`, changed together with the run settings |
| SET-07 | The archived files leave the Aquarium release: into Git or the project's own release, by variant and size |
| SET-08 | The base image and uv leave the Aquarium copies: the project's registry or kept files, same digests |
| SET-09 | `LICENSE` with the user's license and the owner's copyright line; the template's notice stays |
| SET-10 | The program name where users see it, the banner drawn by the agent; the package stays `app` |
| SET-11 | The documentation skeleton in the chosen languages; `AGENTS.md` project sections from the plan |
| SET-12 | `records/` completed and committed for the first time |
| SET-13 | The setup ends with the gates green and one commit |

All in [rules-setup-milestone.md](references/rules-setup-milestone.md). Close by: PLN-05, PLN-14, PLN-18, PLN-19 (in
`aquarium-planning`); BLK-02 to BLK-05 (in `aquarium-architecture`); CTR-12 (in `aquarium-container`); REL-02, REL-03,
REL-08 (in `aquarium-release`); LIC-01, LIC-05 (in `aquarium-stack`); DOC-03, DOC-04, DOC-06, DOC-08, DOC-11 (in
`aquarium-documentation`); GIT-02, GIT-03, GIT-08, GIT-09, GIT-10, GIT-12 (in `aquarium-workflow`); QUA-14 (in
`aquarium-testing`); CLI-05 (in `aquarium-backend`); BAK-08 (in `aquarium-data`); CNV-06 (in `aquarium-conversion`);
FIN-10 (in `aquarium-closing`).

## 8. Traps

| Habit from elsewhere | Here |
| --- | --- |
| set up first, plan later | the plan decides what goes; the setup runs after approval (SET-01) |
| the Git author name as the copyright owner | asked; the Git name is only a suggestion (SET-09) |
| `rm -r` of a block's folder | `scripts/prune`: its packages, texts, contracts, tests and docs go with it (SET-03) |
| "the leftover does no harm" | removed, until `apply` ends with exit 0 |
| editing `uv.lock` or `package-lock.json` by hand | the package manager relocks them; `apply` and `prune` do it |
| `figlet` for the banner, or keeping the aquarium | drawn by the agent within the form; the test fails on the template's picture |
| replacing every "aquarium" with the program's name | `apply` names the command in the examples; paths, labels, variables and the sealed prefix stay |
| "only MIT, Apache, GPL, AGPL or proprietary are possible" | every license; another one from its full text in `inbox/` (SET-09) |
| writing a license text from memory | the text from the license's own source, put into `inbox/` by the user |
| renaming the package `app` | it stays; only the user-facing name changes (SET-10) |
| keeping the template's `topics` and description | the program's own, in `pyproject.toml` (DOC-08) |
| a commit per setup action | one commit; the intermediate states do not build (SET-13) |
| `git add -A` with the toolchain | only the archived files `.gitignore` lets through, by name; never the `.tar` images |
| uploading the toolchain or mirroring the images "while at it" | only with the user's go within `permissions` (GIT-10) |
| copying a deployment file from the internet | written for the program and tested on the target's terms (SET-06, `aquarium-container`) |
| deleting the setup skill afterward | it stays: part of the standards and their checksums |
| "done" while an architecture or Docker was not available | "done except", named, the user decides |

## 9. Never

- A setup before plan approval, or a second setup in a later cycle.
- A value written that the plan or the user did not give: owner, license, name, repository, variant.
- A block, a template-only file or a pointer file removed by hand; a leftover kept; `blocks.toml` edited to hide one.
- An upload, a mirror, a push or a change on GitHub without the user's permission.
- The template's notice removed from `THIRD_PARTY_NOTICES.md` or the README.
- A gate weakened or skipped to make the setup green; the step reported done with a red or unrun gate.
- A secret read or written during the setup; `.env` stays untouched.

## 10. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-apply.md](references/guide-apply.md) | running `scripts/setup check` and `apply`: where each value comes from, the dry run, the report, the messages, running again, `scripts/prune` |
| [references/guide-finishing.md](references/guide-finishing.md) | the work after `apply`: the name everywhere, the banner, the license, the documents, the deployment files, the checks, the commit, the report |
| [references/guide-decoupling.md](references/guide-decoupling.md) | where the archived files and the images live by variant; `--save`, the uploads with permission, later machines |
| [references/rules-setup-milestone.md](references/rules-setup-milestone.md) | the binding rules of the setup step (SET) |
| `aquarium-main/assets/templates/` | the templates `apply` writes from: `project-README.md`, `records/` files, `licenses/` |

> **File:** `.agents/skills/aquarium-setup/references/rules-setup-milestone.md`

# Setup milestone (SET)

The setup step M1-S1 turns the template into this project: it checks the start, decouples the project from the
template's base image and toolchain, removes everything the project does not need, and names the project. Load this
file together with the building blocks (`aquarium-architecture`), `aquarium-release` and `aquarium-container` for M1-S1.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## SET-01 M1-S1 is always the setup step

**Rule.** The first step of the first milestone of every project is the setup step M1-S1. It runs once, after plan
approval, on `main`, or with GitHub on the branch of milestone M1 (GIT-02, GIT-03), in this order:

1. Check the start (SET-02).
2. Decouple the base image (SET-08).
3. Prune unused building blocks (SET-03), remove template-only files (SET-04) and pointer files of unused AI tools
   (SET-05).
4. Decouple the toolchain (SET-07).
5. Add the copyright line (SET-09), set the program name (SET-10) and write the files for the deployment targets
   (SET-06).
6. Create the documentation skeleton and fill the project-owned sections of `AGENTS.md` (SET-11).
7. Complete `records/` (SET-12).
8. Run the gates of a milestone end and commit once (SET-13).

`scripts/setup check --plan records/plan.md` does step 1 and checks that every mandatory item of PLN-05 that applies
is answered and that the building blocks agree with the answers. `scripts/setup apply` does steps 2 to 7 in one pass:
it reads the plan by the keys of its rows, in any working language; flags win over the plan, and a choice that neither
gives stops it (the owner, the one-line description and `--backup-working-data` always come as flags). It relocks
`uv.lock` and `package-lock.json`, adds `[project]` to `config/build/blocks.toml` for the project's files (BLK-03),
removes the GitHub files that `permissions` and `ci` do not need and writes Dependabot's settings for a project on
GitHub (REL-11, REL-02), writes the test package of `testing` into `config/build/gates.toml`, records the starting
Aquarium Core state in `.git/aquarium/core-green` and `mutation-green` (QUA-14), and ends with exit 1 while leftovers
of a pruned block remain. What is left for the agent it lists: the banner, the files of the deployment targets, the
documents of the skeleton, the commit.

The setup step never runs again, not even in extension cycles (PLN-18).

**Why.** The template carries everything any project might need. Removing and adapting it in one planned step, in a
fixed order, leaves every project in the same clean starting state and keeps the setup out of the feature commits.

**Rejected alternatives.** "Remove unused parts when they get in the way": they would be tested, updated and misread
until then. "Set up before planning": what to remove depends on the answers to the mandatory items.

**Applies when.** Every new project, once. A conversion runs it with the differences of CNV-06.

---

## SET-02 Check the start: template commit, no remote to the template

**Rule.** A project starts in one of three ways (described in the template README):

- "Use this template" on GitHub (with GitHub),
- `gh repo create --template` (with GitHub),
- download, `git init` and a first commit `chore: start from Aquarium vX.Y.Z` (local only).

The setup step checks that:

- the history starts with the template commit and contains no foreign work,
- no remote points to the template repository `unclefish870/aquarium-template-docker-python`,
- `[standards]` in `config/build/targets.toml` names the template version the project started from.

If a remote points to the template repository (for example, after a plain `git clone`), the agent explains the problem
and removes the remote with the user's consent.

**Why.** A remote to the template would send the project's commits to the wrong place, or fail every push. Knowing the
exact template version is what makes standards updates (REL-12) and restoring building blocks (BLK-05) possible.

**Rejected alternatives.** "Work in a clone of the template": the clone keeps the template as `origin`, and the
template's own history mixes with the project's.

**Applies when.** M1-S1.

---

## SET-03 Prune unused building blocks with `scripts/prune`

**Rule.** Building blocks the project does not need are removed with `scripts/prune`: the asked blocks the user
answered with no, and the blocks by need that the list `building_blocks` of the plan does not name (BLK-02, BLK-04). The script reads `config/build/blocks.toml` (BLK-03) and removes everything that belongs to the
block: files, its Python packages (out of `pyproject.toml`, then `uv lock`, so that `uv.lock` follows), tests,
documentation sections, import-linter contracts and entries in `targets.toml`, the npm packages with their lock
entries, and the block's workbench section (STK-03). Afterward it checks that no orphans remain and formats the files it
changed with the project's ruff and Biome, as the fast gate expects them. Blocks are never removed by hand. The base is
never removed (BLK-01); blocks that turn out unused later go in the closing milestone (BLK-04).

**Why.** A building block is spread across code, tests, configuration and documentation. Removing it by hand always
leaves something behind. The manifest and the script make removal complete and repeatable, and restoring a block later
reverses exactly what was removed (BLK-05).

**Rejected alternatives.** "Delete the block's folder": requirements, tests, contracts and documentation would stay
behind. "Keep all blocks and ignore unused ones": see PRI-11.

**Applies when.** M1-S1.

---

## SET-04 Remove template-only files

**Rule.** The files listed under `[template_only]` in `blocks.toml` are removed in the setup step: the tests of the
template itself (the matrix of pruned block combinations, its README and release checks), the workflow and script of the
template's own releases (`standards-release.yml`, `scripts/standards_release.py`), the template's README with its
pictures, its notes before the start and its page on Aquarium Core, its security policy, its issue forms
(`.github/ISSUE_TEMPLATE/`), the tools that maintain Aquarium (`scripts/maintain/`), the rules for developing Aquarium
itself (`CONTRIBUTING.md`, `MAINTAINING.md` with `maintaining/`, `CODE_OF_CONDUCT.md`, the pull request template) and
the knowledge base of Aquarium itself (`docs/why.md`, `docs/terms.md`, `docs/decisions/`). The template README is
replaced by the project README built from the template `.agents/skills/aquarium-main/assets/templates/project-README.md`
(DOC-04), the template's `SECURITY.md` by the project's skeleton (SET-11, REL-11). The parts of the shipped documents in
`docs/` that speak only about the template (how Aquarium itself is developed, the choice of a template and its variants,
the checks of the template's own repository) stand between the HTML comments `aquarium:begin template` and
`aquarium:end template`, or end their line with the HTML comment `aquarium:template`. These markers have no name and
stand nowhere else but in section 0 of `AGENTS.md`, the switch between developing Aquarium and building with it, and in
`scripts/gates`, where each of the two is a `#` comment alone on its line. The start hook of that switch goes too: the
keys that `settings` of `[template_only]` names in the agents' settings files.

`scripts/prune` removes them together with the unused blocks (`--template-only`). A restore of a block and an update
of the standards never bring them back (BLK-05, REL-13).

**Why.** These files serve the Aquarium template repository, not the project. Left in place they would run template
workflows in the project's CI and present the template instead of the program.

**Rejected alternatives.** "Disable them instead of removing them": disabled files still confuse readers and agents.

**Applies when.** M1-S1.

---

## SET-05 Remove pointer files of unused AI tools

**Rule.** Only the pointer files, path hints and tool settings of the AI tools the user named (`ai_tools`, PLN-02) stay.
As of December 2026:

| AI tool | Pointer, path hints and settings | Skills |
| --- | --- | --- |
| Claude Code | `CLAUDE.md` (`@AGENTS.md`), `.claude/rules/aquarium-*.md`, `.claude/settings.json` | pointer skills `.claude/skills/aquarium-*/SKILL.md` |
| Gemini CLI | `GEMINI.md` (`@AGENTS.md`), `.gemini/settings.json` | `.agents/skills/` natively |
| Qwen Code | `QWEN.md` (`@AGENTS.md`) | `.agents/skills/` natively |
| GitHub Copilot | `.github/copilot-instructions.md` (VS Code, Coding Agent and CLI also read `AGENTS.md`; other surfaces need the file), `.github/instructions/aquarium-*.instructions.md` | `.agents/skills/` natively |
| Cursor | `.cursor/rules/aquarium-*.mdc` (reads `AGENTS.md` natively) | `.agents/skills/` natively |
| Aider | `.aider.conf.yml` (`read:` `AGENTS.md` and `aquarium-main/SKILL.md`) | via `read:` |
| Codex, Antigravity, Windsurf, Cline, Kiro, TRAE, Grok Build and others that read `AGENTS.md` | none (`.agents/hooks.json` stays in the core) | `.agents/skills/` natively |

If the user names a tool that is not listed, it is treated like the last row: `AGENTS.md` is the open standard for
instruction files and `.agents/skills/` for skills. Only when the user says the tool does not read `AGENTS.md`, and
names the file the tool reads instead, the agent adds a pointer file there with the same content as the others (DOC-12).

**A signpost on the host.** When the project lives in WSL or in a full Linux VM, an AI tool started on Windows or
macOS opens a folder of the host and finds nothing there. The agent offers once to write a signpost folder on the host
(suggested: `Projects\<program>` in the Windows user folder) from the template `signpost.md`: its `AGENTS.md` names the
project's Linux path and the way to open it; beside it stand only the pointer files of the tools above and, on Windows,
a starter for VS Code. It holds no code and no secrets and is not part of the repository. The answer goes into
`records/decisions.md`; the agent renews the signpost when the name, the path or the tools change
([guide-finishing.md](guide-finishing.md) §10).

**Why.** Every pointer file is one more file in the repository. Only the tools the user really uses need their tool-specific
files. The signpost costs the repository nothing and spares the user the way into WSL or the VM at every new session.

**Rejected alternatives.** "Keep all pointer files, they are harmless": they clutter the repository and suggest the
project supports tools nobody uses. "Remove all and rely on `AGENTS.md`": several tools do not read it reliably across
all surfaces, or use their own path-hint and settings files.

**Applies when.** M1-S1; again when the user starts using a new AI tool; the signpost also once in a project in WSL or
a Linux VM that has none.

---

## SET-06 Write the files for the chosen deployment targets

**Rule.** After the program name is set (SET-10), the agent writes one file per chosen deployment target
(`deployment_targets`) into `deploy/<target>/`, by the list and the table of CTR-12, asks about the memory limit
there, and tests each file with the three steps of CTR-12. `docs/installation.md` describes the installation on each
of them (DOC-03). `compose.yaml` and `compose.dev.yaml` always stay, because development, local runs and the gates use
them. When a run setting changes (a volume, an external path, a secret, a variable, a port), every file in `deploy/`
changes in the same commit and is tested again. A new deployment target is added in a step of its own.

**Why.** The files need the program's name and image, and they must be right on the first start; testing them where
they are written catches a wrong path or user ID before the user does. Changing all of them with the run settings
keeps them from drifting apart.

**Rejected alternatives.** "Ship templates and keep only the chosen ones": the template would carry files for systems
it cannot test, and they age quietly (CTR-12). "Write the files at the first release": the setup step already knows
everything they need, and the user can install from the first build on.

**Applies when.** M1-S1; every change of the run settings; a new deployment target.

---

## SET-07 Decouple the toolchain

**Rule.** A new project first builds with the Aquarium entries: its packages come from the registries anyway (CTR-05),
but its archived files (the Playwright browser) come from the attachments of the Aquarium release. In the setup step the agent
decouples it:

1. After pruning, remove every entry in `config/build/targets.toml` that is no longer needed; `scripts/prune` has
   already removed the packages of the pruned blocks from `pyproject.toml` and `frontend/package.json` with their lock
   files (SET-03).
2. Store the remaining archived files according to `permissions`:

| Variant | Where the archived files live |
| --- | --- |
| Local only | in the local Git repository, by the size zones of REL-03 |
| Local first, then GitHub | in the local Git repository; at the upload, files outside the small zone move to the attachments of the next release (while the project does not publish: its own `toolchain-<date>`) or, in the large zones, to their source (REL-03); a file above 100 MiB in the history rules out uploading the full history (FIN-10) |
| Full GitHub | small zone (every file below 50 MiB, the whole set below 100 MiB): directly in Git; otherwise the project's own toolchain release `toolchain-<date>` in its own repository, created with `scripts/update_toolchain upload` (W4, only with permission), or for the large zones the source (REL-03) |

Files with a dependable source need nothing more. No Git LFS (GitHub templates do not support it). Afterward the
project no longer depends on the Aquarium release. `scripts/setup apply` does this: no entry keeps the
template's `release`; the archived files that go into Git are let in by `.gitignore` (the rest of `toolchain/` stays
ignored), with the project's own repository as `[toolchain] repository` (`local/<name>` for local only); the other
files go into the project's own release with `scripts/update_toolchain upload`, or, once it publishes, into the
attachments of each of its releases (`release vX.Y.Z`, REL-01). On updates the agent offers to take
over newer Aquarium entries (REL-02).

**Why.** A project that keeps building from someone else's release breaks the day that release changes or disappears.
Decoupling makes the project self-sufficient while keeping the convenience of a ready-made start.

**Rejected alternatives.** "Keep using the Aquarium release": the project would depend on a repository it does not
control. "Always put the archived files into Git": large sets make every clone slow and hit GitHub's file limits.

**Applies when.** M1-S1; the upload part in the closing milestone of "local first".

---

## SET-08 Decouple the base image

**Rule.** The project first uses the Aquarium copies of the Debian base image and of the uv image. Right at the start
of the setup step the agent decouples them, keeping the same digests:

| Variant | Where the images live |
| --- | --- |
| Local only, and local first until the upload | `[toolchain] images = "local"`: one `.tar` per image and architecture in `toolchain/images/` (`scripts/mirror_images --save`), loaded before every build |
| With GitHub | `[toolchain] images = "registry"`: mirrored into the project's own registry with `scripts/mirror_images --confirm` (W4, only with permission) |

`scripts/setup apply` sets `[toolchain] images` and, for the local variants, keeps the images as files right away. A
kept `.tar` holds the image's own index with its digest and the blobs of one architecture. The `.tar` files stay
outside Git (Git ignores `toolchain/`, SET-07): another machine of the project keeps its own with
`scripts/mirror_images --save`, which fetches them again by the same digests.
`scripts/update_toolchain fetch` (which `scripts/dev` runs before every build, and the image gates) loads them into
Docker for `docker run` and unpacks them as OCI layouts; the build takes the base image and uv from these layouts as
named contexts under the exact `FROM` of the Dockerfile, because BuildKit asks the registry for an image pinned by
digest even when Docker holds it. A missing or different file stops the build. The source packages and the SBOM of the
base image (REL-04) go with it.

**Why.** Same reason as the toolchain (SET-07): the project must build without depending on the template repository.
Keeping the digests guarantees that decoupling changes nothing in the image.

**Rejected alternatives.** "Pull `debian` from Docker Hub and uv from its vendor's registry": tags move, and rate
limits and availability are outside the project's control. "Commit the kept `.tar` files": an image with all its
layers is large (about 100 MB for the base image and uv, several hundred with PostgreSQL), every new base image adds
as much to the history for good, and GitHub refuses a push with a file over 100 MiB; the digests already pin the
images, and the build needs PyPI, npm and the Debian snapshot from the network anyway.

**Applies when.** M1-S1, and again after a new base image or uv (`scripts/mirror_images --save`); mirroring for
"local first" happens at the upload (FIN-10).

---

## SET-09 `LICENSE` and the project owner's copyright line

**Rule.** In the setup step the agent writes `LICENSE` with the license the user chose (LIC-01) and the project
owner's line `Copyright (c) <year> <name>`, the name from the plan's `copyright_owner` (PLN-05), never inferred from
the Git author. `LICENSE` holds the full text of the license, never a pointer to it:
`scripts/setup apply` writes it from `.agents/skills/aquarium-main/assets/templates/licenses/` (MIT, Apache-2.0,
GPL-3.0-only, AGPL-3.0-only, and `LicenseRef-Proprietary` for a program that is not open source); for any other
license the user puts its full text into `inbox/`, and `apply` writes `LICENSE` from it with
`--license <SPDX identifier> --license-file inbox/<file>`, the owner's line in place of the text's copyright line with a placeholder, or above the text. The template's own line moves with the template's MIT text into
`THIRD_PARTY_NOTICES.md` (LIC-05).

**Why.** The project owner's work needs its own license and line; the template's notice must stay with the program as
its MIT license requires.

**Rejected alternatives.** "Keep the template's `LICENSE` and add a line": it would put the user's program under MIT
whatever the user chose. "Drop the template's notice": violates the MIT license.

**Applies when.** M1-S1.
---

## SET-10 Set the program name

**Rule.** `program_name` sets the image name, the repository name, the command name, the metadata in `pyproject.toml`,
the OCI image labels and the repository description in `pyproject.toml` (DOC-08); a program kept in local Git only
names no repository there, and the labels that point to one stay empty. `scripts/setup apply` also writes the
program's command into the examples of `compose.yaml` and `docs/` that show the template's `aquarium <command>`; what
names the template, not the program (paths such as `/opt/aquarium`, the labels `aquarium.*`, the variables
`AQUARIUM_*`, the stored prefix `aquarium sealed 1:`), stays. The internal Python package stays `app`. Setting the description on GitHub (`gh repo edit`) needs permission. `scripts/setup apply` also writes the one-line
description as `program.description` into the English texts, beside the name at the start of the command line and in
the web app's manifest; the agent translates it in the other interface languages. The agent replaces the template's picture
in `src/app/banner.txt` with the program's name in ASCII letters, drawn by itself without a tool such as `figlet`,
within the banner's form (CLI-05). The last line `><(((o> built with Aquarium` comes with the template; the user
decides whether it stays, and kept, it stays last and unchanged. A structural test fails while a
program of another name still shows the template's picture.

**Why.** One internal package name keeps every import, contract, test and pattern identical across all Aquarium
projects, so rules and canonical patterns apply without translation. The user-facing name lives where users see it.

**Rejected alternatives.** "Rename the package to the program name": every file, import and contract changes, and the
canonical patterns no longer match the code.

**Applies when.** M1-S1; again if the program is renamed.

---

## SET-11 Create the documentation skeleton in the chosen languages

**Rule.** The setup step turns the documentation skeletons (DOC-03) into the project's documents, in the
documentation languages the user chose (DOC-06): English only, English with further languages in one file, or one
other language; `[tool.app.docs] languages` in `pyproject.toml` records the choice, and a language without headings
gets a table in `config/build/doc_headings.toml`. Without German as an interface language (`ui_languages`, UI-15), the
step removes `config/frontend/i18n/de.json` and adapts the tests that switch to German; a language besides English and
German it wires like German, with its texts as a copy of the English ones for the step of the plan that translates
them.
Documents of pruned blocks are already gone (SET-03). `scripts/setup apply` creates the documents of DOC-03 the
template does not bring, in the chosen form and in the frame of DOC-03, adds their rows to the map `docs/README.md`,
and lists the template's documents that still need the form. What the template's documents say only about the
template went with its markers (SET-04); `apply` writes the project's source into the first steps of
`docs/installation.md`: the clone of its repository, or for local only its folder. The agent words what is left for
the program, and fills the project-owned sections of `AGENTS.md` that the approved plan already answers (DOC-11).

**Why.** Documentation is part of every step (DOC-09). With the skeleton in place from the start, every step only
fills in its own section.

**Rejected alternatives.** "Write the documentation at the end": it is then written from memory, not from the work.

**Applies when.** M1-S1.

---

## SET-12 Complete `records/`

**Rule.** The project records (DOC-02) are created in the first session, because the requirements summary and the plan
live there (PLN-09, PLN-10). The setup step completes the structure (`README.md`, `sessions/`, `requirements.md`,
`plan.md`, `decisions.md`, `inbox-index.md`, `design/` (PLN-16), `reviews/`, `reports/`,
`standards-feedback.md`) and commits it for the first time. During the build, `records/` is in Git in every variant;
what happens to it at the end depends on the variant (FIN-09). The records are written only in the working language.

**Why.** The plan must exist before approval, so the records cannot wait for the setup step. Their first commit
belongs to the setup step, the first commit after the template commit (GIT-02).

**Rejected alternatives.** "Commit the planning records before plan approval": drafts the user has not approved would
enter the history, and with GitHub `main` receives only milestone merges. Way A of a conversion is the one exception:
the work moves into another repository, and one commit there carries it (CNV-01, GIT-12).

**Applies when.** First session and M1-S1.

---

## SET-13 Setup ends with the gates green and one commit

**Rule.** The setup step ends with the gates of a milestone end green (`scripts/gates verify` with the test package the
user chose in `config/build/gates.toml`, QUA-14), including the block, orphan and pointer-file tests, the build for
every chosen architecture and a start with `health`. What could not run on this machine is named in the report and in
"Current state". The user may move that run to the end of the first milestone (a decision in `records/decisions.md`):
the setup step then ends with `scripts/gates check` green, and "Current state" names the `verify` run as open until
then. It is one commit: `chore(setup): set up <program_name> from Aquarium vX.Y.Z` with `Refs: M1-S1`.

**Why.** A clean, green starting point means every later failure belongs to later work. One commit makes the setup
reviewable as a whole and keeps it separate from the first feature.

**Rejected alternatives.** "One commit per setup action": the intermediate states do not build.

**Applies when.** M1-S1.

> **File:** `.agents/skills/aquarium-setup/references/guide-apply.md`

# Guide: running `scripts/setup`

How to carry the approved plan into the repository with the two commands of the setup step, read what they report,
and handle what stops them. The binding rules are SET-01 to SET-13 in [rules-setup-milestone.md](rules-setup-milestone.md).

## 1. Before the first command

- **The plan is approved.** `records/plan.md` carries the user's approval (PLN-14). No setup on a draft: what is pruned
  follows from the answers, and a block removed by mistake has to be restored (BLK-05).
- **Look before changing.** `git status` and `git log --oneline | head`: the history starts with the template commit
  (SET-02), and the tree holds only the planning records. Changes the agent did not make are named to the user and left
  alone; the setup never runs over them.
- **Where to work (GIT-02, GIT-03).** Local only, and local first until its upload: on `main`. Full GitHub: on the
  branch of milestone M1, `milestone/m1-<slug>`, created from `main`.
- **Read the answers once more.** The values the setup writes come from the plan, word for word: the program name, the
  owner as the user wrote it, the repository address from `permissions`. A value the plan does not hold is asked
  (`aquarium-questions`), never guessed: the Git author name is a suggestion for the owner, not an answer (SET-09).

## 2. The start check

```bash
scripts/setup check --plan records/plan.md
```

| It reports | Meaning | What to do |
| --- | --- | --- |
| `git remote points to template repository …` | the project was cloned, not created from the template | explain, and with the user's consent `git remote remove <name>` (SET-02) |
| `[standards].<field> is missing` | `config/build/targets.toml` was changed by hand | restore the block from the template commit (`git show <first commit>:config/build/targets.toml`) |
| `mandatory item <key> is open` | the plan lacks an answer PLN-05 needs | ask it, write it into the plan, ask for approval of the change |
| `<item> is yes, but the block table lacks <block>` | answer and block list disagree (BLK-02) | correct the plan with the user; never pick one side alone |
| `plan file not found` | wrong path or no plan | the planning is not done; back to `aquarium-planning` |
| `setup: start check passed` | everything is in place | go on |

Some conditions the script cannot see: whether data is changed (`data_protection`), whether another target is named,
whether notifications or a data amount are due. The agent checks those against PLN-05 itself before going on.

## 3. Where each value comes from

`scripts/setup apply --from-plan records/plan.md` finds every answer by the key in the first cell of its row, in any
working language. Three values never come from the plan and are always flags:

| Flag | Value | Why a flag |
| --- | --- | --- |
| `--description "<one sentence>"` | the one-line description of DOC-08, in English | it goes into `pyproject.toml`, the image labels, the README and `AGENTS.md` exactly as written |
| `--owner "<name>"` | the plan's `copyright_owner`, for `Copyright (c) <year> <name>` | a legal name, exactly as the user gave it in planning, never inferred (SET-09) |
| `--backup-working-data yes\|no` | the plan's answer to `backup` about the working data (BAK-08) | the answer is a sentence; the flag makes it a choice |

Every other value can come from the plan or from a flag; a flag wins:

| Plan key | Flag | Read as |
| --- | --- | --- |
| `variant` | `--variant <name>` | the name of one `[variant.<name>]` of `config/build/blocks.toml`; needed only when there are several |
| `program_name` | `--name` | lowercase letters, digits and `-`, starting with a letter, at most 64 characters |
| `start_kind` | `--start-kind new\|convert\|extend` | "new", "convert"/"Umbau", "extend"/"Erweiterung" |
| `working_language` | `--working-language <code>` | one language, by its code or its name (English, Deutsch, French) |
| `scope` | `--scope` | the six options of PLN-19 |
| `architecture` | `--architecture x86_64\|aarch64\|both` | "x86", "amd64", "ARM64", "both"/"beide" |
| `doc_languages` | `--doc-languages en,de` (codes, English first when chosen) | codes in backticks (`` `en`, `fr` ``), a list of codes, or the names in English, in the language itself or in German |
| `ui_languages` | `--ui-languages en,de` | as `doc_languages`; English always first (UI-15) |
| `license` | `--license` | an SPDX identifier, taken as it is when it has a version (`GPL-2.0-only`, `BSD-3-Clause`); the words MIT, Apache, GPL, AGPL, proprietary mapped to the shipped texts |
| `permissions` | `--local-only`, `--local-first`, `--repository <url>`, `--publish yes\|no` | the variant by its words, the GitHub address and publishing from the answer |
| `ci` | `--ci yes\|no` | yes or no, also in German; only with GitHub (local first or full GitHub); "no" removes `.github/workflows/ci.yml` (REL-06) |
| `testing` | `--package light\|standard\|heavy\|complete` | the word package/Paket with its name, written into `config/build/gates.toml` (QUA-14); `standard` when the user gave no answer; the further kinds of tests stay in the plan |
| `ai_tools` | `--ai-tools claude,gemini` | the pointer files to keep (SET-05); "none" keeps none |
| the asked items and `building_blocks` | `--two-factor yes\|no` …, `--keep-block <name>` | the block table of the plan (BLK-02) |
| `working_data` | `--working-data` | copied into `AGENTS.md` section 6 |

A plan answer the script cannot read (a license name it does not know, an architecture in other words) stops it with
the value it read; pass the flag with the value the plan means, never a different one. A flag for an asked block that
contradicts the plan's block table stops it too (BLK-02): the plan is corrected first.

`--license-file inbox/<file>` brings the full text of a license that is none of the five shipped ones (§6).

`--version` keeps a version instead of `0.0.0`: only a conversion that brings its own versions uses it (CNV-06).

## 4. The dry run, then the run

```bash
scripts/setup apply --from-plan records/plan.md --description "Keeps the household ledger." \
  --owner "Jane Doe" --backup-working-data no --dry-run
```

The dry run writes nothing. It shows the program name, the version and the license it read, and lists the blocks,
interface languages and pointer files it would prune, the files it would update, create and remove, and the archived
files that would go into Git. The agent compares that against the plan line by line: every pruned block is one the
plan does not keep, every kept pointer file belongs to a named AI tool, every removed GitHub file follows from
`permissions` and `ci` (REL-11), the archived files fit the variant (SET-07). Anything unexpected is a wrong answer or
a wrong flag; it is cleared before the run, not after.

Then the same command without `--dry-run`. On the host it runs in the dev container (`scripts/dev`), formats the
files the pruning changed with ruff and Biome, relocks `uv.lock` and `package-lock.json` after the pruned packages and
`uv.lock` once more for the project's name, version and architectures (the build installs it frozen), regenerates
`THIRD_PARTY_NOTICES.md` and the reference data, and for local only and local first keeps the base image and uv as
files on the host (`scripts/mirror_images --save`). It takes minutes, mostly for the locks.

## 5. Reading the report

```text
setup (applied): myprog 0.0.0 (MIT)
  pruned blocks: backup-encryption, dashboard, example, example-db, external-access, …
  pruned languages: de
  pruned pointers: aider, copilot, cursor, gemini, qwen
  updated: pyproject.toml, Dockerfile, config/build/targets.toml, LICENSE, README.md, AGENTS.md, .gitignore
  created: docs/functional-spec.md, docs/user-guide.md, …, records/standards-feedback.md
  removed: .github/workflows/ci.yml, .github/workflows/release.yml, .github/dependabot.yml, .github/zizmor.yml
  archived files in Git: toolchain/tools/…, toolchain/wheels/…
  Aquarium Core state: recorded (.git/aquarium/core-green and mutation-green, QUA-14)
  leftover: <path>
  next: <what the agent does now>
```

- **`example` and `example-db` are always pruned.** They are the reference blocks; their patterns stay in the skills.
- **`removed:`** names the GitHub files the project does not use (REL-11): the CI without `ci`, the release workflow
  without publishing, Dependabot's settings without GitHub, zizmor's settings without any workflow. With GitHub,
  `created:` names `.github/dependabot.yml`. The agent tells the user which files went and why.
- **`Aquarium Core state`** is the tree of the tested template release: from now on the gates run Aquarium Core's
  tests and mutation only where the project changes it (QUA-14).
- **`leftover:` lines and exit 1:** parts of a pruned block are still in the repository (a file, a marked line, an
  import). Each one is removed before anything else (SET-03); then `scripts/setup apply` again with the same values,
  until it ends with exit 0. A leftover is never ignored and never kept because it "does no harm".
- **`next:` lines** are the agent's list for the rest of the step, in order. They are worked off one by one
  ([guide-finishing.md](guide-finishing.md)); none is skipped without telling the user why.

## 6. When it stops (exit 2)

| Message | Cause | What to do |
| --- | --- | --- |
| `invalid program name` | capitals, spaces or another sign in the name | ask the user for a name in the allowed form; the display name may differ in the docs |
| `the copyright owner is unknown` | `--owner` missing | pass the plan's `copyright_owner`; a plan without it is completed first (PLN-05, SET-09) |
| `--description is required` | the flag is missing | write the sentence from the confirmed purpose, show it to the user |
| `--backup-working-data yes\|no is required` | the flag is missing | the plan's answer to `backup` |
| `… is no SPDX identifier` | the license answer is a sentence, not an identifier | `--license` with the identifier from the SPDX list the user's choice means |
| `no license text for …` | the license is none of the five shipped texts, and no text was given | the user puts the full text into `inbox/`; then `--license-file inbox/<file>` ([guide-finishing.md](guide-finishing.md) §4) |
| `inbox/<file> is missing` | the path of `--license-file` is wrong | the path relative to the project root |
| `the Git variant is unknown` | `permissions` names none of the three variants | ask; then the flag |
| `ci: whether the project uses the GitHub CI is unknown` | a project on GitHub without an answer to `ci` | the mandatory question (PLN-05); then the plan or `--ci yes\|no` |
| `local only has no repository` | `--local-only` with `--repository` | one of the two is wrong; the plan decides |
| `… is not a GitHub repository` | another Git host | the releases with the toolchain and the image mirrors need GitHub; with another host the project is local only (GIT-09) |
| `a pre-release is published, and local only publishes nothing` | scope and variant contradict each other | correct the plan with the user (PLN-19) |
| `the interface is always English first, other languages follow` | `ui_languages` without English first | UI-15 |
| `… is no language code Django knows` | a language the program cannot speak, or a typo | the code from `django.conf.locale.LANG_INFO` (UI-15, DOC-06) |
| `the plan has no step that translates the interface into …` | a UI language besides English and German without its step | add the step to M1, naming its texts file (UI-15, PLN-05) |
| `toolchain/… is missing; run scripts/update_toolchain fetch` | an archived file that goes into Git is not on this machine | `scripts/update_toolchain fetch`, then again |
| `… failed with exit code …` | `uv lock` or `npm install` failed, mostly the network | fix the cause, run again |

## 7. Running it again

With the same values, `scripts/setup apply` changes nothing more: a second run after a fix is safe. A pruned block does
not come back by changing a flag, because its files are gone. A block removed by mistake is restored with
`scripts/prune --restore <block>` from the template version in `[standards]` (BLK-05, `aquarium-architecture`), then
the setup runs again with the corrected plan.

## 8. `scripts/prune` directly

The setup calls it with the plan's selection; by hand it is needed only to see one part alone or to restore:

```bash
scripts/prune --dry-run two-factor                          # what one block would take with it
scripts/prune --template-only --pointer gemini --without-language de example
scripts/prune --restore dashboard                           # back from the recorded template version
```

Never delete a block's folder by hand, never edit `blocks.toml` to make a leftover disappear (SET-03, BLK-03).

## 9. A conversion

The same commands in way B; in way A first `scripts/convert prepare` from the fresh copy and `scripts/convert check`.
Only the added Aquarium files are pruned, and files on both sides are merged by hand (CNV-06, `aquarium-conversion`).

> **File:** `.agents/skills/aquarium-setup/references/guide-decoupling.md`

# Guide: decoupling the toolchain and the images

After the setup step the project builds without the Aquarium repositories: its archived files live in its own Git
repository or its own release, and its base images in its own registry or as files on its machines. How that looks in
each Git variant, what `scripts/setup apply` already did, and what needs the user's permission. The binding rules are
SET-07 and SET-08 in [rules-setup-milestone.md](rules-setup-milestone.md); the size zones are REL-03 in `aquarium-release`.

## 1. What is decoupled

| Part | Before the setup | After the setup |
| --- | --- | --- |
| packages (PyPI, npm, Debian snapshot) and tools with a dependable source | from their sources by checksum | the same; nothing to do (CTR-05) |
| archived files (the Playwright browser, the packages Aquarium provides itself, their licenses) | from the attachments of the Aquarium release | in the project's Git, or its own release `toolchain-<date>` (SET-07) |
| base image and uv | the Aquarium copies, same digests | the project's registry, or one `.tar` per image and architecture in `toolchain/images/` (SET-08) |
| `[toolchain] repository` in `targets.toml` | the template's | the project's `<owner>/<repo>`, or `local/<name>` for local only |

The digests never change: decoupling moves copies, not versions, so the image is the same before and after.

## 2. By variant

| | Local only | Local first, until the upload | Full GitHub |
| --- | --- | --- | --- |
| `[toolchain] images` | `local` | `local` | `registry` |
| image mirrors in `targets.toml` | unchanged | unchanged until the upload | `ghcr.io/<owner>/<repo>/debian`, `…/uv` (and `…/postgres` with `external-db`) |
| the images themselves | `.tar` files on each machine, never in Git | the same | copied into the registry by `scripts/mirror_images --confirm`, with permission |
| archived files | all of them in Git | all of them in Git | the small zone (each below 50 MiB, all below 100 MiB) in Git; the rest in the project's release by `scripts/update_toolchain upload --confirm`, with permission |
| done by `apply` | everything, including `scripts/mirror_images --save` on the host | the same | the entries and `.gitignore`; the copies wait for permission |

`apply` removes the template's `release` from every entry and writes the lines into `.gitignore` that let exactly the
archived files kept in Git through; the rest of `toolchain/` stays ignored. Those files are added to the setup commit
by name (`git add toolchain/<folder>/<file>`).

## 3. The images as files (local only, local first)

```bash
scripts/mirror_images --save     # once per machine: every image for every architecture into toolchain/images/
scripts/mirror_images --load     # loads them into Docker and unpacks the layouts; scripts/update_toolchain fetch does it
```

`scripts/setup apply` on the host runs `--save` itself. Run it by hand when `apply` ran inside the dev container (it
has no Docker), on every further machine of the project, and after a new base image or uv. It pulls the images by
digest from their original sources, so it needs the network once; the build afterward takes them from the files. The
`.tar` files never go into Git: they are large, and the digest in `targets.toml` already pins them.

A missing or different file stops the build with `run scripts/mirror_images --save`: that is the fix, not a change of
`[toolchain] images`.

## 4. Full GitHub: the two uploads

Both write to GitHub and need the user's go within `permissions` (GIT-10, W4). Ask once, naming what goes where:

```bash
gh auth refresh -s write:packages          # the token needs it for ghcr.io
scripts/mirror_images                      # shows what --confirm would copy
scripts/mirror_images --confirm            # copies base image and uv into ghcr.io/<owner>/<repo>/…, checks each digest
scripts/update_toolchain upload            # shows the release and its files
scripts/update_toolchain upload --confirm  # creates toolchain-<date> in the project's repository and enters it
```

The upload is a draft until every file matches its name, size and SHA-256; an interrupted upload continues on the next
call. After it, the entries carry the project's release again, and the change is committed. Until the upload the
archived files outside Git exist only on this machine: another machine cannot build yet. Say so in "Current state"
when the user postpones the permission.

## 5. Local first: the upload at the end

Until the closing milestone local first works like local only. At the upload (FIN-10) `scripts/mirror_images --confirm`
points the mirrors at the project's registry and sets `images = "registry"`, and the archived files outside the small
zone move into the project's release. A file above 100 MiB in the history rules out uploading the full history; the
fresh start of FIN-10 is then offered. This is `aquarium-closing`'s part; the setup only prepares it.

## 6. Later

- **New Aquarium entries:** a standards update offers newer toolchain entries; taking them over is the user's decision
  (REL-02, `aquarium-release`).
- **A new archived file** (a tool without a dependable source): `scripts/update_toolchain add`, then it goes the same
  way as above (`aquarium-stack`).
- **No Git LFS:** GitHub templates do not carry it, and the size zones make it unnecessary.

> **File:** `.agents/skills/aquarium-setup/references/guide-finishing.md`

# Guide: finishing the setup step by hand

What `scripts/setup apply` leaves for the agent, in the order its `next:` lines name it, and how the step ends: green,
one commit, an honest report. The binding rules are SET-01 to SET-13 in [rules-setup-milestone.md](rules-setup-milestone.md).

## 1. The order

1. Leftovers of pruned blocks, until `apply` ends with exit 0 ([guide-apply.md](guide-apply.md) §5).
2. The program's name everywhere, and the banner (§2, §3).
3. The license, if it is not one of the five shipped texts (§4).
4. The documents: skeleton, languages, README, `AGENTS.md`, `records/` (§5).
5. The files of the deployment targets (§6).
6. The archived files and the images of the variant ([guide-decoupling.md](guide-decoupling.md)).
7. The checks, "Current state", the commit and the report (§7 to §9).
8. In WSL or a Linux VM, the signpost on the host, if the user wants it (§10).

Every layer of the project carries the same choice: the name, the license, the languages and the kept blocks are each
written in several files. A step that changes one place and forgets another leaves a project that contradicts itself.
So each part below ends with a search that proves no old value is left.

## 2. The name everywhere (SET-10)

**What `apply` already set:** `[project] name`, `version` (`0.0.0`), `description`, `license`, `authors` and
`[project.urls] Repository` (none for local only) in `pyproject.toml`; `[tool.app.repository] description_en`; the
OCI labels and `aquarium.commands`, `aquarium.cli-reference`, `aquarium.mcp` in the `Dockerfile`; `[toolchain]` in
`config/build/targets.toml`; the README; `AGENTS.md` section 1.

**What `apply` also wrote:** the program's command in the examples of `compose.yaml`, `compose.dev.yaml` and
`docs/` that showed the template's `aquarium <command>` (`docker exec … aquarium restore …` and the like).

**What follows from it without work:** the program's command in the image (`/opt/python/bin/<name>`, written by the
`Dockerfile` from `pyproject.toml`), `docs/cli.md` and the API documents (`scripts/dev scripts/generate_docs.py`).

**What the agent changes:**

- `[tool.app.repository]` in `pyproject.toml`: `topics` for the program (English, lowercase, hyphenated; the template's
  `template` and `agent-skills` go), `description_<code>` for every further documentation language (such as
  `description_de`), `homepage` if there is one (DOC-08). The GitHub "About" text and topics are set from there with `gh repo edit` only with permission.
- A check that no example still shows the template's command, also in files outside the ones `apply` reads (a
  deployment file, a README section written by hand):

  ```bash
  git grep -n -I -E "(^|[ \`\"(])aquarium (--|[a-z]+ |<)" -- . ':!.agents' ':!.claude' ':!toolchain' \
    ':!src' ':!tests' ':!frontend/tests' ':!scripts'
  ```

  A hit that shows the program's command gets the program's name; a hit of the list below stays.

**What keeps the name Aquarium, always:** the internal package `app`; the paths `/opt/aquarium`, `/run/aquarium` and
`/dev/shm/aquarium`; the image labels `aquarium.*`; the variables `AQUARIUM_*`; the stored prefix `aquarium sealed 1:`
(changing it makes stored secrets unreadable); the markers `<!-- aquarium:begin … -->`; the skills `aquarium-*`;
`[standards]` in `targets.toml`; the template's notice in `THIRD_PARTY_NOTICES.md` and the README's "Built with
Aquarium"; the banner's last line. These name the template the program is built with, not the program.

## 3. The banner (SET-10, CLI-05)

`src/app/banner.txt` shows the template's aquarium until the agent draws the program's name. The agent draws it itself,
in plain ASCII, without a tool such as `figlet` and without copying a font: a structural test fails while a program of
another name still shows the template's picture.

The form, checked by `tests/structure/test_banner.py`:

- printable ASCII, LF line ends, no tabs, no trailing spaces, at most 60 columns and 10 lines, ending with a newline;
- the first line is part of the picture, not empty;
- only the name or a picture, no other words; below it the template's line `><(((o> built with Aquarium`, exactly so
  and last, unless the user removes it.

An example for a program called `myprog`, five rows of `#`, one letter five columns wide, two spaces between letters:

```text
#   #  #   #  ####   ####    ###    ####
## ##   # #   #   #  #   #  #   #  #
# # #    #    ####   ####   #   #  #  ##
#   #    #    #      #  #   #   #  #   #
#   #    #    #      #   #   ###    ####
><(((o> built with Aquarium
```

A long name needs fewer columns per letter (three or four) or two lines of letters; a name of more than about eight
letters in five-column letters does not fit into 60 columns. Show the banner to the user once and ask whether the
line `built with Aquarium` stays; the banner greets them in the shell and above `--version` (CLI-05). Run `scripts/dev pytest tests/structure/test_banner.py` after drawing it.

## 4. The license (SET-09, LIC-01)

`apply` writes `LICENSE` with the full text of MIT, Apache-2.0, GPL-3.0-only, AGPL-3.0-only or the proprietary notice,
with the line `Copyright (c) <year> <owner>`; the template's own MIT notice moves to `THIRD_PARTY_NOTICES.md`. The
agent reads the written `LICENSE` once: the year, the owner as the user wrote it, the full text, no pointer to a web
page.

**Any other license** (BSD-3-Clause, MPL-2.0, LGPL-3.0-only and every other one, LIC-01): the user puts its full text
into `inbox/`, from the license's own source, not from memory. Then:

```bash
scripts/setup apply --from-plan records/plan.md --license BSD-3-Clause --license-file inbox/bsd-3-clause.txt …
```

`--license` is the identifier from the SPDX list; it goes into `pyproject.toml`, the image label and the README badge.
`apply` writes `LICENSE` from the file: a copyright line with a placeholder (`Copyright (c) [year], [fullname]`) is
replaced by the owner's line; a text without one gets the line above it. The agent reads the result once more: the
placeholder gone, no second owner, the text complete. A license without an SPDX identifier is `LicenseRef-<name>`.
Whether the license fits the package's tools is LIC-02 in `aquarium-stack`; every tool of the package is permissive,
so every license is possible.

## 5. The documents (SET-11, SET-12, DOC-03)

- **The skeleton.** `apply` created every document of DOC-03 the template does not bring, in the documentation
  languages: `docs/functional-spec.md`, `user-guide.md`, `ui.md`, `licensing.md`, `adr/README.md`, `CHANGELOG.md`,
  `SECURITY.md`, and `docs/glossary.md` with a documentation language besides English. Each document in `docs/` has the
  frame of DOC-03 (`Overview` with its first sentence, `See also`) and a row in the map `docs/README.md`. The template
  already brings the map, `installation.md`, `development.md`, `faq.md`, `troubleshooting.md` and the documents of the
  base; the project adds its own parts to them. The agent writes into them what the approved plan already says (the
  purpose, the deployment targets, the license, the first glossary terms); the rest grows with the step that builds it
  (DOC-09). Nothing is invented to fill a section: an open point stays visibly open.
- **What still speaks about the template.** `installation.md`, `faq.md` and `development.md` come from the template.
  `apply` removed their parts that speak only about it (SET-04): in `installation.md` how Aquarium is developed and
  the sentence on a project of one's own, in `faq.md` the questions only someone choosing a template asks (what
  Aquarium is made for and its variants, looking around before a project of one's own, converting a program), in
  `development.md` the two rows of the `check` table that run "in the template only". It wrote the project's source
  into "From nothing to a running program": the clone of its repository (its URL and its folder), or for local only
  its folder. The agent checks the result and words what is left for the program: the overview of `faq.md` names the
  program, and a question a developer of the program still asks (the AI tools, working without an agent, the updates
  of the standards) is worded for the program. A search in `docs/` for the template's repository name and for "the
  template" shows what is left; what names the Aquarium template the program is built with (its information, its
  components and licenses) stays.
- **The languages (DOC-06).** With any documentation language besides English, the `next:` line lists the
  template's documents still in English only. Each one gets the form of DOC-06: for several languages every part
  complete, the same headings in the same order, commands and paths unchanged. `docs/cli.md` and `docs/openapi.json`
  stay English (generated). A language the setup step added first gets its headings in
  `config/build/doc_headings.toml`, and a new UI language its texts in the step of the plan
  (`aquarium-frontend`, guide-languages.md).
- **Backup of the working data (BAK-08).** When the user chose not to back up the working data through the program,
  `docs/backup.md` says that the external system backs them up, and what that means for a restore.
- **The README (DOC-04).** Written from `aquarium-main/assets/templates/project-README.md`; the lines of
  `external-access` go with that block. The agent reads it once against the pruned
  blocks and the plan: no feature of a pruned block, no placeholder in angle brackets.
- **`AGENTS.md` (DOC-11).** `apply` wrote sections 1, 6 and 9. Its section 6 is a summary: the agent completes it
  with every mandatory item of the plan in short form, so that it holds all decisions without `records/`. Section 5
  gets the modules of the module cut in a few lines with the link to `docs/architecture.md`. The agent adds what the
  approved plan decided for sections 7 (a deviation the user approved, with its ADR) and 8 (a project rule in the
  rule form). A section the plan does not decide keeps its "None" line.
- **`records/` (SET-12).** `apply` added the missing files and folders; the planning records written before the
  approval are committed now, for the first time.

## 6. The deployment targets (SET-06, CTR-12)

After the name is set, one file per chosen target in `deploy/<target>/`, written and tested as
`aquarium-container` describes in `references/guide-deploy.md`: the list every file meets, the memory limit asked
there, the three steps of the start test, the target's chapter in `docs/installation.md`. `compose.yaml` and
`compose.dev.yaml` always stay. A target that cannot be tested on this machine is said, with what was checked instead.

## 7. The checks (SET-13, QUA-14)

```bash
scripts/setup check                                # the start conditions still hold
scripts/dev scripts/generate_docs.py               # docs/cli.md and the API documents with the program's name
scripts/gates verify                               # all tests, the image per architecture, start and health
```

`verify` is the level of a milestone end: it proves that the pruned project still builds, starts and answers `health`,
and that the block, orphan, owner, pointer-file and banner tests pass; without an earlier green run it always tests the
image. It runs with the test package the user chose (`config/build/gates.toml`, QUA-14); Aquarium Core's own tests stay
out, since the setup recorded the state of the tested template release. A red gate is fixed, never weakened (AUT-08). An
architecture this machine cannot build, or Docker missing, is said plainly with what was not checked; the step is then
not "done" but "done except", and the user decides.

## 8. "Current state" and the one commit

- **"Current state" (GIT-12).** `apply` wrote a provisional section 9; before the commit it says what is done (the
  setup, with the pruned blocks in one line), what comes next (M1-S2 from the plan), and the open points (a permission
  still to ask, an architecture not checked). The commit hook refuses a commit that leaves it unchanged.
- **Everything in one commit (SET-13, GIT-08).** The archived files kept in Git (`git add` them explicitly; `.gitignore`
  lets in only those), the generated documents, `records/`:

  ```text
  chore(setup): set up myprog from Aquarium v1.0.0

  Refs: M1-S1
  ```

  The version is the one in `[standards]`. With GitHub the commit is on the milestone branch; a push only within
  `permissions` (GIT-10).

## 9. The report to the user

Short and checkable: the program name and the version `0.0.0`; the blocks pruned and kept, in the user's words; the
license and owner; the variant and where the toolchain and the images now live; the files of the deployment targets
and how each was tested; what still needs the user's permission (the image mirrors, the toolchain upload, the GitHub
description); what was not verified and why; the next step from the plan. Each statement rests on a command run in
this step, never on what should have happened.

## 10. A signpost on the host (SET-05)

When the project lives in WSL or a full Linux VM, ask once whether the user wants a signpost on Windows or macOS, so
that an AI tool started there finds the project. Record the answer in `records/decisions.md`.

- **The values, in WSL:** the distribution `echo "$WSL_DISTRO_NAME"`, the Linux path `pwd`, the path for Windows
  Explorer `wslpath -w "$PWD"`, the Windows user folder
  `wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')"`. Suggest the folder
  `<user folder>\Projects\<program>` and write to it through its `/mnt/c/…` path: the signpost is a few small files;
  the project itself never goes to `/mnt/c`.
- **The files:** `AGENTS.md` from the template `aquarium-main/assets/templates/signpost.md`; the pointer files of the
  user's AI tools as in the table of SET-05 (`CLAUDE.md`, `GEMINI.md`, `QWEN.md` with `@AGENTS.md`); on Windows,
  `Open <program>.cmd` for VS Code:

  ```text
  @echo off
  code --remote wsl+<distro> /home/<user>/projects/<program>
  ```

- **In a Linux VM:** the host name the user's SSH configuration gives the VM. The VM cannot write to the Mac: show the
  user the content of `AGENTS.md` and the folder to save it in, or write it to a folder the VM shares with the Mac.
- **The check:** list the signpost folder, and compare its paths with `pwd` and `wslpath -w "$PWD"`.
- **Later:** a new name, path, distribution or AI tool renews the signpost. It is not in Git and holds no secrets.

---

# Skill: aquarium-workflow
> **When to use:** How an Aquarium build runs: the three modes (autonomous, guided, expert) and explaining them, working agreement, planned stops for usage limits, a step from plan to one commit (slices test first, exact scope, docs, check gate, Current state), decisions by mode, correction loop and escalation ladder, Conventional Commits, Git on main or a milestone branch, the milestone end (functional check, version, merge), playground, installing, session start, resume, progress, session end, handoff to another tool. Use when: building a step after the setup, committing, writing a commit message, choosing or changing the mode, a step fails repeatedly, a milestone ends, starting, resuming or ending a session, the user asks how far it is. Not for: a change's content (area skills), tests and gates in detail (aquarium-testing), milestone reviews (aquarium-review), version, changelog, publishing (aquarium-release), setup M1-S1 (aquarium-setup), the final milestone (aquarium-closing), a defect's cause (aquarium-debugging).
> **Files:** `SKILL.md`, `references/rules-autonomy.md`, `references/rules-git-workflow.md`, `references/guide-git.md`, `references/guide-modes.md`, `references/guide-sessions.md`, `references/guide-step.md`

> **File:** `.agents/skills/aquarium-workflow/SKILL.md`

# aquarium-workflow

The rhythm of the build: every step from the plan to its one commit, every milestone to its version, every session
to a state the next one can take over. Three things matter most:

1. **One step, one slice, one commit.** The step is built test first through every layer it needs, holds exactly what
   the plan says, and is committed once, with its tests, its documentation and "Current state", after a green
   `scripts/gates check` (GIT-04, QUA-14).
2. **The mode decides who decides, the agreement where the agent stops.** Technical choices the agent takes by the
   rules and records; content, facts and preferences belong to the user; how often the agent asks and stops is what
   the user chose (AUT-01, AUT-04).
3. **Every step and every session ends resumable.** Any new session, in any AI tool, finds its place from
   `AGENTS.md`, the records and the Git log, never from a chat (GIT-12).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. Tests and gates are in `aquarium-testing`; the version step and publishing in
`aquarium-release`; how to ask in `aquarium-questions`; which document a step changes in `aquarium-documentation`.

## 1. When a task touches the workflow

| The situation | What to do | Section |
| --- | --- | --- |
| the plan asks for the mode and the working agreement | explain the modes, ask the agreement and the stops | §2, [guide-modes.md](references/guide-modes.md) §1–§3 |
| a step begins | read it, find the place in the code, slices test first | §3, [guide-step.md](references/guide-step.md) |
| something outside the step turns up during it | the table of what goes where | [guide-step.md](references/guide-step.md) §3 |
| a decision is needed inside a step | its kind and the mode say who takes it | §4, [guide-step.md](references/guide-step.md) §6 |
| a check stays red after a fix | the correction loop, or the ladder in autonomous mode | §5, [guide-modes.md](references/guide-modes.md) §5 |
| a step is ready to commit | "Current state", stage by name, the message | §3, [guide-git.md](references/guide-git.md) §1 |
| a milestone's last step is done | the functional check, the report, the version, the merge with GitHub | §6, [guide-git.md](references/guide-git.md) §3 |
| a stop: planned, agreed, or the tool's limit is near | the stop report, then wait | [guide-modes.md](references/guide-modes.md) §3, §4 |
| a session starts or resumes | the order of reading; what to do when the files disagree | §7, [guide-sessions.md](references/guide-sessions.md) §1 |
| the user asks how far the build is | a read-only overview from the files | [guide-sessions.md](references/guide-sessions.md) §3 |
| a session ends, or the user switches tools | finish or name the step, summary, its commit | §7, [guide-sessions.md](references/guide-sessions.md) §4, §5 |
| a commit was wrong | before or after the push | [guide-git.md](references/guide-git.md) §4 |
| variants must be compared before a decision | the playground | §8 |
| a part of the work could go to a helper agent | bounded parts only, at most two at once, a written brief | §7, [rules-autonomy.md](references/rules-autonomy.md) AUT-12 |
| a tool or a package is missing | the package first, then the ladder of installing | §9 |
| the agent made an architectural mistake | the learning loop | §10 |

## 2. Mode and working agreement

- **The mode** (AUT-01) is a preference, three equal options, explained before the choice with the user's own part,
  the duration and how often the agent stops: **autonomous** (approve the plan, the questions at the end, shortest),
  **guided** (questions of content and structure, W1–W7 and real doubt; a short report after every step), **expert**
  (also the technical questions, bundled with recommendations; clearly the longest). Rules and quality are the same in
  every mode. Autonomous mode carries the deviation authority, named when the user picks it (AUT-05).
- **The working agreement** (AUT-04): checks during the build, report pauses, user acceptance, independent review, a
  new session per milestone, who commits, who merges, the playground on the agent's initiative, installations in the
  dev environment. Expert questions with a recommendation, preferences as equals; autonomous mode derives the
  report pauses, the acceptance, the commits and the merges.
- **Planned stops for usage limits** (AUT-04), asked in every mode: straight through, after every milestone, every
  step, or every part of a step. At every stop the stop report (where, done, missing, estimate), then wait; it asks
  nothing. Near the tool's limit the agent stops at the next resumable point even without an agreed stop.
- **Single-agent or multi-agent mode** (AUT-04, AUT-12) is asked in planning in every mode, never recommended, with
  the trade: faster through parallel work, but considerably more tokens, higher costs and the rate and usage limits
  reached much sooner. No helper before the answer or in single-agent mode.
- **A change** of the mode or the agreement takes one sentence of the user's; it goes into the plan and the decisions.

Wording for the user and the stop report: [guide-modes.md](references/guide-modes.md).

## 3. A step

1. **Read** the step and its criteria in `records/plan.md`, "Current state", `git status`; find the use case, module
   and canonical example the step builds on (ARC-08). An unexplained failure first goes to `aquarium-debugging`.
2. **Slices, test first** (QUA-10, `aquarium-testing` §3): one case, one test at its seam, red for the right reason,
   the least code, green; the next case. Vertical: every layer the criterion needs in the same slice.
3. **Exactly the step:** a bug the step exposes is a `fix:` commit of its own; a refactoring of others' code a
   `refactor:` commit of its own (QUA-15); ideas to the suggestions list (PLN-13); more than the plan says is said
   openly, never absorbed or dropped silently.
4. **Documentation** in the same commit, every documentation language (DOC-09, `aquarium-documentation` §3).
5. **Proof:** the focused tests, then `scripts/gates check`; every criterion's ID found in a test. Treat any finding
   reported by the post-edit hook (`scripts/agent_format.py`) like a red check and fix it before moving on. Stop when
   it is proven; report passed, failed, not run, blocked (REV-03).
6. **Commit:** "Current state" updated (GIT-12), files staged by name, the message by GIT-08 with `Refs:`; the hook
   runs `fast` and checks "Current state" (GIT-04).
7. **Report** the step: what changed and why, the checks with their numbers, what was not run, the agent's
   decisions, what was found and left, the next step.

Every part in detail: [guide-step.md](references/guide-step.md).

## 4. Who decides inside a step

| Kind | Autonomous | Guided | Expert |
| --- | --- | --- | --- |
| fixed by the rules | agent | agent | agent |
| technical and open: package, patch or custom code, module cut, interface | agent, recorded | agent, recorded | user, bundled, with a recommendation |
| content, structure, facts, preferences | provisional, asked at the end (AUT-10) | user | user |
| important, W1–W7 (AUT-02) | never crossed: block list, collected (AUT-08, AUT-10) | user | user |

The agent records every decision it takes at once in `records/decisions.md`, with the reason; between options of
different safety it takes the safer one (AUT-03). A license question (W3) stays the user's in every mode.

## 5. When it does not work

- **Guided and expert:** the correction loop (GIT-06). Fix, check again; after three rounds for the same finding, or
  as soon as the fix would change the plan, stop and report. The milestone stays open: no version, no merge.
- **Autonomous:** the escalation ladder (AUT-06): three attempts to correct, three to rebuild within the rules, three
  to deviate under all six criteria of AUT-07 with an ADR; then the criterion counts as not met and the rest goes on.
  The block list is never crossed (AUT-08); questions only the user can answer are collected (AUT-10), and the final
  report opens with the deviation log (AUT-11).
- **A red run outside an open branch** (`verify`, `full`, `mutation` or any other test run after a milestone end or an
  update) is fixed at once (GIT-13): without GitHub directly on `main` with a commit `fix: …`; with GitHub on a branch
  `fix/<slug>` from `main`, the red run again until everything is green, then commit, pull request, merge, and the
  branch deleted on GitHub and locally.
- **An attempt** is a change with its result written down, not the same red run repeated. A gate is never weakened, a
  test never deleted to turn green.

## 6. The milestone end

1. **The functional check** (GIT-05): the gates of a milestone end green (`scripts/gates verify`, and `scripts/gates
   mutation` when the test package has it, QUA-14); every criterion of the milestone proven by a test; the image builds,
   starts and answers `health` (`verify` checks it when the change reaches the image); the reviews and the user
   acceptance of the working agreement (REV-01); what could not run is named. Each exception to database first is
   checked: does its reason still hold, and is anything still `pending` in `config/build/facts_in_code.toml` (DAT-15)?
2. **The milestone report** in `records/reports/M<n>-report.md` from the template `milestone-report.md` (REV-04).
3. **The version step** as the last commit: `chore(version): set version X.Y.Z` (GIT-07, `aquarium-release` §3).
4. **Without GitHub:** the annotated tag on `main`. **With GitHub:** push, pull request, CI green, "Create a merge
   commit", the tag on the merge commit, the branch deleted on GitHub and locally, also after the user's merge;
   within `permissions` (GIT-07, GIT-09, GIT-10).
5. **Stop** where the report pauses, the user acceptance or the planned stops say; a new session for the next
   milestone when the agreement says so.

Commands: [guide-git.md](references/guide-git.md) §3.

## 7. Sessions

- **Start:** `AGENTS.md` "Current state" and sections 6–8, the newest session summary, `git status` and the log, the
  next step in the plan, the template update check (REL-13). Then a short word to the user on where things stand.
  Changes the agent did not make are named, never discarded or committed.
- **End:** the step finished or named as uncommitted, "Current state" right, the session summary in
  `records/sessions/` committed on its own as `chore(records): …`, a short word to the user.
- **Another tool or person** continues from the same files; nothing important lives only in the chat.
- **Helper agents** (AUT-12) only in multi-agent mode, only for a part with its own files and a finished interface, at
  most two at once unless the user named another number, each with a written brief and only `fast`; after two failed attempts at a red test
  it reports back. Shared files and calculation rules stay with one agent; "Current state" names who works on what.

Details, the table for files that disagree, the progress overview: [guide-sessions.md](references/guide-sessions.md).

## 8. The playground (PLN-20)

When a decision needs two or three variants seen or measured: `playground/<topic>/` with a `README.md` (question,
criteria, variants, result); throwaway code with test data; only gitleaks as a gate. The decision by PRI-09
(measurable → recommendation; look and feel → equal options), the result into `records/decisions.md` or an ADR. The
chosen variant is rebuilt in the program test first, never moved over; the topic is deleted in its own commit.
Commits as `chore(playground): …` with `Refs:`, where the milestone's work goes. On the agent's own initiative only
when the working agreement allows it. The flow in full: `aquarium-planning`, PLN-20.

## 9. Tools and installing

- **The package first** (STK-01, STK-02): the tool for the purpose is already there; a pruned block comes back with
  `scripts/prune --restore` (BLK-05). Only what the package does not cover is added, by STK-06 and STK-08, with its
  license checked (LIC-02) (`aquarium-stack`).
- **Into the project** a tool goes pinned: a lock file or `config/build/targets.toml` with its checksums, or the
  image's `dev` stage (AUT-09, REL-02, REL-03).
- **Into the running dev environment or the playground** only with consent, case by case or in advance for the
  project, and only when the project cannot do it otherwise (PRI-15). **On the host** system-wide never without the
  user's yes in the individual case, in every mode. Every installation goes into `records/decisions.md`.

## 10. The learning loop (DOC-14)

An architectural mistake of the agent is named, with its reasoning, and fixed. A rule the project was missing goes
into `AGENTS.md` section 8 "Project rules" in the rule form; a gap in Aquarium itself into
`records/standards-feedback.md`, shown and sent only with consent (REV-05). The skills are never edited in the
project (PRI-06).

## 11. Commands

| Command | Does |
| --- | --- |
| `scripts/dev pytest <path>`, `scripts/dev scripts/vue.py related <file>` | the tests of what you touch, while working |
| `scripts/gates check` | the proof of a step (QUA-14); on the host when the dev container exits with 3 |
| `scripts/gates verify`, `scripts/gates mutation` | the milestone end; `scripts/gates full` before a release and in the closing milestone |
| `scripts/dev python3 scripts/current_state.py` | the form of "Current state" (the hook also checks that a commit changes it) |
| `git grep -n "M2-S3-AC1" tests frontend/tests` | the test of a criterion |
| `git log --oneline --grep "Refs: M2-S3"` | the commits of a step |
| `git tag -a vX.Y.Z -m "M<n>: <title>"` | the milestone's tag (after the version step) |
| `gh pr create`, `gh pr checks --watch`, `gh pr merge --merge --delete-branch` | the milestone merge with GitHub, within `permissions` |

## 12. Rules of this area

| Rule | In one sentence | File |
| --- | --- | --- |
| AUT-01 | Three modes, explained with the user's part, duration and stops before the choice | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-02 | Important decisions are those of W1–W7; technical choices are not | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-03 | What the agent decides, it records at once, taking the recommendation and the safer option | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-04 | The working agreement in the plan; planned stops in every mode, with the stop report | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-05 | Autonomous mode carries the deviation authority, named at the choice | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-06 | The escalation ladder: correct, rebuild, deviate, three attempts each | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-07 | Six criteria for every deviation, with an ADR | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-08 | The block list: never, even with the authority | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-09 | Tools into the project by the rules, onto the machine only with consent | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-10 | Unavoidable questions are collected for the closing milestone | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-11 | The deviation log opens the final report | [rules-autonomy.md](references/rules-autonomy.md) |
| AUT-12 | Helper agents only for bounded parts, at most two at once, with a brief; calculation rules by worked examples first | [rules-autonomy.md](references/rules-autonomy.md) |
| GIT-01 | Git always | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-02 | The template commit is the base; `main` locally, milestone branches with GitHub | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-03 | With GitHub one branch per milestone, `milestone/m<n>-<slug>` | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-04 | A step is one atomic commit with green gates, tests, docs and "Current state" | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-05 | The functional check closes a milestone | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-06 | The correction loop stops after three rounds or a plan change | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-07 | Milestone end: the version step and tag; with GitHub the merge commit | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-08 | Commit messages: Conventional Commits, 50/72, English, `Refs:` | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-09 | Three variants: local only, local first, full GitHub; every merged branch deleted on GitHub and locally | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-10 | Push and publish only within `permissions`; a first publication needs the user's go | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-11 | Branch protection on GitHub, set with permission | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-12 | Every step, milestone and session ends resumable | [rules-git-workflow.md](references/rules-git-workflow.md) |
| GIT-13 | A red run outside an open branch is fixed at once: on `main` without GitHub, on `fix/<slug>` with GitHub | [rules-git-workflow.md](references/rules-git-workflow.md) |

Close by: PRI-06, PRI-09, PRI-15 (in `aquarium-main`); PLN-05, PLN-10, PLN-13, PLN-20 (in `aquarium-planning`);
QUA-10, QUA-11, QUA-14 (in `aquarium-testing`); QUA-15 (in `aquarium-code-quality`); DOC-09, DOC-11, DOC-14 (in
`aquarium-documentation`); REV-01 to REV-05 (in `aquarium-review`); REL-08, REL-13 (in `aquarium-release`); STK-01,
STK-02, STK-06, STK-08, LIC-02 (in `aquarium-stack`); BLK-05, ARC-08 (in `aquarium-architecture`); SET-12 (in
`aquarium-setup`); FIN-06, FIN-10 (in `aquarium-closing`).

## 13. Traps

| Habit from elsewhere | Here |
| --- | --- |
| all tests first, then the code | one case, one test, the code; the next case |
| "while I am here" a cleanup, a rename, an extra option | the step only; a `refactor:` of its own, ideas to the suggestions list |
| a step needs more, so the agent quietly builds more | said openly; who decides follows the mode |
| a criterion is hard, so it gets narrowed in passing | the correction loop or the ladder; never narrowed silently |
| many work-in-progress commits per step | one commit per step; parts stay uncommitted until it is whole |
| "docs later" | in the step's commit, every documentation language |
| "Current state" at the milestone end | in every step's commit; the hook refuses the commit without it |
| `git add -A` | the step's files by name |
| `git commit --no-verify` when the hook is red | fix the cause; nothing is committed red |
| `added`, `Fixed bug`, `update stuff` as the subject | imperative, what changed, ≤ 50 characters, `Refs:` |
| a branch per step, or branches without GitHub | `main` locally; one branch per milestone only with GitHub |
| squash merge "for a clean history" | "Create a merge commit"; the step commits stay |
| a version only when publishing | a version at every milestone end, in every project |
| asking the user which package to take (guided mode) | the agent decides technical choices and records them; only expert mode asks |
| stopping at every obstacle in autonomous mode | the ladder; questions only the user can answer are collected |
| running the same red gate again "to see" | one attempt is a change; repeat only the failed stage after a fix |
| remembering the user's answer from the chat | written into the records before the session ends |
| a helper agent for every part, to be faster | helpers only for bounded parts, at most two at once, each with a brief (AUT-12) |
| `pip install` or `apt install` to get going | the package, the lock file, consent; the host never without a yes |

## 14. Never

- A commit with a red gate, without its tests, documentation or "Current state", or with `--no-verify`.
- A step's scope widened, narrowed or deferred without saying so.
- A test deleted or weakened, a threshold lowered, an ignore rule added to turn a gate green (AUT-08).
- A push, a pull request, a tag push or a release beyond `permissions`; a force-push; history rewritten (GIT-10,
  AUT-08).
- A milestone closed with a negative functional check, or merged by squash or rebase.
- Changes the agent did not make discarded or committed without the user.
- Something installed on the host without the user's yes in the individual case.
- Calculation rules split between agents, or their worked examples changed to make code pass (AUT-12).
- A skill file edited in the project (PRI-06).
- Secrets in a commit, a message, a summary or a report.

## 15. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-step.md](references/guide-step.md) | building a step: reading it, the place in the code, the slices, exactly the scope, docs, proof, decisions, the commit, the step report |
| [references/guide-modes.md](references/guide-modes.md) | explaining the modes, asking the working agreement and the planned stops, the stop report, autonomous, guided and expert mode in practice |
| [references/guide-git.md](references/guide-git.md) | writing a commit message, working on `main` or a milestone branch, the milestone end in Git, correcting a commit, reading the history |
| [references/guide-sessions.md](references/guide-sessions.md) | starting or resuming a session, files that disagree, a new session per milestone, the progress overview, ending a session, a handoff |
| [references/rules-autonomy.md](references/rules-autonomy.md) | the binding rules of the modes, the agreement and the deviation authority (AUT) |
| [references/rules-git-workflow.md](references/rules-git-workflow.md) | the binding rules of Git, commits, milestones and the resumable state (GIT) |
| `aquarium-main/assets/templates/` | `session-summary.md`, `milestone-report.md`, `plan.md` (working agreement) |

> **File:** `.agents/skills/aquarium-workflow/references/rules-autonomy.md`

# Autonomy (AUT)

How much the agent decides on its own during the build phase, and the strict limits of autonomous mode. Load this file
when writing the plan (mode and working agreement) and throughout the build phase.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## AUT-01 Three autonomy modes for the build phase

**Rule.** The user chooses one mode for the build phase (`autonomy_level`, PLN-05). Planning always runs the same way,
whatever the mode (PLN-01).

| Mode | The agent decides itself (by the skills, recorded) | The agent asks |
| --- | --- | --- |
| Autonomous | everything within the approved plan, with the deviation authority under fixed criteria (AUT-05) | nothing during the build; what cannot wait for an answer gets a provisional choice and is asked in the closing milestone (AUT-10) |
| Guided (half autonomous) | everything technical: which package, a fix, a change inside a package, custom code, the structure of the code, by the rules and with an ADR (STK-08) | facts and preferences (PRI-09); questions of content and structure where several ways lead to the goal ("this way or that?", "from this source or that one?", which flow, what comes when); the important decisions W1–W7 as AUT-02 defines them; and whenever it is in real doubt. It reports more often: a short report after every step, without stopping. |
| Expert | only what the rules fix unambiguously | in addition to guided: the technical questions, such as a package or custom code, a change inside a package, the choice of a library, the cut of the modules and the shape of an interface; coarser than a code review, bundled in rounds of at most three (PLN-07), each with a clear recommendation based on the skills |

**Explaining the choice.** `autonomy_level` is a preference (PRI-09): the agent presents the three modes as equals and
marks none. For each it says, in the user's working language and without jargon, what the mode means for the user:

| Mode | The user's own part | Duration | Stops and questions |
| --- | --- | --- | --- |
| Autonomous | approve the plan, then answer the collected questions at the end | the shortest | the agent does not stop during the build; the user sees the result at the end |
| Guided | answer questions of content and direction, read the short reports | somewhat longer: the build waits at each question | stops only at real forks of content or structure, at important decisions and in doubt |
| Expert | follow the build closely and decide technical questions too | clearly the longest: many more stops | stops often and asks a lot, also about packages, code and structure |

The agent adds that the mode can be changed at any time with one sentence, and that the rules and the quality are the
same in every mode: only who decides and how often the agent stops differ.

**Why.** Users differ in how much they want to be involved and how much time they can give. Most want their program
and to be asked about what only they can judge, not about every package; some want to follow every technical choice.
Fixing the mode in the plan, and explaining its cost in time and attention before the choice, makes the agent's
behavior predictable for the whole build.

**Rejected alternatives.** "One mode for everyone": it either floods busy users with questions or takes control away
from users who want it. "Let the agent decide per situation how much to ask": unpredictable. "Ask every new open
decision": the user is asked about every package and every fix and stops reading; the expert mode asks technical
questions bundled and with a recommendation instead. "Offer the modes without saying what they cost": the user
chooses without knowing how often the build will stop and how long it takes.

**Applies when.** The choice of the mode in planning, and the build phase of every project and extension cycle.

---

## AUT-02 Importance criteria W1–W7

**Rule.** A decision is important if at least one criterion applies:

| ID | Criterion | Examples |
| --- | --- | --- |
| W1 | irreversible | deleting data, releases or their attachments, or history |
| W2 | security of user data | authentication, encryption, what is exposed on the network |
| W3 | legal consequences (licenses) | weak copyleft, AGPL, non-open-source components |
| W4 | publishes something | push, release, registry, repository settings |
| W5 | changes the content or size of the plan significantly | a function the plan does not have, a much larger image, a Python version that a dependency does not support yet; a new package only when it changes the plan or the image this much |
| W6 | choice between fundamentally different solutions of content or structure | a different source of data, a different storage concept, a different process model, a different order of the flow; never the choice of a package, a fix or custom code, which is technical (STK-08) |
| W7 | contradictory requirements | two acceptance criteria that cannot both be met |

Technical choices (a package, a fix, a change inside a package, custom code, the structure of the code) are no important
decision by themselves; the agent decides them by the rules and records them, and asks them only in expert mode
(AUT-01). A license question stays W3 in every mode.

**Why.** A short, fixed list lets every agent recognize the same decisions as important, so that "guided" means the
same thing in every project.

**Rejected alternatives.** "Let the agent judge importance": every model judges differently. "Ask about everything
above a size threshold": size is one criterion among seven, not the only one.

**Applies when.** Guided and expert modes (what to ask), autonomous mode (what the block list and the final report cover), and
every rule that refers to W1–W7.

---

## AUT-03 Decisions the agent makes itself are logged

**Rule.** The agent decides on its own only expert questions (PRI-09); facts and preferences stay with the user (in
autonomous mode see AUT-10). When it decides, it takes the recommendation from the rule set; between options of
different safety it takes the safer one. It records the decision immediately in `records/decisions.md` as "decided by
the agent", with the reason. If a decision would require a deviation from the rule set, the deviation authority
applies in autonomous mode (AUT-05); in the other modes the user decides.

**Why.** Decisions without a record cannot be reviewed or reversed. Taking the recommendation and the safer option
makes the agent's choices predictable.

**Rejected alternatives.** "Log only important decisions": the important ones are asked anyway; the log exists for the
ones that were not.

**Applies when.** Guided and autonomous modes; in expert mode for what the rules fix unambiguously.

---

## AUT-04 Working agreement and its defaults

**Rule.** The working agreement is part of the plan (`workflow_agreements`, PLN-05). Each point has its kind
(PRI-09): expert questions have a recommendation and are covered by "everything as recommended"; preferences are asked
with equal options and count only when the user chooses. The scope is not part of the agreement; it is a mandatory
item of its own (PLN-19).

**Single-agent or multi-agent mode** is asked explicitly before the build, in every mode, and never derived: the agent
asks whether it works alone or with helper agents (AUT-12) and explains the choice in plain words with the question:
several agents work on independent parts at the same time, so the build gets faster; in return they use considerably
more tokens, cost considerably more (API budget), and reach the rate limits and the usage limits of a subscription
much sooner, so that the work may stop until a limit resets. Until the user has answered, the agent starts no helper;
after the answer it works in the chosen mode. The user may change it at any time with one sentence.

| Question | Options | Kind | Recommendation |
| --- | --- | --- | --- |
| Checks during the build (QUA-14) | the minimum and the user's answer to `testing` (PLN-05) | preference, from the plan | – : the minimum always holds (`fast` on every commit, enforced by the pre-commit hook, `check` after every step, `verify` at the milestone end, `full` before a release and in the closing milestone); the test package comes from `testing`, not asked twice |
| Report pauses | after every step / after every milestone / only at the end | preference | – |
| Planned stops for usage limits | straight through / after every milestone / after every step / after every part of a step | preference | – |
| User acceptance | at milestones with a visible result / no | preference | – |
| Independent review | per step / per milestone / only at the end | expert question | per milestone |
| New session per milestone | yes / no | expert question | yes |
| Single-agent or multi-agent mode (AUT-12) | single agent / multi-agent with at most two helpers at the same time / multi-agent with another number the user names | mandatory question, preference | – : asked in every mode, autonomous included, with the gain and the costs; never covered by "everything as recommended" |
| Step commits | agent autonomously / agent prepares, user commits | preference | – |
| Milestone merge | agent autonomously / after the user's review / user | preference | – |
| Playground on the agent's own initiative (PLN-20) | allowed / only after asking | preference | – |
| Installations in the development environment and the playground (PRI-15, AUT-09) | ask every time / allowed in advance for this project | preference | – |
| Push | decided through `permissions`, nowhere else | – | – |

**Autonomous mode:** report pauses, user acceptance, step commits and milestone merge are derived from the mode and
not asked: reports only at the end, no acceptance pauses, commits and milestone merges by the agent. The user may set
hold points instead during planning. The agent uses a new
session per milestone where its tool allows it (for example, subagents). In every mode, the "Current state" section of
`AGENTS.md` is updated with every step and every milestone, so that any new session can take over (GIT-12).

**Planned stops for usage limits.** A planned stop is neither a question nor a report pause: the agent stops so that
the user's AI tool does not run into its usage or token limit in the middle of the work. It is asked in every mode,
autonomous included, and never derived from the mode. When the agent asks, it explains in plain words: an AI tool has
limits on how much it may work per period; the more often it stops, the smaller the risk that a limit cuts off a step
half done, but the longer the build takes and the more often the user has to say "continue"; without stops the build
is fastest but may break off at a limit. The options:

| Option | The agent stops |
| --- | --- |
| straight through | never on its own; only at the stops the mode and the report pauses bring |
| after every milestone | when a milestone is closed: its version is set (GIT-07) |
| after every step | when a step is committed |
| after every part of a step | after each part of a step (test written, code green, documentation done); the step stays uncommitted until it is complete |

At every planned stop, and at every other stop, the agent gives a short stop report and waits for the user's word to
continue: where we stand (milestone and step); what is done; what is still missing in the step, the milestone and the
plan; and its estimate of the remaining work and of anything that could get in the way. A planned stop asks the user
nothing to decide. If the agent notices that its tool's limit is close, it stops at the next point where the state is
resumable (GIT-12), even without an agreed stop, and gives the same report. The user may change the option at any time
with one sentence.

**Guided mode:** the short report after every step (AUT-01) comes in addition and does not stop the build; the report
pauses decide where the agent waits for the user.

Changes to the agreement take one sentence.

**Why.** How often to pause, who commits and when to review are matters of the user's time and trust; how to check the
work has a better answer that the rules know. Fixing all of it up front avoids friction later.

**Rejected alternatives.** "Fixed rhythm for everyone": a beginner and an expert need different checkpoints. "Agree on
these points ad hoc": unclear expectations turn into frustration mid-build. "A recommendation on every point": pauses,
commits and merges depend on the user's time and trust, not on expertise (PRI-09). "Helper agents as an expert
question with a recommendation": speed against tokens, budget and limits is the user's trade, not a question of
expertise, and a user who only took the recommendation would meet the costs without having chosen them.

**Applies when.** Planning; the agreement then applies throughout the build.

---

## AUT-05 The deviation authority is part of autonomous mode

**Rule.** Choosing autonomous mode grants the agent a deviation authority. It is a fixed part of the mode, because
only then can the build run without questions. The agent names it explicitly when the user chooses the mode. Every
autonomous deviation is therefore a user decision given in advance, under fixed criteria (AUT-06 to AUT-08), not an
arbitrary act of the agent.

**Why.** A build without questions will meet problems the plan did not foresee. Without a defined authority the agent
would either stop (and the mode would be pointless) or deviate without rules.

**Rejected alternatives.** "Autonomous mode without deviation authority": the build stops at the first obstacle that
the rules cannot solve. "Unlimited authority": the user would lose control over what is built.

**Applies when.** Autonomous mode.

---

## AUT-06 Escalation ladder

**Rule.** When an acceptance criterion or a gate fails, the agent climbs this ladder:

| Level | What the agent may do | Attempts |
| --- | --- | --- |
| 1 Correct | fix errors in the chosen solution | 3 |
| 2 Rebuild | another solution within the rules and with the prescribed means: recut a module, another algorithm, reorder, split or add steps in the plan | 3 |
| 3 Deviate | deviate from the rules, the prescribed tools or the plan, under the fixed criteria (AUT-07) | 3 |
| End | the acceptance criterion counts as not met; the agent finishes the rest and reports it | – |

The agent deviates only when every possibility with the prescribed means is exhausted and has demonstrably failed.
There is no shortcut to level 3. Plan changes at every level are logged in `records/plan.md`.

**Why.** Most failures are ordinary bugs (level 1) or a poor cut (level 2). Forcing the agent through them first means
deviations happen only where the rules really cannot work.

**Rejected alternatives.** "Deviate as soon as it is faster": that turns autonomous mode into a license to ignore the
rules. "Unlimited attempts": the agent would loop instead of finishing the rest of the plan.

**Applies when.** Autonomous mode. In guided and expert modes the correction loop of GIT-06 applies.

---

## AUT-07 Six criteria for every deviation

**Rule.** A deviation is allowed only if all six criteria are met:

1. **Concrete trigger:** a failing acceptance criterion or gate, proven by error output, measurement or documentation.
2. **Levels 1 and 2 exhausted,** each with three documented attempts.
3. **Smallest effective deviation,** in its own commits and therefore reversible with a revert.
4. **Goal unchanged:** purpose, acceptance criteria and non-goals stay the same in substance. The authority changes
   the way, never the scope.
5. **Not on the block list** (AUT-08).
6. **Fully justified:** an ADR with the trigger, the attempts so far, the prescribed means that was not enough, the
   chosen deviation, rejected alternatives and the consequences for architectures, image size, maintenance and
   licenses. The commit refers to the ADR.

**Why.** Each criterion closes a specific gap: no deviation without need, without trying, without a way back, without
staying on target, on forbidden ground, or without a record.

**Rejected alternatives.** "A general instruction to deviate responsibly": responsibility needs criteria that can be
checked afterward.

**Applies when.** Every deviation under the deviation authority.

---

## AUT-08 Block list: never, even with the authority

**Rule.** Even with the deviation authority the agent never:

- publishes beyond the mandatory item `permissions`; never force-pushes and never rewrites history;
- weakens security rules, for example `shell=True`, the debug mode, removing authentication, dropping defusedxml, or
  putting secrets into code, the image, Git or the project records (SEC-05, SEC-06);
- adds non-open-source components, AGPL or weak copyleft (W3 stays the user's decision);
- breaks the installation rules (PRI-15): the image stays self-contained and is built only from what the lock files and
  `targets.toml` pin (CTR-05); nothing is installed on the host or in the development environment without the user's
  consent;
- changes or deletes real user data during the build; testing uses fixtures or copies, and the chosen data protection
  is never weakened;
- games the checks: deleting or weakening tests, lowering thresholds, or adding ignore rules just to turn gates green;
- keeps internal information outside the databases, beyond the technical exception of DAT-15 with its conditions: the
  authority makes no third exception, and what is always in the databases stays there;
- edits the Aquarium rule files (PRI-06).

**Why.** These are the decisions whose damage cannot be undone by a revert, or that would make every other guarantee
worthless. They stay with the user in every mode.

**Rejected alternatives.** "Allow them when the escalation ladder is exhausted": the end of the ladder is "criterion
not met", which is honest; crossing the block list is not.

**Applies when.** Every mode: the agent never does these on its own; in autonomous mode not even under the deviation
authority.

---

## AUT-09 Tools: into the project by the rules, onto the machine only with consent

**Rule.** The agent may add tools to the project, with license check and checksum: as a package in a lock file or with
an entry in `config/build/targets.toml` (REL-02, REL-03), and development tools into the `dev` stage of the project's
image (CTR-04). This follows PRI-07 and PRI-12 like every dependency.

Installing anything in the running development environment, in the playground or on the user's machine follows PRI-15:
the ladder first (what the project brings, then more effort), then only with the user's consent. For the development
environment and the playground the consent is given case by case or in advance for the project (working agreement,
AUT-04). System-wide installations on the host, with administrator rights or through a package manager such as `apt` or
Homebrew, always need the user's explicit consent in the individual case, in every mode; advance consent does not cover
them. In autonomous mode the agent then does not install, continues where it can, and collects the question (AUT-10).
Every installation is recorded in `records/decisions.md`.

**Why.** Everything inside the project is versioned and reversible. The user's machine is not the project's to change,
and a silent change to it cannot be reverted from the repository.

**Rejected alternatives.** "Install what is needed to keep going": a silent change to the host can break other
software. "Ask before every single installation, without exception": a user who has agreed in advance to installations
in the project's development environment would be interrupted for nothing. "Let advance consent cover the host too":
the agent could then change the user's machine unasked during an autonomous build.

**Applies when.** Every mode.

---

## AUT-10 Unavoidable questions are collected for the closing milestone

**Rule.** If autonomous mode meets a question that only the user can answer (for example W1 or W4 beyond the granted
permissions, which toolchain versions to delete, REL-05, or a new fact or preference, PRI-09), the agent does not
stop. It continues with the safe default (keep, do not publish, do not delete); for a fact or a preference it takes
the option that is easiest to change later and marks it as provisional. It collects the question and asks all
collected questions in the closing milestone.

**Why.** Stopping for one question defeats the mode; deciding it alone would cross the block list. Collecting
questions keeps both the flow and the user's authority.

**Rejected alternatives.** "Stop and wait": the build halts for hours over a question that could wait. "Decide it
anyway": the block list exists for exactly these decisions.

**Applies when.** Autonomous mode.

---

## AUT-11 The deviation log opens the final report

**Rule.** The final report (REV-04) starts with the deviation log from `records/plan.md`: every autonomous deviation
with its reason, ADR and the commits involved. The user can then reverse each one individually.

**Why.** The user granted the authority in advance; the deviation log is how they check what was done with it. Putting
it first makes sure it is read.

**Rejected alternatives.** "Mention deviations where they occurred in the report": they would be easy to miss.

**Applies when.** The final report of every autonomous build; in the other modes the log is usually empty, and the
report says so.

---

## AUT-12 Several agents only where they pay off

**Rule.** Whether the agent works alone (single-agent mode) or with helper agents (multi-agent mode: sub-agents,
parallel sessions, worktrees, where its tool offers them) is the user's choice in planning (AUT-04): asked explicitly
with the gain (faster through parallel work) and the costs (considerably more tokens, higher costs, rate limits and
usage limits reached much sooner), never decided by the agent. Before the answer, and in single-agent mode, there are no
helpers. In multi-agent mode these limits hold:

1. **Only bounded parts.** A helper gets a part with its own files and a finished interface: a module of its own, a
   page against an existing API, the tests of a finished port. Shared files stay with the main agent: the migrations,
   the wiring in `src/app/wiring.py`, the texts and translations, the command catalog, `records/` and `AGENTS.md`.
   Business logic with calculation rules (money, periods, rounding, imports and their mapping) is built by one agent at
   a time, never split between agents.
2. **At most two helpers at the same time**, unless the user named another number with the mode (AUT-04). Each one
   costs tokens, memory and processor time, and every handover costs the main agent's attention.
3. **A short written brief.** Each helper gets the step and its criterion IDs, the files it may change, the interface
   it builds against, and that it runs only `scripts/gates fast` (QUA-14). It reads its module and the skill for its
   part, not the whole project.
4. **Two attempts at a red test, then back.** After two changes that do not turn the same red test green, the helper
   stops and reports to the main agent what it suspects; the main agent decides by the ladder (AUT-06).
5. **The main agent keeps the overview and does not review alone.** It notes in "Current state" of `AGENTS.md` which
   helper works on which part and branch, merges the branches, runs `check` and `verify` and decides; the review comes
   from the independent reviewer (REV-02), never from the main agent that handed out the work.
6. **Calculation rules are fixed by worked examples first.** Before any agent builds a calculation, a table of worked
   examples (input, expected result, the rule behind it) is confirmed by the user and written as tests (QUA-10); no
   agent changes those tests or their expected values to make its code pass (AUT-08).

**Why.** Helpers pay off where parts are independent: they shorten the build without anyone losing the thread. Beyond
that, the costs grow faster than the gain: every helper runs its own tests and tools on the same machine, the tokens
add up, and the main agent spends its context on coordinating instead of checking. Calculation rules split between
agents drift apart in small differences that no single agent sees, and a main agent that reviews its own handout
misses what it overlooked while handing out.

**Rejected alternatives.** "No helpers at all": independent parts would wait for each other for no reason. "As many
helpers as the tool allows": the machine is overloaded, the token use explodes and the main agent loses the overview.
"Every helper runs `check` or `verify` for itself": several heavy runs at once slow each other down; `scripts/gates`
lets only one of them run at a time (QUA-14). "The main agent reviews the helpers' work": it is not independent of the
plan it made.

**Applies when.** The question in planning; the build phase, as soon as the agent works with more than itself; in every
mode.

> **File:** `.agents/skills/aquarium-workflow/references/rules-git-workflow.md`

# Git workflow (GIT)

How work is recorded in Git: one commit per step, a version at the end of every milestone, milestone branches and
merges only with GitHub, commit messages, the three working variants, the resumable state after every step and
milestone, and the fix of a red run outside an open branch. Load this file when writing the plan, during the
build and in the closing milestone.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## GIT-01 Git is always mandatory

**Rule.** Every project uses Git, in every variant, including "local only".

**Why.** Milestones, step commits, reverts of deviations, the changelog and the resumable state all rest on Git.
Without it none of the guarantees in this rule set can be checked.

**Rejected alternatives.** "Git only when publishing": the history that makes work reviewable would be missing exactly
when it is needed.

---

## GIT-02 The template commit is the base; where the work happens

**Rule.** The repository starts with the template commit (SET-02). Where the work happens depends on the variant
(GIT-09):

| Variant | Where the agent works |
| --- | --- |
| Local only, and local first until the upload | directly on `main`: one commit per step (GIT-04), a version at the end of every milestone (GIT-07) |
| Full GitHub, and local first after the upload | on a branch per milestone (GIT-03); `main` receives only milestone merges |

**Why.** On one machine without a second person, a branch adds merges and nothing else: the step commits keep every
step revertable, and the version tag at the milestone end marks every approved state. On GitHub, branches and pull
requests let the CI and the branch protection check a milestone before it reaches `main`.

**Rejected alternatives.** "An empty first commit": the template commit already is the common base, and it records
which template version the project started from. "Branches for every project": work done alone and locally gains
nothing from them. "Work on `main` also on GitHub": every push would reach `main` before the CI has checked it.

---

## GIT-03 With GitHub: milestone = branch

**Rule.** With GitHub (full GitHub, and local first after the upload), every milestone gets its own branch from the
current `main`, named `milestone/m<number>-<slug>`, for example `milestone/m2-import`. Without GitHub there are no
branches (GIT-02).

**Why.** One branch per milestone keeps unfinished work away from the `main` others see and checks, and makes the
milestone's changes visible as one pull request.

**Rejected alternatives.** "One branch per step": too many merges for no gain, because steps are already atomic
commits. "Trunk-based development on `main` with GitHub": `main` would contain states the CI has not checked.

**Applies when.** Build phase with GitHub.

---

## GIT-04 Step = one atomic commit with green gates and updated docs

**Rule.** Every step is exactly one atomic commit; the plan cuts the steps so that this fits (PLN-10). A step is
committed only after a green `scripts/gates check` and with green fast gates, enforced by the pre-commit hook (QUA-14),
and only together with its tests, its
documentation in every required language (DOC-09) and the updated resumable state (GIT-12). Corrections are separate
commits (`fix: …`), and so is every refactoring (`refactor: …`), which never shares a commit with a change of behavior
(QUA-15). A hook is never bypassed: no `--no-verify`, no other `core.hooksPath`, no `SKIP=`; a red hook is fixed at its
cause, and only the user may decide otherwise for one commit (QUA-14, AUT-08).

**Why.** One commit per step makes every step revertable and reviewable on its own, and the changelog reflects the
plan. Docs in the same commit keep them from falling behind the code.

**Rejected alternatives.** "Many small work-in-progress commits": the history no longer matches the plan, and
intermediate states do not pass the gates. "Docs in a later commit": they are then forgotten. "`--no-verify` when the
hook is slow or red": the commit then carries what the gates would have stopped.

**Applies when.** Build phase.

---

## GIT-05 Functional check at the milestone

**Rule.** Before a milestone is closed (its version, and with GitHub its merge, GIT-07), its functional check must be
positive:

- the gates of a milestone end green: `scripts/gates verify`, and mutation testing of the changed files
  (`scripts/gates mutation`, QUA-11) when the test package in `config/build/gates.toml` has it (QUA-14); in the closing
  milestone `scripts/gates full` (FIN-02); what could not run on this machine is named in the milestone report,
- every acceptance criterion of the milestone proven by a test,
- the container builds, starts and answers `health` (smoke test; `verify` runs it when the change since its last green
  run reaches the image),
- reviews (REV-01) and user acceptance done as agreed in the working agreement (AUT-04),
- milestone report written and the resumable state reached (GIT-12).

**Why.** The end of a milestone is the moment it is accepted. Everything that "done" means for a milestone is checked
at that one point.

**Rejected alternatives.** "Check only in the CI after merging": a red `main` blocks every next milestone.

**Applies when.** End of every milestone.

---

## GIT-06 Correction loop and when to stop

**Rule.** If the functional check is negative, the agent fixes and checks again. In guided and expert mode it
stops after three unsuccessful rounds for the same finding, or as soon as the fix would change the plan, and reports
to the user. The milestone then stays incomplete: no version, no merge. Autonomous mode uses its escalation ladder instead
(AUT-06).

**Why.** Three rounds are enough to solve an ordinary problem; beyond that, the problem is not ordinary and the user
should know. A fix that changes the plan is a plan change, which the user approves.

**Rejected alternatives.** "Keep trying until it works": the agent loops and burns time without telling the user.

**Applies when.** Guided and expert modes.

---

## GIT-07 Milestone end: the version, and with GitHub the merge

**Rule.** Only a positive functional check (GIT-05) closes a milestone:

1. **The version step** is the milestone's last commit: the next version by REL-08 in `pyproject.toml`, its entry in
   `CHANGELOG.md` and "Current state" (GIT-12), as `chore(version): set version X.Y.Z`. A milestone with only
   `chore(playground)` commits gets no version.
2. **Without GitHub:** the annotated tag on that commit on `main`: `git tag -a vX.Y.Z -m "M2: <milestone title>"`.
3. **With GitHub:** the branch through a pull request with the method "Create a merge commit" (GIT-09), then the
   annotated tag on the merge commit; the milestone branch is deleted, locally and on GitHub. The tag is pushed with
   the branch (GIT-10); pushing a tag publishes nothing (REL-07). Whoever merges, the agent then deletes the branch on
   GitHub, if the merge left it there, and locally (GIT-09).

**Why.** A version per milestone makes every approved state findable and comparable by its number, also for a user
who never publishes. The merge commit groups a milestone on GitHub while keeping every step commit; locally the tag
marks the boundary. Deleting the branch loses nothing, because its commits are in `main`.

**Rejected alternatives.** Squash merge (destroys the step commits and the changelog built from them); fast-forward
merge (the milestone boundary disappears); keeping or archiving the branch (its history is already in `main`);
"a version only on request": the history loses its fixed points exactly where nobody asked; "tags only for
releases": a project that never publishes would have no versions.

**Applies when.** End of every milestone.

---

## GIT-08 Commit messages: Conventional Commits, 50/72, English, with a `Refs:` footer

**Rule.** Every commit message follows Conventional Commits and the 50/72 rule, in English. It is short, standardized
and says enough to understand the change without narrating the diff or giving away internals.

```text
<type>(<scope>): <subject>

[body, only when needed]

Refs: M2-S3, M2-S3-AC1
[BREAKING CHANGE: …]
[Closes #42]
```

**Subject.**

- The imperative: it completes "If applied, this commit will …": `add`, `fix`, `remove`, `update`, `prevent`; never
  `added`, `fixes`, `updating`.
- Lowercase after the colon, no period at the end.
- At most 50 characters as the target, 72 as the hard limit.
- What changed, at the level of function: no file, function or variable names, no implementation details.

**Types**, exactly these:

| Type | For |
| --- | --- |
| `feat` | a new function for users or the API |
| `fix` | a bug fix |
| `refactor` | restructuring without a change of behavior (QUA-15) |
| `perf` | a performance improvement without a change of behavior |
| `docs` | documentation or comments only |
| `test` | tests added, changed or fixed |
| `build` | dependencies, the image, the build scripts |
| `ci` | the CI workflows and their scripts |
| `chore` | upkeep, configuration, tooling without a change to the program's code; `chore(playground)` for the playground, left out of the changelog (PLN-20) |
| `revert` | the revert of an earlier commit; the body names it |

**Scope**, optional: one short lowercase noun for the area, kept the same across the project: a module (`invoices`),
or `api`, `cli`, `db`, `ui`, `auth`, `jobs`, `deps`, `docs`. No scope when the change spans many areas.

**Body**, only when needed. A small, clear commit has none. Otherwise: one blank line after the subject, lines wrapped
at 72 characters, and only the why: the motivation, the cause, the trade-off, a side effect worth knowing. Never the
how; the diff shows it. One or two short sentences, or up to four short bullet points.

**Footer.** `Refs:` with the IDs of the step and its acceptance criteria on every commit of a step (`Refs: M2-S3,
M2-S3-AC1`). A breaking change gets `!` after type or scope (`feat(api)!: …`) and a footer `BREAKING CHANGE:` that
says what users must change; it makes the next release a major one, in 0.x a minor one (REL-08). Issues as `Closes #42` or `Refs #18`.

**Not too much, not too little.**

- Never vague: `fix: bug`, `chore: updates`, `refactor: cleanup`.
- Never the diff told again: names of variables, line edits, exact parameter values, unless the value is the change
  of the contract itself.
- Never secrets, tokens, local paths, host names, internal jargon without context or plans for later.
- One logical change per commit (GIT-04): a subject that needs "and" is two commits.

**Examples.**

```text
chore(deps): pin runtime packages and update the lock file

Refs: M3-S2
```

```text
fix(db): prevent lock timeouts under concurrent writes

Retry transient lock errors so that bursts of writes from several
workers no longer fail.

Refs: M4-S1, M4-S1-AC2
```

```text
feat(config)!: require an explicit schema version in settings

Reject settings without a version at start, so that a wrong migration
cannot pass unnoticed.

Refs: M5-S3, M5-S3-AC1
BREAKING CHANGE: exported settings need a top-level schema_version.
```

Wrong:

```text
fix: fixed issue                                     ← vague, past tense
fix(db): change timeout in writer.py from 5 to 15    ← tells the diff, names a file
feat(API): Added new endpoint for exporting data.    ← past tense, uppercase scope, period
```

The version step of a milestone reads `chore(version): set version X.Y.Z` (GIT-07). With GitHub, the merge commit of a
milestone reads `Merge milestone M2: <title>` and lists the acceptance criteria met.
The `commit-msg` hook checks the form (`scripts/commit_message.py`, the standard library only, with the host's
`python3` of 3.9 or newer, else in the dev container): the type, a scope in lowercase, a subject of at most 72
characters that starts in lowercase and does not end with a period, the blank line, body lines of at most 72 characters.
A merge commit and the message `git revert` writes (`Revert "…"`, its body then says why) pass as they are. What the
message says stays the agent's, and the review reads it (REV-02).

**Why.** The changelog is generated from these messages (REL-08), the type decides the next version, and the `Refs:`
footer connects every commit to the plan. A fixed form lets a person and an agent read the history in seconds: the
subject says what, the body why, the footer where it belongs.

**Rejected alternatives.** "Free-form messages": no changelog, no version from the history, no link to the plan.
"Messages in the working language": the history is read by agents and contributors of any language; English is the
common ground. "A body on every commit": small commits get filler that repeats the subject. "The how in the body": it
duplicates the diff and goes stale. "A package such as commitlint": a Node tool and its configuration for a check of a
few lines; the project's own script needs nothing.

**Applies when.** Every commit.

---

## GIT-09 Three working variants

**Rule.** The user chooses the variant in the mandatory item `permissions`:

| Variant | Flow |
| --- | --- |
| Local only | local Git on `main`, never GitHub; no push |
| Local first, then GitHub | as local only until the closing milestone; then the finished result goes up (FIN-10), and from then on every further development works as in "full GitHub" |
| Full GitHub | local and online from the start: push the milestone branch, pull request, merge with "Create a merge commit" when the CI is green, then update the local `main` and tag it |

**Every branch is deleted after its merge.** With GitHub, as soon as a branch is merged (a milestone branch, a fix
branch of GIT-13 or any other), the agent deletes it on GitHub and locally, also when the user merged it:
`git push origin --delete <branch>` when the merge left it on GitHub, then `git switch main`, `git pull --ff-only`
and `git branch -d <branch>`. Its commits are in `main`; a branch left behind only hides which work is still open.

Whether versions are also published (releases, pre-releases, the image in `ghcr.io`) is a separate choice in
`permissions`, only with GitHub (REL-07, REL-08). Every variant has the same step commits and the same versions.

**Why.** Users differ in what they want to publish and when. The step commits and the versions are the same in every
variant, so the history reads the same; only the way to `main` differs.

**Rejected alternatives.** "GitHub for everyone": some programs are private and stay on one machine. "Local for
everyone": users who want CI and releases would lose them. "Delete merged branches now and then": they pile up, and
nobody can tell any more which of them still carry open work.

---

## GIT-10 Push and publish only with permission

**Rule.** Push, release, registry upload and changes to repository settings happen only within what the mandatory item
`permissions` grants, and every first publication of something new needs the user's explicit go. Publishing is
irreversible (W4). The user may give a standing go for one kind of step in a scope they name (for example every
release of the private project, or bug reports to the template's issue); the agent writes it with its scope into
`AGENTS.md`, section "Project rules", keeps to that scope, and drops it when the user takes it back.

**Why.** Once something is public, it can be copied, cached and indexed; deleting it later does not undo that.

**Rejected alternatives.** "Push automatically after every merge": the user loses the moment to decide.

**Applies when.** Every push, release or publication.

---

## GIT-11 Branch protection on GitHub

**Rule.** As soon as the whole history is on GitHub (full GitHub, or after the upload of "local first"), `main` is
protected: changes only through pull requests with a merge commit (no squash), and only with a green CI. The agent
sets the protection with `gh` after the user's permission. Branch protection for private repositories needs a paid
GitHub plan; without it the agent follows the workflow by discipline and names the gap in the report (REV-03).

**Why.** Protection makes the workflow binding for every agent and every person, including on days when someone is in
a hurry.

**Rejected alternatives.** "Rely on the workflow rules alone": one direct push breaks the guarantee that `main` is
always approved.

**Applies when.** Repositories on GitHub.

---

## GIT-12 Every step and every milestone ends in a resumable state

**Rule.** Before the commit of every step and at the end of every milestone, in every mode including autonomous mode,
the agent:

- updates `AGENTS.md`, section "Current state": milestone, step, what is done, what comes next, open points,
- brings the documentation in line with the work and checks it for contradictions,
- leaves nothing half-finished without a note.

The resumable state is part of the step's commit (GIT-04). In a configured project, the pre-commit hook
(`scripts/current_state.py`) enforces that `AGENTS.md` "Current state" keeps its fields and that every commit updates
it, a correction (`fix: …`) as well; `git commit --amend` compares with the commit before the amended one. Not checked
are the first commit, a commit during a merge, rebase, cherry-pick or revert, and a commit that touches only
`playground/` or `records/` (the session summary, for one). The gates check only the section's form, because they make
no commit, and so does a structural test (DOC-11, QUA-13).
The version step is the milestone's last commit and carries the state that applies after it (GIT-07); with GitHub it
is the last commit on the milestone branch, because nothing is committed on `main` itself there (GIT-02). In addition, every
milestone ends with its report in `records/reports/`, and every working session ends with its summary in
`records/sessions/`. Before the setup step nothing is committed yet: during planning the state lives in
`records/plan.md` and the session summary, which the setup step commits (SET-12). The one exception is way A of a
conversion: the template-owned files and the planning so far are committed once in the existing repository, so that
the next session there finds them (CNV-01).

The measure: the user can stop after any step. A new session the next day, without any prior knowledge, finds the
right place to continue instead of starting from zero; after a crash, work resumes cleanly from the last step or
milestone.

**Why.** Sessions end, context windows fill up, tools crash, and users switch between AI tools. A project that can
only be continued by the session that started it is fragile. A state updated only per milestone loses every step done
since then.

**Rejected alternatives.** "Rely on the chat history": it belongs to one tool and one session. "Update the state only
at the end of each milestone": an interruption in the middle of a milestone loses the thread. "Update the state in a
separate commit": a crash between the two commits leaves a state that does not match the code.

**Applies when.** Every step, every milestone and every session.

---

## GIT-13 A red run outside an open branch is fixed at once

**Rule.** When `scripts/gates verify`, `full`, `mutation` or any other run of the tests turns red while no branch
of the work is open (after a milestone end, after an update, or a run the user asked for), the agent fixes it at once
and does not leave it for a later milestone:

| Variant | The way of the fix |
| --- | --- |
| Local only, and local first until the upload | directly on `main`, without a branch: fix the cause, run the red stage again, then the run that was red; when everything is green, one commit `fix: …` (GIT-04, GIT-08) |
| Full GitHub, and local first after the upload | at once a branch `fix/<slug>` from the current `main`, for example `fix/backup-timeout`; fix the cause there, run the red stage again, then the run that was red; when everything is green, one commit `fix: …`, push, pull request, merge with "Create a merge commit" when the CI is green, then the branch is deleted on GitHub and locally (GIT-09) |

A run that turns red on an open branch (a milestone branch, or a fix branch that is still open) is fixed on that
branch, by the correction loop (GIT-06) or the escalation ladder (AUT-06). The fix gets no version of its own: the next
version takes it in (REL-08). Commits, pushes and merges follow the working agreement and `permissions` like every
other change (AUT-04, GIT-10).

**Why.** A red run on `main` means that the state everybody builds on is broken. Fixed at once, the cause is still
fresh and the next milestone, update or release starts from a green `main`; left for later, the next work is built on
the error and hides it. On GitHub the fix goes the way every other change goes, so the CI checks it before it reaches
`main`.

**Rejected alternatives.** "Note it and fix it in the next milestone": the next milestone starts on a red base, and
its own failures can no longer be told apart from the old one. "Fix it on `main` also with GitHub": the fix would reach
`main` before the CI has checked it (GIT-02). "A fix branch also without GitHub": on one machine it adds a merge and
nothing else (GIT-02).

**Applies when.** Every red run of the tests while no branch of the work is open.

> **File:** `.agents/skills/aquarium-workflow/references/guide-git.md`

# Git in practice

Writing the messages, working on `main` or on a milestone branch, correcting mistakes, and the milestone end in Git.
The binding rules are GIT-01 to GIT-13 in [rules-git-workflow.md](rules-git-workflow.md); the version number, the
changelog and the tag are in `aquarium-release`; the commands that lose work are in `aquarium-security` §9.

## 1. Writing a message (GIT-08)

**Find the type from the change, not from the work.** The question is what the commit does to the program:

| The commit | Type |
| --- | --- |
| users or the API can do something new | `feat` |
| something that was wrong now works | `fix` |
| the same behavior, another structure | `refactor` |
| the same behavior, measurably faster or smaller | `perf` |
| only `docs/`, the README, comments | `docs` |
| only tests | `test` |
| packages, the lock files, the Dockerfile, `targets.toml`, build scripts | `build` |
| the CI workflows | `ci` |
| configuration, tools, the setup, `records/` alone | `chore` |
| the version step | `chore(version)` |
| an experiment in `playground/` | `chore(playground)` |
| the undoing of an earlier commit | `revert` |

A step that adds a function with its tests and documents is one `feat`; the tests and documents do not make it
`test` or `docs`. A step that needed a new package first: the package can come in its own `build(deps):` commit
before the step, when it stands alone.

**The scope** is the module or area, the same word every time: look at `git log --format=%s | grep -o '^[a-z]*([a-z-]*)'
| sort | uniq -c` before inventing a new one.

**The subject** completes "If applied, this commit will …": `export a month as CSV`, not `CSV export added` or
`changes to export`. What changed for the user or the code's contract, never the file or the function.

**The body** only when the why is not obvious: the cause of a bug, a trade-off, a side effect someone will trip over.
Plain words, no filler, no list of what the diff shows:

```text
fix(import): keep the last row of a supplier file without a line break

The supplier ends its files without a newline; the reader dropped the
row it could not terminate.

Refs: M2-S1, M2-S1-AC3
```

Moving or renaming a tracked file: `git mv old new` stages both sides at once; after a plain `mv`, `git add -A`
before the commit, or the old path stays in the index.

Before the commit, read the message once against these questions: would the subject make sense in the changelog
next to the others? Does any word say "and"? (Then it is two commits.) Is anything in it a secret, a host name, a
local path? Is it the why, or the diff told again?

## 2. The three variants

The user chose the variant in the mandatory item `permissions` (GIT-09). The step commits are the same in each; only
where they go differs.

**Local only, and local first until the upload: everything on `main`.**

```bash
git switch main                       # once; there is no other branch
# … the step …
git add <files of the step>
git commit                            # the hook runs the fast gates and the "Current state" check
# … at the milestone end, after the version step (aquarium-release §3):
git tag -a v0.2.0 -m "M2: Invoices"
```

No branch, no push, no remote. A crash loses nothing that was committed.

**Full GitHub, and local first after the upload: a branch per milestone (GIT-03).**

```bash
git switch main && git pull --ff-only
git switch -c milestone/m2-invoices
# … every step: commit on the branch; push it when `permissions` allows pushing:
git push -u origin milestone/m2-invoices
```

Nothing is ever committed on `main` itself; the session summary and an extra fix go on the branch of the current
milestone. Between two milestones, the next branch is opened first.

## 3. The milestone end in Git

After the positive functional check (GIT-05) and the version step (`aquarium-release` §3), which is the last commit:

**Without GitHub:** the annotated tag on that commit, as above. `git log --oneline --decorate -3` shows it.

**With GitHub (GIT-07):**

```bash
git push origin milestone/m2-invoices
gh pr create --base main --head milestone/m2-invoices \
  --title "M2: Invoices" --body-file <file with the criteria met and the report's link>
gh pr checks --watch                   # the CI must be green
gh pr merge --merge --subject "Merge milestone M2: Invoices" --body-file <same file> --delete-branch
git switch main && git pull --ff-only
git tag -a v0.2.0 -m "M2: Invoices"   # on the merge commit, now the tip of main
git push origin v0.2.0
git branch -d milestone/m2-invoices    # if it is still there; -d refuses unmerged work
```

When the user merges on GitHub instead, the agent deletes the branch afterward all the same:
`git push origin --delete milestone/m2-invoices` if it is still on GitHub, then `git switch main`, `git pull
--ff-only` and `git branch -d milestone/m2-invoices`. Every merged branch goes, a fix branch as well (GIT-09).

Always "Create a merge commit" (`--merge`), never squash or rebase: the step commits stay, and the merge commit
groups them. The merge is done by whom the working agreement says (agent, after the user's review, or the user).
A push, a pull request and the tag's push are within what `permissions` grants; the first publication of something
new waits for the user's explicit go (GIT-10). Pushing a tag publishes nothing; a release is a separate decision in
`aquarium-release` §6.

**Branch protection (GIT-11)**, once, after the user's permission, as soon as the history is on GitHub:

```bash
gh repo edit --enable-merge-commit --enable-squash-merge=false --enable-rebase-merge=false --delete-branch-on-merge
gh api -X PUT repos/<owner>/<repo>/branches/main/protection --input protection.json
```

with `protection.json` requiring a pull request and the CI's status checks on `main`. For a private repository
without a paid plan GitHub refuses the second command; the workflow then holds by discipline, and the milestone
report names the gap.

## 4. Correcting mistakes

| The mistake | Not pushed yet | Already pushed |
| --- | --- | --- |
| the message of the last commit is wrong | `git commit --amend` (the hook compares "Current state" with the commit before) | it stays; the next commit is right |
| a file is missing in the last commit | `git add <file>`, `git commit --amend --no-edit` | a new commit `fix: …` |
| a step's commit is wrong in substance | a new `fix: …` commit with its test (GIT-04) | the same |
| a whole commit must go | `git revert <hash>`, the body says why | the same; never `reset` of pushed history |
| a deviation turns out wrong (autonomous mode) | `git revert` of its own commits; the ADR gets `Status: rejected` | the same |
| a secret was committed | stop; tell the user; the secret is replaced at its service, because history keeps it (`aquarium-security` §4) | the same; a rewrite of the history is the user's decision, never the agent's |
| commits on the wrong branch, not pushed | `git switch -c <right branch>` keeps them; the user is told before anything is moved | the user decides |

`git reset --hard`, `git checkout .`, `git restore .`, `git clean -fd` and `git branch -D` lose work: never on
changes the agent did not make, and on its own only after saying what goes (`aquarium-security` §9). Interactive Git
(`rebase -i`, `add -p`) is not used: agents cannot answer its prompts, and it hides what was changed.

## 5. Reading the history

| Question | Command |
| --- | --- |
| what happened in this milestone | `git log --oneline v0.1.0..HEAD` (or since the template commit) |
| which commits belong to a step | `git log --oneline --grep "Refs: M2-S3"` |
| which commit proves a criterion | `git log --oneline --grep "M2-S3-AC1"` and `git grep -n "M2-S3-AC1" tests frontend/tests` |
| what the last version was | `git describe --tags --abbrev=0` |
| what changed since the last green check | `scripts/gates check` knows it; by hand `git diff --stat` |

> **File:** `.agents/skills/aquarium-workflow/references/guide-modes.md`

# Modes, the working agreement and stops

How the agent explains the three modes, asks the working agreement, stops and reports, and how autonomous mode runs
without questions. The binding rules are AUT-01 to AUT-11 in [rules-autonomy.md](rules-autonomy.md); the form of
every question is in `aquarium-questions`.

## 1. Explaining the modes

The mode is a preference (PRI-09): three equal options, none marked. It is asked once the plan's content is clear,
together with the working agreement, in the user's working language and without jargon. A good explanation says, for
each mode, what the user will do, how long the build takes and how often it stops:

```text
How closely do you want to follow the build? All three build the same program with the same rules and the same
quality; only who decides and how often I stop differ. You can switch at any time with one sentence.

1a Autonomous – you approve the plan, I build it without stopping and ask the few questions only I cannot answer
   at the end. The shortest way; you see the result when it is done.
1b Guided – I decide the technical things myself and record them; I ask you when the content or the structure
   could go more than one way, at important decisions and when I am in real doubt. After every step a short note
   from me. Somewhat longer: the build waits at each question.
1c Expert – like guided, and you also decide the technical questions (packages, custom code, the cut of the modules),
   in rounds of up to three, each with my recommendation. Clearly the longest: I stop often and ask a lot.
```

When the user picks **autonomous**, the agent names what comes with it in the same answer: the deviation authority,
its ladder, its six criteria and its block list (AUT-05 to AUT-08), in two or three sentences, and that every
deviation will open the final report (AUT-11).

## 2. The working agreement

Asked in the same round or the next, by the kind of every point (AUT-04). Expert questions come with a
recommendation, and "everything as recommended" covers them; preferences come as equals.

| Point | Kind | What the agent says with it |
| --- | --- | --- |
| checks during the build | preference, from the plan | the minimum always holds: `fast` on every commit, `check` per step, `verify` at the milestone, `full` before a release and in the closing milestone; the test package and further tests are the user's answer to `testing` (PLN-05), not asked twice and not recommended (QUA-14) |
| report pauses | preference | after every step / every milestone / only at the end; not asked in autonomous mode |
| planned stops for usage limits | preference | §3; asked in every mode |
| user acceptance | preference | the user looks at milestones with a visible result before the version |
| independent review | expert question | per milestone (recommended) |
| new session per milestone | expert question | yes (recommended): a fresh context reads the records, not the memory |
| single-agent or multi-agent mode | mandatory question, preference | asked in every mode, autonomous included, never recommended: alone, or with helper agents on bounded parts (at most two at once, or the number the user names); with it the trade in plain words: faster through parallel work, but considerably more tokens, higher costs and the rate and usage limits reached much sooner; no helper before the answer (AUT-04, AUT-12) |
| step commits | preference | agent / agent prepares, user commits; autonomous: the agent |
| milestone merge (with GitHub) | preference | agent / after the user's review / user; autonomous: the agent |
| playground on the agent's initiative | preference | allowed / only after asking (PLN-20) |
| installations in the dev environment and the playground | preference | ask every time / allowed in advance for this project (AUT-09); never the host |

The answers go into `records/plan.md` (`workflow_agreements`, `autonomy_level`). A change later takes one sentence of
the user's; the agent writes it into the plan and `records/decisions.md` and follows it from the next step on.

## 3. Planned stops for usage limits

A planned stop is neither a question nor a report pause: the agent stops so that the user's AI tool does not reach
its usage limit in the middle of a step. It is asked in every mode, autonomous included:

```text
Your AI tool can only work a certain amount per period. If it reaches that limit in the middle of a step, the step
is left half done. The more often I stop, the smaller that risk, but the longer the build takes and the more often
you have to say "continue". Where should I stop and wait?
2a Straight through   2b After every milestone   2c After every step   2d After every part of a step
```

| Option | The agent stops | State at the stop |
| --- | --- | --- |
| straight through | only where the mode and the report pauses stop anyway | – |
| after every milestone | after the version step (GIT-07) | clean, tagged |
| after every step | after the step's commit | clean |
| after every part of a step | after the test is written, after the code is green, after the documentation | the step uncommitted; its files in `git status` |

**Close to the limit without an agreed stop:** when the tool shows that its limit is near (a warning, a shrinking
budget the tool reports), the agent stops at the next resumable point (GIT-12): it finishes the part it is in, or
leaves it cleanly uncommitted, and gives the stop report. Never a commit with a red gate to save the state.

## 4. The stop report

At every stop, planned or not, the same short report, then the agent waits for the user's word:

```text
Stop (planned: after every step).
Where we are: M2 Invoices, step M2-S3 of 5 done (commit 3f9c2a1).
Done: import, list and CSV export of invoices; gates check green.
Missing: in M2 the Excel export (S4) and the monthly mail (S5); in the plan M3 and M4.
Estimate: M2 needs about two more steps of this size; the mail depends on the SMTP settings the user still owes.
Say "continue" when you want me to go on.
```

It asks nothing to decide. A question that is due anyway is asked separately, by `aquarium-questions`.

## 5. Autonomous mode in practice

**The ladder (AUT-06).** For each failing criterion or gate the agent keeps a short log in `records/plan.md`, plan
changes and deviation log:

| Level | Examples of an attempt |
| --- | --- |
| 1 correct | the error in the chosen solution: a wrong query, a missing case, a race fixed with the transaction `aquarium-data` prescribes |
| 2 rebuild | within the rules: another algorithm, a job instead of a request, a module recut, a step split in two |
| 3 deviate | outside the rules, under all six criteria of AUT-07: a tool beyond the package, another pattern |
| end | the criterion counts as not met, the rest of the plan goes on, the report names it |

Each attempt: what was tried, which check, what it said. Three attempts per level; no level skipped, even when level 3
looks faster.

**A deviation (AUT-07)** gets its ADR in `docs/adr/` before its commit: the trigger with the error output, the six
earlier attempts, the means that did not suffice, the deviation, the rejected alternatives, the consequences for the
architectures, the image size, maintenance and licenses. Its commits are separate and name it in the body ("Deviation, see ADR 0012."); a
revert undoes them. `AGENTS.md` section 7 gets the row.

**The block list (AUT-08)** is never crossed. What only the user may decide (publishing, deleting, a license of W3, a
new fact or preference) is collected (AUT-10): the safe default now (keep, do not publish, do not delete), the option
easiest to change for a fact or a preference, marked "provisional" in `records/decisions.md`; the question in the
list of the closing milestone.

**New session per milestone** where the tool allows it: the next milestone starts from `AGENTS.md`, the plan and the
records, not from the conversation (GIT-12).

**At the end** the final report opens with the deviation log (AUT-11), then the questions collected; each deviation
can be reverted on its own.

## 6. Guided and expert in practice

- **Guided:** the agent decides everything technical by the skills and records it (AUT-03). It asks when the content
  or the structure could go two ways ("the supplier's CSV or its API as the source?", "an invoice locked after sending, or
  editable with a history?"), at W1–W7, and in real doubt. After every step the short step report, without stopping
  (AUT-01); it waits only at the agreed report pauses and at questions it cannot work around.
- **Expert:** in addition the technical questions, bundled at most three per round, each with the recommendation
  from the skills and its reason in one line. Coarser than a code review: which package, custom code or a patch, the cut
  of the modules, the shape of a port; never the name of a variable.
- **In both,** independent work goes on while a question waits; the step that needs the answer waits.

> **File:** `.agents/skills/aquarium-workflow/references/guide-sessions.md`

# Sessions: start, resume, progress, end, handoff

How a session finds its place, how it shows progress when asked, and how it ends so that any session in any AI tool
can continue. The binding rule is GIT-12 in [rules-git-workflow.md](rules-git-workflow.md); the session summary and
"Current state" are written as `aquarium-documentation`,
[guide-decisions.md](../../aquarium-documentation/references/guide-decisions.md) §4 and §5, describe; writing for the
next agent is `aquarium-main`, [guide-working.md](../../aquarium-main/references/guide-working.md) §7.

## 1. Starting a session

The agent knows nothing from earlier sessions; the files know everything. In this order:

1. `AGENTS.md`: section 9 "Current state", then sections 6 to 8 (decisions, deviations, project rules).
2. The newest summary in `records/sessions/` (`ls records/sessions | tail -1`).
3. `git status` and `git log --oneline --decorate -10`: the last commit should be the step "Current state" names.
4. The step in `records/plan.md` that "Next" names, with its acceptance criteria and the working agreement.
5. The check for a newer template version, once per session (REL-13, `aquarium-release` §7).

Then a short message to the user, in the working language: where the project stands, what comes next by the plan,
anything that does not fit (below). The build goes on as the mode and the agreed stops say; a user who says
"continue" has given the word.

**When the files disagree:**

| Found | What it means | What to do |
| --- | --- | --- |
| uncommitted changes that fit the step "Next" names | a planned stop after a part, or an interruption | read the diff; the stop report or the summary says which parts are done; go on from there |
| uncommitted changes that fit no step | someone else worked, or a session crashed mid-edit | name them to the user; never discard or commit them unasked |
| "Current state" names a step the log does not show | the step was not committed | the step is not done; check its files, finish it or start it over |
| the log shows commits after the step "Current state" names | a commit without the state, or one made outside the workflow | name it; bring "Current state" in line in the next commit |
| a half-finished merge, rebase or cherry-pick (`git status` says so) | a crash in the middle | name it; `git merge --abort` or `--continue` only with the user |
| a red gate on the last commit | the hook was bypassed, or the environment changed | run `scripts/gates check`; the fix comes before the next step |
| an open question in "Open points" that the user may have answered | the answer lives in the chat of another session | ask once; never answer it from a guess |

## 2. A new session per milestone

When the working agreement says so (recommended, AUT-04), every milestone starts in a fresh session. The previous one
ends at the milestone end with its summary; the new one starts with §1. Where the tool can start a sub-agent or a
background session, the agent may do so for the next milestone, seeding it only with pointers: "Read `AGENTS.md`,
section 9, and follow the skill `aquarium-workflow`." Everything else it reads from the files, so nothing is lost
when the context is new. Agents that work in parallel do so only on bounded parts, at most two helpers at once, each
with a written brief (AUT-12); they leave the heavy gates to the main agent at the milestone end (QUA-14, "Several
agents at once").

## 3. Progress, when the user asks

"How far are we?" gets a read-only overview from the files, never a guess and never a change:

| Source | Gives |
| --- | --- |
| `records/plan.md` | the milestones, steps and criteria |
| `git log --oneline --grep "Refs: M"` | which steps are committed |
| `git tag -l "v*"` | the versions so far |
| `AGENTS.md` "Current state" | the step now and the open points |
| `records/plan.md`, the suggestions list | ideas waiting outside the scope |
| `records/reports/` | the reports of closed milestones, what was not met |

```text
Progress: M2 of 4, step 3 of 5.
M1 Base         done   v0.1.0
M2 Invoices     3/5    S4 Excel export next
M3 Reminders    –
M4 Closing      –
Open: the second supplier's sample file (asked 2026-12-03). Suggestions waiting: 2.
```

Counts come from the plan and the log; a percentage only when the steps are of a similar size, and then rounded.

## 4. Ending a session

When the user ends the session ("enough for today", "I'll switch to another tool"), or before the agent's tool
limit cuts it off:

1. **The step in progress:** finish it if that takes minutes, or leave it uncommitted and say which parts are done.
   Never a commit with a red gate or without its documentation to "save" it.
2. **"Current state"** is right for the last commit (GIT-12). Uncommitted parts are named in the summary, not in a
   commit.
3. **The session summary** in `records/sessions/<YYYY-MM-DD>-<nn>-<slug>.md` from the template `session-summary.md`:
   the goal, the tool and model, what the user brought in, what the agent understood, the decisions with their
   `D<n>`, what was done with the commits, what is open, the next step. A summary, not a transcript: what a person
   who missed the session needs, nothing a file already says (point to the plan, the ADR, the commit instead).
4. **Commit the summary** on its own: `chore(records): add the session summary of <YYYY-MM-DD>`, where the
   milestone's work goes (on `main` locally, on the milestone branch with GitHub). The hook lets a commit that touches
   only `records/` pass without a new "Current state". With the step's parts still uncommitted, the summary waits
   uncommitted with them.
5. **Tell the user** in two or three lines: what was done, where the next session starts, what waits for them.

No secrets anywhere in it: no token, no password, no key from an example file, no personal data the user did not put
into the records themselves.

## 5. Handing over to another AI tool or person

Aquarium works the same in every tool that reads `AGENTS.md`; the handoff is the session end of §4. In addition:

- **Nothing lives only in the chat.** A decision, an answer of the user, a finding: it goes into `records/` or
  "Current state" before the session ends, or the next tool will not know it.
- **The next tool's first message** can be one line: "Continue the project: read `AGENTS.md` first." The summary and
  "Current state" do the rest.
- **For a person** taking over (a developer, the user later), the same files serve; a separate handoff document is
  written only when the user asks for one, then from the records, with every fact pointing to its file and nothing
  invented to fill a section. Credentials are named with where to find them, never with their values.
- **Planning, before the setup step,** has no commits yet: the summary and `records/plan.md` are the state, and the
  setup step commits them (SET-12).

> **File:** `.agents/skills/aquarium-workflow/references/guide-step.md`

# One step, from the plan to the commit

How a build step runs: reading it, finding the place in the code, the slices test first, staying inside its scope,
the proof, the commit and the report. The binding rules are GIT-04, GIT-06 and GIT-12 in
[rules-git-workflow.md](rules-git-workflow.md), AUT-01 to AUT-03 in [rules-autonomy.md](rules-autonomy.md), QUA-10,
QUA-14 and QUA-15 in `aquarium-testing` and `aquarium-code-quality`, DOC-09 in `aquarium-documentation`, PLN-13 in
`aquarium-planning`.

## 1. Before the first line

1. **Read the step in `records/plan.md`:** its goal, its acceptance criteria (`M2-S3-AC1` …), the modules it touches,
   what the plan says it does not do. Read "Current state" in `AGENTS.md`: the step may be half done.
2. **`git status` and `git log --oneline -5`.** The tree is clean, or it holds exactly the uncommitted parts of this
   step (planned stop after a part, §8). Changes the agent did not make are named to the user and left alone.
3. **Find the place in the code.** Search for what the step needs before writing anything: the use case that already
   does half of it, the module that owns the data, the helper that formats it, the component that shows it
   (`git grep -n`, the module's `__init__.py`, `config/build/blocks.toml`). Copy the shape of the nearest canonical
   example in the template code: a catalog command, a port and its adapter, a view (ARC-08).
4. **Name the seams.** The acceptance criteria say what must hold; the seam is where a test observes it: the use
   case's result, the command's output, the API's answer, what the page shows. Write them down for yourself in one
   line each ("M2-S3-AC1 at the `export month` command: a CSV with one row per invoice"). A criterion with no seam to
   observe it is a gap in the plan: ask, do not guess (AUT-01 decides how).
5. **An unclear cause comes first.** When the step meets behavior nobody understands yet (a test that is already red,
   an error in a module the step only reads), the step stops for the investigation of `aquarium-debugging`: evidence,
   one cause that explains it, then the fix as its own commit (`fix: …`), then the step goes on.

## 2. The slices, test first

The loop is in `aquarium-testing` §3; in short:

- **One slice at a time:** one criterion's case, one test at its seam, red for the right reason, the least code that
  turns it green; then the next case. Never all tests first: they test the design you imagined, not the one the code
  needs.
- **The vertical slice:** a step that adds a function goes through every layer it needs in the same slice (domain,
  use case, catalog command, the API and the view when the plan asks for them), so that the first green test already
  runs end to end at its seam.
- **Run what you touch while you work, and only that:** `scripts/dev pytest tests/unit/modules/<module>` or one file,
  `scripts/dev scripts/vue.py related <file>`; the types with `scripts/dev mypy`. These are for the loop, never
  a whole level; `scripts/gates check` decides once, at the end (QUA-14).
- **Tidy while green,** inside the step: a name, a duplicate, a long function you just wrote (`aquarium-code-quality`).
  A restructuring of code the step did not write is a separate `refactor:` commit before the step or after it, never
  in it (QUA-15).

## 3. Exactly the step

The step's commit holds the step: its code, its tests, its documentation, "Current state". Nothing else.

| Found during the step | What happens |
| --- | --- |
| a bug in code the step uses, which the step's tests expose | fixed first as its own `fix:` commit with its test, named in the step report |
| a bug elsewhere, not needed for the step | noted in "Open points" and the step report; not fixed now |
| an idea of your own: an option, a setting, a nicer flow | the suggestions list in `records/plan.md` (PLN-13); never built unasked |
| the step needs more than the plan says: another module, a new package, a changed data model | said openly; who decides follows the mode (§6); never absorbed silently |
| the step cannot meet a criterion as written | the correction loop or the ladder (§7); never narrowed, deferred or dropped silently |
| a test of another step breaks | the step broke it: fixed in this step; a test is never weakened to pass (AUT-08) |
| code that looks unused or wrong but is outside the step | left as it is; named in the report |

The narrowest place wins: a fix goes into the layer that owns the wrong behavior, not into the caller that suffers
from it, and it keeps the surrounding behavior and the user's own changes as they are.

## 4. Documentation in the same commit

Before the commit, every document the step changes the truth of is brought in line, in every documentation language
(DOC-09): the function's entry in `docs/functional-spec.md` (without its line `- **Planned:** …` once the step builds
it, DOC-05), `docs/cli.md` and the API documents through
`scripts/dev scripts/generate_docs.py` for a new or changed command, `docs/architecture.md` for a new module or port,
the data map in `docs/data.md` for a new table, document group or folder. The table of `aquarium-documentation` §3
says which step touches which document. A search for the old wording (`git grep -n "<old phrase>" docs README*.md`)
proves that no copy was missed.

## 5. The proof and the stop

1. **The focused tests** of the step, then `scripts/gates check` (QUA-14), once everything of the step is in place: its
   code, its tests, its documents. On the host when it exits with 3 in the dev container.
2. **Every criterion has its test,** found by its ID: `git grep -n "M2-S3-AC1" tests frontend/tests`.
3. **Stop when it is proven.** No polish, no extra tests for cases the step does not have, no "while I am here". What
   still seems worth doing goes into the report.
4. **Four results, never mixed up:** passed; failed (with the first error line); not run, and why (no Docker, no
   ARM64 machine); blocked (waiting for the user, a file, a permission). "Should work" is not a result.

A red `check` is fixed at its cause and that stage is run again; the loop of attempts is §7.

## 6. Decisions inside a step

Every decision the step needs is one of three kinds, and the mode says who takes it (AUT-01, AUT-02):

| Kind | Examples | Autonomous | Guided | Expert |
| --- | --- | --- | --- | --- |
| technical, the rules fix it | the canonical pattern, the package's tool for the purpose, a test level | agent | agent | agent |
| technical, open | which package for a general task, a fix inside a package or custom code, the cut of a module, the shape of an interface | agent | agent | user, bundled, with a recommendation |
| content, structure, facts, preferences | another source of data, the order of a flow, a wording the user will read, a look | provisional choice, asked at the end (AUT-10) | user | user |
| important (W1–W7) | deleting data, a license, publishing, a much larger plan | the block list and the collected questions (AUT-08, AUT-10) | user | user |

Every decision the agent takes goes into `records/decisions.md` at once, "decided by the agent", with the reason
(AUT-03). A question to the user follows `aquarium-questions`: the kind, the recommendation where there is one, at most
three per round. In guided and expert mode the step waits only for the question it cannot go on without; independent
work goes on meanwhile.

## 7. When it does not work

| Mode | After an attempt fails |
| --- | --- |
| guided, expert | the correction loop: fix, check again; after three rounds for the same finding, or as soon as the fix would change the plan, stop and report (GIT-06) |
| autonomous | the escalation ladder: three attempts to correct, three to rebuild within the rules, three to deviate under the six criteria; then the criterion counts as not met and the rest goes on (AUT-06, AUT-07) |

An attempt is a real change with its result written down in a line (what was tried, what the check said), not the
same run repeated. Three runs of the same red gate are one attempt. The details of the ladder:
[guide-modes.md](guide-modes.md) §5.

## 8. The commit

1. **"Current state"** in `AGENTS.md` (GIT-12): the step done, the next step with its criteria, the open points.
   Example in `aquarium-documentation`, [guide-decisions.md](../../aquarium-documentation/references/guide-decisions.md)
   §4.
2. **Stage by name:** `git add <the files of the step>`; `git status` shows nothing staged that is not the step's and
   nothing of the step left out. Never `git add -A` blindly: it takes scratch files and the toolchain archives.
3. **The message** by GIT-08: `feat(invoices): export a month as CSV` with `Refs: M2-S3, M2-S3-AC1, M2-S3-AC2`.
   Writing it well: [guide-git.md](guide-git.md) §1.
4. **The hook** runs `scripts/gates fast` and checks that "Current state" changed. Red: fix, stage again, commit
   again; never `--no-verify`. Nothing is committed with a red gate.

A planned stop "after every part of a step" (AUT-04) leaves the parts uncommitted: the stop report names exactly which
parts are done and which files hold them, so that the next session finds them in `git status`.

## 9. The step report

After the commit, a few lines in the working language (in guided mode every step, in the other modes at the agreed
report pauses, AUT-04):

```text
M2-S3 done: a month's invoices export as CSV (commit 3f9c2a1).
Proven: M2-S3-AC1, AC2 by tests; scripts/gates check green (pytest 412 passed, vitest 96 passed).
Not run: the image gates, no Docker in this session.
Decided by the agent: one export job per month, not one per day, so that a failed month runs again alone (D14).
Found, not fixed: the import ignores empty lines at the end (open point).
Next: M2-S4 export to Excel.
```

What changed and why, the checks with the numbers copied from their output, what was not run, the agent's decisions,
what was found and left, the next step. Claims about the code only where a command or a file showed them. How to
write it plainly: `aquarium-main`, [guide-working.md](../../aquarium-main/references/guide-working.md) §5, §6.

---

# Skill: aquarium-debugging
> **When to use:** Finding and fixing an Aquarium defect: the symptom apart from guesses, a fast command red on exactly this bug (pytest at the right seam, CLI on a fixture, Vitest or browser test, replayed record, git bisect), smallest failing scenario, three to five disprovable hypotheses, one tagged probe per prediction, the regression test before the fix, the fix as its own commit naming the cause, cleanup; flaky and timing bugs; Vue symptoms, Playwright traces, performance regressions, bugs in the template's own parts. Use when: a test or gate is red for no obvious reason, a test is flaky, the program or the interface misbehaves, throws, shows an error ID or a 500, the user reports something broken, a step is blocked by an unrelated failure, the user asks why something happens. Not for: status, health, logs, a 413 or memory_stage of a running program (aquarium-operations; for a 500 or 503 load both), writing tests and gates (aquarium-testing), planned new behavior (aquarium-workflow), a milestone review (aquarium-review).
> **Files:** `SKILL.md`, `references/guide-interface.md`, `references/guide-loops.md`

> **File:** `.agents/skills/aquarium-debugging/SKILL.md`

# aquarium-debugging

A disciplined way from a symptom to a proven cause and a tested fix. Three things matter most:

1. **First the loop, then the theory.** Before reading code to explain a bug, build one command that goes red on
   exactly this symptom, fast and every time. With it the cause is found by elimination; without it every theory is a
   guess.
2. **The cause is proven, not plausible.** Three to five hypotheses, each with a prediction that can fail; one
   survives because the evidence killed the others. Until then it is called a hypothesis, in the report as well.
3. **The test before the fix, the fix alone.** The minimal failing case becomes a test at the seam where the bug really
   happens, red first; then the smallest fix, its own `fix:` commit, with the cause in the message (QUA-10, GIT-08).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. Reading a running program's signals is in `aquarium-operations`; tests and gates in
`aquarium-testing`; where a fix goes in a step and the correction loop in `aquarium-workflow`.

## 1. When a task touches debugging

| The situation | What to do | Section |
| --- | --- | --- |
| a test or a gate is red and the reason is not in the message | the way below, from step 1 | §2 |
| a test is red now and then | raise the rate until it is red often enough to work with | §5, [guide-loops.md](references/guide-loops.md) §5 |
| the user reports an error ID, a 500, a 503 | the signals first (`aquarium-operations` guide-diagnosis), then a loop | [guide-loops.md](references/guide-loops.md) §1 |
| the interface shows the wrong thing, a Vue warning, a console error | the symptom table, then a Vitest or browser loop | [guide-interface.md](references/guide-interface.md) §1–§3 |
| a browser test is red, or flaky | the one test alone, its trace | [guide-interface.md](references/guide-interface.md) §4, §5 |
| it worked at an earlier commit | bisect | [guide-loops.md](references/guide-loops.md) §4 |
| it became slow | measure first, then bisect; never logs | §6 |
| no loop can be built | stop, say what was tried, ask for what is missing | §7 |
| the user only asks why something happens | the investigation, the cause with its proof; the fix only when the task or the mode allows it | §8 |
| the evidence points into the template's own parts | collect it and report it, do not patch it | §9 |

## 2. The way

1. **Write the symptom down exactly.** What the user saw or the test printed: the message, the error ID, the wrong
   value and the right one, the time, the page or the command, how often. Keep two lists while working: what was
   **seen** (an output, a log line, a value) and what is **inferred**. Show nothing secret: a password, a token, a
   cookie, an `Authorization` header become `<REDACTED>` before they appear in a command, an output or a report
   (LOG-11, SEC-05).
2. **Build the loop.** One command, run at least once, that drives the real code path and checks the user's exact
   symptom: red now, green when fixed, the same verdict every run, seconds not minutes, runnable without a person.
   Not "it does not crash", but "the total is 12.40, not 12.04". The ways to build one, in the order to try them:
   §3. Then tighten it: less setup, a sharper assertion, time and randomness passed in.
3. **Reproduce and shrink.** Run it and confirm it fails the way the user described, not with a different error close
   by. Then remove one input, record, setting or step at a time and run again; keep only what makes it fail. Done when
   removing any remaining part turns it green.
4. **Hypothesize.** Three to five causes, ranked, each with its prediction: "if X is the cause, then changing Y makes
   it go away and Z makes it worse". A cause without a prediction is a feeling: sharpen it or drop it. Show the ranked
   list to the user when they are there; they may know that #3 changed yesterday. Do not wait for an answer.
5. **Probe.** One probe per prediction, one variable at a time, the cheapest disproof first. Read a value in a test
   assertion, a `-l` traceback, a targeted log line at the boundary that separates two hypotheses; never "log
   everything and search". Every temporary line carries one tag (`DEBUG-a4f2`), so that one `git grep` finds them all
   (§4). Stop when one mechanism explains every observation and the others are disproved; if two survive, the cause
   is not known yet.
6. **The regression test, red.** The shrunk case becomes a test at the seam where the bug really happens (the lowest
   level that shows the symptom, `aquarium-testing` guide-writing-tests §9), named for the behavior that must hold,
   red for the right reason. If no seam reaches it (the bug needs two processes, a real browser, a restart), that is a
   finding: write it into the report and test at the nearest level that does reach it.
7. **The fix.** The smallest change at the cause, in the owner of the behavior, following the canonical example
   (ARC-08). The test turns green; then the original, unshrunk loop of step 2 is run once more.
8. **Clean up and commit** (§4): tags gone, throwaway files gone, the focused tests and `scripts/gates check` green
   (QUA-14). One `fix:` commit with its test; the body names the cause that proved true and how it was proven
   (GIT-08). Other bugs found on the way are not fixed in it.
9. **Report:** the symptom, the cause with its evidence, the fix, the test, what was not run, other findings.

## 3. Ways to build a loop

| Way | Fits when | How |
| --- | --- | --- |
| a pytest test | almost always: a use case, a domain rule, an adapter | `scripts/dev pytest <file>::<test>`; [guide-loops.md](references/guide-loops.md) §2 |
| the program through its CLI | the bug shows in a command, its output or its exit code | the integration test's way (`aquarium-testing` guide-writing-tests §6) with a fixture input |
| a request against the program | an API or page answer, a status code, a header | the web client of the tests, or `curl` against `scripts/dev scripts/vue.py dev` on port 5173 |
| a Vitest test | a view, a composable, a store, a form | `scripts/dev scripts/vue.py related <file>`; [guide-interface.md](references/guide-interface.md) §3 |
| a browser test | only the built app in a real browser shows it | one test of `tests/browser/`, alone; [guide-interface.md](references/guide-interface.md) §4 |
| a replayed record | the bug needs data the user has | the record, anonymized, as a fixture; run through the path in isolation |
| a property test | "sometimes the result is wrong" | Hypothesis over the input; the falsifying example becomes the fixture (QUA-12) |
| bisect | it worked at an earlier commit | `git bisect run` with a script outside the tracked files; [guide-loops.md](references/guide-loops.md) §4 |
| a comparison | two versions or two settings give different results | the same input through both, the outputs compared |
| the user's hands | only the user's browser, NAS or data shows it | numbered steps and exactly what to report back; then one of the ways above |

A loop that takes 30 seconds and fails one time in three is barely better than none; one that takes two seconds and
fails every time finds the bug.

## 4. Temporary lines and cleanup

- **Tag** every temporary line with the same tag for this bug: `logger.warning("DEBUG-a4f2", extra={"total": total})` in
  Python, `console.warn("DEBUG-a4f2", total)` in TypeScript (a warning in Vitest fails the test, so take it out before
  you read the verdict of the test itself).
- **What the gates refuse:** in Python `print` (ruff `T20`), `breakpoint()` and `pdb` (`T10`); in `frontend/`
  `console.log`, `console.info`, `console.debug` and `debugger` (ESLint). An agent has no terminal to step through a
  debugger anyway: use a value in an assertion or a tagged log line. A tagged `logger.warning` or `console.warn`
  passes every gate on purpose: only the tag finds it.
- **Throwaway files** (a trace, a screenshot, a bisect script, a captured record) go to `.git/debug/`, which no check
  sees and no commit takes.
- **Before the commit:** `git grep -n "DEBUG-a4f2"` finds nothing; `.git/debug/` is deleted; the diff holds only
  the test and the fix; a log line that proved useful for the future is a real event of the module (LOG-06,
  `aquarium-operations` guide-logging §6), not a left-over.

## 5. Flaky, timing and order

A test that is red and green without a change is a bug, in the test or in the program; never a retry, never a longer
wait. The aim is not a clean reproduction but a high rate: the seed of the red run, the test alone and in its file,
with and without parallel workers, a loop of runs; then the usual causes: another test left something behind, a wait
for a time instead of a state, a clock read twice, an order of events taken for granted. Fixed when it stays green
across several seeds. Details: [guide-loops.md](references/guide-loops.md) §5, the gate side in `aquarium-testing`
guide-gates §5.

## 6. Slower than before

Logs are the wrong tool for time. Measure a baseline first (`scripts/benchmark`, a profile, the query plan, the
request times of `/metrics`), then bisect between the fast and the slow commit with the measurement as the loop, then
fix what the profile names. Measure again before calling it fixed (QUA-08, `aquarium-operations` guide-performance).

## 7. When no loop can be built

Stop and say so: what was tried, why each way did not reach the bug. Ask the user for exactly what is missing: access
to the place where it happens, the error ID and the time, a screenshot or a screen recording with the address, a
redacted log excerpt (`docker compose logs --since 2h app`), the data that triggers it. Never guess a cause and fix it
without a loop; a fix that cannot be shown red first cannot be shown to work.

## 8. Who decides and when it stops

- **A question, not a task** ("why does it do that?"): investigate, report the cause with its proof, offer the fix.
  The fix follows when the user asks for it or the mode allows it (`aquarium-workflow` §4).
- **Inside a step** a failure the step did not cause stops the step: the cause, its own `fix:` commit, then the step
  goes on; a bug elsewhere that the step does not need goes into "Open points" (`aquarium-workflow` guide-step §3).
- **It stays red:** the correction loop stops after three rounds for the same finding, or when the fix would change
  the plan (GIT-06); autonomous mode follows its ladder (AUT-06). An attempt is a change with its result written down,
  not the same red run repeated.
- **A fix that needs more** than the bug (a migration, a new dependency, a changed interface, a changed criterion) is
  a decision by its kind and the mode, never taken silently.

## 9. A bug in the template's own parts

The Stewards, the Watcher, the Regulator, the database engine, the document writer, the gates and the scripts are the
template's.
When the evidence points there, the agent keeps the loop and the evidence, works around it in the program's code if
it can, tells the user, and writes it into `records/standards-feedback.md` (sent to Aquarium only with the user's
consent). Changing those parts in the project is a deviation by PRI-03 and PRI-06, never a quick fix.

## 10. Commands

| Command | Does |
| --- | --- |
| `scripts/dev pytest <file>::<test> -x -l -p no:randomly -n 0` | the one test, stopping at the first failure, with local values, in a fixed order, in one process |
| `scripts/dev pytest --lf` | only the tests that failed last time |
| `scripts/dev pytest <file> --randomly-seed=<seed>` | the order of a red run again (the seed is in its first lines) |
| `scripts/dev scripts/vue.py related <file>` | the Vitest tests of a file |
| `scripts/dev pytest -n 0 tests/browser/<file>::<test>` | one browser test alone |
| `scripts/dev playwright trace open .git/debug/trace.zip` | a Playwright trace from the command line ([guide-interface.md](references/guide-interface.md) §5) |
| `scripts/dev python3 -m app -vv <verb> …` | a command with its debug log on stderr, against the dev container's empty volumes |
| `git log --oneline -15 -- <file>`, `git log -S "<text>"` | recent changes of a file, the commit that added or removed a text |
| `git bisect start <bad> <good>`, `git bisect run <script>`, `git bisect reset` | the commit that brought the bug |
| `git grep -n "DEBUG-<tag>"` | every temporary line, before the commit |

## 11. Rules this skill applies

This skill has no rule file of its own. It applies: QUA-10 (test first, the regression test), QUA-08 (measure
first), QUA-12 (property tests), QUA-14 (the gates) in `aquarium-testing` and `aquarium-code-quality`; QUA-15 (a
refactoring is its own commit); GIT-04, GIT-06, GIT-08, AUT-06 in `aquarium-workflow`; LOG-05 (error IDs), LOG-06,
LOG-11 (no secrets in logs) in `aquarium-operations`; SEC-05 in `aquarium-security`; ARC-08 in
`aquarium-architecture`; PRI-03, PRI-06 in `aquarium-main`.

## 12. Traps

| Habit from elsewhere | Here |
| --- | --- |
| reading code until a theory forms | the loop first; the code is read to explain what the loop shows |
| the first cause that fits is fixed | three to five, each with a prediction; one survives the evidence |
| "it does not crash any more" as the check | the user's exact symptom, asserted |
| `print` or `console.log` everywhere, then searching | one tagged line at the boundary that separates two hypotheses |
| `breakpoint()`, `pdb`, `debugger` | an assertion on the value, `-l`, a tagged log line; the agent has no terminal to step, and the gates refuse them |
| a `sleep`, a longer timeout, a retry for a flaky test | the state waited for, the time passed in; the cause found |
| `@pytest.mark.flaky`, `xfail`, `skip` to get green | never; a flaky test is a bug |
| the fix first, the test after | the test red first, at the right seam; then the fix |
| a "while I'm here" refactoring in the fix | the fix alone; a refactoring is its own `refactor:` commit (QUA-15) |
| a catch that swallows the error | the cause fixed; an error that cannot be avoided is named with its ID (LOG-05) |
| the bug reproduced in a second container | the running one: `docker compose exec app …` (CTR-10) |
| `Fixed bug` as the message | `fix:` with what now holds; the body names the cause and the proof |
| patching the template's Steward or gate in the project | the evidence to `records/standards-feedback.md` (§9) |

## 13. Never

- A fix without a loop that was red first, or a cause reported as certain while another hypothesis still stands.
- A test deleted, weakened, skipped or marked flaky, a timeout raised, a threshold lowered to turn a gate green
  (AUT-08).
- A secret in a command shown to the user, a pasted log, a report, a test fixture or a commit.
- A temporary line, a throwaway file or a captured user record left in the commit.
- Data of the user changed, a container restarted or a volume deleted to "see what happens" without the user's yes;
  `docker compose down -v` never.
- Several bugs, or a bug and a refactoring, in one commit.

## 14. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-loops.md](references/guide-loops.md) | building the loop on the Python side: pytest options, from an error ID to a test, the CLI and the web client, a captured record, bisect, flaky and timing bugs, Hypothesis |
| [references/guide-interface.md](references/guide-interface.md) | the bug is in the Vue app or only a browser shows it: Vue symptoms and causes, Vue's debug hooks, Vitest, a red browser test, a Playwright trace |

> **File:** `.agents/skills/aquarium-debugging/references/guide-interface.md`

# Debugging the interface: Vue, Vitest, the browser

How to find a bug that shows in the Vue app or only in a real browser. The Python side is
[guide-loops.md](guide-loops.md); how the app is written is `aquarium-frontend`, how its tests are written
`aquarium-testing` guide-interface-tests.

## 1. Server or interface

First decide which side is wrong; it halves the search.

1. **The answer of the API call** that fills the view: the call alone through the `web` fixture
   ([guide-loops.md](guide-loops.md) §1), or in the user's browser the network tab. A wrong answer is a server bug.
2. **A right answer, a wrong screen** is an interface bug: a Vitest test of the view with that answer from an MSW
   handler is the loop (§3).
3. **An error no view caught** reaches the server's log as `browser_error` with `kind` (`vue`, `error`,
   `rejection`), the message, `stack`, `page` and the error ID the app showed; `type error <ID>` finds it. The built
   files have no source maps and short names, so the stack names a built file: find the code by the message and the
   page, then reproduce it with the dev server (`scripts/dev scripts/vue.py dev`, `http://localhost:5173/`), where Vite
   serves the sources, or in a Vitest test.
4. **Only in the built app** (the CSP, hashed files, the service worker, the pages outside the app, the islands):
   a browser test is the loop (§4).

## 2. Vue symptoms and their usual causes

The common pitfalls are in `aquarium-frontend` guide-web-app §7; this table starts from what is seen.

| What is seen | Usual cause | Check |
| --- | --- | --- |
| the screen does not follow a change | reactivity lost: a `reactive` or a store destructured, a plain variable instead of a `ref`, a ref inside an array, a `Map` or a `Set` read without `.value` | the value through `storeToRefs`, `toRefs` or `state.x` |
| `[object Object]` or a ref shown as an object | only refs at the top of the script are unwrapped in the template; a ref inside an object is not | destructure it to the top, or `.value` |
| a `computed` stops updating | it read a non-reactive value (a plain variable, `Date.now()`, the browser's storage) and returned before its reactive ones | every input reactive, or read before the branch |
| a watcher never fires | `watch(state.count, …)` watched the number, not the property | `watch(() => state.count, …)` |
| a `watchEffect` misses changes | only what it reads before its first `await` is tracked | read the values first, or `watch` with explicit sources |
| a watcher reads the old DOM | it runs before the DOM is updated | `flush: "post"`, or `await nextTick()` |
| a deep watcher's old and new values are the same | the object was changed in place; both point to it | copy what must be compared |
| an older answer overwrites a newer one | a watcher's request returned after a later one | the query key does it; else cancel in `onCleanup` |
| a lifecycle hook, a watcher or `provide` does nothing | registered after an `await` in `setup` or in a callback | register synchronously, do the async work inside |
| `inject` gives `undefined` or the default | no ancestor provides it, or it was provided after an `await`; a plugin installed after `mount` | the provider in the tree, synchronous; the plugin before `mount` |
| an injected value does not follow | `.value` was provided, not the ref | provide the `ref` or a `computed` |
| the parent's ref to a child has nothing | `<script setup>` exposes nothing | `defineExpose` in the child, before any `await` |
| `@click` on a component does nothing | the component neither emits `click` nor passes attributes to a clickable root | emit it, or put the listener on the element inside |
| an event arrives twice | the component emits an event with a native name it did not declare in `defineEmits`, so the native one falls through too | declare it |
| list rows swap their state, a field keeps the wrong text | `v-for` without a stable key, or the index as key | the record's ID as `:key` |
| a template ref is `null` | read before mount or after `v-if` removed the element | `useTemplateRef`, checked; read in `onMounted` or after `nextTick()` |
| "Cannot read properties of undefined" in a template | the data is not there yet (a query's data is `undefined` until its first answer), or `v-if` comes after the access | render by the query's state (`aquarium-frontend` guide-web-app §2) |
| a `v-model` field starts empty | the initial value is in a `value` attribute, which `v-model` ignores | the value in the model |
| a number field gives `""` | an empty number input is an empty string, also with `.number` | handle the empty case in the form's schema |
| the parent and the child disagree on a model | `defineModel` with a default the parent never received | the default in the parent's state |
| a change inside a model object does not reach the parent | a property was changed, the model was not set | set a new object |
| a transition does not play | the same element was reused | a `key` that changes |
| after an update, an open tab fails to load a view ("Failed to fetch dynamically imported module") | the tab still holds the old build's file names, which the new image no longer has | a reload; not a code bug |

**When the cause is not visible:** Vue's debug hooks name the dependency that tracked or triggered: `onTrack` and
`onTrigger` in the options of `computed`, `watch` and `watchEffect`, `onRenderTracked` and `onRenderTriggered` in a
component. They work only in development builds (the dev server, Vitest), never in the built app. Each line with the
tag (SKILL §4), removed before the commit.

## 3. Vitest as the loop

- `scripts/dev scripts/vue.py related <file>` runs the tests that import a file; never Vitest from the project root.
- The loop for a view: mount it with the answer that shows the bug from an MSW handler, act as the user (`trigger`,
  `setValue`, each awaited, then `flushPromises()`), assert the wrong text or state. The patterns:
  `aquarium-testing` guide-interface-tests §2–§4.
- **A warning or an error on the console fails the test** (`frontend/tests/setup.ts`). A Vue warning that suddenly
  fails a test is a finding, often the cause itself ("Extraneous non-emits event listeners", "injection not found",
  "Invalid prop"). A test that expects a message replaces the console function itself and checks what it got.
- **Red only together:** a module that keeps something across tests (a cache loaded once, fake timers left on, a
  handler not reset). `vi.useRealTimers()`, `vi.restoreAllMocks()`, `vi.resetModules()`; MSW handlers are reset after
  every test.
- **Timing:** never a fixed number of `flushPromises()` for something that appears later; wait for the element
  (`shown(selector, text)`).

## 4. A red browser test

1. **Alone:** `scripts/dev pytest -n 0 tests/browser/<file>::<test>`. The browser tests start `serve` and build the
   interface first, so the first run takes a while; later runs in the same session are faster.
2. **Read the failure:** Playwright names the locator and what it found instead (none, several, hidden, another
   text). The `page` fixture fails the test with every console error, which includes every violation of the CSP: the
   message names the blocked source or the script.
3. **Look:** `page.screenshot(path=".git/debug/<name>.png")` at the point of doubt, then read the image; or a trace
   (§5), which holds every step with its DOM, network and console.
4. **Flaky:** a wait for a time (`wait_for_timeout`) instead of `expect(locator)`, which waits by itself; an animation
   or a transition still running; a request still open when the test reads. Wait for the state the user would see.

## 5. A Playwright trace

A trace records every action of a test with a DOM snapshot before and after, the network, the console and the
errors, and the command line reads it without a window. The tests do not record one by default; for the search, add
it to the one test and remove it again:

```python
def test_the_invoice_shows_its_total(page: Page) -> None:
    page.context.tracing.start(screenshots=True, snapshots=True)  # DEBUG-a4f2
    try:
        ...  # the test as it was
    finally:
        page.context.tracing.stop(path=".git/debug/trace.zip")  # DEBUG-a4f2
```

Create `.git/debug/` first (`mkdir -p .git/debug`). Then read it. `trace open` extracts into `.playwright-cli/` below the current folder, so work inside `.git/debug/`:

```bash
scripts/dev bash -c 'cd .git/debug && playwright trace open trace.zip'          # browser, duration, counts
scripts/dev bash -c 'cd .git/debug && playwright trace actions --errors-only'   # the failed actions with their IDs
scripts/dev bash -c 'cd .git/debug && playwright trace action 12'               # parameters, log, source line, snapshots
scripts/dev bash -c 'cd .git/debug && playwright trace snapshot 12 --phase before'   # the page's accessibility tree then
scripts/dev bash -c 'cd .git/debug && playwright trace requests --failed'       # answers with a status of 400 or more
scripts/dev bash -c 'cd .git/debug && playwright trace console --errors-only'   # console errors, CSP violations included
scripts/dev bash -c 'cd .git/debug && playwright trace errors'                  # errors with their stacks and actions
```

More: `trace actions --grep "click"`, `trace request <id>` (headers and body), `trace screenshot <id>`,
`trace snapshot <id> -- eval "document.querySelector('.alert').textContent"`, `trace attachments`. The order of a
typical search: the failed action, what the page looked like just before it, a failed request, a console error.
A trace holds the cookies and the bodies of every request: it stays in `.git/debug/`, is never pasted whole and never
committed. At the end `playwright trace close` (inside `.git/debug/` as well), the two lines out of the test,
`.git/debug/` deleted.

## 6. The user's browser

When only the user's browser shows it (their data, their device, an extension, a proxy in front of the program):
ask for numbered steps they took, the address, the time, the error ID the frame showed, a screenshot, and the
messages of the browser's console. The error ID leads to `browser_error` in the log (§1). Then build the loop with
their data, anonymized, in a Vitest or browser test.

> **File:** `.agents/skills/aquarium-debugging/references/guide-loops.md`

# Building the loop: the Python side

How to get from a report or a red gate to one command that goes red on exactly this bug, and how to keep it fast and
certain. The interface side is [guide-interface.md](guide-interface.md); reading a running program's status, events
and log is `aquarium-operations` guide-diagnosis.

## 1. From a report to a loop

| The user brings | First | Then the loop |
| --- | --- | --- |
| an error ID (`E-3F9A`) | `type error E-3F9A` in the running container (`docker compose exec app <program> type error E-3F9A`, role `operate`): the event, the fields, the masked traceback | the command or request and its input from the record, as a `cli` or `web` test |
| a 500 or 503 with a request ID | `dir event --level warning --since 1h` around that time; the container log for that ID and the stacks (`docker compose logs --since 1h app \| grep 'request_id=<id>'`) | the same request through the `web` fixture |
| a command that ends with an error | the command again with `-vv` (debug details on stderr) in the dev container: `scripts/dev python3 -m app -vv <verb> …` | the same command line through the `cli` fixture |
| wrong data on a page | which API call fills it (the browser's network tab, or the view's query in `frontend/src/`); the call alone through `web` | if the answer is right, the bug is in the interface ([guide-interface.md](guide-interface.md)) |
| "it worked last week" | the version they run (`status`), `git log` since that tag | bisect (§4) |

The traceback names the line where it failed, not the line that is wrong: read up the frames to the first one in the
program's own code, then ask which value there was not what the code assumed and where it came from.

Data from the user's installation (a file, a record, an export) comes into a test only anonymized: names, addresses,
amounts and texts replaced unless the bug depends on them, and never a secret. Small data is written into the test as
literals; a larger file goes next to the module's tests as a fixture, with a comment that says what it shows.

## 2. pytest as the loop

| Option | Use |
| --- | --- |
| `<file>::<test>` or `-k "<words>"` | only the test that shows the bug |
| `-x` | stop at the first failure |
| `-l` (`--showlocals`), `--tb=long` | the local values of every frame in the traceback: often the probe that is needed |
| `--lf`, `--ff` | the last failures only, or first |
| `-n 0` | one process: the output in order, no worker in between |
| `-p no:randomly` | the order of the file, not shuffled |
| `--randomly-seed=<seed>` | the shuffled order of a red run again; every run prints its seed in its first lines |
| `--timeout=20` | a hang becomes a failure fast; the timeout prints the stack of every thread, which names where it waits (the default is 300 s) |
| `-s` | output of the code under test to the terminal instead of being captured |
| `--durations=10` | the slowest tests, when the loop itself is too slow |

What the configuration in `pyproject.toml` turns into failures, and what they mean:

- **`SocketBlockedError`, `SocketConnectBlockedError`**: the code under test reached the network; only `127.0.0.1` and `::1` are allowed. Either
  a call out that should go through `outgoing` and a fake, or a test that forgot its fake.
- **`ResourceWarning`, `PytestUnraisableExceptionWarning`**: a file or a connection was left open. The test that fails
  is the one in which the garbage collector found it, often not the one that opened it: run the file with
  `-p no:randomly -n 0`, then halve it until the opener is found.
- **A failing `xfail`** (`xfail_strict`): the bug it marked is fixed, or another one hides it. Remove the mark; never
  keep a test as `xfail` to get green.

The `events` fixture captures the log records of a test: `logged(events, Event.X)` gives one record's fields, a better
probe than reading the log by eye.

## 3. Tightening the loop

- **Narrow the scope:** the use case against its fake (`aquarium-testing` guide-writing-tests §3) is milliseconds; the
  `cli` fixture is a wired program; a `serve`, a browser or the image are seconds to minutes. Go down to the lowest
  level that still shows the symptom.
- **Pass time in:** code that reads the clock takes a `now: Callable[[], datetime]`, as the platform's limits and the
  audit do; the test passes a fixed time. A test that sleeps to let time pass is slow and flaky at once.
- **Pass randomness in:** a seed, an ID generator, an order. The bug then appears on every run, not on some.
- **Keep the filesystem to the test:** `tmp_path`; inside a Hypothesis test `tmp_path_factory.mktemp(...)`, since
  `tmp_path` is shared by all its examples.
- **Assert the symptom:** the wrong value against the right one, the message the user saw, the exit code; not "no
  exception".

## 4. Bisect

When it worked at a known commit or tag and fails now:

1. The working tree must be clean: bisect checks out other commits. Changes of the agent's own are committed or set
   aside first; changes the agent did not make are the user's, and the user decides.
2. Write the check as a script **outside the tracked files**, so that checkouts do not change it:
   `.git/debug/bisect.sh`, which runs the test or the command and exits `0` when good, `1` when bad, `125` when this
   commit cannot be judged (it does not build, the test cannot run there).
3. `git bisect start <bad> <good>`, then `git bisect run .git/debug/bisect.sh`. Each step builds the dev image anew
   when the `Dockerfile` or a lock file differs; `scripts/dev --no-build` skips that when the step's own environment
   does not matter, and the script answers `125` when it fails for that reason.
4. Read the commit it names: `git show <commit>`. The bug is in what changed there, or in what the change made
   reachable.
5. Always `git bisect reset` at the end, even when it was interrupted; then `git status` must be as before.

The same works for time: the measurement as the check, a threshold between the good and the bad numbers.

## 5. Flaky, timing and order

1. **Get it red again.** The seed of the red run (`--randomly-seed`); the test alone, in its file, with `-n 0` and
   with `-n 4`. Then raise the rate inside one container instead of starting one per run:

   ```bash
   scripts/dev bash -c 'for i in $(seq 50); do pytest -q -x -p no:randomly <file>::<test> || exit 1; done'
   ```

   A bug that fails in half the runs can be worked with; one in a hundred cannot yet: add load (`-n 8` on its file),
   shorten a timeout in the test, or repeat the critical part inside the test.
2. **Red only with others:** another test left something behind in the same worker. `tests/conftest.py` cleans up
   with autouse fixtures what a started program leaves (database claims, cache shards, documents, audit threads, root
   log handlers, the flag `serve` sets); a new kind of resource needs its own, as it drops the inherited variables
   that bind Git to a repository. Find the polluter by running the failing test after halves of the file.
3. **Red alone now and then:** a wait for a time instead of a state, an order of events taken for granted, a clock
   read twice, two processes or threads on one file. Wait for the state (a condition with a deadline, Playwright's
   `expect`); pass the time in; make the order explicit.
4. **Fixed** when the loop of step 1 stays green across several seeds and the parallel run. Report the cause; "it
   passed three times" is not one.

A flaky test is never retried, marked, skipped or given a longer wait to get green (AUT-08).

## 6. Hypothesis

- The red run prints the **falsifying example** (`Falsifying example: test_x(text='\x00a')`), already shrunk. That
  is the minimal case.
- The local example database (`.hypothesis/`, not committed) replays it first on the next run, so the loop stays red
  until it is fixed; `--hypothesis-seed=<n>` repeats a whole run.
- Keep it for good: an `@example(...)` on the property test, or a plain test with the value, named for the behavior.
  Fix, then let the property run again with the `full` profile once (`HYPOTHESIS_PROFILE=full`).

## 7. A probe that answers

| The question | The probe |
| --- | --- |
| which value arrives here | an assertion on it in the test, or `-l` on the failure |
| does this branch run at all | a tagged log line in it, or a `pytest.raises` that names it |
| which of two layers changes the value | one tagged line at each boundary, the same tag |
| what the database holds after the step | read it through the module's own query in the test, not with a second connection |
| which process or thread holds a lock | `--timeout` and its stacks; in a running program the Watcher's stacks (`aquarium-operations`) |
| how long a part takes | a measured run (`aquarium-operations` guide-performance §2), never a log of times |

Every probe is removed before the commit (SKILL §4).

---

# Skill: aquarium-review
> **When to use:** Checking work in an Aquarium program before it counts as done: rule and acceptance review in a fresh context; the independent reviewer (empty-context subagent, new session, or self-review marked not independent); range and base commit; passes hunting one kind of failure each (criteria, rules, security, failure paths, concurrency, resources, data, memory, contracts, boundaries, tests, what the user sees); findings with place, trigger, evidence, verified by trying to disprove them; severity; fixing test first; records/reviews/; done message; standards feedback. Use when: a milestone ends or the working agreement calls for a review; the user asks to review a change, a module or the program, or whether something is ready; a reviewer's report comes back; findings are to be fixed. Not for: the self-check of one's own diff (aquarium-code-quality), the plan review (aquarium-planning), the closing checklist (aquarium-closing), the security passes (aquarium-security), a known bug's cause (aquarium-debugging).
> **Files:** `SKILL.md`, `references/rules-review.md`, `references/guide-findings.md`, `references/guide-passes.md`

> **File:** `.agents/skills/aquarium-review/SKILL.md`

# aquarium-review

How work is checked before it counts as done. Three things matter most:

1. **Try to break it, do not bless it.** A review that asks "is this good?" finds nothing. Ask of every change: which
   input, which failure, which order, which second call makes it wrong; which simpler form would do the same. If no
   way to break a part can be found after a real attempt, that is a result too, said plainly.
2. **A finding is proven or it is not a finding.** A place that can be found again, the trigger, the bad result, and
   the evidence; then one more attempt to disprove it before it is reported. What cannot be decided from what is
   visible is reported as unverified, with the exact piece that is missing.
3. **Review first, repair second, and say what was not checked.** The review changes nothing; fixes follow as their
   own commits with a test first, and are looked at again. Every pass not run, every check that could not run, is
   named.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The security passes are in `aquarium-security`, the gates in `aquarium-testing`, the
milestone end and the correction loop in `aquarium-workflow`.

## 1. When a task touches review

| The situation | What to do | Section |
| --- | --- | --- |
| a milestone ends, or a step ends and the working agreement says "per step" | the rule review and the acceptance review over the range (REV-01) | §2, §3 |
| the closing milestone | both reviews over the whole project, every pass (FIN-11, `aquarium-closing`) | §3 |
| the user asks to review a change, a module, the program, or whether it is ready | the passes the range needs, in a fresh context when the tool allows it | §3, [guide-passes.md](references/guide-passes.md) |
| a reviewer's report comes back | read it as the builder: each finding checked, answered, recorded | [guide-findings.md](references/guide-findings.md) §6 |
| findings are to be fixed | after the report, one at a time, test first; then the fixes reviewed | §6 |
| the plan is ready for approval | the plan review of `aquarium-planning` (PLN-21), with the method of §3 | – |
| a step is done and about to be reported | the self-check of `aquarium-code-quality`; it is no review | – |
| a rule of Aquarium was missing or wrong for the program | standards feedback, collected, sent only with consent (REV-05) | §8 |

## 2. Two reviews, two questions

- **The rule review** (`review-rules.md`): does the range follow the rules of the skills, the project rules and
  recorded deviations in `AGENTS.md`, and the canonical patterns of the template? It carries the failure passes the
  range needs (guide-passes.md §2).
- **The acceptance review** (`review-acceptance.md`): is every acceptance criterion of the range built and decided by a
  test, does the functional specification match, is nothing built that the plan does not carry?

They run apart, because each can pass while the other fails: code that follows every rule can build the wrong thing,
and the right thing can be built against the rules. Their findings are reported side by side, not merged into one
ranking. How often they run is part of the working agreement (AUT-04: per step, per milestone, which is recommended,
or only at the end); the closing milestone always reviews the whole project.

## 3. The way

1. **Fix the range and its base.** The step commits are done, `git status` is clean; the range is the commits since
   the previous version tag, with GitHub the milestone branch against `main`, in the closing milestone the whole
   project. Note the base and the head commit.
2. **Machines first.** The gates of the milestone end (`scripts/gates verify`, in the closing milestone `full`, and
   `scripts/gates mutation` when the test package has it, QUA-14) are green on the head commit; a result from an earlier
   commit does not count. A red gate is a finding before any reading starts. The surviving mutants, if any, feed pass
   16.
3. **Choose the passes** from what the range contains (guide-passes.md §2). A pass that does not apply is named with
   its reason.
4. **Hand it to an independent reviewer** (REV-02, guide-findings.md §5): a subagent with an empty context and only
   the filled prompt, one per review; without subagents a new session; only as the last resort a self-review, called
   "not independent" in the record. Never a fork of the builder's context.
5. **The reviewer** builds the picture of the range first (guide-passes.md §1), runs the passes one question at a
   time, records what each inspected, also where it found nothing, verifies every candidate by trying to disprove it
   (guide-findings.md §3), scores it (§5) and writes the record to `records/reviews/`.
6. **The builder reads the report** (guide-findings.md §6): each finding found again and checked, accepted, rejected
   with the place that disproves it, or left unverified with what is missing; a skipped pass is a gap to close.
7. **Fix** (§6), then review the fixes.
8. **Report** in the milestone report (REV-04) and say "done" only as REV-03 allows (§7).

## 4. The passes

Seventeen passes, each one kind of failure, each with where to look in an Aquarium program:
[guide-passes.md](references/guide-passes.md).

| No. | Pass | No. | Pass |
| --- | --- | --- | --- |
| 1 | plan and criteria | 10 | hot paths |
| 2 | rules and patterns | 11 | memory and growth |
| 3 | security (seven passes of `aquarium-security`) | 12 | calls outside the program |
| 4 | failure paths | 13 | the catalog as a contract |
| 5 | duplicate delivery | 14 | module boundaries |
| 6 | consistency boundaries | 15 | data in the right place |
| 7 | concurrency | 16 | tests that would catch it |
| 8 | resources | 17 | what the user sees |
| 9 | data access | | |

Passes 1, 2 and 16 run in every milestone review; the closing milestone and a release run all of them.

## 5. Findings and what blocks

- **A rule finding** names the rule ID and `file:line`; **a criterion finding** the criterion ID and its test or the
  missing one; **a failure finding** the form of guide-findings.md §1 (place, trigger, evidence, controls checked,
  failure, impact, fix direction, the test that would prove the fix).
- **Status:** candidate while the pass runs; confirmed, unverified or rejected after the verification. Only confirmed
  findings count in the result; unverified ones are listed with the missing piece.
- **Consequence** (guide-findings.md §4): **blocking** (a criterion not met, critical or high harm, a pattern the next
  steps would copy, a gate or test weakened): no version and no merge until it is fixed or the user decides.
  **Should fix:** fixed in the milestone or justified in the milestone report. **Note:** into "Open suggestions".
- **Earlier findings** put off before are checked again in every review (guide-findings.md §8).

## 6. Fixing after a review

- The review changes nothing: no fix, no reformatting, no package, no data until the report is written. A fix mixed
  into a review hides what was found and is reviewed by nobody.
- Each finding: the test that catches it, red first, then the smallest fix at the cause, one `fix(<scope>): …` commit
  per finding with its ID in the body (QUA-10, GIT-08).
- The correction loop applies (GIT-06): three rounds for the same finding, or a fix that would change the plan, and
  the milestone stops; autonomous mode follows its ladder (AUT-06). A test is never weakened, a gate never lowered to
  close a finding (AUT-08).
- The fix commits get a second look with the passes their findings came from: for the finding, and for what the fix
  broke. A blocking finding is closed only by that look (`M<n>-fix-review.md`).

## 7. Done, the report, and the words

- **"Done"** only with green gates at the agreed level on the final commit, the reviews of the working agreement done
  and their blocking findings closed (REV-03). Whatever could not run (an architecture, a device, a pass that needs
  something not there) is named. There is no "tested" without a run and no "reviewed" without a record.
- **The milestone report** follows the order of REV-04 (deviations first, then unmet criteria, then what was not run)
  and links the review records; every finding that was not fixed stands there with its justification.
- **The words:** what was checked and what was found ("no blocking finding in passes 1, 2, 4–6 and 16 over M3;
  pass 12 does not apply; not run: the ARM64 image"). Never "secure", "bug-free", "production-ready" or "fully
  reviewed".

## 8. Standards feedback

When a rule of Aquarium was missing, unclear or wrong for the program (REV-05): a rule specific to the program goes
into `AGENTS.md`, "Project rules", in the rule form (PRI-10, DOC-14); a gap of Aquarium itself into
`records/standards-feedback.md`, without project code, data, names or paths. During the work it is only collected;
after the done message it is shown in full and sent as an issue to the template repository only with the user's
consent. The agent never changes the Aquarium rule files (PRI-06).

## 9. Rules of this area

The binding text is in [rules-review.md](references/rules-review.md). Cite the IDs in plans, commits and reviews.

| ID | Rule in one sentence |
| --- | --- |
| REV-01 | A rule review and an acceptance review in a fresh context, at the frequency of the working agreement and over the whole project in the closing milestone; results in `records/reviews/`, every finding fixed or justified |
| REV-02 | The most independent method the tool offers: a subagent, else a new session with the prompt, else a self-review marked "not independent" |
| REV-03 | "Done" only with green gates at the agreed level, and everything not run named |
| REV-04 | Reports in a fixed order: deviations, unmet criteria, not run, collected questions, results, the agent's own decisions, suggestions, next steps |
| REV-05 | Rule gaps collected quietly, shown after the done message, sent to Aquarium only with consent |

Applied here as well: AUT-04 (the frequency), AUT-06, AUT-08 (in `aquarium-workflow`); GIT-05, GIT-06, GIT-08 (in
`aquarium-workflow`); QUA-10, QUA-14 (in `aquarium-testing`); PLN-13, PLN-21 (in `aquarium-planning`); FIN-11 (in
`aquarium-closing`); ARC-08 (in `aquarium-architecture`); SEC-13 (in `aquarium-security`); PRI-06, PRI-10 (in
`aquarium-main`); DOC-14 (in `aquarium-documentation`).

## 10. Traps

| Habit from elsewhere | Here |
| --- | --- |
| "review this and tell me if it is good" | "find what breaks it": the stance decides what is found |
| one read-through of the whole diff | one pass, one question, over the whole range; then the next |
| "nothing found" for a pass | what was inspected, by name; a silent pass reads as clean when nobody looked |
| a finding without a place, or "consider edge cases" | `file:line`, the input or the order that breaks it, the bad result |
| every suspicion reported | each one tried against the code once more; disproved ones listed as rejected |
| high severity for a chain of guesses | a guess is at most medium and unverified; critical needs the visible path |
| the reviewer forked from the builder's chat | an empty context and only the prompt; the builder's reasons are what it must question |
| two agents agreeing as proof | a run, the code, or the documentation of what is outside |
| the review fixes as it goes | the report first; each fix its own commit with its test, then looked at again |
| the reviewer's findings accepted or dismissed wholesale | each one found again, checked, answered in the record |
| a gate green on an earlier commit | the gates on the head commit of the range |
| "secure", "ready", "fully reviewed" in the report | what was checked, what was found, what was not run |

## 11. Never

- A finding argued away, lowered or left out to make the report cleaner, or a test weakened, a gate lowered or a
  check switched off to close one (AUT-08).
- "Done", "tested" or "reviewed" without the run or the record behind it.
- An invented line number, an unseen setting or middleware taken for granted, a known vulnerability claimed from
  memory.
- A fix made during the review, or several findings fixed in one commit.
- A self-review presented as independent, or a same-model review as a third party's.
- A secret, a personal value or a record of internal or external data in a finding, a record or a standards feedback.

## 12. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-review.md](references/rules-review.md) | every milestone check and the closing milestone: the binding rules REV-01 to REV-05 |
| [references/guide-passes.md](references/guide-passes.md) | running a review: the context, which passes a range needs, what each pass looks for and where |
| [references/guide-findings.md](references/guide-findings.md) | writing, proving and scoring a finding; preparing an independent reviewer; reading its report; fixing; the review record |
| `aquarium-main` `assets/templates/` | `review-rules.md`, `review-acceptance.md` (the prompts), `milestone-report.md`, `final-report.md` |
| `aquarium-security` guide-review.md | the security passes, the finding form and its verification |

> **File:** `.agents/skills/aquarium-review/references/rules-review.md`

# Review (REV)

How work is checked independently, when "done" may be said, how reports are ordered, and how feedback on the Aquarium
rules reaches the template. Load this file at every milestone check and in the closing milestone.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## REV-01 Independent rule review and acceptance review in a fresh context

**Rule.** Work is reviewed in two independent reviews, at the frequency agreed in the working agreement (AUT-04;
recommended per milestone) and always over the whole project in the closing milestone (FIN-11):

- **Rule review:** are the skill rules, `AGENTS.md` and the canonical patterns (ARC-08) followed?
- **Acceptance review:** is every acceptance criterion ID implemented and tested?

Both run in a fresh context (REV-02). The results go into `records/reviews/`; every finding is fixed or justified in
the milestone report.

**Why.** The agent that wrote the code shares its own blind spots. A fresh context reads the code as the next
maintainer will.

**Rejected alternatives.** "The gates are the review": gates check what can be measured; patterns, fitness for purpose
and the meaning of documentation cannot be measured.

**Applies when.** Milestones as agreed; the closing milestone always.

---

## REV-02 Review method per AI tool

**Rule.** The review runs in the most independent way the tool offers:

1. a subagent with its own context, if the tool has subagents;
2. otherwise a new session with the provided review prompt (`review-rules.md`, `review-acceptance.md` in
   `.agents/skills/aquarium-main/assets/templates/`);
3. otherwise a structured self-review, explicitly marked as "not independent" in the report.

**Why.** Tools differ. The order gives every tool the best review it can do and makes the limits visible.

**Rejected alternatives.** "Always a self-review": the weakest form for every tool. "Require a second tool": many
users only have one.

**Applies when.** Every review.

---

## REV-03 "Done" only with green gates; name what was not run

**Rule.** The agent reports "done" only with green gates at the agreed level. Whatever it could not run (an
architecture it could not build, a test that needs a device it does not have) it names explicitly. There is no
"tested" without a test run.

**Why.** A done message is a claim the user acts on. A claim that hides what was not checked is worse than an honest
gap.

**Rejected alternatives.** "Report done when the code looks right": looking right is not evidence.

**Applies when.** Every done message: steps, milestones, the program.

---

## REV-04 Final report order

**Rule.** The final report (and, in short form, every milestone report) follows this order:

1. Deviation log (AUT-11); "none" if empty.
2. Acceptance criteria not met.
3. What was not run or checked (REV-03).
4. Questions collected in autonomous mode (AUT-10).
5. Results: milestones, acceptance criteria met, gate results.
6. Decisions the agent made itself (AUT-03).
7. Open suggestions (PLN-13).
8. Next steps.

The templates for it are `milestone-report.md` and `final-report.md` in
`.agents/skills/aquarium-main/assets/templates/`.

**Why.** The user reads the top of a report most carefully. Putting what went differently than agreed first makes sure
it is seen.

**Rejected alternatives.** "Lead with the achievements": a report that leads with success buries the parts that need
the user's decision.

**Applies when.** Milestone reports and final reports.

---

## REV-05 Standards feedback: collect, show, send only with consent

**Rule.** The agent never changes the Aquarium rule files (PRI-06). When something goes wrong architecturally, it does
not correct it silently: it names its reasoning and, if a project-specific rule was missing, adds it to `AGENTS.md`,
section "Project rules", in the rule form (PRI-10). Gaps in the Aquarium rules that are not specific to the project
are collected in `records/standards-feedback.md`.

During the work the agent only collects; it does not ask. After the done message (for the first finished program and
after every later completed extension) it shows what it has collected and asks whether it should be sent. The user can
add their own remarks. The text:

- contains no project code, data, names or paths,
- is shown to the user in full before sending,
- is sent as an issue to the template repository `unclefish870/aquarium-template-docker-python`, matching the fields
  of its issue form, with `gh issue create` or a prefilled link to the form, only with the user's consent.

A standing go of the user for such reports (GIT-10) replaces the question and the showing within its scope: the agent
sends each report when it is ready, cleaned as above, and notes its link in `records/standards-feedback.md`.

**Why.** Only the template owner changes the rules, but the rules improve through what projects learn. Collecting
quietly keeps the work flowing; asking at the end keeps the user in control of what leaves their machine.

**Rejected alternatives.** "Ask about feedback whenever a gap appears": it interrupts the work for something that can
wait. "Send feedback automatically": it could leak project details without the user's knowledge. "Let agents fix the
rules in the project": see PRI-06.

**Applies when.** Whenever a rule gap is noticed (collect); after every done message (ask).

> **File:** `.agents/skills/aquarium-review/references/guide-findings.md`

# Guide: findings, independent reviewers and the review record

How a finding is written, proven and scored, how an independent review is prepared and read, and what goes into
`records/reviews/`. Not binding by itself; the rules are REV-01 to REV-04 in [rules-review.md](rules-review.md). The
passes that produce the findings are in [guide-passes.md](guide-passes.md).

## 1. Three kinds of findings

| Kind | Comes from | Names |
| --- | --- | --- |
| a rule finding | pass 2 | the rule ID (or the project rule in `AGENTS.md`), the place `file:line`, what the code does instead |
| a criterion finding | pass 1 | the acceptance criterion ID, its test or the missing one, what the test does not decide or the code does not do |
| a failure finding | passes 3 to 17 | the form below |

A failure finding has the form of `aquarium-security` guide-review.md §5, with the pass in its ID (`P5-F2`: pass 5,
second finding; the security passes keep their own `S<n>-F<n>`):

```yaml
id: P5-F2
title: A second `run reminder` sends every reminder again
status: confirmed               # candidate, confirmed, unverified, rejected
severity: high                  # critical, high, medium, low, info (§4)
confidence: high
location: src/app/modules/invoices/application/use_cases/remind_invoices.py:38
entry: run reminder, from the schedule `daily-reminder`, and `retry job`
evidence: process() sends the mail before it marks the invoice; the mark is written in a second transaction
controls_checked: no key on the send; `reminded` is checked, but only set after the mail went out
failure: the job process ends between the send and the mark; `cont job` sends the reminder again
impact: customers get the same reminder twice after every interrupted run
fix_direction: the mail's key from invoice and day (aquarium-backend guide-jobs.md §3), or the mark first in the item
verification: test_an_interrupted_reminder_run_sends_each_reminder_once
needs_context: null
```

A suspicion is not a finding until the trigger and the bad result can be written down. "This looks fragile" is
nothing; "with an empty `items` the total divides by zero at line 42" is a finding.

## 2. What counts as evidence

- **A place that can be found again:** `file:line`, or the function when lines moved, with lower confidence. A finding
  whose citation does not match the code is rejected.
- **Seen and inferred kept apart:** what the code, a run or a log showed; what follows from it. A chain of reasoning
  without a run is at most medium and keeps its confidence honest.
- **Run what can be run:** the test, a short script in the dev container, the command against the dev volumes, the
  query plan. A finding with the command and its output beside it needs no trust.
- **A test is proven to catch something by breaking the code:** a surviving mutant, or the line changed by hand in a
  throwaway edit, the test run, the edit reverted. A test that stays green proves nothing.
- **Behavior of something outside** (a library, the user's NAS, a service, Django's defaults): from its code, its
  documentation in `docs/reference/`, or a run. Two agents agreeing is no evidence: they share their blind spots.
- **Nothing invented:** no unseen middleware, constraint, setting or deployment fact. If it decides the finding and is
  not visible, the finding is `unverified` and names exactly what would decide it.

## 3. Verifying before reporting

Every candidate of every pass goes through the verification of `aquarium-security` guide-review.md §6: find the code
again, try to disprove it (a check upstream, a constraint, a transaction, the catalog's check, a test that proves the
opposite), mark what depends on unseen pieces as unverified, merge duplicates, score conservatively. Verifying adds no
findings; a new suspicion that comes up there starts its own pass. Do not lower a real finding to get a cleaner
report.

## 4. Severity and what it means for the milestone

| Severity | Failure findings (`aquarium-security` guide-review.md §7) | Rule and criterion findings | Consequence |
| --- | --- | --- | --- |
| critical, high | a reachable path to real harm | a criterion not met; a rule broken so that data, security or later steps suffer (a second pattern the next step will copy, a gate weakened, a test deleted) | **blocking**: no version, no merge until it is fixed, or the user decides |
| medium | needs conditions, or harms a limited part | a rule broken without that harm | **should fix**: fixed in the milestone, or justified in the milestone report |
| low, info | little harm, defense in depth | a style or a wording a tool does not catch | **note**: into "Open suggestions" of the report |

The rule review's table names the consequence (blocking, should fix, note); a failure finding names both.

## 5. Preparing an independent review

1. **A fixed base:** the step commits are done, `git status` is clean, and the report header names the base and the
   head commit. A review of a moving working tree cannot be repeated.
2. **The range:** the commits since the previous version tag (with GitHub: the branch `milestone/m<n>-<slug>` against
   `main`), or the whole project in the closing milestone (FIN-11).
3. **The passes:** chosen with guide-passes.md §2 and written into the prompt by number.
4. **The prompt:** `review-rules.md` and `review-acceptance.md` from the templates of `aquarium-main`, with the
   placeholders filled. The two reviews run apart, so that a range that follows every rule but builds the wrong thing,
   or the reverse, does not hide behind the other.
5. **The reviewer** (REV-02): a subagent that starts with an empty context and only the prompt, one per review. Not a
   fork or a continuation of the agent that built the range: it would inherit the reasons it is meant to question.
   Without subagents, a new session of the tool with the prompt; only then a self-review, which the report calls
   "not independent".
6. **Its output:** the reviewer writes its report to the file the prompt names and returns only the summary table and
   the path; a long report passed back through a chat gets cut.

The reviewer is usually the same model as the builder. Its value comes from the stance and the evidence the prompt
demands, not from a second opinion; the report says "reviewed in a fresh context", never "verified by a third party".

## 6. Reading a review as the builder

The builder does not take a finding on trust, and does not argue one away. For each one:

1. Find the place again; after the reviewer's run lines may have moved.
2. Check it as in §3. Accepted, rejected with the place that disproves it, or unverified with the missing piece.
3. A rejected blocking finding goes to the user with both sides in guided and expert mode; in autonomous mode the
   safer reading wins and the decision goes into `records/decisions.md` (AUT-03).
4. Also look at what the reviewer did not do: a pass it skipped without a reason, a "nothing found" with no place
   inspected. That is a gap of the review, to be closed before the result counts.

The answers stand in the review record beside the findings, so the next reader sees what was decided and why.

## 7. Fixing

- **The report first.** The review changes nothing; fixes come after it, so that what was found stays visible.
- **One finding, one fix:** the test that catches it, red first (pass 16 says which), then the smallest fix at the
  cause, its own `fix(<scope>): …` commit with the finding's ID in the body (QUA-10, GIT-08). Several findings in one
  commit make each fix impossible to judge.
- **The correction loop** (GIT-06) applies: three rounds for the same finding, or a fix that would change the plan,
  and the milestone stops and goes to the user; autonomous mode follows its ladder (AUT-06).
- **The fixes are reviewed too.** A fix is new code nobody has read yet. The passes the finding came from run again
  over the fix commits, looking for what the fix broke as well as for the finding itself; a blocking finding is closed
  only by that second look.
- **Line numbers in the report** are stale after the fixes; the record says at which commit they were read.

## 8. Findings of earlier reviews

Before a review reports, it reads the earlier records in `records/reviews/` and the "Open suggestions" of the earlier
reports. Every finding that was left for later is checked again: fixed (with the commit), still there, or no longer
relevant. One that is still there after it was put off once goes to the user, with the cost of leaving it.

## 9. The review record

One file per review in `records/reviews/`, for example `M3-rule-review.md`, `M3-acceptance-review.md`,
`M3-fix-review.md`; the closing milestone `final-rule-review.md` and `final-acceptance-review.md`. In it:

1. **Header:** range, base and head commit, date, method (subagent, new session, or "not independent"), passes run.
2. **Findings** by consequence, blocking first, each in its form (§1) and with the builder's answer (§6).
3. **Unverified** ones with the missing piece.
4. **Rejected** ones in one line each, with the place that disproves them.
5. **Coverage:** each pass, what it inspected, what was clean, and the passes not run with their reason.
6. **Missing tests:** the ranked list of pass 16.
7. **Result:** the number of findings per consequence, and whether the range may get its version and be merged.

The milestone report (REV-04) links the records and lists every finding that was not fixed with its justification.

## 10. Words for the result

Say what was checked and what was found: "No blocking finding in passes 1, 2, 4–6, 13 and 16 over M3 (a1b2c3d to
e4f5a6b); pass 12 does not apply; two should-fix findings fixed (`fix(invoices): …`), one note open; not run: the
ARM64 image." Never "secure", "bug-free", "production-ready" or "fully reviewed": no review can show that, and the
user acts on the words.

> **File:** `.agents/skills/aquarium-review/references/guide-passes.md`

# Guide: the passes of a review

What a reviewer looks for, one kind of failure at a time, and where to look for it in an Aquarium program. Not binding
by itself; the rules are REV-01 to REV-03 in [rules-review.md](rules-review.md). How a finding is written, checked
and scored is in [guide-findings.md](guide-findings.md).

A pass asks one question of the whole review range. One question at a time finds what a general read-through misses,
because a general read-through looks at what the code does, not at what it fails to do.

## 1. Context first

Before the first pass, write down without judging: the commands of the range (`git diff <base> -- src/app/catalog
src/app/modules/*/commands.py`), the modules and their ports, the tables, document groups and files they keep, the
jobs and schedules, the calls outside (`outgoing`, the tool runner, the external database), the screens, and the
tests of the range. The picture decides which passes apply and where each one starts. Base: the previous version tag
(`git describe --tags --abbrev=0 --match 'v[0-9]*'`), with GitHub the branch against `main`.

## 2. Which passes

| The range contains | Passes |
| --- | --- |
| any milestone | 1, 2, 16, and every pass the rows below add |
| a new or changed command, use case or store | 4, 6, 9, 13, 14, 15 |
| a command that changes data, a job, a schedule, a webhook | 5, 6, 7 |
| input from outside, files, tools, accounts, roles, settings, a dependency | 3 |
| a call to a service, a tool, the external database | 12, 4, 5 |
| a list, an import, a job over many items, a page users open often | 9, 10, 11 |
| a cache, a collection kept between calls, a thread | 11, 7, 8 |
| a screen or a component | 17, 13 |
| a dependency of the shipped package or beyond it | 3 (pass 6 there), and the licenses in `aquarium-stack` |
| the closing milestone, a release | all of them, over the whole program |

A milestone review that is "per milestone" by the working agreement (AUT-04) runs the passes over the commits of the
milestone and over every place those commits touch. A pass that does not apply is named with its reason ("no call
outside in this range"); a pass that is silently left out reads as clean when nobody looked.

## 3. The passes

Each pass reports what it inspected, also where it found nothing: "pass 5: `send invoice`, `run reminder`,
`import invoice` inspected; `run reminder` unsafe, the others protected".

### Pass 1. Plan and criteria

Does the range do what the approved plan says, and nothing else? For every acceptance criterion of the range: the
test that names its ID, whether the test really decides the criterion (not only that something runs), and whether the
entry in `docs/functional-spec.md` matches the behavior. What the plan does not carry is a finding too (PLN-13).
Where a criterion is visible to the user (a screen, a command's output), look at it running: the browser test's
screenshot, or the command in the dev container; if that was not possible, say so. The acceptance review
(`review-acceptance.md`) is this pass.

### Pass 2. Rules and patterns

Do the changes follow the rules of the skills that cover them, the project rules and recorded deviations in
`AGENTS.md`, and the canonical example of the template (ARC-08)? A second way of doing what the template already does
(paging, calling a tool, loading a file, retrying, a form) is a finding even when it works: the next step copies it.
The signals of a hard-to-change structure are in `aquarium-architecture` guide-review.md §3, the code smells with
Aquarium eyes in `aquarium-code-quality` guide-refactoring.md §4. A finding cites the rule's ID and the place. The
rule review (`review-rules.md`) is this pass with the passes the range needs.

### Pass 3. Security

The seven security passes (input to sink, sign-in and sessions, who may do what, secrets and sensitive data,
configuration, dependencies, traces) are in `aquarium-security` guide-review.md §3, with the searches for the sinks.
Run them there, in that order; their findings join the others.

### Pass 4. Failure paths

What is left when the last step fails after the earlier ones succeeded? For every use case, job item and ending that
does more than one thing, list the steps 1 to N and let N fail:

| Steps | What can be left behind | The template's way |
| --- | --- | --- |
| a record and a file on `/data` | a record without its file, a file without its record | an order chosen on purpose, and what the next run does with the rest; a job's `ChangeGuard` keeps the original (DAT-12) |
| a record and a call outside | the call made, the record not written, so it is made again; or the record says done, the call never went out | the outside call keyed (pass 5), the record checked before the call |
| several records | half of them changed | one store method, one transaction (DAT-11) |
| an export, a backup | a half-written file on the share | the outbox: written whole on `/config`, copied, read back (DAT-01) |
| a job's items | an item half done | `process` atomic and idempotent (`aquarium-backend` guide-jobs.md §3) |

Then look for the ways an error disappears: `except Exception:` or a bare `except:` that goes on (ruff does not refuse
the first), an error logged and the work continued with a half state, an `AdapterError` that will fail the same way
again (it must be a `RefusedError`, or the queue retries it), an item that catches everything so the job looks green,
a thread whose exception nobody sees. And whether the caller can still tell the kinds apart: not found, not allowed,
changed meanwhile, refused by the business, blocked, failed outside (`aquarium-backend` guide-commands.md §5); one
class for all of them makes every caller guess.

### Pass 5. Duplicate delivery

Assume every command that changes something arrives twice: a double click, a retried request, `retry job`, `cont job`
after a crash, a schedule that overlaps itself, a timeout after the work was done. Class each such command or item:

| Class | Means | Example |
| --- | --- | --- |
| idempotent by nature | the second call finds the work done | setting a value, deleting a record, `set` |
| protected | a version, a unique key, a state check or a key the other side knows refuses the second | `versioned` with `If-Match`; `process` that skips a reminded invoice; `outgoing` with `idempotency_key` |
| unsafe | the second call does it again | a `new` that creates a second record, a mail sent again, a counter raised twice |

For each unsafe one, write the sequence that runs it twice and the result. Then check the catalog flag: `idempotent`
must be true exactly when the second call changes nothing more (MCP-03), and `repeatable` only when running it again
after an interruption does no harm (DAT-10). A flag that promises more than the use case keeps is a finding of its own,
because agents and the queue act on it.

### Pass 6. Consistency boundaries

Which changes must hold together, and what holds them together?

- **Inside `retrying()`** the block runs again after a conflict: a mail, a file, a call outside or a cache entry
  inside it happens once per try. It belongs after the loop or in `transaction.on_commit()` (`platform/orm.py`).
- **A cache entry or an event before the commit** describes a change that may roll back: after the commit only.
- **The database and a file, a document, a service:** no transaction spans them. Name the order and what a failure
  between them leaves (pass 4); a written document and a table of the same change are two writes.
- **A call outside inside a transaction** holds the write lock of the database for every other writer while it waits
  (DAT-11): the call before the transaction, the transaction only the writes.
- **Read, then write later** (a version read in one request and compared in another, a count checked before an
  insert): the compare happens inside the write (`versioned`, a conditional update, a unique constraint).

For each gap: the inconsistent state, who sees it, and how long.

### Pass 7. Concurrency

Two requests, two workers, a job and a request, two job processes: find the state both may change and the order of
their steps that breaks it. The method, the usual fixes in the database and why a lock in memory protects nothing here
are in `aquarium-operations` guide-performance.md §7; the processes and threads of the program in guide-runtime.md §5.
A category the runtime rules out is named and skipped.

### Pass 8. Resources

Every file, socket, subprocess, temporary file, connection, timer and listener is released on every way out: success,
error, stop, timeout, early `return`. Where to look and the template's means (the tool runner, `ProgramThread`,
`TemporaryDirectory`): `aquarium-operations` guide-performance.md §6. In the Vue app: timers, listeners and
subscriptions end with their component.

### Pass 9. Data access

A query per item, a list without a page, a filter or an order without an index, a long write transaction, the same
rarely changing rows read on every request: `aquarium-operations` guide-performance.md §4. Estimate the number of
queries as a function of the input ("1 + n per page"); an index observation without the table's migration at hand is
unverified.

### Pass 10. Hot paths

The pages users open most and the jobs over the most items, with the workload of the plan (`data_amount`, the users):
a loop inside a loop, a search in a list inside a loop, work repeated per item, everything built before anything is
used. `aquarium-operations` guide-performance.md §3. Each finding names the scale at which it hurts; below that scale
it is a note.

### Pass 11. Memory and growth

A collection at module level or in a long-lived object that grows per request, user, job or item; a cache without a
bound; a queue or a list of retries without a maximum; a file read whole to use a part. Growth driver, what is kept
and how it ends: `aquarium-operations` guide-performance.md §5. Data the module keeps in memory instead of in its
store is pass 15 as well.

### Pass 12. Calls outside the program

A table per call: call site, what it calls, timeout, tries, bound, what the user sees when it fails. The template's
answers (`outgoing`, the tool runner, the external database) and the ten seconds of a request:
`aquarium-operations` guide-performance.md §8 and guide-runtime.md §3. A module's own HTTP client, a `time.sleep` in a
retry, a retry on top of the retries of `outgoing` or the queue (each layer multiplies the others), or a call without
a timeout is a finding whatever it measures.

### Pass 13. The catalog as a contract

The catalog makes the API, the CLI and the MCP tools, so the envelope is the same everywhere: errors, status codes,
`schema_version`, pages with `--limit` and `--after`, `null` for an empty value (`catalog/schema.py`). What a module
still decides, and where callers break when it is wrong, is in its catalog entries and results. Read them as a
consumer, against the other modules of the program:

- **The same concept, the same name and type** across commands: an invoice is `number` everywhere, not `number` here
  and `id` there; a size in bytes, money in the smallest unit, a time aware and in UTC (`aquarium-backend`
  guide-commands.md §2). Findings come as pairs: "`dir invoice` returns `created`; `type payment` names the same thing
  `date`".
- **Empty values:** a list is an empty tuple, never `None`; `None` means "not known" or "not set" and says which in the
  field's docstring.
- **Choices** come from an `Enum` of the domain, so the domain and the catalog cannot drift.
- **Exit codes** list every error the use case can raise (a `NotFoundError` needs `ExitCode.INPUT` in the entry);
  one cause, one message key, the same key wherever the cause is the same.
- **Flags tell the truth:** `changes_data`, `deletes_data`, `confirm`, `idempotent` (pass 5), `versioned`,
  `open_world`, `level`; the outside acts on them (MCP-03).
- **A `dir` pages** through `position` and `cut` with a stable sort key, and its `export` follows it.
- **Changes since the last version:** `git diff <tag> -- docs/openapi.json docs/cli.md`. A field removed, renamed or
  changed in type or meaning raises `schema_version` and is a breaking change; from `1.0.0` on the fast gate refuses
  it (`aquarium-release` guide-compatibility.md, `aquarium-external-access` guide-commands.md §5).

Style alone is no finding; a difference a script, an agent or the Vue app would trip over is.

### Pass 14. Module boundaries

At each boundary where both sides are visible (a port and its adapter, a module that uses another through a port
filled in `wiring.py`, the Vue app and the API), write down who does what, from both sides:

| Question | Where Aquarium puts it |
| --- | --- |
| who checks the input's form | the catalog's check of the call; the domain's value objects |
| who decides whether the caller may | the role, before the use case; the owner, in the use case (`aquarium-security` guide-access.md) |
| who owns the transaction | the store method (DAT-11) |
| who retries | `outgoing` and the queue (`retries`), never a second layer in the module |
| who escapes and translates | the renderers and the Vue app; texts from i18n (UI-15) |
| which errors cross | the port's own error classes, translated at the adapter's edge |
| which order and which `None` each side assumes | the port's docstring, its fake and its contract test |

Then hunt the gaps: a check both sides leave to the other, a retry or a cache on both sides, an error the consumer
catches that the producer never raises (and the one it does raise, uncaught), a fake that answers differently from the
real adapter, an ordering one side assumes and the other does not keep. A finding names both sides and both places.
Where only one side is visible (a service outside, a module of another program), the finding stays unverified. The
imports themselves are checked by import-linter; a planned `ignore_imports` line is an ADR, an unplanned one a finding.

### Pass 15. Data in the right place

Facts that belong in a table, a document or a setting, kept in code: lists and mappings at module level, files read by
hand, caches made of dictionaries, state transitions decided by `if` chains over states, paths into `/data` or
`/config` written into a module. The searches and the questions are in `aquarium-data` guide-placement.md §8; a
finding is fixed by moving the data, never by a new exception.

Then the register `config/build/facts_in_code.toml` (DAT-15), every entry the range adds or whose code it changes:

- `logic`: is the sentence true? The named code depends on it, and a person who knows the subject but not the code
  could not want another value. Otherwise it is a fact, and the finding is to move it.
- `exception`: the review **agrees or refuses**, in one sentence with its reason. It agrees only when one of the two
  reasons of DAT-15 is shown in the ADR: that it cannot work, or all four proofs, with the measurement repeated or its
  numbers checked. A refused exception is a finding that blocks.
- `user`: the user's own words stand in the ADR, cover this one thing in a module of the project, and nothing that
  always stays in the databases. An instruction the agent asked for or suggested does not count.
- `pending`: only what an update found; none for code of the range.

The test does not see facts in a class, an `Enum`, a function or a long string: look for them by hand.

### Pass 16. Tests that would catch it

Not the coverage, but whether the tests would fail when the code goes wrong:

- every confirmed finding of the other passes: is there a test that fails on it? If not, that test is part of its fix;
- the failure paths, duplicate deliveries, races, timeouts, a wrong account or role, the empty input, the boundary
  value, the large input, the rollback of the range: tested where they matter;
- assertions on what the caller sees (the result, the record, the event), not on how the code got there; no test that
  only checks that nothing was raised;
- the surviving mutants of the changed modules (`scripts/gates mutation`, when the project keeps it): each survivor
  is a change of the code no test noticed (`aquarium-testing` guide-gates.md §4);
- shared state or an order between tests, a fixed `sleep`, a mock of the module's own class
  (`aquarium-testing` guide-writing-tests.md).

The result is a ranked list of the missing tests, at most ten, each with its setup, its action and its assertion:
"two `edit invoice` with the same version at once: one answers 412, the record holds one change".

### Pass 17. What the user sees

For every screen and every command output of the range: the empty state, the loading state, the error state with its
message from i18n, a second click while the first is running (the button disabled while the change runs,
`aquarium-frontend` guide-web-app.md §3), the keyboard, a long text, the other UI language, the dark theme. The rules
are in `aquarium-ui` (UI-14 and the browser checks) and `aquarium-frontend`; the accessibility test of the browser
tests covers what a tool can see, not whether the screen makes sense.

## 4. After the passes

The candidates of all passes go together into one verification (guide-findings.md §3): duplicates merged, each one
tried against the code once more. Only then are they scored and reported.

---

# Skill: aquarium-closing
> **When to use:** The closing milestone of an Aquarium program, the final check before done: the collected questions of autonomous mode first, clean-up with scripts/finish (unused blocks and packages, dead code, TODO/FIXME, playground, leftover suggestions, template leftovers, banner), the inbox, secrets in .secrets/, the consistency audit of code, documents, ADRs and AGENTS.md in both languages, gates at the agreed level on every architecture, every acceptance criterion proven, independent review of the whole project, final report and look back, records out of Git, version step, uploading a local project, done message, standards feedback. Use when: the last milestone of a plan or plan addendum starts; the user wants to finish, wrap up, hand over or publish the finished program, asks whether it is done, or wants to stop before the plan is built. Not for: an ordinary milestone end (aquarium-workflow, aquarium-review), a release of a finished program (aquarium-release), the security passes (aquarium-security).
> **Files:** `SKILL.md`, `references/rules-closing-milestone.md`, `references/guide-checklist.md`, `references/guide-handover.md`

> **File:** `.agents/skills/aquarium-closing/SKILL.md`

# aquarium-closing

The large final check before every "done". Three things matter most:

1. **Nothing is "almost done".** Every leftover, contradiction and gap found is fixed, not listed (FIN-01, FIN-04).
   What stays open does so only by the user's decision, and stands in the final report with that decision.
2. **Change first, prove last.** Answers, clean-up and corrections change the program; the gates, the criteria and
   the review come after them and see the final state. A change after the proof sends the milestone back to the gates.
3. **What leaves or goes is the user's word.** Deleting the inbox, each secret, the records leaving Git, the upload,
   the standards feedback: the agent prepares, shows and recommends; the user decides; `scripts/finish` refuses the
   unsafe states.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The review itself is in `aquarium-review`, the gates in `aquarium-testing`, Git and
the milestone end in `aquarium-workflow`, the version step in `aquarium-release`, secrets in `aquarium-security`.

## 1. When a task touches the closing

| The situation | What to do | Section |
| --- | --- | --- |
| the last milestone of the plan or of a plan addendum starts (PLN-18) | the checklist of §2, in its order | §2 |
| the user asks "is it done?" before the closing milestone ran | no: say which items of §2 are open | §2 |
| the user wants to stop before the plan is built | cut the plan with the user (a decision row, the milestones not built become open suggestions), then the closing milestone over what is built | §2 |
| the user wants to publish the finished program (local first) | the upload of FIN-10 inside the closing milestone, only with permission | [guide-handover.md](references/guide-handover.md) §5 |
| a converted program is finished (`aquarium-conversion`) | the same closing milestone, last after the modules (CNV) | §2 |
| an extension cycle ends | the same closing milestone again; records leave Git only in the first one | §2, §6 |
| the program is done and the user wants a release | `aquarium-release` | – |

## 2. The checklist

The closing milestone is one milestone with its steps in the plan (`M<n>-S1 closing checklist`, criterion "every item
of FIN-01 done"). Its range is the whole project. Start with `scripts/finish check --no-tests`: it shows most of what
is open in one run.

| No. | Step | How | Done when |
| --- | --- | --- | --- |
| 1 | Collected questions (AUT-10) | asked in rounds (`aquarium-questions`), answers built as steps with tests | every provisional choice confirmed or changed |
| 2 | Clean-up (FIN-06) | `scripts/finish blocks`, `clean`; deptry, knip, vulture; by hand what no tool sees | `finish` shows no FIN-06, BLK-04, SET-03/04/10, PLN-20 finding |
| 3 | Inbox (FIN-07), secrets (FIN-08) | `scripts/finish inbox`, one question, `--delete`; `scripts/finish secrets` on the host, each entry with the user | inbox gone; each secret kept, moved or deleted by decision |
| 4 | Consistency (FIN-04), languages (FIN-05), look back | read the pairs side by side; fix, never list | no contradiction left; the look back's checks built |
| 5 | Gates (FIN-02) | tell the user that `full` takes long; `scripts/gates full`, and `scripts/gates mutation` when the test package has it; each architecture | green on the head commit, or what did not run named |
| 6 | Criteria (FIN-03) | each criterion ID → the test that names it → its result | every criterion met, or named as not met |
| 7 | Review (FIN-11) | `aquarium-review` over the whole project, every pass; fixes; gates again | no blocking finding; gates green on the final commit |
| 8 | Report, `AGENTS.md` (FIN-12) | `final-report.md` in the order of REV-04; sections 6–9 of `AGENTS.md` | both describe the finished state |
| 9 | Records (FIN-09) | `scripts/finish records`, then `--apply` per variant | complete, free of credentials, in or out of Git as the variant says |
| 10 | Version step (REL-08) | the functional check (GIT-05), with the user's own acceptance where the working agreement asks for it, then `aquarium-release` §3, changelog with the parts of its other languages; with GitHub through the pull request | the tag on the last commit |
| 11 | Upload (FIN-10) | local first only, with permission: full history or fresh start | `main` and the tags on GitHub, branch protection set |
| 12 | Done, feedback (REV-03, REV-05) | the done message; then the collected standards feedback | the user has seen both |

How each step is done: [guide-checklist.md](references/guide-checklist.md) (steps 1–7) and
[guide-handover.md](references/guide-handover.md) (steps 8–12).

## 3. `scripts/finish`

| Command | What it does |
| --- | --- |
| `scripts/finish check [--no-tests] [--variant …]` | every read-only check except secrets; exit 1 while a finding is open; notes need a look |
| `scripts/finish blocks [--remove [<block>…]] [--dry-run]` | blocks against the plan; removes through `scripts/prune`, never a block the code uses |
| `scripts/finish clean [--apply] [--dry-run]` | template leftovers, stays/goes list, TODO and FIXME, suggestions, banner; `--apply` prunes the reference blocks and the template-only files |
| `scripts/finish inbox [--delete]` | the inbox against `records/inbox-index.md`; `--delete` only after the user's answer, refused while an item waits |
| `scripts/finish secrets` | on the host: each entry of `.secrets/`, its mode, its ignore entries, a value that leaked into a file (never printed) |
| `scripts/finish records [--apply] [--variant …]` | records complete and free of credentials; `--apply` takes them out of Git where the variant says so |

A finding names its rule ID. Two are expected until their step: "no final report in records/reports/" (step 8) and
"records/ is still in Git" (step 9). `finish check` does not replace reading: commented-out code in the interface,
dead documents, contradictions and unused `targets.toml` entries need the agent's eyes.

## 4. Who decides in the closing milestone

| Question | Who | How |
| --- | --- | --- |
| the collected questions (AUT-10) | the user | in rounds of at most three, each with the provisional choice and a recommendation |
| a block the code uses but the plan does not keep | the user | name the function in the plan, or remove the use first |
| each suggestion left in the plan | the user | build it now, keep it for an extension, or drop it; recorded in `records/decisions.md` |
| deleting the inbox | the user, once | the full list, one question, deleting is the default |
| each secret | the user | keep locally, or one of the safe homes of FIN-08 |
| checks beyond the agreed level | the user | the agent recommends with what it finds and its time (QUA-14) |
| a finding of the review not fixed | the user | written in the final report with the reason |
| the upload, its form, the repository's visibility | the user | only with explicit permission (GIT-10) |
| sending the standards feedback | the user | the full text shown first (REV-05) |
| everything else | the agent, by the rules | recorded as its decision |

## 5. Done

- **Done** only when every step of §2 is through, the gates are green at the agreed level on the final commit and the
  review's blocking findings are closed (REV-03). Whatever did not run is named: an architecture, a device, a pass.
- **The words:** what was built, what was proven, what was not run, and what the user decided to leave open. Never
  "production-ready", "bug-free", "secure" or "fully tested".
- **The feedback question** comes after the done message, never before it and never during the work (REV-05).

## 6. After the closing

The program keeps growing in extension cycles (PLN-18): each starts with the update check (REL-13) and ends with this
checklist again. In later cycles the records stay where the first closing put them; with GitHub they are local only,
so a new machine starts from `AGENTS.md` (DOC-11), which therefore carries every project decision.

## 7. Commands

| Command | Purpose |
| --- | --- |
| `scripts/finish check --no-tests` | the open items at a glance, at the start and before the done message |
| `scripts/finish blocks --remove --dry-run`, then without `--dry-run` | unused blocks out, with their files, packages and lock entries |
| `scripts/finish clean --apply` | the reference blocks and the template-only files out |
| `scripts/finish inbox --delete` | both inbox folders deleted, after the user's yes |
| `scripts/finish secrets` (host) | the entries of `.secrets/` for the talk with the user |
| `scripts/finish records --apply` | records out of Git for the GitHub variants |
| `scripts/gates full`, `scripts/gates mutation` | the proof of step 5 |
| `scripts/mirror_images --confirm`, `scripts/update_toolchain upload --confirm` (or `release vX.Y.Z --confirm` when the project publishes) | the upload of local first, with permission |

## 8. Rules of this area

The binding text is in [rules-closing-milestone.md](references/rules-closing-milestone.md). Cite the IDs in plans,
commits and reports.

| ID | Rule in one sentence |
| --- | --- |
| FIN-01 | Every plan and plan addendum ends with the closing milestone and its checklist in a fixed order; changes before the proof |
| FIN-02 | The gates with the user's test package (`full`, and `mutation` of the changed files when the package has it) on every chosen architecture; what did not run named |
| FIN-03 | Every acceptance criterion with the test that names it and its result; one without a passing test is not met |
| FIN-04 | Code, documents, ADRs, specification, plan and `AGENTS.md` checked against each other; every inconsistency fixed |
| FIN-05 | Every document complete in both documentation languages, read side by side, terms from the glossary |
| FIN-06 | Dead files, unused packages and blocks, TODOs, the playground and plan suggestions removed; the stays/goes list |
| FIN-07 | The inbox worked through, indexed, deleted after one question |
| FIN-08 | Every secret listed and kept, moved to a safe home or deleted by the user's decision; gitleaks over the history |
| FIN-09 | The records complete and free of credentials; out of Git for the GitHub variants |
| FIN-10 | Local first uploads in the closing milestone with permission: full history or fresh start |
| FIN-11 | A rule review and an acceptance review over the whole project in a fresh context |
| FIN-12 | Final report, `AGENTS.md` and changelog before the done message; the feedback question after it |

Applied here as well: AUT-10, AUT-11, GIT-05, GIT-09 to GIT-11 (in `aquarium-workflow`); REV-01 to REV-05 (in
`aquarium-review`); QUA-10, QUA-14 (in `aquarium-testing`); PLN-15, PLN-18, PLN-20 (in `aquarium-planning`); BLK-04
(in `aquarium-architecture`); SET-03, SET-04, SET-08, SET-10 (in `aquarium-setup`); SEC-06, SEC-13 (in
`aquarium-security`); REL-03, REL-07, REL-08 (in `aquarium-release`); LIC-05 (in `aquarium-stack`); DOC-06, DOC-10,
DOC-11, DOC-14 (in `aquarium-documentation`); PRI-06 (in `aquarium-main`).

## 9. Traps

| Habit from elsewhere | Here |
| --- | --- |
| gates first, then tidy up | tidy up first; the gates prove what is shipped |
| the collected questions in the final report | asked at the start of the closing milestone; the answers are built |
| a list of inconsistencies in the report | each one fixed; only the user can leave one open |
| deleting a TODO comment to make `finish` quiet | the work it waits for done, or turned into a decided suggestion |
| `rm -r` on a block's folder | `scripts/finish blocks --remove`: files, workbench section, packages, lock entries together |
| "the docs look fine" | each pair of FIN-04 read side by side; the code says what is, the plan what was agreed |
| deleting `.secrets/` at the end | each entry with the user; emptied only once the replacement works |
| the gates from the last feature milestone | the gates on the head commit of the closing milestone, per architecture |
| "all 40 criteria pass" | a table criterion → test → result; the evidence, not the count |
| `git filter-repo` to hide the records | they leave Git by a commit; their history stays and holds nothing secret |
| `git push --tags` at the upload | the version tags by name; other local tags stay local |
| the feedback issue sent with the done message | shown in full after it, sent only with consent |

## 10. Never

- "Done" before every step of §2 is through, or a step skipped without the user's decision in the report.
- A check, a test or a gate weakened, or a finding argued away, to finish sooner (AUT-08).
- The inbox, a secret, a block the code uses or a suggestion removed without the user's word.
- A push, a repository, a tag on GitHub or a feedback issue without explicit permission (GIT-10, REV-05).
- A rewrite of Git history, a force push, or a tag moved after it was pushed.
- A secret, a password or personal data in the records, the final report or the standards feedback.
- A change to the Aquarium skills in the project (PRI-06).

## 11. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-closing-milestone.md](references/rules-closing-milestone.md) | the closing milestone: the binding rules FIN-01 to FIN-12 |
| [references/guide-checklist.md](references/guide-checklist.md) | steps 1–7: questions, clean-up, inbox and secrets, the consistency audit and the look back, gates, criteria, review |
| [references/guide-handover.md](references/guide-handover.md) | steps 8–12: final report, `AGENTS.md`, records, version, upload, done message, standards feedback |
| `aquarium-main` `assets/templates/` | `final-report.md`, `standards-feedback.md`, `standards-feedback-issue.md`, `inbox-index.md` |
| `aquarium-review` SKILL.md | the review of step 7 |
| `aquarium-security` guide-secrets.md | the safe homes for a secret (step 3) |

> **File:** `.agents/skills/aquarium-closing/references/rules-closing-milestone.md`

# Closing milestone (FIN)

The closing milestone is the large final check before every "done": everything is cleaned up, checked and made
consistent. Load this file together with the skills `aquarium-review`, `aquarium-documentation`,
`aquarium-workflow` (git workflow) and `aquarium-security`.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## FIN-01 Every "done" is preceded by the closing milestone

**Rule.** The last milestone of every plan and of every plan addendum (PLN-18) is a small closing milestone with a
fixed checklist. The agent reports the program as done only after it has passed. Nothing is "almost done": every
inconsistency, contradiction and leftover found is fixed.

The checklist runs in this order:

1. The questions collected in autonomous mode asked, and their answers built (AUT-10).
2. Clean-up (FIN-06).
3. Inbox (FIN-07) and secrets (FIN-08).
4. Consistency audit (FIN-04) and completeness in every documentation language (FIN-05).
5. Gates at the agreed level on every architecture (FIN-02).
6. Every acceptance criterion proven (FIN-03).
7. Independent review of the whole project (FIN-11); its fixes, then the gates again on the final commit.
8. Final report and `AGENTS.md` (FIN-12).
9. Records out of Git, depending on the variant (FIN-09).
10. The version step with the changelog (REL-08, FIN-12), with GitHub through the pull request (GIT-05).
11. Upload, depending on the variant (FIN-10).
12. Done message, then the feedback question (FIN-12, REV-05).

Whatever changes code, packages or documents comes before the gates, so that the gates, the criteria and the review
see the final state. A change after them sends the milestone back to the gates.

**Why.** Milestones check their own work; nobody checks how the pieces fit together unless a step is planned for it. A
fixed checklist makes the final state of every Aquarium project equally complete. Answers, clean-up and corrections
come first because they change the program; gates run earlier would prove a state that is no longer shipped.

**Rejected alternatives.** "The last feature milestone is the closing check": its scope is its own features, not the
whole project. "Check informally before saying done": informal checks skip the tedious parts, which are the ones that
matter. "Gates first, clean-up after": removing a block or a package changes the program and its lock files after the
proof. "The collected questions at the very end": an answer can change code, and the checks would have to run again.

**Applies when.** End of every plan and every extension cycle.

---

## FIN-02 Gates at the agreed level on every architecture

**Rule.** The gates run on the final state with the test package the user chose for the project
(`config/build/gates.toml`, QUA-14): `scripts/gates full`, and `scripts/gates mutation` on the files changed since its
last green run when the package has mutation testing (QUA-11). `full` takes long, and the agent says so before it
starts. `full` carries the security gate (SEC-13), the license audit (LIC-05), the image build, a start with the
`health` command, the end-to-end tests and the load test of the package in the container. They run for every chosen
architecture: on this machine for its own, on a machine of the other or in the CI, which runs the same script. Where the
program's risk touches what the package leaves out, the agent asks once whether the user wants it, with what it would
find and its realistic time, and recommends neither way (QUA-14). Whatever could not be run is named explicitly
(REV-03).

**Why.** Milestones may build one architecture locally, and the clean-up changes the program after the last one. The
release state must be proven for everything that will be shipped, with the test package the user chose for the project.

**Rejected alternatives.** "The CI ran green at the last milestone": the clean-up changed the program since. "The
package `complete` and mutation of every file, whatever the user decided": how much a project tests is the user's
decision (QUA-14), and an hour of mutation finds nothing in files that did not change.

**Applies when.** Closing milestone.

---

## FIN-03 Every acceptance criterion proven

**Rule.** For every acceptance criterion ID in the plan, the agent lists the test that names it and its result. Every
function in `docs/functional-spec.md` has its acceptance criteria. A criterion without a passing test is not met and
is named in the final report.

**Why.** "Done" means "does what was agreed". The ID chain from plan to test is the evidence.

**Rejected alternatives.** "Spot-check the important criteria": the unimportant-looking ones are where gaps hide.

**Applies when.** Closing milestone.

---

## FIN-04 Consistency audit: code, documents, ADRs, `AGENTS.md`

**Rule.** The agent checks against each other: code and documentation, the documents among themselves, ADRs and code,
the functional specification and the code, the plan and the result, `AGENTS.md` and the actual state. Every
inconsistency, contradiction and outdated statement is fixed, not listed.

**Why.** Documents written over many milestones drift apart even when each step was correct. The automatic drift tests
(DOC-10) catch names and keys; contradictions in content need a reader.

**Rejected alternatives.** "Rely on the drift tests": they check presence, not meaning.

**Applies when.** Closing milestone.

---

## FIN-05 Completeness in every documentation language

**Rule.** With several documentation languages, every human-readable document is complete in each, with the same
structure (DOC-06). The agent reads the parts side by side, beyond the automatic test, and checks terms against
`docs/glossary.md`. `CHANGELOG.md` has every version in every part.

**Why.** The automatic test checks the structure; only reading shows a part that says less than the English one.

**Rejected alternatives.** "The test is enough": a translation can match the headings and still be incomplete.

**Applies when.** Closing milestone, several documentation languages.

---

## FIN-06 Clean-up: dead files, unused dependencies and blocks, TODOs

**Rule.** The agent removes:

- dead files and code nobody uses,
- unused dependencies in `pyproject.toml` and `frontend/package.json` (removed with uv and npm, so that the lock files
  follow) and unused entries in `targets.toml`,
- building blocks that turned out to be unused (with `scripts/prune`, BLK-04), with their workbench sections and
  packages,
- `TODO`, `FIXME` and commented-out code,
- the playground: `playground/` is empty or missing, and every topic's result is in the records or an ADR (PLN-20),
- suggestions in `records/plan.md`: each one is decided, implemented or rejected, and moves to the decisions; none
  stays in the plan.

The banner `src/app/banner.txt` shows the program's name, no longer the template's picture (SET-10).

`scripts/finish check` finds what is left of this list in one run (unused and missing blocks, blocks the code uses but
the plan does not keep, the purpose table, the structural tests, leftovers of the template, TODO and FIXME comments,
suggestions left in the plan, the playground, the inbox, the records); `scripts/finish blocks --remove` and
`scripts/finish clean --apply` remove through `scripts/prune`, never a block the code still uses.

What stays and what goes is fixed:

| Stays | Goes |
| --- | --- |
| the base of the package with code, tests and gates, and the building blocks the program uses | unused building blocks, the example module, template-only files |
| `AGENTS.md`, the pointer files and the Aquarium skills `.agents/skills/aquarium-*/` (needed for every later extension and for `update_standards`) | `inbox/` and `inbox/processed/` (FIN-07), `playground/` |
| `docs/`, `LICENSE`, `THIRD_PARTY_NOTICES.md` with Aquarium as a third-party component (LIC-05) | `records/` from Git, by the Git variant (FIN-09) |
| the entries in `targets.toml` and the lock files | |

**Why.** Every leftover is something the next agent or the next maintainer has to understand first.

**Rejected alternatives.** "Clean up in the next extension": leftovers are cheapest to remove while the context is
fresh.

**Applies when.** Closing milestone.

---

## FIN-07 Inbox: incorporated, deleted after one question

**Rule.** Every item in `inbox/` and `inbox/processed/` is either incorporated or marked as not relevant in
`records/inbox-index.md` (PLN-15). Then the agent shows the list and asks once whether everything may be deleted;
deleting is the default. Items the user wants to keep are moved out of the project by the user, then both folders are
deleted. `scripts/finish inbox` lists both folders against `records/inbox-index.md`; after the user's answer,
`scripts/finish inbox --delete` deletes them, and refuses while an item is waiting or not in the index.

**Why.** The inbox often contains personal material and has no place in a finished program. One question protects the
user's only copy without turning the clean-up into a negotiation.

**Rejected alternatives.** "Delete the inbox without asking": it may hold the user's only copy. "Ask item by item":
long lists make the question meaningless.

**Applies when.** Closing milestone.
---

## FIN-08 Secrets: list, keep locally or migrate safely

**Rule.** The agent lists every entry in `.secrets/` (SEC-06) and clarifies with the user whether it is still needed.
Nothing that is needed is simply deleted.

- **Local only:** needed entries stay (tolerated); unneeded ones are deleted only with consent.
- **With GitHub:** for each needed entry the agent offers safe alternatives, and the user chooses:
  a) a secret file outside the repository, mounted as a Docker secret (recommended),
  b) a password manager,
  c) a masked variable in the NAS interface,
  d) encrypted in the repository with SOPS and age.

  The agent transfers an entry only after consent, and empties `.secrets/` only once the replacement is confirmed
  working. CI secrets go into GitHub Actions secrets (`gh secret set`, only with permission).

Finally gitleaks scans the whole Git history. `scripts/finish secrets` lists the entries with their mode and ignore
entries and reports any secret value that leaked into a file, never the value itself (the frame of a key file, such as
the armor of a PEM key, is no secret); it runs on the host with its `python3` (3.9 or newer, only the standard
library), because the dev container does not see `.secrets/` (SEC-06).

**Why.** Secrets left in a working folder outlive the project's attention; secrets deleted too early break the
program. The procedure moves each one to a safe, working home.

**Rejected alternatives.** "Delete `.secrets/` at the end": the running program may still need them. "Leave them where
they are": with GitHub, a later mistake could publish them.

**Applies when.** Closing milestone.

---

## FIN-09 Records: complete; remove from Git per variant

**Rule.** The records (DOC-02) are complete: session summaries, decisions, reviews, reports. Then, depending on
`permissions`:

| Variant | `records/` |
| --- | --- |
| Local only | stays in Git |
| Local first, then GitHub | removed from Git before the upload (`git rm -r --cached records/`, entry in `.gitignore`) |
| Full GitHub | removed from Git and therefore deleted on GitHub |

In both GitHub variants the folder stays locally, outside Git. That `records/` stays visible in the Git history is
explicitly accepted; therefore the records never contain passwords, tokens or personal data, which the agent checks
before removing them. `scripts/finish records` checks completeness and credentials; `scripts/finish records --apply`
removes the folder from Git and adds it to `.gitignore` where the variant asks for it.

**Why.** The records explain how the program came about; they are valuable for the user and for agents, but they are
not part of the published program.

**Rejected alternatives.** "Rewrite history to remove the records": force-pushing and rewriting history are on the
block list (AUT-08), and the records contain nothing that needs hiding.

**Applies when.** Closing milestone of the first finished program; in later cycles only for "local only" (the folder
is already out of Git otherwise).

---

## FIN-10 Upload to GitHub per variant

**Rule.** For "local first, then GitHub" the upload happens in the closing milestone, only with permission:

1. Upload as chosen in planning (`permissions`, follow-up question):
   - **Full history:** push `main` with its complete history. Possible only if no file in the history ever exceeded
     GitHub's limit of 100 MiB; otherwise only the fresh start is offered.
   - **Fresh start:** the complete history is kept locally in the branch `archive/local-history`; the final state is
     pushed as the first commit of the online repository.

   The version tags go up with the full history. With a fresh start the tag of the current version moves to the new
   first commit before the push (it was never pushed), and the older tags stay local with the archive branch. Pushing
   a tag publishes nothing (REL-07).
2. Then, because they live in the new repository, the archived files outside the small zone move to the attachments of
   the next release (while the project does not publish: its own `toolchain-<date>`) or, in the large zones, to their
   source (SET-07, REL-03); the base image and uv are mirrored into the project's registry: `scripts/mirror_images
   --confirm` points the mirrors at it, copies the images by digest and sets `[toolchain] images = "registry"` (SET-08).
   The changed `targets.toml` is committed and pushed.
3. From then on every further development also goes to the online repository (GIT-09), with branch protection
   (GIT-11).

For "full GitHub" the closing milestone is merged through its pull request like every other milestone.

**Why.** "Local first" users want to publish a finished result. The two upload forms let them choose between a
complete history and a clean start, without losing either locally.

**Rejected alternatives.** "Always push the full history": some users do not want their experiments public. "Always
start fresh": others want the history; both choices are legitimate.

**Applies when.** Closing milestone, variant "local first, then GitHub".

---

## FIN-11 Independent review of the whole project

**Rule.** A rule review and an acceptance review (REV-01) run over the whole project, not just the last milestone, in
a fresh context (REV-02). Every finding is fixed or justified in the final report.

**Why.** Milestone reviews see their milestone. Patterns that drifted across milestones are only visible from the
whole.

**Rejected alternatives.** "The milestone reviews add up to a project review": they never looked at the connections
between milestones.

**Applies when.** Closing milestone.

---

## FIN-12 Final report, changelog, `AGENTS.md`, feedback question

**Rule.** Before the done message:

- the final report in `records/reports/`, in the order of REV-04 (deviation log first), with the questions collected
  in autonomous mode and the user's answers (AUT-10),
- `AGENTS.md` updated: project decisions, deviations, project rules, current state,
- `CHANGELOG.md` complete with the closing milestone's version, in every documentation language (DOC-06, REL-08).

After the done message the agent asks the feedback question (REV-05).

**Why.** The final report is what the user reads to accept the program; `AGENTS.md` is what the next agent reads to
continue it. Both must describe the finished state.

**Rejected alternatives.** "Report done and write the report afterward": the report is part of the result.

**Applies when.** Closing milestone.

> **File:** `.agents/skills/aquarium-closing/references/guide-checklist.md`

# The checklist, steps 1 to 7

How the closing milestone gets from the last feature to a proven state: the collected questions, the clean-up, the
inbox and the secrets, the consistency audit with a look back, the gates, the criteria and the review. Guidance, not
binding; the rules are in [rules-closing-milestone.md](rules-closing-milestone.md). Steps 8 to 12 are in
[guide-handover.md](guide-handover.md).

## 1. Before the first step

- **The picture.** Read `AGENTS.md` (sections 6 to 9), `records/plan.md` (milestones, criteria, suggestions, deviation
  log), `records/decisions.md` and the milestone reports in `records/reports/`. Note what earlier reports left open:
  findings put off, criteria not met, what did not run. Each of them is closed in this milestone or decided by the
  user.
- **The open list.** `scripts/finish check --no-tests` shows most of what is open in one run, each line with its rule
  ID. Keep its output in the step's notes; it is the measure of progress.
- **The plan.** The closing milestone stands in the plan like every milestone (`M<n>-S1 closing checklist`). If the
  work turns out larger (many collected questions, a large clean-up), split it into steps with their own criteria; the
  order of FIN-01 stays.
- **The user stops early.** When the user wants to finish before the plan is built, the plan is cut first: a decision
  row in `records/decisions.md` with the user's words, the milestones not built moved to the suggestions as "kept for
  an extension", their criteria marked so in the plan. Then the closing milestone runs over what is built. A criterion
  that belonged to a built function stays a criterion.

## 2. Step 1: the collected questions (AUT-10)

Autonomous mode collected what only the user can answer and went on with a safe default. Now each one is asked, with
the technique of `aquarium-questions` (rounds of at most three, a recommendation each):

```text
1. Which deletes old exports? (asked in M3)
   I kept every export and marked it provisional. Options: keep all (now), keep the last 12 months,
   keep the last 3. Recommended: 12 months – a year of history, and the folder stays below 1 GB.
   If you choose another option: one setting and a scheduled job, about one step.
```

- An answer that confirms the provisional choice: the mark "provisional" goes, the decision row gets the user as the
  one who decided.
- An answer that changes it: a step with its test, like every change (`aquarium-workflow`); an ADR of a deviation gets
  its new status.
- An answer the user cannot give yet: the safe default stays, the question goes to the final report under "Questions
  collected", and the user's words are recorded.

## 3. Step 2: the clean-up (FIN-06)

Everything that goes, goes before the proof. Work from the open list of `scripts/finish check`, then look where no tool
looks.

| What | Found by | Removed with |
| --- | --- | --- |
| reference blocks, template-only files | `finish check` (SET-03, SET-04) | `scripts/finish clean --apply` |
| blocks the plan does not keep | `finish blocks` (BLK-04) | `scripts/finish blocks --remove --dry-run`, then without `--dry-run` |
| a block the code uses but the plan does not keep | `finish blocks` ("the code uses …") | the user decides: name the function in the plan, or remove the use first |
| a kept block nothing uses | `finish blocks` ("nothing outside … uses the block") | remove it, or name its function in the plan |
| unused Python packages | deptry `DEP002` (gates) | `scripts/dev uv remove <name>` |
| unused npm packages, files, exports | knip (gates) | `scripts/dev bash -c 'cd frontend && npm uninstall <name>'`; delete the file |
| unused functions, classes, constants | vulture (gates) | delete them; a use only in a test is no use |
| commented-out code in Python | ruff `ERA` (gates) | delete it |
| commented-out code in Vue, TypeScript, SCSS, templates | nobody: read | delete it |
| `TODO`, `FIXME` | `finish check` (FIN-06) | do the work, or decide it as a suggestion; never only delete the comment |
| `playground/` not empty | `finish check` (PLN-20) | each topic's result into the records or an ADR; the folder deleted in a commit of its own |
| suggestions left in `records/plan.md` | `finish check` (FIN-06) | each decided by the user and moved to `records/decisions.md` |
| the template's picture in the banner | `finish check` (SET-10) | the program's name in `src/app/banner.txt` |
| an entry of `targets.toml` no stage uses | nobody: read | `grep` its name in `Dockerfile` and `scripts/`; remove it with the tool's own command (`aquarium-stack`) |
| a document about something that is gone | nobody: read | delete or rewrite it; fix the links |

- **Blocks go through prune.** `scripts/finish blocks --remove` removes a block's files, its workbench section, its
  packages and its lock entries together and never one the code still uses. A folder deleted by hand leaves packages,
  tests and owners in `config/build/blocks.toml` behind.
- **One commit per kind** keeps the clean-up reviewable: `refactor: remove the unused building block <name>`,
  `build(deps): remove unused packages`, `chore(playground): remove the playground`.
- **After each removal** `scripts/gates check`; a removal that breaks a test was not unused.
- **What stays** is fixed by FIN-06 (`AGENTS.md`, the pointer files, the skills, `docs/`, `LICENSE`,
  `THIRD_PARTY_NOTICES.md`, `targets.toml`, the lock files). `finish check` reports one of them missing.

## 4. Step 3: the inbox and the secrets (FIN-07, FIN-08)

**The inbox.** `scripts/finish inbox` lists every item against `records/inbox-index.md`. An item still waiting is
worked through first (incorporated, or marked not relevant with a reason) and moved to `inbox/processed/`. Then one
question, with the whole list:

```text
The inbox holds 7 items, all worked through (see records/inbox-index.md):
supplier-export-2025.csv, old-tool.zip, screenshot-1.png … (full list below)
The finished program needs none of them. May I delete both inbox folders?
Deleting is the default. If you want to keep something, move it out of the project first and tell me.
```

After the answer: `scripts/finish inbox --delete`. It refuses while an item waits or is not in the index.

**The secrets.** `.secrets/` is hidden in the dev container, so `scripts/finish secrets` runs on the host with its
`python3`. It lists each entry with its mode and ignore entries and reports a value that leaked into a file, never the
value. Then each entry with the user:

| The entry | Local only | With GitHub |
| --- | --- | --- |
| still needed by the program | stays (tolerated) | a safe home, the user chooses: a Docker secret from a file outside the repository (recommended), a password manager, a masked variable in the NAS interface, or SOPS with age in the repository |
| needed by the CI | – | `gh secret set <NAME>`, with permission |
| no longer needed | deleted with consent; revoked at its service when it was a real credential | the same |

How a Docker secret is read and mounted: `aquarium-security` guide-secrets §2. An entry is moved only after the user's
yes, and `.secrets/` is emptied only once the replacement is confirmed working (a start with `health`, the function
that uses it). A value that leaked into a file or the history is a stop: `aquarium-security` guide-secrets §8. The
gitleaks scan over the whole history runs in `scripts/gates full` (step 5).

## 5. Step 4: consistency, languages, and a look back (FIN-04, FIN-05)

The drift tests (DOC-10) check names and keys; this step checks meaning. Read each pair side by side and fix every
difference, in the commit of what it belongs to.

| Pair | Read for |
| --- | --- |
| the code and `docs/` | every command, setting, page and path the documents name exists and does what they say; `docs/cli.md`, `docs/configuration.md` and `docs/api.md` against the catalog and the settings |
| `docs/functional-spec.md` and the code | every function with its ID has its code and its criteria; every command of the catalog belongs to a function |
| the ADRs and the code | every accepted ADR still describes the code; a replaced one says so and names its successor |
| the plan and the result | every milestone done or decided otherwise; every deviation in the deviation log with its ADR |
| the documents among themselves | the same thing called the same everywhere (`docs/glossary.md`); no two documents that answer the same question differently |
| `AGENTS.md` and the state | sections 5 to 9 match the code, the decisions and the records |

When two disagree, the code says what is and the plan and the decisions say what was agreed. A difference is one of
three things: a bug (the code is fixed, with a test), a deviation nobody recorded (recorded now, with the user in the
guided and expert modes), or an outdated document (rewritten). Search for old names after every rename:
`git grep -n -i "<old name>"`.

**Every language (FIN-05).** With several documentation languages, read each document's parts side by side, section
by section: each part says everything the English one says, with the terms of the glossary. `CHANGELOG.md` gets the
parts of the other languages in the version step (step 10).

**A look back.** Read the session summaries and milestone reports once more and ask what cost the agents time or
produced mistakes. Each answer goes where it works best:

| What happened | Where it goes |
| --- | --- |
| a mistake of a fixed shape repeated (a banned call, an import across modules, a file in the wrong place) | a check that catches it: a structural test in `tests/structure/`, a ruff or ESLint rule, an import-linter contract; built and green now |
| a judgment the agents got wrong (which module owns a thing, how amounts are read) | a project rule in `AGENTS.md` section 8, in the rule form (DOC-14) |
| the agents searched long for something | a pointer in `docs/README.md` or in the `AGENTS.md` section that leads there |
| a project rule nobody needs any more, or one a check now enforces | removed from section 8; `AGENTS.md` stays short |
| a gap in Aquarium itself (it would happen in any project) | `records/standards-feedback.md`, without project details (REV-05) |

Checks come before written rules: a mechanical rule as text gets forgotten, a test does not. Everything built here is
built before the gates.

## 6. Step 5: the gates (FIN-02)

The state is final now. On the head commit:

```bash
scripts/gates full              # ≤ 15 min: everything but mutation, with image, end-to-end and load test
scripts/gates mutation          # the changed files, with the package heavy or complete (QUA-11)
```

with the test package the user chose (`config/build/gates.toml`, QUA-14). Say before the start that `full` takes long.
Then:

- **The other architecture.** `full` builds the image for this machine's architecture. For each other chosen
  architecture the same gates run on a machine of it, or in the CI where the project has one. With GitHub CI,
  mutation testing runs there and the agent does not wait for it (QUA-14). What could not run is named: "ARM64: image,
  end-to-end and load test not run, no ARM64 machine".
- **More than chosen.** When the program's risk touches what the package leaves out, ask once with the check's finding
  and its time, for example: "A one-hour run under load would show whether memory grows with the nightly import; about
  70 min, once now. Do you want it?" The user decides; a run on demand is never a stage of a gate.
- **Red.** A red gate is fixed at its cause, with a test first (`aquarium-debugging`); never weakened (AUT-08). After
  the fix, the gates again.
- **Record the result:** level, architecture, duration, mutation score (or that the package has none), the load
  test's measurements (the gate prints their table; the agent copies it into `docs/operations.md`, or runs
  `tests/e2e/serve <image> <file>` for it as a file). The final report quotes them.

## 7. Step 6: every criterion proven (FIN-03)

A table, one row per criterion ID of the plan, with the test that names it and the result of step 5:

```bash
git grep -n "M3-S2-AC1" tests frontend/tests     # the tests that name the criterion
```

| Criterion | Test | Result |
| --- | --- | --- |
| M3-S2-AC1 an export of one month holds every booking of the month | `tests/integration/test_export.py::test_month_export_holds_every_booking` | passed |
| M3-S2-AC2 an empty month gives an empty file with its header | – | not met: no test |

- A criterion without a test whose behavior exists: write the test, see it fail against a broken version, then pass;
  the gates of that file again.
- A criterion whose behavior does not exist: not met. It is built now if it is small and inside the plan, or named in
  the final report under "Acceptance criteria not met", with the user's decision.
- Every function in `docs/functional-spec.md` has its criteria; a function without one is a finding of step 4.

The table goes into the final report (or is linked from it).

## 8. Step 7: the review of the whole project (FIN-11)

`aquarium-review` with the range "the whole project": both reviews, every pass, in a fresh context. Then, as there:
each finding read and answered, the blocking ones fixed with a test first, one commit each, the fixes looked at again.
A finding the user decides to leave stands in the final report with the reason.

After the last fix the gates of step 5 run again on the final commit; after a fix that touched only a document,
`scripts/gates check` proves it against the last green `full`. The criteria table of step 6 is updated if a fix
touched a criterion's test.

> **File:** `.agents/skills/aquarium-closing/references/guide-handover.md`

# Handing over, steps 8 to 12

How the proven program is handed over: the final report, `AGENTS.md`, the records, the version, the upload of local
first, the done message and the standards feedback. Guidance, not binding; the rules are in
[rules-closing-milestone.md](rules-closing-milestone.md). Steps 1 to 7 are in [guide-checklist.md](guide-checklist.md).

## 1. Step 8: the final report (FIN-12, REV-04)

`records/reports/final-report-<YYYY-MM-DD>.md` from the template `final-report.md` of `aquarium-main`, in the working
language. The order is fixed, and the uncomfortable parts come first, so they are read:

| Section | Write | An example line |
| --- | --- | --- |
| 1. Deviation log | every autonomous deviation: rule or plan item, reason, ADR, commits to revert; or "None." | "M3: export as CSV instead of Excel (plan M3-S4), the supplier's portal has no Excel import; ADR-0007; revert a1b2c3d, d4e5f6a" |
| 2. Criteria not met | each with the reason and the user's decision | "M4-S2-AC3 a backup to the NAS share: not met, the share was not reachable from the dev container; the user decided to test it on the NAS (2026-12-14)" |
| 3. Not run or not checked | each gate, architecture, device or pass, and why | "ARM64: image, end-to-end and load test not run, no ARM64 machine" |
| 4. Questions collected | each question, the default applied, the answer, what changed | "Which exports are deleted? Default: none. Answer: older than 12 months. Built in M5-S1." |
| 5. Results | milestones, the criteria table (step 6), gates per architecture and level, mutation score, review records, `docs/security.md` | "Gates: `full` and `mutation` on x86-64, green, 13 min and 6 min; mutation 84%" |
| 6. The agent's decisions | the list with links to `records/decisions.md` | – |
| 7. Open suggestions | what the plan suggested and the user kept for later | – |
| 8. Next steps | what the user can do now | "Install on the NAS with `docs/installation.md`; first extension ideas: …" |

The words: what was built, proven and not run, with numbers and record links. A review finding the user left open
stands in sections 2 or 3 with the reason. Never "production-ready", "bug-free", "secure" or "fully tested".

## 2. Step 8: `AGENTS.md` at the end

`AGENTS.md` is what the next agent reads, on this machine or another, maybe years later, and with GitHub it is the
only description of the project's decisions once the records have left Git. The project-owned sections
(`aquarium-documentation` guide-decisions §4):

- **6. Project decisions:** every mandatory item in short form, complete without `records/`.
- **7. Deviations:** one row per deviation, each with its ADR.
- **8. Project rules:** after the look back of step 4, short and in the rule form.
- **9. Current state:** the finished state, for example:

```markdown
## 9. Current state

<!-- project-owned -->
- Milestone: M6 closing milestone, done (version 1.0.0)
- Step: M6-S1 closing checklist, done
- Done: the program as planned, final report in records/reports/final-report-2026-12-15.md (local)
- Next: – (an extension starts with the update check and a plan addendum, PLN-18)
- Open points: ARM64 not built (no ARM64 machine); the user tests the NAS backup on the NAS
```

## 3. Step 9: the records (FIN-09)

```bash
scripts/finish records                   # complete? credentials? where they belong for the variant
scripts/finish records --apply           # GitHub variants: out of the Git index, /records/ into .gitignore
```

- **First the notes.** `finish records` reports credentials as findings and e-mail addresses or a possible credential
  as notes. Every note is looked at; a real credential or personal data is removed from the file before anything
  else (and a credential is revoked: it is in the history, `aquarium-security` guide-secrets §8).
- **Local only:** the records stay in Git; nothing to apply.
- **The GitHub variants:** `--apply` takes them out of the index and ignores them; the folder stays on disk. The
  commit changes `.gitignore`, so it updates "Current state" as well:
  `chore(records): take the records out of Git` with `Refs: M<n>`.
- **Tell the user** that `records/` is now only on this machine: it is not in Git and not in the image, so it belongs
  into their own backup of the project folder.

## 4. Step 10: the version step

The closing milestone ends like every milestone (`aquarium-workflow` §6): the functional check of the finished program
(GIT-05), with the user's own acceptance where the working agreement asks for it, then the version step of `aquarium-release` §3 as its last commit: the number from the commits, the
changelog entry with the part of each documentation language besides English, `chore(version): set version X.Y.Z`, the
tag. With full GitHub the closing milestone is merged through its pull request first and the tag goes on the merge
commit. The first finished program is often `1.0.0`; the number follows the commits and the plan, not the occasion.
Publishing a release is a decision of its own (`aquarium-release` §6).

## 5. Step 11: the upload of local first (FIN-10)

Only with the user's explicit permission (GIT-10), and only for "local first, then GitHub". Account and repository
are in the plan (`permissions`).

**1. The repository: full history or fresh start.** The plan holds the user's choice; check whether the full history is possible:

```bash
git rev-list --objects --all \
  | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' \
  | awk '$1 == "blob" && $2 > 104857600'           # every file over 100 MiB ever committed
```

Any line rules out the full history (GitHub refuses the push); the fresh start is then offered. Before the full
history goes up, tell the user what it carries: every earlier state of `records/` and `playground/`, every experiment
and its commit message. gitleaks has checked it for secrets (step 5); what the user does not want public is a reason
for the fresh start, never for a rewrite.

**Full history:**

```bash
gh repo create <owner>/<repo> --private --source . --remote origin   # private unless the user chose public
git push -u origin main
git push origin v0.1.0 v0.2.0 v1.0.0       # the version tags by name, never --tags
```

**Fresh start:**

```bash
git branch -m main archive/local-history   # the complete history stays here, locally, never pushed
git checkout --orphan main                 # same files, no history
git commit -m "chore: start the public history at X.Y.Z" -m "The complete history is kept locally in archive/local-history."
git tag -d vX.Y.Z                          # this tag was never pushed, so it may move
git tag -a vX.Y.Z -m "M<n>: <milestone title>"
gh repo create <owner>/<repo> --private --source . --remote origin
git push -u origin main
git push origin vX.Y.Z
```

The older tags stay local with the archive branch. `git checkout --orphan` keeps the working tree and the index;
`git switch --orphan` would empty them.

**2. The archived files and the images,** once the repository exists, because the release with the toolchain and the images
live in it. Files outside the small zone and the images move to the project's own homes (SET-07, SET-08, REL-03):

```bash
scripts/update_toolchain upload            # shows the release and its files
scripts/update_toolchain upload --confirm  # creates the project's toolchain release, enters it in targets.toml
scripts/mirror_images --confirm            # base image and uv into the project's registry, images = "registry"
```

Then `scripts/gates check`, a commit of the changed `targets.toml` and `git push`. An interrupted upload continues on
the next call.

**3. Afterward.** Branch protection (GIT-11, `aquarium-workflow` guide-git §3), the CI if the project has one, and
from now on every further development works as in "full GitHub" (GIT-09): a branch per milestone, a pull request.
Making the repository public, a release, a package in `ghcr.io`: each a separate yes.

## 6. Step 12: the done message

After every step is through, short and in the working language:

```text
The program is done: version 1.0.0, all 6 milestones.
Proven: the gates `full` and `mutation` on x86-64, green; 41 of 42 acceptance criteria met by their tests;
the review of the whole project without a blocking finding.
Not run: ARM64 (no ARM64 machine).
Your decisions: M4-S2-AC3 (NAS backup) is tested by you on the NAS.
Final report: records/reports/final-report-2026-12-15.md. To install: docs/installation.md.
```

Then, and only then, the feedback question (§7). The program can keep growing: every wish later starts an extension
cycle (PLN-18), with the update check first and this checklist again at its end.

## 7. Standards feedback (REV-05)

What was collected in `records/standards-feedback.md` is shown now, in full, with one question: may it be sent to the
template repository as an issue? The user may add remarks, change the text, choose single items, or decline.

**Without project details.** Before the user sees the text, replace what belongs to the project:

| In the project | In the feedback |
| --- | --- |
| a path (`/home/anna/haushalt/src/app/modules/invoices/import.py`) | `<path>` or "a module's adapter" |
| a credential, a token, a key | `<redacted>` |
| the program's or a company's name | `<program>`, `<company>` |
| a person's name, an e-mail address | `<user>` |
| a private address, URL or host | `<url>` |
| project code, data, a sample file | a neutral description of its shape |

Keep what helps to understand the gap: the Aquarium version, the rule IDs, the AI tool and model, what happened and
why the rule did not fit.

**Sending.** One issue per item, the body from `standards-feedback-issue.md` of `aquarium-main`, written in English:

```bash
gh issue create --repo unclefish870/aquarium-template-docker-python --title "<title>" --body-file <file>
```

Without `gh` or without a login, a link to the issue form "Rule feedback" with the fields filled in, for the user to
open and send; each field is a URL-encoded parameter named after its ID:

```text
https://github.com/unclefish870/aquarium-template-docker-python/issues/new?template=rule-feedback.yml&title=<title>&version=<x.y.z>&tool=<tool and model>&rules=<rule IDs>&happened=<…>&problem=<…>&suggestion=<…>&remarks=<…>
```

After sending, each row of `records/standards-feedback.md` gets its status (`sent as issue #…`,
`dropped`). Nothing is sent without the user's yes; a declined item stays "shown".
