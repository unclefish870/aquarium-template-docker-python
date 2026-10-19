---
name: aquarium
description: Binding rule set for building Python programs as Docker containers from the Aquarium template. Use for any planning, building, reviewing, extending or updating of this project, including questions about its architecture, commands, data formats, storage, backup, security, tests, documentation, deployment targets (Unraid, TrueNAS, Synology, Portainer, CasaOS, Docker Compose), releases or the Aquarium standards themselves, and when converting an existing Python project to Aquarium.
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
- **Solution ladder** (PRI-04): never simply refuse a wish. Try 1. the prescribed means, even at greater effort,
  2. a middle path within the rules, 3. an architecture change within the rules, 4. only then a rule deviation
     (PRI-05).
- **The agent recommends, the user decides** (PRI-09). Every open decision comes with options and a reasoned
  recommendation; "everything as recommended" is always valid; never ask again what is decided.

## 2. Binding rules summary

This block is copied unchanged into `AGENTS.md`; a test keeps both identical.

<!-- aquarium:begin rules-summary v1.0.0 -->
1. Load the Aquarium skill (`.agents/skills/aquarium/SKILL.md`) before any planning, coding, review or answer about
   this project, and the reference files it names for the current phase.
2. Precedence: skill rules, then user decisions, then project rules in `AGENTS.md`, then everything else. Owner
   decisions are final; deviate only as PRI-03, PRI-05 and PRI-06 allow. Never edit the skill files. (PRI-01–PRI-06)
3. Never simply refuse a wish: prescribed means first, then a middle path, then an architecture change, then a rule
   deviation with consequences and the user's explicit decision. (PRI-04, PRI-05)
4. Recommend, let the user decide, never ask twice. At most three questions per round, recommendation first, own
   answer always possible. (PRI-09, PLN-07)
5. Start round: working language, deployment targets, architecture, AI tools. Then listen, confirm summaries, ask the
   transition question before targeted questions. (PLN-02–PLN-04)
6. Completion gate: no plan approval and no project code while an applicable mandatory item is open. (PLN-05, PLN-06)
7. No project code before plan approval; build only what the approved plan contains; own ideas go to the suggestions
   list. (PLN-13, PLN-14)
8. M1-S1 is always the setup step; the last milestone is always the closing milestone; nothing is "done" before it.
   (SET-01, FIN-01)
9. Never work on `main`: one branch per milestone, one atomic commit per step with green fast gates, tests and
   documentation; merge with `--no-ff`. Conventional Commits in English with `Refs:`. (GIT-02–GIT-08)
10. Push, release, registry and repository settings only with permission. (GIT-10)
11. Important decisions (W1–W7) are asked in guided mode; decisions the agent makes itself are logged at once. The
    block list applies in every mode. (AUT-02, AUT-03, AUT-08)
12. Nothing is installed: the image brings everything; the build installs only from the toolchain with checksums; the
    host needs only Docker and Git; system-wide installations only with explicit consent. (PRI-15, CTR-05, AUT-09)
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
24. Every milestone and session ends in a resumable state: `AGENTS.md` "Current state", session summary, report.
    (GIT-12)
25. Collect feedback on the Aquarium rules in `records/standards-feedback.md`; show it and send it only with consent,
    after the done message. (REV-05)
<!-- aquarium:end rules-summary -->

## 3. Workflow at a glance

| Phase | What happens | Load |
| --- | --- | --- |
| Session start | read `AGENTS.md` "Current state"; check for a newer template version (REL-13) | principles, release |
| Start round | four fixed questions (§4) | principles, planning, blocks |
| Discovery | the user tells; summaries confirmed; inbox (§5) | principles, planning, blocks |
| Targeted questions | mandatory items until the completion gate (§6, §7) | planning, blocks, and the files of the topics asked |
| Plan | requirements, module cut, milestones, acceptance criteria, functional spec (§8) | planning, autonomy, git-workflow, architecture, documentation, and topic files |
| Setup step M1-S1 | template → project (§9) | setup-milestone, blocks, release, container |
| Build | milestones of steps, vertical slices (§9) | autonomy, git-workflow, architecture, cli, interfaces, data-formats, persistence, backup, mcp, quality, logging, security, container, licensing, documentation |
| Milestone check | gates, reviews, report (§9) | review, quality, security, documentation, licensing |
| Closing milestone | final check, report, done, feedback (§10) | closing-milestone, review, documentation, git-workflow, security |
| Release, update | tag, toolchain, standards (§11) | release, licensing, container |
| Extension cycle | the same flow for every later wish (PLN-18) | planning, and as above |

Load a reference file when its phase or topic comes up; [references/index.md](references/index.md) lists every rule
with its file.

## 4. Start round

Ask four fixed questions, in this order, skipping what the first message already answers (PLN-02). The three-questions
limit does not apply here.

1. **Working language**: English or German. Ask this one in both languages. From then on speak the chosen language.
2. **Deployment targets** (multiple choice): Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, plain Docker/Compose,
   other.
3. **Architecture**: x86-64, ARM64 or both; recommend from the targets and say how to find out.
4. **AI tools** (multiple choice): every tool the user works with; they decide the pointer files.

The UI languages of the program are a separate, later question (UI-15).

## 5. Discovery

Ask what the program is about, then listen (PLN-03). The user may bring text, files, images and interface ideas; store
files in `inbox/` and list them in `records/inbox-index.md` (PLN-15). Confirm a summary of what you understood, every
time. Flag conflicts with fixed rules immediately and visibly; resolve them later with the solution ladder.

