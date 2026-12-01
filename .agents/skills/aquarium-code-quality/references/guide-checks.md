# Guide: the checks, their findings, and the self-check

What the agent does with a finding of ruff, mypy, vulture, deptry or typos, how an exception is written, which
mistakes agents typically make, and how a step is checked and reported. Not binding by itself; the rules are QUA-02,
QUA-03, QUA-05 and QUA-16 in [rules-code.md](rules-code.md). The gates that run all of them are in `aquarium-testing`
guide-gates; the interface's own checks (ESLint, stylelint, `vue-tsc`, knip, dependency-cruiser) in
`aquarium-frontend`.

## 1. Reading a finding

Every tool names the file, the line and a code. Fix the cause in the code, then run that one tool again on that file;
never the whole gate to see whether it was chance.

1. **Read the code and the message**, not only the code number. `ruff rule <code>` explains a ruff rule.
2. **Ask why the rule exists here.** Most findings point at a real problem: a function doing two things, a value
   without a name, an error swallowed.
3. **Fix it in the code.** An exception (§3) is for a place where the rule is broken on purpose, and it names the
   purpose.
4. **`ruff check --fix`** only for the safe, mechanical fixes (imports, `UP` syntax, `SIM`); read the diff afterwards.
   `ruff format` formats; never by hand against it.

## 2. Common findings and the answer

### ruff

