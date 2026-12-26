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
