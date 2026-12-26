---
name: aquarium-debugging
description: "Finding and fixing an Aquarium defect: the symptom apart from guesses, a fast command red on exactly this bug (pytest at the right seam, CLI on a fixture, Vitest or browser test, replayed record, git bisect), smallest failing scenario, three to five disprovable hypotheses, one tagged probe per prediction, the regression test before the fix, the fix as its own commit naming the cause, cleanup; flaky and timing bugs; Vue symptoms, Playwright traces, performance regressions, bugs in the template's own parts. Use when: a test or gate is red for no obvious reason, a test is flaky, the program or the interface misbehaves, throws, shows an error ID or a 500, the user reports something broken, a step is blocked by an unrelated failure, the user asks why something happens. Not for: status, health, logs, a 413 or memory_stage of a running program (aquarium-operations; for a 500 or 503 load both), writing tests and gates (aquarium-testing), planned new behavior (aquarium-workflow), a milestone review (aquarium-review)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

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