| Code | Finding | Answer |
| --- | --- | --- |
| `C901`, `PLR0912`, `PLR0915`, `PLR1702` | too complex, too many branches, statements, nested blocks | split by meaning: extract the part that deserves a name, guard clauses, a mapping for a chain of `if` on a kind |
| `PLR0913` | too many arguments | a frozen dataclass for values that travel together; options keyword-only after `*` |
| `PLR0911` | too many returns | usually fine for a function that answers per type or case; the exception names it (`one return per JSON type`) |
| `PLR2004` | a bare number in a comparison | a named constant; a number whose meaning is plain in place carries it in the reason (`/calls/<id>/<step>`) |
| `PLC0415` | an import inside a function | move it up; it stays inside only where it must load late (a development package that may be missing, Django set up first), with that reason |
| `S101` | `assert` | outside tests: raise the program's error or restructure (guide-python-code §3) |
| `S603`, `S607` | a subprocess call, a program found on `PATH` | only in a tool adapter through the tool runner (SEC-02); the reason says what makes it safe (`fixed arguments`) |
| `S608` | SQL built from a string | parameters, never formatted values; a fixed table name from the code carries the reason |
| `S310` | `urlopen` of a URL | outgoing calls go through `platform/outgoing.py`; elsewhere the reason names the check |
| `T201` | `print` | user output only in the CLI's output module (CLI-06); for debugging, an assertion in a test or a tagged log line (`aquarium-debugging`) |
| `T100` | `breakpoint()`, `pdb` | a left-over of a debugging session: remove it; an agent has no terminal to step through it anyway |
| `ERA001` | commented-out code | delete it |
| `D1xx` | a public name without docstring | write its contract (guide-python-code §4); a private helper may go without |
| `ARG001`, `ARG002` | an unused argument | remove it; it stays only where a signature is fixed from outside (a port, a framework's hook), with that reason |
| `RUF012` | a mutable class attribute | a `tuple` or `frozenset`, or `ClassVar`; Django's own class attributes carry the reason |
| `TID251` | a banned API (`yaml.load`, `pickle`, `os.system`, …) | the loader module or the tool adapter it names (FMT-12, SEC-02) |
| `PTH…` | `os.path`, `open()` with a string | `pathlib.Path` |
| `UP…` | old syntax | `ruff check --fix` |
| `N8…` | a name against Python's naming | rename (guide-python-code §1) |
| `B…`, `SIM…`, `RUF…` | a likely bug or a simpler form | take the suggestion unless it makes the code less clear |

### mypy

| Error | Usually means | Answer |
| --- | --- | --- |
| `arg-type`, `return-value`, `assignment` | the types do not fit | find which side is wrong; change the annotation or the code, never the call to make it fit |
| `union-attr`, `operator` on `X \| None` | the `None` case is not handled | handle it (a guard clause), or pass the narrowed value |
| `attr-defined` | the object does not have that attribute in its type | a wrong type, or a `Protocol` that lacks the member |
| `no-untyped-def`, `no-untyped-call` | missing annotations | annotate fully (QUA-02) |
| `unreachable` | a branch that can never run (`warn_unreachable`) | a dead branch to delete, or a type that is too narrow |
| `import-untyped`, `import-not-found` | a library without types | an override with `ignore_missing_imports` and a comment naming the library; give the values a type at the adapter's edge |
| `misc` on a subclass of an untyped class | the library has no types | `# type: ignore[misc]  # the toolkit has no types` |

### The tools of QUA-16

| Tool | Finding | Answer |
| --- | --- | --- |
| vulture | an unused function, class, field or constant | delete it; a use only in a test is no use. A name a framework calls by itself goes into `ignore_names` in the group with its reason |
| deptry | `DEP001` imported but not declared, `DEP002` declared but not imported, `DEP003` transitive, `DEP004` a development package in the program | declare it (`aquarium-stack`), remove it from the lock file, or import it where it belongs; an exception in `per_rule_ignores` names its reason |
| typos | a misspelling | correct it; a word that is right goes into `[tool.typos.default.extend-words]` |
| import-linter | a forbidden import | the architecture decides (`aquarium-architecture` §4); a contract is never loosened |

## 3. Writing an exception

An exception is the last answer, not the first, and always names its reason in a few words:

```python
subprocess.run(command, check=True)  # noqa: S603 - fixed arguments
if len(parts) != 3:  # noqa: PLR2004 - /calls/<id>/<step>
class Consent(AuthorizationView):  # type: ignore[misc]  # the toolkit has no types
choices = cast(list[tuple[str, str]], field.choices)
```

```toml
# Django: named as a text in its settings, or looked up by a fixed name
ignore_names = ["AccessMiddleware", …]
```

- **The narrowest form**: one code on one line, never a bare `# noqa` or `# type: ignore`, never a file-wide
  `# ruff: noqa`.
- **Not in the configuration**: `per-file-ignores` is for whole kinds of files (tests, migrations) and stays as the
  template has it; the limits in `[tool.ruff.lint.pylint]` and `mccabe` are never raised; a contract or a structural
  test is never weakened.
- **When editing a line with an older exception without reason**, add the reason or remove the exception if the code
  no longer needs it.

## 4. What agents typically get wrong

Check the own diff for these before reporting; they are what reviews most often find in code an agent wrote.

| Mistake | Looks like | Instead |
| --- | --- | --- |
| reimplementing what exists | a new `_format_size` beside `platform/sizes.py`'s `size_text`; a local retry loop beside the jobs' retries | search first (`git grep` for the concept and its synonyms); extend or reuse |
| scope creep | the task was one field, the diff also renames, reorders and reformats | the task and its lines; the rest in the report |
| speculative generality | a `Protocol` with one implementation and no fake, a strategy parameter with one strategy | build for the cases that exist |
| defensive noise | `if x is not None` after a call that cannot return `None`; `try/except` around code that cannot raise | trust the types inside; check foreign input once at the boundary |
| making errors disappear | `except Exception: pass`, a default on failure, a log line and go on | the error goes up with context, or is handled visibly |
| narrating comments | `# updated to use the new store`, a docstring that repeats the parameters | comments say why; history goes into the commit |
| leftovers | `print`, an unused import, `scratch.py`, commented-out code, a TODO you could resolve | read the whole diff top to bottom |
| unverified claims | "all tests pass" without running them; a test skipped or an assertion loosened | run, copy the result, report failures as failures |
| habits against the template | `Optional`, `os.path`, a `services.py`, an ABC for a port, a DI container | the template's pattern (ARC-08) |
| a second pattern | a new way for a concept the template has | the reference in `aquarium-architecture` §6 |

## 5. The self-check and the report

The checklist is in SKILL.md §11. How to work through it:

1. **After the last edit**, run what the change touches: ruff and mypy on the changed files, the touched tests
   (`scripts/dev pytest <path>`, `scripts/dev scripts/vue.py related <file>`), then `scripts/gates check` when the step
   is done (`aquarium-testing`). A result from before the last edit is not a result.
2. **Read the diff**: `git status` for new and deleted files, `git diff` for the rest. Read it as the reviewer will:
   every hunk belongs to the task, nothing is left over.
3. **Write the report** from what was run and read, not from memory:
   - what changed and why, in a few lines;
   - each command and its result, copied ("ruff: all checks passed", "pytest: 41 passed, 2 skipped"), and what was
     **not** run, said plainly;
   - claims about the code only where a command or a file showed them: "I did not find a test for X" instead of "no
     test covers X", unless every relevant test was read;
   - where the task states numbers, what the code does with them, worked out ("the retries now span about 75 s; the
     outages last about 60 s");
   - what was deliberately left alone and why; follow-up suggestions only where they hold against the code and the
     docs.
