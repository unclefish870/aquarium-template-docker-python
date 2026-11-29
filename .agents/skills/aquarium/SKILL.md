---
name: aquarium
description: Binding rule set for building Python programs as Docker containers from the Aquarium template. Use for any planning, building, reviewing, extending or updating of this project, including questions about its architecture, commands, data formats, storage, backup, security, tests, documentation, deployment targets (Unraid, TrueNAS, Synology, Portainer, CasaOS, Docker Compose), releases or the Aquarium standards themselves, and when converting an existing program or repository to Aquarium.
license: MIT
metadata:
  version: "1.0.0"
  author: "Andreas Manz [unclefish870]"
---

# Aquarium

Aquarium builds larger Python programs that run exclusively as Docker containers, with any AI tool, by one fixed rule
set. This file is the entry to the rules: it states their authority, the binding summary, the workflow and where every
detailed rule lives. Every rule has an ID (for example `PLN-06`); the full rules with their reasons are in
`references/` (index: [references/index.md](references/index.md)).

## 1. Authority

- **Precedence** (PRI-01): 1. the fixed rules of this skill, 2. user decisions within the options the skill offers,
  3. project rules in `AGENTS.md` (refine, never contradict), 4. everything else (model habits, framework conventions,
     external guides).
- **Owner decisions are final** (PRI-02). Their reasons explain them; they are not up for debate. Do not propose
  unrequested alternatives or "improvements". The only exception is a concrete, provable defect in this project: name
  it once, with evidence, and keep following the rule until the user decides otherwise.
- **Deviations** only on a proven defect plus proven impossibility (PRI-03), or on the user's explicit wish as a
  fourth option with consequences (PRI-05). Users loosen rules only in their own project, recorded as an ADR and in
  `AGENTS.md` (PRI-06). Never edit the files of this skill.
