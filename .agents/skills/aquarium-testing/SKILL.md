---
name: aquarium-testing
description: "Testing an Aquarium program: which level proves a change (unit against fakes, contract, integration through the CLI and the web client, Vitest over MSW, browser tests with Playwright, end-to-end in the image, structural tests), test first with the acceptance criterion IDs, what makes a test worth keeping, fakes instead of mocks, property-based tests, mutation testing, the gates fast, check, verify, full and mutation, reading a red gate, and how much to test: the test packages light, standard, heavy and complete, chosen by the user with an honest time for each. Use when: writing, changing or running a test, a fake or a contract test, running or reading a gate, coverage or mutants are short, deciding which tests a change needs, offering further checks. Not for: finding the cause of a bug, a flaky test or an unclear red gate (aquarium-debugging), style, types and refactoring (aquarium-code-quality), the milestone review (aquarium-review)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-testing

Two things decide almost everything an agent does with tests in an Aquarium program:

1. **A test proves behavior the plan asked for, at the lowest level that can prove it.** It is written before the
   code, fails for the right reason, names the acceptance criterion it proves, and checks what a caller sees, never
   how the code does it (QUA-09, QUA-10).
2. **The script decides what runs.** `scripts/gates check` after every step picks from the diff what the change can
   break; the agent never picks tests by hand instead and never weakens a gate to turn it green. Beyond the minimum
   every project keeps, how the project tests is the user's decision, on the agent's question with honest numbers
   (QUA-14).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. Which tests a new command, view or table needs is also named in `aquarium-backend`,
`aquarium-frontend` and `aquarium-data`; the levels, tools and gates behind them are here.

## 1. Where tests are

| Place | Holds | An agent adds there |
| --- | --- | --- |
| `tests/unit/<path>/` | tests of `src/app/<path>/`, the same folders (a structural test checks it); `tests/unit/scripts/` for the scripts | a test file per domain file and use case |
| `tests/fakes/<thing>.py` | the in-memory fakes of the ports | the fake of every new port |
| `tests/contract/test_<thing>_store_contract.py` | the same tests against the fake and the real adapter | the contract test of every new store |
| `tests/integration/test_<module>_program.py` | the wired program: `cli(...)`, `web()`, real SQLite in `tmp_path` | the module's commands and calls |
| `tests/browser/` | Playwright against a running `serve` and the built interface | a journey through a new view |
| `tests/e2e/run`, `serve`, `storage`, `database` | the image on the host: start, volumes, user IDs, load | rarely: a check the image itself must pass |
| `tests/structure/` | rules about the repository (QUA-13) | a rule of the project that would erode silently |
| `tests/conftest.py`, `tests/support/` | the fixtures `paths`, `cli`, `events`, `web`; `browsing.py`, `databases.py`, `web_client.py` | a helper two test files need |
| `frontend/tests/<path>/` | Vitest, mirroring `frontend/src/`; `server.ts` (MSW), `setup.ts`, `app/mount.ts` | a test file per view, composable and module |

`tests/template/` belongs to the template and is gone after the setup step (SET-04). Every test file has its owner in
`config/build/blocks.toml`, `[project]` for the project's own tests, as every file does (BLK-03).

## 2. Which level proves it

| You changed | The test | With |
| --- | --- | --- |
| a rule of the domain | unit | plain values, no fake, no I/O |
| a use case | unit | the fake from `tests/fakes/`; the result, each error, the dry run, ownership, the version |
| a port and its adapter (a store) | contract | `@pytest.fixture(params=["fake", "real"])`; the real one on `core_database(tmp_path / ...)` |
| a parser, loader, format, path or name check | its acceptance test; property-based when the user chose it (QUA-12) | Hypothesis `@given`; in the interface `fast-check` |
| a catalog command | integration | `cli("verb", "object", ...)`: exit code, text, `--json`, the question and `--yes` |
| a Django view, an API call, a list | integration | `web()`, `sign_in()`, `call()`; a busy list also in `test_query_counts.py` |
| a migration of the program's tables | integration | `test_the_migrations_hold_every_change_of_the_models` already fails on a gap; a data migration gets its own test |
| a function or composable of the interface | Vitest | called directly; with component context through a small host |
| a view of the app | Vitest | `mountApp("/<path>")`, answers with `server.use(...)`, `shown(...)` for what appears late |
| a page as the user sees it, a journey | browser, when the user chose browser tests or a criterion needs the real browser | the `page` fixture; the view's address in `PROJECT_PAGES` (`tests/support/project_pages.py`) |
| a rule about files, names or configuration | structural | `tests/structure/`, with a check that it finds a breach |
| a bug | the lowest level that shows it | the test first, red with the bug's symptom; then the fix (`aquarium-debugging`) |

