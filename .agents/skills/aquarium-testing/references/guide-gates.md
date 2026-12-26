# Gates: running, reading, going deeper

Guidance, not binding: how the agent uses `scripts/gates` in an Aquarium program, what it does with a red gate, and
how it offers checks beyond the minimum. The binding rules are QUA-10, QUA-11 and QUA-14 in
[rules-testing.md](rules-testing.md); the full list of what each level runs is in `docs/development.md`, "The gates".

## 1. Which level, when

| Moment | Command | Then |
| --- | --- | --- |
| while working on a step | only the tests of the file at hand: `scripts/dev pytest <path>`, `scripts/dev scripts/vue.py related <file>`; no whole level | quick feedback; it decides nothing |
| a step is done, with its tests and documents | `scripts/gates check`, once | green: the step may count as done and be committed |
| every commit | `scripts/gates fast`, run by the pre-commit hook | never `--no-verify` |
| a milestone ends | `scripts/gates verify`, then `scripts/gates mutation` when the test package is `heavy` or `complete` | the milestone report names both results, or that the package has no mutation testing |
| a release, the closing milestone | tell the user that it takes long (up to 15 minutes, more when Aquarium Core changed), then `scripts/gates full`, and `mutation` as above | the readiness check or the final report names both |
| a level was red and the failure is fixed | the one test, or `scripts/gates verify --failed`; then the same level again | the level skips every part that was green on the same files; it says so and names the time of each part |
| a helper agent works beside the main agent | only `scripts/gates fast`, through the commit hook | the main agent merges and runs `verify` once at the milestone end (QUA-14, AUT-12) |

Run the gates on the host. In the dev container `check`, `verify` and `full` run the code part only and end with exit
code 3 when the image gates are due; then run the same command on the host. Without Docker on the host the image gates
cannot run: say so in the report (REV-03), never call the step done as if they had.

