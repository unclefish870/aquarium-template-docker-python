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