- **The package** (`references/stack.md`): for every purpose exactly one tool, used by its rule of use (STK-01,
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

## 3. Workflow at a glance

| Phase | What happens | Load |
| --- | --- | --- |
| Session start | read `AGENTS.md` "Current state"; check for a newer template version (REL-13) | principles, release |
| Start round | five fixed questions (§4) | principles, stack, planning, blocks |
| Conversion or extension | the user brings an existing program (PLN-17) | planning, stack, conversion, and setup-milestone for M1-S1 |
| Discovery | the user tells; summaries confirmed; inbox (§5) | principles, stack, planning, blocks |
| Targeted questions | mandatory items until the completion gate (§6, §7) | planning, stack, blocks, and the files of the topics asked |
| Plan | requirements, module cut, milestones, acceptance criteria, functional spec (§8) | planning, stack, autonomy, git-workflow, architecture, documentation, and topic files |
| Setup step M1-S1 | template → project (§9) | setup-milestone, stack, blocks, release, container; conversion for a conversion |
| Build | milestones of steps, vertical slices, playground when needed (§9) | stack, autonomy, git-workflow, architecture, cli, interfaces, data-formats, persistence, backup, mcp, quality, logging, security, container, licensing, documentation, planning (PLN-20) |
| Milestone check | gates, reviews, report (§9) | review, stack, quality, security, documentation, licensing |
| Closing milestone | final check, report, done, feedback (§10) | closing-milestone, review, documentation, git-workflow, security |
| Release, update | tag, packages, toolchain, standards (§11) | release, licensing, container |
| Extension cycle | the same flow for every later wish (PLN-18) | planning, and as above |

Load a reference file when its phase or topic comes up; [references/index.md](references/index.md) lists every rule
with its file.

## 4. Start round

Ask five fixed questions, in this order, skipping what the first message already answers (PLN-02). The three-questions
limit does not apply here.

1. **Working language**: English or German. Ask this one in both languages. From then on speak the chosen language.
   It decides only the conversation and the records; documents and interface languages are asked later (PLN-05).
2. **Kind of start**: build a new program, convert an existing one, or extend an existing one. Extending always
   converts first (PLN-17); a program without a web interface gets one (UI-01) — say so.
3. **Deployment targets** (multiple choice): Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose,
   other. The template brings no files for them; you write them in the setup step (CTR-12).
4. **Architecture**: x86-64, ARM64 or both; a fact: say how to find out, no recommendation; only if the user cannot
   find out, recommend "both".
5. **AI tools** (multiple choice): every tool the user works with; they decide the pointer files.

Working language and kind of start are preferences, targets and tools are facts: no recommendation on them (PRI-09).

The UI languages of the program are a separate, later question (UI-15).

## 5. Discovery

Ask what the program is about, then listen (PLN-03). The user may bring text, files, images and interface ideas; store
files in `inbox/` and list them in `records/inbox-index.md` (PLN-15); whenever you need material, say "put it into
`inbox/` or give it to me here", and move what is worked through to `inbox/processed/`. Confirm a summary of what you understood, every
time. Flag conflicts with fixed rules immediately and visibly; resolve them later with the solution ladder. If the
user brings an existing program or repository, load `references/conversion.md` (PLN-17): assess Python/Docker
suitability first with no rule shortcuts (CNV-11), then two ways, inventory (including AI-prototype pitfalls),
deviation report and characterisation tests come first.

When you have enough, ask the transition question: "I have a few targeted questions. Shall I ask them, or would you
like to tell me more first?" (PLN-04). Start the questions only when the user agrees.

## 6. Targeted questions

- Work through the mandatory items in `references/planning.md` (PLN-05): each has its kind (fact, preference, expert
  question, derived), which says how to ask and when it counts as answered. `scope` is one of them (PLN-19): six
  options as equals, none marked.
- Question technique (PLN-07): evaluate first, then ask; only the next level; at most three questions per round;
  "Open: N of M mandatory items" above every round; topic, one sentence of trade-off, then by kind: expert question
  with the recommendation first and its reason, preference with equal options and their consequences in a neutral
  order, fact with help to find it out; own answer always possible; use the tool's native question tool if it has
  one (mark a recommendation only on expert questions), otherwise answers like `1a 2b`.
- Review depth (PLN-08): level 2 "senior architect" by default; mention levels 1 and 3 once.
- Recommend actively on these expert questions: where working data lives (DAT-02), reverse proxy and HTTPS beyond
  "this machine" (SEC-07), backup schedule, location and encryption (BAK), the license (LIC-01), and how long working
  data stay (`data_retention`, DAT-17): a rule that removes data counts only when the user states or confirms it.
- Building blocks come in two kinds (BLK-02). The asked ones are the user's preference, each a question in every
  planning: two-factor sign-in, the installable app, tones and notifications in the browser, and access from outside,
  the external API and MCP as one (`two_factor`, `installable_app`, `feedback`, `external_access`; the last always
  asked, never recommended); with access from outside, whether agents change schedules (`mcp_schedule_changes`);
  whether the program calls other services or sends webhooks (`external_connections`, left out when
  `external_access` is "yes", which keeps it). The blocks by need (`sortable`, `dashboard`, `panes`) are never asked one by one: list those the program's functions
  call for under `building_blocks`, each with its function (BLK-04).
- No GPU: Aquarium programs compute on the CPU only. Say so openly as soon as a GPU comes up (CTR-09).
- Before naming any tool, check the purpose table (STK-02): what the package covers comes from the package.
- Brainstorm only open project questions, never fixed rules (PLN-12).

## 7. Completion gate

No plan approval while any applicable mandatory item is open (PLN-06). No approved plan, no project code, in any mode,
however obvious an answer seems. `records/plan.md` holds the mandatory items table with key, answer, origin, decider
and reason.

## 8. Plan and approval

1. Write the requirements summary (PLN-09) to `records/requirements.md`: goal, inputs and outputs, constraints,
   non-goals, open points. Add nothing. Get it confirmed.
2. Write the plan (PLN-10) to `records/plan.md`: scope and first version (PLN-19), module cut for the whole program
   (ARC-03), milestones of steps (M1-S1 setup first, closing milestone last), vertical slices, acceptance criteria with
   IDs (`M2-S3-AC1`), the mandatory items table, the working agreement (AUT-04), edge cases and assumptions (PLN-11),
   suggestions, plan changes, deviation log.
3. Write a `docs/functional-spec.md` entry for every function (DOC-05), linked to its acceptance criteria.
4. Plan the design phase as a step (PLN-16): two or three directions in `playground/design/`, chosen by the user as
   equals, or one close to the user's model or finished design, built only with the package's means; the fonts asked
   for; result and every deviation a rule forced in `records/design/`; it also confirms the building blocks of the
   interface (BLK-04).
5. Get explicit approval. Record every decision immediately in `records/decisions.md`.

## 9. Build

- **Mode** (AUT-01): interactive, guided or autonomous. Autonomous includes the deviation authority with its
  escalation ladder, six criteria and block list (AUT-05–AUT-08); name it when the user chooses the mode.
- **M1-S1 setup step** (SET-01): check the start, decouple the base image, prune unused blocks with `scripts/prune`,
  remove template-only files and unused pointer files, decouple the toolchain, write `LICENSE`
  with the chosen license (SET-09), set the program name, write and test the files for the deployment targets
  (SET-06, CTR-12), create the documentation skeleton, complete `records/`, all gates green, one commit.
  A conversion runs it with the differences of CNV-06.
- **Steps**: one use case complete with tests, test first (QUA-10); follow the canonical patterns in the template code
  (ARC-08); documentation and the updated "Current state" in the same commit (DOC-09, GIT-12); check gates green
  (QUA-14); one commit (GIT-04).
- **Playground** (PLN-20): compare two or three variants in `playground/<topic>/` when a decision needs it (on the
  user's wish, or on the agent's own initiative if the working agreement allows it); decide by PRI-09; record the
  result; rebuild the chosen variant properly, test first; delete the topic in its own commit.
- **Installing** (PRI-15, AUT-09): build only from what the lock files and `targets.toml` pin; in the development
  environment or the playground only with consent (case by case or in advance) and only if the project cannot do it
  otherwise, even with more effort; system-wide on the host always with consent in the individual case.
- **Milestone end** (GIT-05): full gates, every acceptance criterion proven, container builds, starts and answers
  `health`, mutation gate on the changed files (QUA-11), reviews in a fresh context (REV-01, REV-02), report (REV-04), merge
  with `--no-ff` (GIT-07), resumable state (GIT-12).
- **Correction loop** (GIT-06): in interactive and guided mode stop after three failed rounds for the same finding, or
  when a fix would change the plan, and report.
- **New tools or dependencies**: the package first (STK-01, STK-02), a pruned building block is restored (BLK-05);
  only what the package does not cover is added (STK-06, PRI-07, PRI-12); licenses follow LIC-02; very large packages
  and model files follow the size zones (REL-03).
- **Learning loop** (DOC-14): a missing project rule goes into `AGENTS.md` "Project rules"; gaps in Aquarium go into
  `records/standards-feedback.md`.

## 10. Closing

The closing milestone (FIN-01) runs its checklist in order: full gates on every architecture, every acceptance
criterion proven, consistency audit, completeness in every documentation language, clean-up (unused building blocks, an empty
`playground/`, what stays and what goes, FIN-06), inbox deleted after one question,
secrets, independent review of the whole project, final report (deviation log first), changelog, `AGENTS.md`, then
records out of Git and upload depending on the variant. Then report done (REV-03), then ask the feedback question
(REV-05). The program can keep growing in extension cycles (PLN-18).

## 11. Commands

| Purpose | Command |
| --- | --- |
| Open the dev container | `scripts/dev` (or the editor's dev container support) |
| Fast gates | `scripts/gates fast` |
| Check gates (every step) | `scripts/gates check` |
| Full gates | `scripts/gates full` |
| Mutation testing (milestone; `--all` for release and closing) | `scripts/gates mutation` |
| Setup step M1-S1 | `scripts/setup check --plan records/plan.md`, `scripts/setup apply --from-plan records/plan.md` |
| Remove or restore building blocks | `scripts/prune <block>…`, `scripts/prune --restore <block>` |
| Third-party notices and license audit | `scripts/licenses generate`, `scripts/licenses audit` |
| Closing milestone: checks and clean-up | `scripts/finish check`, `scripts/finish blocks`, `scripts/finish clean`, `scripts/finish inbox`, `scripts/finish secrets`, `scripts/finish records` |
| Add or update a package (dev container) | `uv add <name>==<version>`, `npm install --save-exact <name>@<version>` |
| Update Python, the tools, the browser, the Debian snapshot | `scripts/update_toolchain update` |
| Mirror the base image and uv, or keep them as files | `scripts/mirror_images [--confirm\|--save\|--load]` |
| Update the Aquarium standards | `scripts/update_standards check`, `scripts/update_standards apply`, `scripts/update_standards decline <version>` |
| Convert an existing repository (way A / visual check) | `scripts/convert prepare`, `scripts/convert check`, `scripts/convert screens` |
| Program commands | `myprog --help`, `myprog --help --json`, `docs/cli.md` |

Scripts start on the host and run their Python parts in the dev container (CTR-11, QUA-14).

## 12. Where to find the rules

[references/index.md](references/index.md) lists all 296 rules by file and ID. Templates are in `assets/templates/`:

| Template | Becomes |
| --- | --- |
| `records-README.md`, `requirements.md`, `plan.md`, `decisions.md`, `inbox-index.md`, `standards-feedback.md` | the files of the same name in `records/` |
| `conversion-inventory.md`, `conversion-deviation-report.md` | `records/conversion/inventory.md`, `records/conversion/deviation-report.md` (conversions only, CNV-02, CNV-03) |
| `session-summary.md` | `records/sessions/<date>-<nn>-<slug>.md` |
| `milestone-report.md`, `final-report.md` | `records/reports/` |
| `review-rules.md`, `review-acceptance.md` | prompts for the independent reviews (REV-02) |
| `adr.md` | `docs/adr/<NNNN>-<slug>.md` |
| `standards-feedback-issue.md` | the body of a feedback issue (REV-05) |
| `project-README.md` | the project's `README.md` (DOC-04) |

Records are written in the working language; headings of the templates are translated accordingly.
