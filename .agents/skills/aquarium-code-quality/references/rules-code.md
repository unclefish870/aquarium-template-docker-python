# Code quality (QUA)

Quality is measured, not hoped for: every style rule that can be checked is bound to a tool. Python version, types, Ruff, comments, what a senior never writes, guard clauses, the rule of three, measuring before optimizing, refactoring and unused code. Load this file for every change to code.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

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
upstream source, unmodified or with the one recorded patch of STK-08, archived with its checksum, and only with the
user's approval.

**Applies when.** Always; on every update of `targets.toml` and before every release.

---

## QUA-02 Full type hints, mypy strict

**Rule.** All code has complete type hints in modern syntax (`list[str]`, `X | None`) and passes `mypy --strict`. No
`Any` without a comment giving the reason.

**Why.** Types document contracts and catch a whole class of errors before tests run. Strict mode prevents gradual
erosion.

**Rejected alternatives.** "Types where helpful": the unhelpful places are where the bugs hide. "pyright instead of
mypy": both are good; one checker keeps one set of behaviors.

---

## QUA-03 Ruff configuration and justified per-file ignores

**Rule.** ruff lints and formats with this configuration in `pyproject.toml`:

```toml
[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = ["E","W","F","I","N","UP","B","SIM","C90","PL","D","S","PTH",
          "RUF","TID","ARG","ERA","T10","T20"]
preview = true
explicit-preview-rules = true
extend-select = ["PLR1702"]
ignore = ["D107"]

[tool.ruff.lint.pydocstyle]
convention = "google"

[tool.ruff.lint.mccabe]
max-complexity = 10

[tool.ruff.lint.pylint]
max-args = 5
max-branches = 10
max-statements = 40
max-nested-blocks = 3
```

`T20` forbids `print`, `T10` `breakpoint()` and `pdb`, `ERA` commented-out code, `S` checks security, `PTH` enforces `pathlib`. `max-nested-blocks`
(PLR1702) is a preview rule, enabled explicitly. `D107` is off because constructor arguments are documented in the
class docstring (Google style). `T201` does not report `print(..., file=...)`, so a structural test keeps every
`print` in the CLI output module, the one place for user output (CLI-06). Rules are suspended only where they are
deliberately broken, with a reason: `S603` in tool adapters (calling a subprocess is their purpose, secured by
SEC-02). Type stubs (for example `types-PyYAML`) are development dependencies. A line of a shell script or of the C
source of an SQLite extension has at most 120 characters (a structural test); a long command breaks before an option,
a long word list grows with `+=`, and a block marker on such a line becomes a `begin`/`end` pair. The C source
compiles without a warning (the stage `native` builds it with `-Werror`). `.editorconfig` gives every editor these
limits.

**Why.** Limits on complexity, arguments and nesting keep functions readable; one formatter ends style discussions.

**Rejected alternatives.** "Black plus flake8 plus isort": three tools for what ruff does alone. "Relax limits when
code gets complex": the limits exist to signal that the code should be split.

---

## QUA-04 Comments and docstrings

**Rule.**

- Inline comments only for the why: business logic, edge cases, workarounds, the intent of complex regexes or formulas
  (for example the source of a calculation). At most one or two lines, English only, plain and specific, the way an
  experienced developer writes them by hand. If more is needed, the code or the name is wrong.
- Docstrings (Google style, ruff `D`) are mandatory for everything public. They describe the contract: what the
  function does, `Args`, `Returns`, `Raises`, side effects.
- Module docstring: one line on the module's role in the architecture.

**Why.** Code says what; only comments can say why. Contracts in docstrings let callers use a function without reading
it.

**Rejected alternatives.** "Comment every step": comments that repeat the code go stale and add noise.

---

## QUA-05 What a senior never writes

**Rule.** Not allowed: banner and step comments, emojis, docstrings that only repeat the signature, `try/except`
around everything or `except Exception: pass`, defensive checks against the type system, pure pass-through wrappers,
"clever" one-liners (nested comprehensions, chained walrus expressions, complex lambdas), names of a vague role
(`manager`, `helper`, `processor`, `utils.py`, `helpers.py`, `common.py`), and generic names (`data`, `result`,
`info`, `item`, `value`, `temp`) for anything that leaves its function: a return value's variable passed on, a
parameter, a field, a module-level name. The length of a name grows with its scope: a generic name is fine for a value
read within a few lines (`result = subprocess.run(...)` checked on the next line), never beyond.

