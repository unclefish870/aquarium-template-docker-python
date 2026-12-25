---
name: aquarium-code-quality
description: "How every line of code is written and checked: keeping a change in scope, reusing what exists, names, functions, types with mypy strict, comments and docstrings, handling errors in code, constants and facts, the newest Python, measuring before optimizing, refactoring in small behavior-preserving steps, unused code and dependencies, the findings of ruff, mypy, vulture, deptry and typos and how to answer them, an exception with its reason, the self-check of one's own diff. Use when: writing, changing, fixing or refactoring code, a lint, type or unused-code check fails, choosing a name, adding a `noqa`, `type: ignore` or `cast`, optimizing, cleaning up, checking a diff before calling a step done. Not for: where code goes and how modules work together (aquarium-architecture), writing a command, use case or job (aquarium-backend), TypeScript and Vue (aquarium-frontend), tests and gates (aquarium-testing), a bug's cause (aquarium-debugging), reviewing a milestone (aquarium-review), packages (aquarium-stack)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-code-quality

The standard every line of code is held to. Three things matter most:

1. **The diff does what was asked, and only that.** Clean the lines you touch; name everything else in the report.
   Reuse what the program already has before writing anything new.
2. **The tools decide what they can check.** ruff, mypy strict, vulture, deptry, typos and the interface's checks run
   in the fast gate on every commit (QUA-03, QUA-16). A finding is fixed in the code; an exception names its reason.
3. **Nothing is claimed that was not run.** Before reporting, the agent reads its own diff against the self-check (§11)
   and reports the commands it ran with their real results.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. Where code goes is in `aquarium-architecture`; the shape of a use case, a command
and a job in `aquarium-backend`; TypeScript in `aquarium-frontend` §10.

## 1. Before writing

1. **Read the code around the change**: the module, its ports, the reference for the concept (`aquarium-architecture`
   §6). The template's way is the way (ARC-08).
2. **Search before writing.** Look for the function, type, constant, text key or setting under its name and its
   synonyms (`git grep`). A second `format_size` next to `size_text` in `platform/sizes.py` is a duplicate even if
   yours is nicer. If something close exists, extend it or say why not. For a general task the program does not have
   yet (a format, a parser, a protocol, an algorithm), search for a finished package before writing a line and make
   it fit behind a wrapper (STK-08).
3. **Note the facts the task states** (sizes, durations, counts, formats); the design has to hold for them.
4. **Pick the smallest change** that solves the task across the layers it needs: domain, use case, catalog, adapter,
   wiring, tests, texts, docs. Small means no extra scope, never a shortcut past a layer.

## 2. Scope

- **The task, and the lines it touches.** Tidying the lines in the diff and their direct neighbors is welcome; a
  rename, reformat or "while I was here" change elsewhere is not. Other problems go into the report or the
  suggestions list (PLN-13): "Not changed, worth a look: …".
- **A refactoring is a step of its own** (QUA-15). When the task is to clean up a unit, the whole unit is the task,
  types included; scope protects the code outside it.
- **Let the tools decide what is safe.** Tightening a type, renaming a private name, removing a dead branch: make the
  change and run mypy and the tests instead of leaving it because it might break something.
- **Public names stay** unless the task changes them: a module's `__all__`, a port, a catalog command, a setting, an
  API field. Changing one means listing every caller; a catalog command or an API field is a change of the program's
  interface (`aquarium-backend`).
- **Nothing for imagined needs** (PRI-11): no option nobody sets, no parameter whose default no caller changes, no
  `Protocol` without a second adapter or a fake, no hook "for later".

## 3. Names

- **Say why it exists and what it does.** If a name needs a comment, it is the wrong name. The domain's words, as the
  plan uses them; one word per concept across the program (an `account` is never also a `user`).
- **Python's forms:** `snake_case` functions and variables, verbs for functions that act (`load_texts`), nouns for
  values (`checksum_line`), `is_`, `has_`, `can_` for booleans, `CapWords` classes as nouns, `UPPER_SNAKE` constants,
  a leading `_` for what the module keeps to itself. A side effect belongs in the name: a `read_…` that also writes
  surprises every caller.
- **Length grows with the scope.** `i` in a three-line loop is fine; a parameter, a field, a function, a module or a
  constant needs a name that says what it holds. Generic names (`data`, `result`, `info`, `item`, `value`, `obj`)
  are for a few lines at most and never for anything that leaves its function (QUA-05).
- **Never** `manager`, `helper`, `processor`, `handler` as a vague role, `utils.py`, `helpers.py`, `common.py`
  (QUA-05): they hide a missing concept. No encodings (`str_name`, `lst_items`), no noise pairs (`info`/`data`).