The Schemathesis calls of every API operation, the catalog checks (parser, parity, schema, docs drift) and the checks
of every view in the browser (CSP, console, names, axe) run by themselves; a new command or view joins them by being
in the catalog or in `PROJECT_PAGES`. Write the tests of the behavior; do not repeat what these check.

## 3. Test first, step by step

1. **Take the criterion** from the plan (`M2-S3-AC1`): a given input, an action, an observable result.
2. **Choose the level** (§2) and write one test that proves it. Name it for what it proves:
   `test_a_sent_invoice_is_never_changed`. Mark it with the ID: `@pytest.mark.ac("M2-S3-AC1")` in Python, the ID at
   the start of the title in Vitest: `it("M2-S3-AC1 keeps a sent invoice as it was", ...)`.
3. **Run it and see it red** for the reason the criterion names: the assertion fails, not an import or a typo.
4. **Write the least code** that turns it green; nothing for a test that does not exist yet.
5. **Next slice:** the next case of the same criterion (an error, the empty list, the dry run), one test, one bit of
   code. Never all tests first and all code after: tests written ahead test an imagined design.
6. **Tidy up while green**, inside the step's scope (`aquarium-code-quality`), and run the tests again.
7. **`scripts/gates check`** before the step counts as done (QUA-14).

Every acceptance criterion ends with at least one test that names its ID; `git grep -n "M2-S3-AC1" tests frontend/tests`
finds it (FIN-03).

## 4. What makes a test worth keeping

- **It checks behavior through the public interface:** the use case's result, the command's output, what the page
  shows. A test that breaks when the code is restructured but behaves the same was testing the structure.
- **Its expected value comes from somewhere else than the code:** the criterion, a worked example, a literal
  (`assert total == 15`). An expectation computed the way the code computes it passes by construction.
- **It can fail.** Every assertion would catch a real mistake; mutation testing, when the test package has it, finds the
  ones that cannot (QUA-11).
- **One behavior per test**, its name a sentence of what holds; `parametrize` only for the same check over many
  inputs.
- **Fakes, not mocks.** The fake of a port behaves like the adapter, and the contract test keeps it honest. Replace
  only what lies at the edge: time (`now` is a parameter; pass a fixed one), the network (MSW, a local server), a
  file system that must fail. Never mock the code under test or a class of the program.
- **It stands alone.** pytest runs in a random order, without the network, five minutes at most, and a file or
  connection left open fails the test that leaked it. Everything a test makes lives in `tmp_path`; nothing is shared
  through module state.
- **It waits for a state, never for a time.** `expect(...)` in Playwright, `shown(...)` and `vi.waitFor` in Vitest,
  fake timers for polling; never `time.sleep` or `setTimeout` to let something happen.
- **It is short.** A test adds seconds to the gates; a run of hours or a repeat under load belongs to no gate.

Examples, the fixtures and the traps per level: [guide-writing-tests.md](references/guide-writing-tests.md) and
[guide-interface-tests.md](references/guide-interface-tests.md).

## 5. The gates

Five levels with the budgets of QUA-14: `scripts/gates fast` at every commit (≤ 3 min), `check` after every step (≤ 4
min, what the diff reaches), `verify` at a milestone end (≤ 10 min), `full` for a release and the closing milestone (≤
15 min; tell the user first that it takes long), `mutation` at a milestone end on the changed files when the test
package has it. All test with the package of `config/build/gates.toml` (§6); with every package they leave out Aquarium
Core's pytest tests while Aquarium Core has not changed since `.git/aquarium/core-green`, while `fast`, the project's
own tests and Vitest go on running at their levels, and the audits in `verify` and `full`. A new module, a new package
or another change to Aquarium Core beyond its Markdown and registers runs them again, and `verify` and `full` then take
noticeably longer (QUA-14).