**Why.** These are the typical marks of code that was produced, not designed. Each one costs the next reader time. A
short name in a short scope costs nothing; the same name carried through three functions hides what it holds.

**Rejected alternatives.** "Allow them where they are harmless": they never stay isolated. "Forbid generic names
everywhere": a short local that is read on the next line gains nothing from a longer name, and the rule would be
broken in every file.

**Applies when.** Always; reviews treat them as findings.

---

## QUA-06 Guard clauses

**Rule.** Invalid cases are handled at the start of a function with an early `return` or `raise`. Validation of
foreign input stays at the system boundaries; the core does not re-check what the types guarantee.

**Why.** Early exits keep the main path unindented and readable. Checking at the boundary once is enough.

**Rejected alternatives.** "Nested if-else for every case": the main path disappears in indentation.

---

## QUA-07 Rule of three

**Rule.** Logic is abstracted only on the third repetition. Facts (values, paths, texts, defaults) are never
duplicated (PRI-13); this rule is about logic only.

**Why.** A wrong abstraction is worse than two similar places; by the third occurrence the common shape is clear.

**Rejected alternatives.** "Abstract at the second occurrence": two cases rarely show what varies.

---

## QUA-08 Measure before optimizing

**Rule.** Optimization happens only after a measurement with the profiler (`cProfile`). Data structures are chosen by
access pattern (a set instead of a list for lookups); lookup columns in SQLite get an index.

**Why.** Guessed bottlenecks are usually wrong; optimized code is harder to read, so it must pay off.

**Rejected alternatives.** "Write fast code from the start": premature optimization at the expense of clarity.

---

## QUA-15 Refactoring: behavior-preserving, in small steps, separate commits

**Rule.** A refactoring changes the structure of the code, never what it does.

- **Safety net first.** The tests that pass before pass afterward, unchanged; a test that has to change shows a
  change of behavior, which is not a refactoring. Code without tests that pin its behavior gets characterization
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
| long parameter list, the same values traveling together | a frozen dataclass as one parameter or a domain value type; keyword-only arguments |
| bare numbers, strings and flags for domain concepts | a named constant, a `StrEnum`, a small value type in the domain (ARC-07); a value users change is a setting (FMT-07), one only developers set goes to `app_config.yaml` (FMT-05) |
| a chain of `if`/`match` on a kind that keeps growing | a mapping from kind to handler, or a `Protocol` with one implementation per kind when each kind brings behavior |
| duplicated logic | abstract on the third repetition (QUA-07); a duplicated fact goes at once (PRI-13) |
| a module or class with several reasons to change | split it by responsibility along modules and layers (ARC-02, ARC-03) |
| one change needs edits in many places | one source for the fact (PRI-13), generated from the catalog where it is a command (CLI-02) |
| a function that works mostly on another module's data | move it to the module that owns the data, called through its public interface (ARC-04) |
| reaching through objects, pass-through wrappers | ask the object that owns the answer; remove the wrapper (QUA-05) |
| a comment that explains what the code does | a better name or an extracted function; comments explain why (QUA-04) |
| dead code, hooks for imagined needs | delete it; additions need a requirement (PRI-11) |
| an attribute that is set only in some states | separate types per state, or a value that is passed instead of stored |

**Why.** A refactoring that changes behavior, or shares a commit with a change that does, hides regressions from the
tests and from the review, and cannot be taken back alone. Small, green steps keep every state of the project
releasable.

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
| spelling in every text file, except the texts in other languages, lock files and the files of others | typos | the word list in `pyproject.toml` |
| no unused file, export or npm package in the interface | knip | `frontend/knip.json` |
| the imports of the interface: no cycle, nothing that cannot be resolved, no development package outside the workbench, no building block that imports another, the islands and the Django pages without the app, the sources without tests and build steps | dependency-cruiser | `frontend/.dependency-cruiser.mjs`, each rule with its reason |
| at least 99% of the interface's TypeScript has a type other than `any` | type-coverage | – |
| the Sass partials follow the standard rules and name no color besides the tokens (UI-06) | stylelint | a `stylelint-disable` comment with the reason |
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
