# Quality (QUA)

Quality is measured, not hoped for: every style rule that can be checked is bound to a tool, and every test level has
a purpose. Load this file throughout the build and at every milestone check.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## QUA-01 Newest stable Python, pinned, patched before release

**Rule.** The project uses the newest stable Python version (never a pre-release), pinned exactly in
`config/build/targets.toml`, and brought to the newest patch release before every release. If a required dependency
does not support the newest version yet (no official wheels for both architectures, PRI-12), the agent reports it as an
important decision (W5) with a proposal, usually the previous version until the dependency catches up. Every run of
`scripts/update_toolchain update` checks whether the newest version has become possible.

**Why.** New Python versions bring performance, security fixes and language features; staying current in small steps
is cheaper than jumping several versions later. Missing wheels are the one legitimate reason to wait.

**Rejected alternatives.** "Stay on an older version for stability": security support ends, and the eventual jump is
larger. "Build missing wheels ourselves": the image would contain files nobody else verified; uv builds no package
(`no-build`, FMT-14). The one exception is a self-provided package (REL-03): built once, outside the build, from the
unmodified upstream source, archived with its checksum, and only with the owner's approval.

**Applies when.** Always; on every update of `targets.toml` and before every release.

---

## QUA-02 Full type hints, mypy strict

**Rule.** All code has complete type hints in modern syntax (`list[str]`, `X | None`) and passes `mypy --strict`. No
`Any` without a comment giving the reason.

**Why.** Types document contracts and catch a whole class of errors before tests run. Strict mode prevents gradual
erosion.

**Rejected alternatives.** "Types where helpful": the unhelpful places are where the bugs hide. "pyright instead of
mypy": both are good; one checker keeps one set of behaviours.

**Applies when.** Always.

---

## QUA-03 Ruff configuration and justified per-file ignores

**Rule.** ruff lints and formats with this configuration in `pyproject.toml`:

```toml
[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = ["E","W","F","I","N","UP","B","SIM","C90","PL","D","S","PTH",
          "RUF","TID","ARG","ERA","T20"]
preview = true
explicit-preview-rules = true
ignore = ["D107"]

[tool.ruff.lint.mccabe]
max-complexity = 10

[tool.ruff.lint.pylint]
max-args = 5
max-branches = 10
max-statements = 40
max-nested-blocks = 3
```

`T20` forbids `print`, `ERA` commented-out code, `S` checks security, `PTH` enforces `pathlib`. `max-nested-blocks`
(PLR1702) is a preview rule, enabled explicitly. `D107` is off because constructor arguments are documented in the
class docstring (Google style). `T201` does not report `print(..., file=...)`, so a structural test keeps every
`print` in the CLI output module, the one place for user output (CLI-06). Rules are suspended only where they are
deliberately broken, with a reason: `S603` in tool adapters (calling a subprocess is their purpose, secured by
SEC-02). Type stubs (for example `types-PyYAML`) are development dependencies.

**Why.** Limits on complexity, arguments and nesting keep functions readable; one formatter ends style discussions.

**Rejected alternatives.** "Black plus flake8 plus isort": three tools for what ruff does alone. "Relax limits when
code gets complex": the limits exist to signal that the code should be split.

**Applies when.** Always.

---

## QUA-04 Comments and docstrings

**Rule.**

- Inline comments only for the why: business logic, edge cases, workarounds, the intent of complex regexes or formulas
  (for example the source of a calculation). At most one or two lines, English only. If more is needed, the code or
  the name is wrong.
- Docstrings (Google style, ruff `D`) are mandatory for everything public. They describe the contract: what the
  function does, `Args`, `Returns`, `Raises`, side effects.
- Module docstring: one line on the module's role in the architecture.

**Why.** Code says what; only comments can say why. Contracts in docstrings let callers use a function without reading
it.

**Rejected alternatives.** "Comment every step": comments that repeat the code go stale and add noise.

**Applies when.** Always.

---

## QUA-05 What a senior never writes