- Run them from the host; in the dev container `check`, `verify` and `full` run the code part and exit with 3 when the
  image gates are due: then run the same command on the host.
- A red gate names its stage. Fix the cause, repeat that stage or test, then `check` again; never a second full run
  to see whether it was chance.
- Before `verify`, `full`, `mutation` and every image build the gates check the room (`scripts/doctor --space`) and stop
  below 15 GiB free for the engine or, under WSL2, on the Windows drive: a build that fills the disk stops WSL mid-run.
  Show the user what it names; a prune needs the user's yes (`aquarium-security` §9), and a build cache without a limit
  is set up as `aquarium-operations` §9 says. Never run a heavy gate around the check. The same check names the
  project's expired items in Docker (CTR-17) and a virtual disk far larger than its content: read them to the user,
  remove only with their yes.
- A run that turns red while no branch of the work is open is fixed at once (GIT-13): without GitHub on `main`, with
  GitHub on a branch `fix/<slug>`, the red run again until green, then commit, pull request and merge.
- While working, only the tests of what changed: `scripts/dev pytest tests/unit/modules/invoices`, `scripts/dev
  scripts/vue.py related src/invoices/InvoicesView.vue`; never a whole level in between. They are for the loop; `check`,
  once at the end, decides whether the step is done. What was green on the same files is not run again (QUA-14).

Reading a red gate, coverage and surviving mutants, a flaky test, a gate over its budget:
[guide-gates.md](references/guide-gates.md).

## 6. How much: the test package is the user's choice

The user chooses one of four test packages at setup (PLN-05 `testing`, in `records/plan.md` and
`config/build/gates.toml`; a later change in `records/decisions.md`), and can change it at any time:

| Package | What it adds |
| --- | --- |
| `light` | the minimum: a test for every acceptance criterion written first, the contract test of every port, properties with few examples |
| `standard` | coverage limits, the browser tests of the project's pages, a short load test |
| `heavy` | mutation testing of the changed files, more property examples, a longer load test |
| `complete` | everything, as the template tests itself |

Always ask, name what each package finds and costs, recommend none; without an answer `standard` stands, and say so.
The levels run with every package, and Aquarium Core's tests when Aquarium Core changed. Property-based and end-to-end
tests of the project's own code are further tests the user may add to any package.

**Ask again when it matters:** before the first release, and where a change touches something the package leaves out (a
payment, a migration of user data, a parser of foreign files, a change under many writers). Once, naming what the
check would find, its realistic time on this machine and in the CI and when it would run (every push, before a
release, on demand), recommending neither way. The user decides; a changed package names the decision in its commit.
The agent never changes it on its own, and never to turn a gate green (QUA-14, AUT-08). Typical further checks with
their cost: [guide-gates.md](references/guide-gates.md) §6.

## 7. When a test fails

Classify before changing anything:

| The failure | Then |
| --- | --- |
| the test asserted the wrong thing | fix the test, and say why in the step's report |
| the test is right and the code is wrong | fix the code: the test did its job |
| it fails only in some orders | run it with the seed of the failed run (`--randomly-seed=<seed>`); fix the test that leaves something behind |
| it fails now and then without a change | find the race or the wait for a time; never a retry, never a longer timeout as the fix |
| it fails only in the gate, not alone | something another test left: a thread, a handler, a file, an environment variable |

A test is never deleted, skipped, marked `xfail` or loosened to reach green (AUT-08); `xfail_strict` makes a passing
`xfail` fail. The search for a cause: `aquarium-debugging`.

## 8. Commands

| Command | Does |
| --- | --- |
| `scripts/dev pytest <folder, file or file::test>` | one part of the tests, in a random order |
| `scripts/dev pytest -k "<words>"` | the tests whose names contain the words |
| `scripts/dev pytest --randomly-seed=<seed> …`, `-p no:randomly` | the order of an earlier run; the order of the files |
| `scripts/dev pytest -n 4 -m heavy tests/browser/test_<name>.py` | browser tests; the fixture builds the interface once for the run, as the image has it |
| `scripts/dev pytest tests/browser/test_screens.py --update-screenshots` | new reference images after a meant change of the look; look at each |
| `scripts/dev scripts/vue.py related <file>` | the Vitest tests that import a file |
| `scripts/dev scripts/vue.py test` | all Vitest tests with coverage |
| `scripts/gates fast`, `check`, `verify`, `full`, `mutation` | the gates (§5) |
| `scripts/dev mutmut results`, `scripts/dev mutmut show <mutant>` | the surviving mutants after a red mutation gate |

