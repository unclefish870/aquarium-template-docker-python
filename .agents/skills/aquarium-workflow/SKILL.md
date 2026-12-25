---
name: aquarium-workflow
description: "How an Aquarium build runs: the three modes (autonomous, guided, expert) and explaining them, working agreement, planned stops for usage limits, a step from plan to one commit (slices test first, exact scope, docs, check gate, Current state), decisions by mode, correction loop and escalation ladder, Conventional Commits, Git on main or a milestone branch, the milestone end (functional check, version, merge), playground, installing, session start, resume, progress, session end, handoff to another tool. Use when: building a step after the setup, committing, writing a commit message, choosing or changing the mode, a step fails repeatedly, a milestone ends, starting, resuming or ending a session, the user asks how far it is. Not for: a change's content (area skills), tests and gates in detail (aquarium-testing), milestone reviews (aquarium-review), version, changelog, publishing (aquarium-release), setup M1-S1 (aquarium-setup), the final milestone (aquarium-closing), a defect's cause (aquarium-debugging)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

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