**Rule.** Not allowed: banner and step comments, emojis, docstrings that only repeat the signature, `try/except`
around everything or `except Exception: pass`, defensive checks against the type system, pure pass-through wrappers,
"clever" one-liners (nested comprehensions, chained walrus expressions, complex lambdas), names such as `data`,
`result`, `temp`, `manager`, `helper`, `utils.py`.

**Why.** These are the typical marks of code that was produced, not designed. Each one costs the next reader time.

**Rejected alternatives.** "Allow them where they are harmless": they never stay isolated.

**Applies when.** Always; reviews treat them as findings.

---

## QUA-06 Guard clauses

**Rule.** Invalid cases are handled at the start of a function with an early `return` or `raise`. Validation of
foreign input stays at the system boundaries; the core does not re-check what the types guarantee.

**Why.** Early exits keep the main path unindented and readable. Checking at the boundary once is enough.

**Rejected alternatives.** "Nested if-else for every case": the main path disappears in indentation.

**Applies when.** Always.

---

## QUA-07 Rule of three

**Rule.** Logic is abstracted only on the third repetition. Facts (values, paths, texts, defaults) are never
duplicated (PRI-13); this rule is about logic only.

**Why.** A wrong abstraction is worse than two similar places; by the third occurrence the common shape is clear.

**Rejected alternatives.** "Abstract at the second occurrence": two cases rarely show what varies.

**Applies when.** Always.

---

## QUA-08 Measure before optimizing

**Rule.** Optimisation happens only after a measurement with the profiler (`cProfile`). Data structures are chosen by
access pattern (a set instead of a list for lookups); lookup columns in SQLite get an index.

**Why.** Guessed bottlenecks are usually wrong; optimised code is harder to read, so it must pay off.

**Rejected alternatives.** "Write fast code from the start": premature optimisation at the expense of clarity.

**Applies when.** Always.

---

## QUA-09 Test levels

**Rule.** Tests are organised in levels:

| Level | What | With |
| --- | --- | --- |
| `unit/` | domain and use cases | fake adapters from `tests/fakes/`, no I/O |
| `contract/` | the same suite against the fake and the real adapter | makes sure fakes do not lie |
| `integration/` | real adapters with bundled tools | `tmp_path`, small fixtures |
| `e2e/` | the program in its container | real start, real volumes |
| `structure/` | rules about the repository itself (QUA-13) | file system and metadata |

Fixtures have a clear license, preferably generated by the tests themselves.

pytest runs the tests in a random order (`pytest-randomly`; the run names its seed, and `--randomly-seed=<seed>`
repeats the order), ends each test after five minutes (`pytest-timeout`) and blocks every connection except to the
computer itself (`pytest-socket`). The check and full gates run them in parallel (`pytest-xdist`). A test that starts
its own server and browser or builds a copy of the interface carries the marker `heavy` and runs after the others, a
few at a time, each worker with its own server and browser. A test that needs the machine or a shared file for itself,
because it puts web workers under load or changes the built interface the servers share, carries the marker `serial`
and runs last, one at a time, never in the parallel runs, even when it is `heavy` too (QUA-14).

The tests a program ships are short and compact: a new test adds seconds to the full gate, never a long run. Repeating
a test under load for hours or running the program for days belongs to the development of Aquarium, not to the gates
of a program.


**Why.** Fast unit tests give feedback on every step; contract tests keep the fakes honest; end-to-end tests prove the
image works as shipped. A random order finds the test that only passes after another one; a time limit turns a test
that hangs into a failure instead of a gate that never ends; without the network no test depends on another computer.

**Rejected alternatives.** "Mocks instead of fakes": mocks test calls, not behaviour, and drift silently. "Only
end-to-end tests": slow, and failures do not point to the cause.

**Applies when.** Always.

---

## QUA-10 Coverage, test first, acceptance criteria IDs in tests

**Rule.** Coverage is at least 90 % for the kernel and for the domain and application layers of every module. For
every acceptance criterion the test is written first (red), then the code (green). Every acceptance criterion has at
least one test that names its ID (for example in the test name or a marker).