- **The checked names:** file names as their place spells them (structural test), the CLI's fixed verbs and objects
  (`aquarium-backend`), text keys from i18n (UI-15), spelling by typos (QUA-16).

## 4. Functions

- **One thing, one level of abstraction.** If a part can be extracted under a name that is more than its body
  restated, the function did two things. Read top-down: a function, then the ones it calls.
- **Ruff's limits are the signal** (QUA-03): complexity 10, 5 arguments, 10 branches, 40 statements, 3 nested blocks.
  When one fires, find the part that deserves a name; never split a clear function into pieces the reader must chase.
- **Guard clauses first** (QUA-06): invalid cases leave at the top with `return` or `raise`; the main path stays
  unindented. Foreign input is checked once at the boundary; inside, the types are trusted.
- **Arguments:** keyword-only after `*` for options; no flag that switches behavior (two functions instead); several
  values that travel together become a frozen dataclass; no output arguments, return a value.
- **Ask or act, not both.** A function that returns an answer changes nothing; one that changes state says so in its
  name. An order that matters shows in the code: the first step's result is the second step's argument.
- **Dependencies come in** (`aquarium-architecture` §5): the clock as `now`, settings as `SettingsOf`, ports in
  `__init__`; never `datetime.now()`, `open()` or an environment variable in a use case.

## 5. Types

All code passes `mypy --strict` with `warn_unreachable` (QUA-02); the interface `vue-tsc` with type coverage
(`aquarium-frontend` §10).

- **Modern syntax:** `list[str]`, `X | None`, `type Alias = …`, `collections.abc` for `Callable`, `Iterator`,
  `Mapping`. Domain values are frozen, slotted dataclasses (ARC-07); fixed choices a `StrEnum`; a capability a
  `Protocol`.
- **Model, do not silence.** Narrow with `isinstance`, `is None`, `match`; accept the widest type the function needs
  (`Mapping`, `Iterable`, `object`) and return the narrowest. `object` for a value that is only passed on; `Any` only
  where no type can be written, with a comment giving the reason (QUA-02).
- **When mypy is wrong**, in this order: a precise annotation; `cast(T, value)` where a library returns too wide a type
  (it states what you expect and silences nothing else); `# type: ignore[code]  # reason` only for a library without
  types or a known checker limit. Never a bare `# type: ignore`.
- **No `assert` for narrowing in the program**: ruff refuses it outside tests (S101), and `python -O` removes it. Raise
  the program's error, or restructure so the type is known.
- **No `from __future__ import annotations`** in `src/`: Python evaluates annotations lazily, and a type needed only
  for checking is imported under `if TYPE_CHECKING:`.

## 6. Comments and docstrings

(QUA-04, QUA-05)

- **Docstrings for everything public**, Google style: what it does, `Args`, `Returns`, `Raises`, side effects. The
  module's docstring starts with one line on its role and may go on with what a reader needs before the code. A
  docstring that only repeats the signature is noise.
- **Comments say why**: a business reason, an edge case, a workaround with what would remove it, the source of a
  formula. One or two lines, American English (DOC-15), written the way an experienced developer writes them by
  hand: plain, specific, no filler. `except Exception as error:  # the next interval tries again` is a good one.
- **Never**: comments that say what the code says, banner and step comments, journal lines (`# changed to …`,
  `# fixed …`, `# added by agent`), commented-out code (ruff `ERA`), emojis, TODOs you could resolve now. History goes
  into the commit message.
- **Keep** comments that carry a reason, a security note or a license text when you rewrite the code around them.

## 7. Errors in code

The hierarchy and who translates what: `aquarium-architecture` guide-design §5. In every function:

- **Never swallow.** No `except: pass`, no `except Exception: pass`, no catch-log-go-on, no default on failure. An
  error goes up with its context, or is handled so the caller sees it.
- **Catch narrowly**: the exception the code can actually raise, around the line that raises it. A broad
  `except Exception` only where the program must go on by design (an upkeep loop, a status that shows the rest), with
  a comment saying why, and the error logged.
- **Raise the program's errors** with a message key (`raise ExclusionExistsError("exclusion_exists", exclusion=name)`),
  never `Exception`, `ValueError` for a business case, or an f-string message (UI-15).
- **No defensive checks against the type system**: `if x is not None` after a call that cannot return `None` tells the
  reader the case exists.

## 8. Constants and facts

- **Facts are data, not constants** (PRI-14, DAT-15): a list, mapping, set or table of facts (codes, units, media
  types, categories, texts, translation tables of an adapter, the allowed transitions of a state machine) is rows in
  the database, never a `dict`, `list`, `tuple`, `set` or `Enum` in a `.py` file, however small. A constant holds logic
  only: a limit the domain checks, a protocol value, a technical constant. `tests/structure/test_facts_in_code.py`
  finds every collection at module level; one that is logic has its entry in `config/build/facts_in_code.toml`, whose
  reason names the code that depends on it. Hiding a list in a class, a function or a string is the same breach.