`check` compares the files Git would commit with the state of its last green run (a Git tree in `.git/aquarium/green`)
and adds what the difference can break: the integration tests after a change of Python code, tests or configuration; the
Vitest tests of the changed frontend files (all of them after a change of the frontend's configuration); the browser
tests after a change of the interface, the web entry point, the kernel, texts or tokens; the image and its end-to-end
tests after a change of the Dockerfile, the packages or the entry points (about 5 minutes more). A change of tests alone
runs those tests and the ones that use a changed helper; a text alone (Markdown, `docs/`) only the hooks and the tests
that read texts. A file of a kind the script does not know runs everything. The table in `docs/development.md` ("The
gates") says it for every part. Without a recorded state, after work on another machine for one, it runs everything;
that takes longer and is expected. `verify` runs all tests with coverage and the audits, and compares with its own last
green state (`.git/aquarium/verify-green`, which a green `full` writes too) to decide about the image gates; `full`
always runs them.

A level consists of parts: the hooks (`static`), the unit, contract and structural tests (`quick`, and `texts` for those
that read the repository's texts), the integration tests, the tests with programs of their own (`programs`), the browser
tests, those that run alone (`serial`), Vitest, the audits, the history, and each test of the image. Each records its
green state in `.git/aquarium/parts/`: a hash of every file the part can depend on, with the level and the package. The
same part on the same files is not run again, neither by the next level nor by the commit hook. So a commit right after
a green `check` takes only the hooks, a red `full` goes on where it stopped, and after a change of one test of the image
only that test runs. What a part leaves out stands in `leaves_out` in `scripts/gates`; every other file, a new one too,
runs it again, and a test that reads a file its part leaves out fails. The audits of the packages count for a day. `rm
-r .git/aquarium/parts` makes every part run again; that is needed only when the computer itself is in doubt (a damaged
image, a full disk).

With every test package `check`, `verify` and `full` also compare the files of Aquarium Core (`core`, `block.*` and
`language.*` in `config/build/blocks.toml`) with `.git/aquarium/core-green`. While Aquarium Core has not changed since
its last green run (`scripts/setup apply` records the starting state from the tested template release; without the
record the setup commit counts), the pytest tests owned by Aquarium Core are left out and coverage measures only the
project's own modules (`[project]`). The fast gate (all unit, contract and structural tests), the project's own pytest
tests, Vitest, the audits, the image build and the end-to-end tests run at their levels as before. Markdown in `docs/`,
`AGENTS.md`, the generated files and the registers a new command, text, file or test choice changes
(`src/app/catalog/commands.py`, `config/frontend/i18n/*.json`, `config/build/gates.toml`) do not count as a change of
Aquarium Core. A new package, module in `blocks.toml`, setting group, place of the data map or section of
`app_config.yaml` counts only by what it changes of Core's own entries (`scripts/core_changed.py`). The project's wiring
files are the project's: a new module goes into `src/app/wiring.py`, its output into `render_project.py`, its views into
`frontend/src/project/routes.ts`, their addresses into `tests/support/project_pages.py`, the bounds of its tables into
`tests/support/project_stores.py`, the Hypothesis strategies of its types into `tests/support/project_strategies.py`. A
change to the frontend or to the pages runs the browser checks of every page (`test_interface.py`,
`test_accessibility.py`) anyway, except with the package `light`, and the gate names them. Any other change runs Core's
tests again: a changed version of a package, a change to the kernel, a block or a script. `verify` and `full` then take
noticeably longer than their budgets; that is expected, not a defect. Only a green `verify` or `full` that ran them
updates `core-green`, never `check`. With GitHub CI the jobs take Aquarium Core's green state from the last green run on
`main`.

## 2. Reading a red gate

Every stage prints its name (`== ...`) before it runs; the last one printed is the red one. Fix the cause, repeat
that stage or the one test, then run `check` again. Never start the whole gate again to see whether it was chance.

| Red stage | Look at | Then |
| --- | --- | --- |
| ruff, mypy, import-linter, deptry, vulture, typos, Biome, ESLint, stylelint, `vue-tsc`, knip, dependency-cruiser | the file and line it names | fix the code (`aquarium-code-quality`); an ignore rule only with its reason, never to get green |
| pytest | the first failure, its assertion and the seed in the first lines of the run | classify (SKILL §7), repeat with `--randomly-seed=<seed>` and the one test |
| Vitest | the test name, the expected and the received value; a console message that failed it | the same; a console warning is a real finding |
| the browser tests | the locator and what it found, a console or CSP error | run the one test alone with `-n 0` (`guide-interface-tests.md` §7) |
| coverage below 90% (with every package but `light`) | the table of `coverage report`: file and missing lines | §3 |
| the image build, ldd gate, `tests/e2e/*` | the log of the container the script prints | on the host; a missing library is a package of the stage `runtime` (`aquarium-container`) |
| the load test | the kind of request, the status codes it got, its p95 against the limit | a 5xx or a job twice is a bug; a time over the limit is measured again once before it is called a regression |
| pip-audit, npm audit, the license audit | the package and the finding | `aquarium-stack`, `aquarium-security`; never an exception without the user |
| mutation | the score and the surviving mutants | §4 |

## 3. Coverage

With the test packages `standard`, `heavy` and `complete`, the limit is 90% of the lines and branches of the kernel and
of every module's domain and application layers, and the limits of `vite.config.ts` for the interface (QUA-10); with
`light` the gate shows the coverage and sets no limit. When it is short:

1. Look at the missing lines: `verify` and `full` print them; `scripts/dev coverage report --show-missing
   --include='src/app/modules/invoices/*'` after a run with `--cov` shows one module.
2. Ask what behavior the missing lines are: an error nobody tested, a branch of a rule, a dry run. Write the test of
   that behavior, with its criterion where there is one.
3. A line that can never run (an `AssertionError` after a loop that always returns) gets
   `# pragma: no cover - <why it cannot run>`, as the template's own code has it; never a test that only executes it
   and never a pragma for a line that can run.

## 4. Mutation testing

With the test packages `heavy` and `complete`, `scripts/gates mutation` mutates the files changed since its last green
run: mutmut the kernel and the domain and application layers, Stryker the TypeScript modules of the interface. It needs
at least 80% killed of each. Aquarium Core is mutated only where it was changed: setup records the starting tree as its
green state. With `light` and `standard` it ends at once and says so; a project never runs `--all`, which is the
template's own test of every file, and `scripts/gates` refuses it there.

When it is red:

1. **Python:** `mutants/` stays after a red run. `scripts/dev mutmut results` lists the survivors,
   `scripts/dev mutmut show <name>` shows one as a diff.
2. **Interface:** the report is `frontend/reports/mutation/index.html`; each survivor with its line and change.
3. **For each survivor decide:**
   - a test is missing: the changed line would be a real mistake (`<` for `<=`, a dropped condition, a constant
     changed). Write the test that tells the two apart, with an expected value from the rule, not from the code.
   - the mutant behaves the same (an equivalent mutant, a log text, a default nobody can observe): name it and why in
     the milestone report (QUA-11). A whole module without logic in the interface (a list of modules to register, a
     call handed to the browser) gets `// Stryker disable all: <why>` or `// Stryker disable next-line all: <why>`.
4. Run `scripts/gates mutation` again; it takes the same files until it is green.

A survivor is never killed by a test that asserts the implementation (`assert limit_check.__code__ …`) or by deleting
the line it mutated without asking whether the line was needed.

## 5. A flaky test and a slow gate

**Flaky** means red and green without a change. It is a bug, either in the test or in the program; never a retry.

1. Get it red again: the seed of the red run; the test alone and in its file; `-n 4` and `-n 0`.
2. Red only with others: another test left something (a thread, a log handler, an open file, an environment
   variable, a record in a shared `serve`). The autouse fixtures in `tests/conftest.py` show what is cleaned up today.
3. Red alone now and then: a wait for a time, an order of events taken for granted, a clock read twice. Wait for the
   state instead; pass the time in.
4. Fix it, then run the test several times with different seeds before calling it fixed.

**Over its budget** (QUA-14) a gate is a defect too, unless the machine is only slower than those the budgets were
measured on; then tell the user the time it takes here. `scripts/dev pytest --durations=20 <folder>` names the slowest
tests. Make them faster (less data, a fake where the real adapter proves nothing more, one program for several
checks), run them in parallel, or merge tests that check the same thing. A test never leaves the gate for being slow.

## 6. The test package: ask, the user decides

The test package (QUA-14) is asked in planning and written by the setup step. Name the four in one message, each with
what it finds and its time on this machine, measured or called an estimate, and in the CI when the project has one;
recommend none. "Decide for me" and no answer mean `standard`; say so. For example:

> How much should the gates test your program? You can change it at any time.
> - `light`: every function you ordered has its test. The quickest runs.
> - `standard`: also a limit for untested code, automatic checks of your pages in a real browser and a short load test. Some minutes more
>   at the end of a milestone.
> - `heavy`: also checks whether the tests would notice a mistake (mutation testing), with more generated inputs and a
>   longer load test. Several minutes more per milestone.
> - `complete`: everything, as Aquarium tests itself. The longest runs.

**Changing it:** the line `package = "…"` in `config/build/gates.toml`, a line in `records/decisions.md`, one commit
that names the decision. From `light` or `standard` to `heavy` or `complete` the first `scripts/gates mutation` takes
every file changed since the setup; say so. `scripts/gates verify --package heavy` tries another one for one run.

**Ask again when it matters:** before the first release, and when a change touches what the package leaves out. Then
ask once whether the user wants that check, in one message, with:

- **what it would find** that the current gates do not,
- **its time**, measured on this machine or honestly estimated and called an estimate, and in the CI when the project
  has one,
- **when it would run:** once now, before every release, on every push, on demand, or with another package.

The agent recommends neither way; the user decides: yes or no. The decision goes into `records/decisions.md` with its
reason; a change of `config/build/gates.toml`, a limit or a stage names it in its commit. Never on the agent's own,
never to turn a gate green (AUT-08).

| Further check | Finds | Time |
| --- | --- | --- |
| `scripts/gates verify` in the middle of a milestone | what `check` did not pick: audits, coverage, every browser test | up to 10 minutes, its budget |
| `HYPOTHESIS_PROFILE=full scripts/dev pytest tests/unit/modules/<module>` | rare inputs of one parser or rule | seconds to minutes; measure once |
| a property-based test for a rule that has none | inputs nobody wrote down | minutes to write, seconds per run |
| a browser journey for a flow not yet covered | the view and the server out of step | some minutes to write, seconds per run, `heavy` |
| `scripts/gates full` on the other architecture (ARM64 or x86-64) | a package or a binary that differs there | up to 15 minutes on that machine |
| the program against a copy of the user's real data | sizes, names and contents no fixture has | depends on the data; measure once |
| a test repeated with many seeds | a test that depends on the order | the test's time times the repeats |

A run of hours under load, a test of days, or a repeat of the whole suite belongs to no gate; it is a task of its own
that the user plans, on demand. The shipped tests stay short (QUA-09).

### How to say it

> The new CSV import reads files from your supplier's export. The gates test it with the three examples from the
> plan. A property-based test of the reader with generated rows would find odd quotes, empty fields and other line
> endings the examples miss: about 15 minutes to write, a few seconds in every gate. Your call: add it, or keep the
> three examples.

One question per risk, at the moment it arises; never a list of everything that could still be tested.