The interface is measured the same way: Vitest reports the coverage of `frontend/src/` (`@vitest/coverage-v8`) and
fails below 90 % of the lines and statements, 85 % of the functions and 75 % of the branches. The generated client and
the entry files, which only start the app, are left out.

**Why.** Test first proves that the test can fail. The ID connects plan, test and proof (FIN-03).

**Rejected alternatives.** "100 % coverage": the last percent costs more than it finds. "Coverage of adapters":
adapters are covered by contract and integration tests, where line coverage says little.

**Applies when.** Always.

---

## QUA-11 Mutation testing

**Rule.** Mutation testing checks whether the tests really detect errors: mutmut for the Python code, Stryker for the
TypeScript modules of the interface. At least 80 % of mutants are killed, for mutmut in the kernel and the domain and
application layers; every surviving mutant is killed by a new test or justified in the report. It runs as its own gate
level (QUA-14): `scripts/gates mutation` at every milestone end on the files changed since its last green run, and
`scripts/gates mutation --all` before every release and in the closing milestone. With GitHub CI it runs there, not in
the agent's session: the agent does not wait for it and evaluates the result before the merge. Without GitHub CI
(variants "local only" and "local first") the agent starts it locally in the dev container as a separate run. Stryker
ignores static mutants (values computed once at load); a module without logic, such as a list of modules to register or
a call handed to the browser, is excluded with a `Stryker disable` comment that names the reason, never with a test that
only executes it.

**Why.** Coverage shows which lines ran, not whether a wrong line would be noticed. Mutation testing does. Limited to
the changed files, it costs minutes at a milestone instead of an hour.

**Rejected alternatives.** "Mutation testing on every step": far too slow. "Never": coverage alone rewards tests
without assertions. "Stryker's incremental mode": old results could hide a test that changed; the selection from the
diff is just as fast.

**Applies when.** Milestones, releases, the closing milestone.

---

## QUA-12 Property-based testing for parsers and adapters

**Rule.** Every parser and adapter is tested with Hypothesis: tool outputs, file names, configuration and settings
loaders, the backup manifest, import formats. In the interface, `fast-check` does the same for every function that
reads or formats text it did not write itself: the texts with their placeholders, the colours of a tool's output, a
stored layout.

**Why.** Parsers fail on inputs nobody thought of. Hypothesis generates them systematically.

**Rejected alternatives.** "Example-based tests only": they test the cases the author already knew.

**Applies when.** Every parser and adapter, and every reading or formatting function of the interface.

---

## QUA-13 Structural tests

**Rule.** `tests/structure/` checks the repository itself:

- **doc drift:** every CLI command, configuration key, exit code, log event, database table and use case is documented
  (DOC-10),
- **parity:** every use case reachable from an interface has its CLI command (CLI-01),
- **documentation languages:** every document has the form of the chosen documentation languages, and with English
  and German both parts have the same structure (DOC-06),
- **blocks:** every file is assigned exactly once in `blocks.toml` (BLK-03), no orphans after pruning; every block
  names its kind and the sentence it is explained with (BLK-02); `playground/` is excluded,
- **playground:** no code outside `playground/` imports from it (PLN-20),
- **paths:** no two paths in the repository differ only in upper and lower case (CTR-01),
- **pointer files:** they contain only the pointer (DOC-12),
- **rule files:** the Aquarium rule files match their checksums (PRI-06), the rules block in `AGENTS.md` matches the
  skill (PRI-13), and `AGENTS.md` "Current state" keeps its project-owned marker and required fields (DOC-11, GIT-12),
- **consistency of forced duplicates** (PRI-13),
- **package:** no blocked tool used (STK-07); every tool of the package has its workbench section (UI-12),
- **API:** no JSON endpoint without a schema, `docs/openapi.json` and the generated client, types and Zod schemas
  without drift (UI-18),