- **No bare numbers and meaningful strings in logic** (ruff `PLR2004` for comparisons): a named constant in the module
  that owns the fact, `_PRIVATE` when only that module uses it, a `StrEnum` for a set of states. Fixed small numbers
  whose meaning is plain in place (`len(parts) != 3` for `/calls/<id>/<step>`) carry their reason in the `noqa`.
- **Each fact has one source** (PRI-13): what the user may change is a setting (FMT-05, FMT-07); a text is an i18n key
  (UI-15); a version or path lives where the template keeps it (`targets.toml`, `AppPaths`). No `constants.py` that
  gathers facts of many modules.
- **Logic** is abstracted on its third repetition (QUA-07); a fact at once.

## 9. Python, performance, unused code

- **The newest stable Python**, pinned in `targets.toml`, patched before every release (QUA-01); its features are
  used (`match`, `type` aliases, `StrEnum`, `pathlib` (ruff `PTH`)).
- **Measure before optimizing** (QUA-08): `cProfile`, or `scripts/benchmark` for a job; choose data structures by
  access (a `set` for lookups), give looked-up columns an index. A measured hot path may bend a rule (a flat `match`
  instead of dispatch); a comment says why.
- **Unused code is deleted** (QUA-16, PRI-11): vulture for functions, classes, fields and constants (a use in a test
  does not count), deptry for packages, knip for the interface. An entry in `ignore_names` only for what a framework
  calls by name, grouped under its reason.

## 10. Refactoring

(QUA-15) Behavior stays; the tests that passed before pass after, unchanged.

1. **Safety net:** the tests that pin the behavior exist and are green. Code without them gets characterization
   tests first, odd cases included (`aquarium-testing`).
2. **One transformation at a time**: extract, rename, move, inline, split. Run the touched tests after each; the
   program stays working between steps.
3. **Its own commit:** `refactor: <what> (<smell>)`, never with a feature or a fix. A fix comes first with its test.
4. **Judge the result:** read it. If it is not clearer than before, take the step back.

Smells and what helps here: the table in QUA-15. Walk-through: [guide-refactoring.md](references/guide-refactoring.md).

## 11. Self-check before reporting

Read the whole diff (`git diff`, and the new files) top to bottom, then answer each line honestly:

- [ ] The fast checks and the touched tests ran **after my last edit** and passed; I ran them, I do not assume.
- [ ] New behavior and each fixed bug are covered by a test I added (`aquarium-testing`).
- [ ] The diff holds only the task and its tidying; other findings are in the report.
- [ ] Nothing reimplements what the program has; no fact stands twice.
- [ ] Names say what things are and use the program's words.
- [ ] Functions do one thing at one level; no flag or output arguments.
- [ ] No error is swallowed, no defensive check against the types, no `assert` outside tests.
- [ ] No bare number or meaningful string in logic.
- [ ] No debug output, commented-out code, unused import, scratch file, narrating comment.
- [ ] Every new element earns its place; every exception (`noqa`, `type: ignore`, `ignore_names`) names its reason.
- [ ] Where I bent a rule (hot path, a library's limit), I said why.

**The report** (the workflow's step report, `aquarium-workflow`): what changed and why in a few lines; the commands
run and their results copied from the output ("pytest: 41 passed"); what was not run, said plainly; claims about the
code only where a command or a file showed them; what was left alone and why. Details:
[guide-checks.md](references/guide-checks.md) §5.

## 12. Commands and checks

All in the dev container through `scripts/dev`:

| Command | Does |
| --- | --- |
| `scripts/dev ruff check <path>` / `--fix` | lint; `--fix` only for the safe fixes, then read the diff |
| `scripts/dev ruff format <path>` | formats; never format by hand against it |
| `scripts/dev mypy` | strict type check of `src`, `scripts`, `tests` |
| `scripts/dev vulture` | unused code in `src/` and `scripts/` |
| `scripts/dev deptry src scripts` | declared and imported packages agree |
| `scripts/dev typos` | spelling |
| `scripts/dev scripts/vue.py check` | the interface: ESLint, stylelint, `vue-tsc`, type coverage, knip, dependency-cruiser |
| `scripts/dev python -m cProfile -s cumtime -m app <command>` | where a CLI command spends its time |
| `scripts/dev scripts/benchmark … -- run <task> {folder} --yes` | a job's time and peak memory per executor |
| `scripts/gates fast` | all of them, as the commit hook runs them |

What to do with each finding: [guide-checks.md](references/guide-checks.md).

## 13. Rules of this area

| Rule | In one sentence |
| --- | --- |
| QUA-01 | Newest stable Python, pinned, patched before every release |
| QUA-02 | Full type hints in modern syntax, `mypy --strict`, `Any` only with a reason |
| QUA-03 | ruff with the fixed configuration and limits; an ignore only where a rule is broken on purpose, with its reason |
| QUA-04 | Comments say why; docstrings (Google style) for everything public |
| QUA-05 | What a senior never writes: banners, emojis, catch-all `except`, pass-through wrappers, clever one-liners, generic names |
| QUA-06 | Guard clauses; foreign input checked at the boundary only |
| QUA-07 | Logic abstracted on the third repetition; facts never duplicated |
| QUA-08 | Measure with the profiler before optimizing; data structures by access |
| QUA-15 | Refactoring keeps behavior, in small green steps, as its own commit |
| QUA-16 | Unused code, dependencies, spelling and the interface's imports checked by their tools |

All in [rules-code.md](references/rules-code.md). Close by: QUA-09 to QUA-14 (in `aquarium-testing`); ARC-07, ARC-08,
ARC-09 (in `aquarium-architecture`); PRI-11, PRI-13 (in `aquarium-main`); PLN-13 (in `aquarium-planning`); GIT-04 (in
`aquarium-workflow`); UI-15 (in `aquarium-frontend`); FMT-05, FMT-07 (in `aquarium-data`).

## 14. Traps

| Habit from elsewhere | Here |
| --- | --- |
| Black, isort, flake8, pylint each with its config | ruff alone, configured in `pyproject.toml` (QUA-03) |
| a project's own import order | ruff's `I` sorts; never disable it |
| `Optional[X]`, `List[str]`, `typing.Callable` | `X \| None`, `list[str]`, `collections.abc.Callable` (ruff `UP`) |
| `TypeAlias`, `TypeVar`, `Generic[T]`, `except (A, B):` | Python 3.15 syntax: `type Alias = …`, `def f[T](…)`, `except A, B:` (PEP 695/758, ruff `UP`) |
| `from __future__ import annotations` in every file | not in the program; Python evaluates annotations lazily |
| `assert x is not None` to please mypy | restructure, or raise the program's error; S101 refuses `assert` outside tests |
| `# type: ignore` on a line mypy complains about | a precise type, then `cast`, then `# type: ignore[code]  # reason` |
| `constants.py`, `utils.py`, `helpers.py` for everything | the constant in the module that owns it; the function in its business area |
| `MEDIA_TYPES = {"jpg": "image/jpeg", …}` or a short `Enum` of categories at the top of a module | a table, shipped as a seed; the code asks the store (PRI-14, DAT-15) |
| a small helper written for a solved problem (slugs, date parsing, retries) | a finished package behind a wrapper; custom code only under a limit of STK-08 |
| `os.path`, `open()` with a string path | `pathlib.Path` (ruff `PTH`), and files through their port |
| `print()` or `breakpoint()` to see a value | an assertion in a test or a tagged log line (`aquarium-debugging`); output only through the CLI's output module (CLI-06); ruff refuses `print` (`T20`) and `breakpoint()` (`T10`) |
| getters and setters around fields | a frozen dataclass; plain data stays plain |
| `try/except Exception` around a whole function "to be safe" | the narrow exception at its line; the rest goes up (§7) |
| DRY at the second copy | the third (QUA-07); a fact at once (PRI-13) |
| "refactor while I am here" inside a feature commit | its own step and commit (QUA-15) |
| loosening a limit, a `noqa`, an `ignore_names` entry to get a gate green | find why it fires; split, rename, delete |

## 15. Never

- A diff that does more than the task without saying so; a public name changed without listing its callers.
- A second implementation of something the program has; custom code for a general task without a proven limit of
  STK-08.
- A list, mapping or table of facts in a `.py` file, however small, or an entry in `facts_in_code.toml` whose reason is
  not true (DAT-15).
- `except: pass`, a swallowed or downgraded error, a default returned on failure.
- A bare `# type: ignore` or `# noqa`, a new `Any` without its reason, `assert` in program code.
- Commented-out code, debug output, narrating comments, emojis, banner comments.
- A gate made green by loosening a check, skipping a test or weakening an assertion.
- "Tests pass" without having run them after the last edit.

## 16. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-python-code.md](references/guide-python-code.md) | writing or changing Python: names, functions, types, comments, errors, constants, with before and after |
| [references/guide-refactoring.md](references/guide-refactoring.md) | cleaning up or restructuring code, a smell, characterization tests before a change, the commit of a refactoring |
| [references/guide-checks.md](references/guide-checks.md) | a ruff, mypy, vulture, deptry or typos finding, an exception with its reason, the self-check and the report |
| [references/rules-code.md](references/rules-code.md) | the binding rules of Python version, types, ruff, comments, guard clauses, repetition, performance, refactoring and unused code (QUA) |
