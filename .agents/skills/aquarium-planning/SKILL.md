---
name: aquarium-planning
description: "From the first message to the approved plan in an Aquarium project: start round, discovery, mandatory items, completion gate, requirements summary, plan with module cut, milestones and acceptance criteria, design phase, scope, inbox, plan changes and extension cycles. Use when: a new project starts, the user describes a program, an idea or a new wish, brings material for it, wants to change what was agreed, or the plan is written or changed. Not for: converting an existing program (aquarium-conversion), the visual work of the design phase (aquarium-ui), or building the steps (aquarium-workflow)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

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