- **interface:** every `t()` key exists in every UI language (UI-15), every icon name exists in Lucide, every file
  linked by `index.html` has a hashed name and is in the manifest (UI-10),
- **state:** no module-level mutable state in `entrypoints/` and `modules/` that would have to hold for all users,
  except caches with a reason recorded in the test (ARC-01),
- **data:** every place the program keeps something is in the data map, and after writing example data `/config`
  holds nothing the map does not name (DAT-01); files are written, moved and removed only by the writer of `/config`
  and the file gateway, working data are read only through the file gateway, and each tool of the gateways stays in its
  gateway (ARC-14); a module's settings live in its own section with its own dataclass, never in the kernel's `Settings`
  (FMT-07); every Debian package the image adds to the base image belongs to the group `runtime` or its dependencies
  (CTR-05),
- **entry points:** no route besides the template's and the catalog's, from the modules only what a use case returns,
  use cases only through `perform`, no parsing or calculating libraries (ARC-13),
- **environment:** the Compose files, `.env.example` and `config/build/environment.toml` agree, and no value of `.env`
  is a secret (SEC-05).

**Why.** These rules are about the repository, not the code, and they would erode silently without a test.

**Rejected alternatives.** "Check them in reviews": a review that has to remember thirty mechanical checks misses
some.

**Applies when.** Always; they run in the fast gate.

---

## QUA-14 Quality gates (fast / check / full / mutation)

**Rule.** Gates run with `scripts/gates <level>`: the code gates in the dev container, the image gates with the host's
Docker (CTR-11). Four levels, each with a time budget on a current developer machine:

| Level | When | Budget | What |
| --- | --- | --- | --- |
| `fast` | every commit (pre-commit hook) | ≤ 3 min | the hooks on every file Git would commit, uncommitted ones included |
| `check` | after every step, before the step counts as done | 1–5 min | `fast`, then only what the change since the last green `check` or `full` can break, chosen by the script from `git diff` |
| `full` | milestone end, release, closing milestone | ≤ 15 min | everything below except mutation testing |
| `mutation` | milestone end; `--all` before a release and in the closing milestone | – | mutation testing (QUA-11) of the files changed since its last green run |

| Gate | Fast | Check | Full |
| --- | --- | --- | --- |
| ruff check and format, mypy strict, import-linter | yes | yes | yes |
| deptry, vulture, typos (QUA-16) | yes | yes | yes |
| unit, contract and structural tests | yes | yes | yes |
| `AGENTS.md` "Current state": its form; in the commit hook also that the commit updates it (GIT-12) | yes | yes | yes |
| gitleaks | yes | yes | yes |
| Biome, ESLint, stylelint, `vue-tsc`, type coverage, knip, dependency-cruiser (UI-09, QUA-16) | yes | yes | yes |
| integration tests in parallel (QUA-09), Schemathesis against the API's document among them (UI-18) | – | on a change to Python code, tests or configuration | yes, with coverage |
| no breaking change of the API against the last release, oasdiff (UI-18, block `external-access`) | yes | yes | yes |
| property-based tests at full strength | – | – | yes |
| Vitest | – | the tests of the changed frontend files; all on a change to its configuration | yes, with coverage (QUA-10) |
| Playwright with contrast and focus measurement, `axe-core` and the visual comparison per architecture (UI-14) | – | on a change to the interface, the web entry point, the kernel, the texts, the tokens or the browser tests | yes |
| pip-audit, license audit, security gate (SEC-13) | – | – | yes |
| image build per chosen architecture, ldd gate, start and `health` | – | on a change to the Dockerfile, the packages, the entry points or `serve` | yes |
| end-to-end tests in the container (any user ID, read-only root, `docker stop` with a running job, memory emergency mode with `docker run --memory`) | – | with the image build | yes |
| load test against the image: correctness under load is checked strictly (no 5xx, no job twice, no event lost, only the status codes each kind of request may answer, such as 412 when another user changed a record first), times with generous limits per architecture: the p95 of each kind of request with at least 50 requests against its limit, the rarer kinds that change data together with `change setting` as one p95 `changes` against twice the limit; the measurements go into the gate log and `docs/operations.md` | – | with the image build | yes |
| log tests (LOG-12), web header, debug and health tests | in unit tests | in unit tests | yes |