When you have enough, ask the transition question: "I have a few targeted questions. Shall I ask them, or would you
like to tell me more first?" (PLN-04). Start the questions only when the user agrees.

## 6. Targeted questions

- Work through the mandatory items in `references/planning.md` (PLN-05): their answer types say where a recommendation
  is acceptable and where only the user may answer.
- Question technique (PLN-07): evaluate first, then ask; only the next level; at most three questions per round;
  "Open: N of M mandatory items" above every round; topic, one sentence of trade-off, numbered options with the
  recommendation first and its reason, own answer always possible; use the tool's native question tool if it has one,
  otherwise answers like `1a 2b`.
- Review depth (PLN-08): level 2 "senior architect" by default; mention levels 1 and 3 once.
- Recommend actively: external storage for processed data (DAT-02), reverse proxy and HTTPS beyond "this machine"
  (SEC-07), backup schedule, location and encryption (BAK), keeping `backup` and `mcp` (BLK-04).
- Brainstorm only open project questions, never fixed rules (PLN-12).

## 7. Completion gate

No plan approval while any applicable mandatory item is open (PLN-06). No approved plan, no project code, in any mode,
however obvious an answer seems. `records/plan.md` holds the mandatory items table with key, answer, origin, decider
and reason.

## 8. Plan and approval

1. Write the requirements summary (PLN-09) to `records/requirements.md`: goal, inputs and outputs, constraints,
   non-goals, open points. Add nothing. Get it confirmed.
2. Write the plan (PLN-10) to `records/plan.md`: module cut (ARC-03), milestones of steps (M1-S1 setup first, closing
   milestone last), vertical slices, acceptance criteria with IDs (`M2-S3-AC1`), the mandatory items table, the
   working agreement (AUT-04), edge cases and assumptions (PLN-11), suggestions, plan changes, deviation log.
3. Write a `docs/functional-spec.md` entry for every function (DOC-05), linked to its acceptance criteria.
4. For web interfaces, plan the design phase as a step (PLN-16) and derive the frontend levels provisionally (UI-05);
   the design phase confirms them.
5. Get explicit approval. Record every decision immediately in `records/decisions.md`.

## 9. Build

- **Mode** (AUT-01): interactive, guided or autonomous. Autonomous includes the deviation authority with its
  escalation ladder, six criteria and block list (AUT-05–AUT-08); name it when the user chooses the mode.
- **M1-S1 setup step** (SET-01): check the start, decouple the base image, prune unused blocks with `scripts/prune`,
  remove template-only files, unused pointer files and deployment templates, decouple the toolchain, add the copyright
  line, set the program name, create the documentation skeleton, complete `records/`, all gates green, one commit.
- **Steps**: one use case complete with tests, test first (QUA-10); follow the canonical patterns in the template code
  (ARC-08); documentation in the same commit (DOC-09); fast gates green (QUA-14); one commit (GIT-04).
- **Milestone end** (GIT-05): full gates, every acceptance criterion proven, container builds, starts and answers
  `health`, mutation testing of changed modules, reviews in a fresh context (REV-01, REV-02), report (REV-04), merge
  with `--no-ff` (GIT-07), resumable state (GIT-12).
- **Correction loop** (GIT-06): in interactive and guided mode stop after three failed rounds for the same finding, or
  when a fix would change the plan, and report.
- **New tools or dependencies** follow PRI-07 and PRI-12; licenses follow LIC-02.
- **Learning loop** (DOC-14): a missing project rule goes into `AGENTS.md` "Project rules"; gaps in Aquarium go into
  `records/standards-feedback.md`.

## 10. Closing

The closing milestone (FIN-01) runs its checklist in order: full gates on every architecture, every acceptance
criterion proven, consistency audit, bilingual completeness, clean-up, inbox, secrets, independent review of the whole
project, final report (deviation log first), changelog, `AGENTS.md`, then records out of Git and upload depending on
the variant. Then report done (REV-03), then ask the feedback question (REV-05). The program can keep growing in
extension cycles (PLN-18).

## 11. Commands

| Purpose | Command |
| --- | --- |
| Open the dev container | `docker compose -f compose.dev.yaml run --rm dev` (or the editor's dev container support) |
| Fast gates | `scripts/gates fast` |
| Full gates | `scripts/gates full` |
| Remove or restore building blocks | `scripts/prune <block>…`, `scripts/prune --restore <block>` |
| Update the toolchain | `scripts/update_toolchain` |
| Mirror the base image | `scripts/mirror_base_image` |
| Update the Aquarium standards | `scripts/update_standards` |
| Program commands | `myprog --help`, `myprog --help --json`, `docs/cli.md` |

Scripts run inside the dev container.

## 12. Where to find the rules

[references/index.md](references/index.md) lists all 258 rules by file and ID. Templates are in `assets/templates/`:

| Template | Becomes |
| --- | --- |
| `records-README.md`, `requirements.md`, `plan.md`, `decisions.md`, `inbox-index.md`, `standards-feedback.md` | the files of the same name in `records/` |
| `session-summary.md` | `records/sessions/<date>-<nn>-<slug>.md` |
| `milestone-report.md`, `final-report.md` | `records/reports/` |
| `review-rules.md`, `review-acceptance.md` | prompts for the independent reviews (REV-02) |
| `adr.md` | `docs/adr/<NNNN>-<slug>.md` |
| `standards-feedback-issue.md` | the body of a feedback issue (REV-05) |
| `project-README.md` | the project's `README.md` (DOC-04) |

Records are written in the working language; headings of the templates are translated accordingly.