## 9. Rules of this area

| Rule | In one sentence |
| --- | --- |
| QUA-09 | Unit, contract, integration, end-to-end and structural tests; random order, time limit, no network; tests stay short |
| QUA-10 | Test first; every criterion has a test with its ID; coverage limits (90% for kernel, domain and application, the interface's limits in Vitest) with every test package but `light` |
| QUA-11 | Mutation testing of the changed files with mutmut and Stryker when the test package has it, at least 80% killed, every survivor killed or justified; every file only in the template |
| QUA-12 | Hypothesis for every parser and adapter of Aquarium Core, fast-check for its interface's reading and formatting functions; for the project's own ones when the user chose it |
| QUA-13 | Structural tests check the repository's own rules |
| QUA-14 | The gates `fast`, `check`, `verify`, `full`, `mutation`; the script picks the tests; the test package `light`, `standard`, `heavy` or `complete` is the user's choice |

All in [rules-testing.md](references/rules-testing.md). Close by: AUT-08 (in `aquarium-workflow`), FIN-03 (in
`aquarium-closing`), REV-03 (in `aquarium-review`), UI-14 and the browser checks (in `aquarium-ui`).

## 10. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `unittest.mock.patch` of a class of the program, `MagicMock` for a store | a fake in `tests/fakes/` and its contract test |
| a test that reads the table to check a write | read back through the port, as a caller would |
| `@pytest.mark.django_db`, Django's `TestCase`, a test database of its own | the fixtures `paths`, `cli`, `web`; `core_database()` for an adapter |
| `freezegun`, `datetime.now()` in a test | `now` is a parameter of the use case; pass `lambda: MOMENT` |
| `time.sleep()`, `setTimeout`, `page.wait_for_timeout()` | wait for the state: Playwright's `expect`, `shown()`, `vi.waitFor`, fake timers |
| `pytest.mark.skip`, `xfail`, a loosened assertion to get green | find the cause; the gate stays as it is (AUT-08) |
| picking "the relevant tests" by hand at the end of a step | `scripts/gates check` |
| `npx vitest`, `npx playwright test`, a `playwright.config.ts` | `scripts/vue.py related`; the browser tests are pytest with Playwright for Python |
| `jest.mock`, `vi.mock` of the API module | an MSW handler: `server.use(http.get(...))` or the `answers` of `tests/server.ts` |
| a snapshot of a whole component as the only check | assertions on what the user sees; snapshots at most beside them |
| `data-testid` on every element | roles, labels and texts, as a user and a screen reader find them |
| `page.wait_for_function(...)` | `page.evaluate(...)` in a loop with `expect`; the page's CSP forbids `eval` |
| a test that calls a server on the internet | a local server or MSW; pytest blocks every other host |
| reference images updated without looking | open every changed image before it is committed |
| more tests "to be safe" in every gate, a run of hours in `full` | ask the user with its time; on demand or before a release (§6) |

## 11. Never

- A test written after the code that it then only describes; a criterion without a test that names its ID.
- A test that cannot fail, or whose expectation is computed like the code computes it.
- A mock of the code under test or of a class of the program where a fake belongs.
- A gate, a threshold, an ignore rule or a test weakened or removed to turn a gate green.
- A test that depends on the order, the clock, the network or another test's leftovers.
- Tests picked by hand instead of `scripts/gates check`; "done" without a green gate (REV-03).
- Real user data in a test; fixtures are generated or carry a clear license.

## 12. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-writing-tests.md](references/guide-writing-tests.md) | writing a Python test: unit, fake and contract, integration through `cli` and `web`, Hypothesis, structural, a regression test; the fixtures and helpers |
| [references/guide-interface-tests.md](references/guide-interface-tests.md) | writing a Vitest test of a function, composable or view, or a browser test with Playwright |
| [references/guide-gates.md](references/guide-gates.md) | running a gate, reading a red one, coverage and mutants, flaky tests, a gate over its budget, offering further checks |
| [references/rules-testing.md](references/rules-testing.md) | the binding rules of test levels, coverage, mutation, property-based and structural tests and the gates (QUA-09 to QUA-14) |