The agent runs `check` after every step and never picks tests by hand instead; the pre-commit hook runs `fast`; `full`
and `mutation` close the milestone. A green `check` or `full` records the state it checked (a Git tree in `.git/`,
never a commit), so the next `check` sees what changed; without one it checks everything. A level that outgrows its
budget is a defect: slow tests are made faster, run in parallel or merged with tests that check the same thing, never
dropped from the gate. The CI runs the same script; with GitHub CI, `scripts/gates mutation --all` runs there and the
agent does not wait for it (QUA-11). A gate is never weakened to turn it green (AUT-08). `playground/` is excluded from
every gate except gitleaks (PLN-20).

Every test file belongs to the core or to a block in `config/build/blocks.toml` and is shipped and pruned with it
(BLK-03). Only tests of the template itself are `template_only` and go in the setup step (SET-04):

| Shipped (core or block) | Template only |
| --- | --- |
| unit, contract, integration, browser and end-to-end tests of the program; structural tests of the repository's rules; tests of the scripts the project keeps | the matrix of pruned block combinations; the check that no file names the template makers' internal decisions |

**Why.** Fast gates keep every commit sound; the check level gives each step the slower tests it can break, within
minutes, so the agent runs it every time instead of skipping it; full gates prove the milestone without the hour
mutation testing takes. Running the same script locally and in the CI means "green here" equals "green there".

**Rejected alternatives.** "All gates on every commit": too slow, so they get skipped. "Gates only in the CI":
problems surface after pushing, or never, for local projects. "The agent picks the tests for a step": it forgets the
browser test a template change breaks; the script decides from the diff. "Mutation testing in the full gate": it
tripled the time.

**Applies when.** Always.

---

## QUA-15 Refactoring: behaviour-preserving, in small steps, separate commits

**Rule.** A refactoring changes the structure of the code, never what it does.

- **Safety net first.** The tests that pass before pass afterwards, unchanged; a test that has to change shows a
  change of behaviour, which is not a refactoring. Code without tests that pin its behaviour gets characterisation
  tests first, as in a conversion (CNV-05).
- **Small steps.** One transformation at a time, fast gates green after each; what cannot be cut into green steps is a
  rewrite and goes into the plan with the user (PLN-10), never as one large change.
- **A step of its own.** A refactoring is its own step and commit (`refactor: …`, GIT-04), never together with a
  feature or a fix; the message names the smell and what was done, for example `refactor: split the export into one
  function per format (long function)`. A fix comes first with its test (`fix: …`), a clean-up after it.
- **When.** Before a feature that the current shape makes hard (first make the change easy, then make the easy
  change), after a fix that showed the weakness, and for findings of a review. Only code the step touches anyway;
  other smells become a finding or an entry in the suggestions list (PLN-13), not a change in passing.
- **Judged by the result.** The limits of QUA-03 are signals to split, not targets to meet mechanically; cohesion
  comes first. The agent reads the result and takes the step back if the code is not clearer than before.

Typical smells and what helps in this rule set:

| Smell | What helps here |
| --- | --- |
| long function, deep nesting, tangled conditions | extract a function with a name for its purpose, guard clauses (QUA-06), one function per case of a condition; Ruff's limits point to them (QUA-03) |
| long parameter list, the same values travelling together | a frozen dataclass as one parameter or a domain value type; keyword-only arguments |
| bare numbers, strings and flags for domain concepts | a named constant, a `StrEnum`, a small value type in the domain (ARC-02); settings in YAML (FMT-05) |
| a chain of `if`/`match` on a kind that keeps growing | a mapping from kind to handler, or a `Protocol` with one implementation per kind when each kind brings behaviour |
| duplicated logic | abstract on the third repetition (QUA-07); a duplicated fact goes at once (PRI-13) |
| a module or class with several reasons to change | split it by responsibility along modules and layers (ARC-02, ARC-03) |
| one change needs edits in many places | one source for the fact (PRI-13), generated from the catalog where it is a command (CLI-02) |
| a function that works mostly on another module's data | move it to the module that owns the data, called through its public interface (ARC-04) |
| reaching through objects, pass-through wrappers | ask the object that owns the answer; remove the wrapper (QUA-05) |
| a comment that explains what the code does | a better name or an extracted function; comments explain why (QUA-04) |
| dead code, hooks for imagined needs | delete it; additions need a requirement (PRI-11) |
| an attribute that is set only in some states | separate types per state, or a value that is passed instead of stored |

**Why.** A refactoring that changes behaviour, or shares a commit with a change that does, hides regressions from the
tests and from the review, and cannot be taken back alone. Small, green steps keep every state of the project
releasable. The smells follow Martin Fowler's catalog, as refactoring.guru presents it, adapted to Python and this rule
set.

**Rejected alternatives.** "A general clean-code skill next to this rule set": a second source of rules that
contradicts it, for example removing duplication at its second occurrence (QUA-07), getters and setters, data classes
as a smell, patterns not tied to the layers (ARC-05). "Rewrite the module in one go": no green intermediate state, and
the review sees everything at once. "Clean up whatever the step passes by": the diff hides the step, and unrelated
changes slip through.

**Applies when.** Build phase and maintenance; reviews treat mixed commits and refactorings that change tests as
findings.

---

## QUA-16 Unused code, dependencies, spelling and import rules

**Rule.** What no linter sees in a single file is checked by tools of their own, in the fast gate (QUA-14):

| Check | Tool | Where an exception stands |
| --- | --- | --- |
| no unused function, class, method, constant or field in `src/` and `scripts/`; a use in a test alone does not count | vulture | `ignore_names` in `pyproject.toml`, grouped by the reason: what a framework calls by its name, fields that leave through a serializer, what the structural tests read |
| every imported package is a declared dependency, every declared one is imported, and the program imports no development package | deptry | `per_rule_ignores` in `pyproject.toml`, with the reason |
| spelling in every text file, except German texts, lock files and the files of others | typos | the word list in `pyproject.toml` |
| no unused file, export or npm package in the interface | knip | `frontend/knip.json` |
| the imports of the interface: no cycle, nothing that cannot be resolved, no development package outside the workbench, no building block that imports another, the islands and the Django pages without the app, the sources without tests and build steps | dependency-cruiser | `frontend/.dependency-cruiser.mjs`, each rule with its reason |
| at least 99 % of the interface's TypeScript has a type other than `any` | type-coverage | – |
| the Sass partials follow the standard rules and name no colour besides the tokens (UI-06) | stylelint | a `stylelint-disable` comment with the reason |
| accessible templates and sound regular expressions | ESLint with `eslint-plugin-vuejs-accessibility` and `eslint-plugin-regexp` (UI-09) | an `eslint-disable` comment with the reason, or the rule's option in `eslint.config.js` |

A finding is fixed, not listed: unused code is deleted (PRI-11), an export that nobody imports loses its `export`, a
package that nobody uses leaves the lock file. An exception is only for code that is used in a way the tool cannot
see, and it names that way. A decision about the structure of the interface that a test of single files cannot hold
becomes a rule of dependency-cruiser.

**Why.** Unused code is read, secured and updated like used code, and it hides which paths the program really takes.
An import without a declared dependency works until the package that happened to bring it changes. A misspelled name
is found by no search. These checks take seconds and keep what a review lets through.

**Rejected alternatives.** "Count a use in a test": code that only its test calls is dead in the program. "Report
only what is certainly unused": that leaves unused imports and variables, which ruff reports already. "A spell checker
with a dictionary": too many false alarms in code; typos knows the common mistakes and is silent otherwise. "Leave
these to the review": no reviewer counts imports.

**Applies when.** Always; they run in the fast gate.
