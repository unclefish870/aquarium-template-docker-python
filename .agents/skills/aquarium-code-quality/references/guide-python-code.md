# Guide: writing Python in an Aquarium program

How a line, a function and a module are written so the next reader understands them without asking. Not binding by
itself; the rules are QUA-01 to QUA-08 in [rules-code.md](rules-code.md). Where code goes is in
`aquarium-architecture`, the steps of a program function in `aquarium-backend`. The examples use the template's
`example` module; read the real files next to them.

The order of authority when two pieces of advice pull apart: correct and checked first (tests, mypy, ruff green,
behavior unchanged where it should be), then the Aquarium rules and the template's patterns, then Python's idioms,
then the advice below. A file that does something one way consistently is easier to read than a cleaner island in it.

## 1. Names

| Instead of | Write | Why |
| --- | --- | --- |
| `def check(u)` | `def can_place_order(account: AccountSummary) -> bool` | the name says what is decided |
| `d = 86400` | `SECONDS_PER_DAY = 86_400` | a number with a name is searchable |
| `data = store.load(name)` passed on through three functions | `exclusion = store.load(name)` | it leaves the line, so it needs its meaning |
| `items`, `lst`, `exclusions_list` | `exclusions`, `patterns` | the plural is enough; no type in the name |
| `ExclusionManager`, `ChecksumHelper` | `ExclusionStore` (a port), `checksum_line` (a function) | a vague role hides the concept |
| `get_x` that also writes the cache | `load_and_remember_x`, or two functions | a side effect belongs in the name |
| `flag`, `mode`, `type_` | `dry_run`, `executor`, `kind` | say which choice it is |
| `is_not_hidden`, `if not skip_disabled` | `is_visible`, `if skip` | a positive name reads without a double negation |
| a new word for an old thing (`remove_exclusion` beside `del exclusion`) | the word the program uses | one word per concept |

- **Generic names in a narrow scope** are fine: `result = subprocess.run(...)` read on the next line,
  `data = response.read()` parsed at once. The moment the value is returned, stored or passed on, it gets its meaning
  as a name.
- **Module and file names** are the business area or the concept (`exclusion.py`, `checksum.py`, `area_files.py`),
  never a technique (`utils.py`, `helpers.py`, `misc.py`). A structural test checks how file names are spelled in each
  place.
- **Names change with the meaning.** When a function grows a second job, it either splits or gets a new name; a name
  that now lies is a bug for the next reader.

## 2. Functions

### One thing, one level

Before, a function that reads settings, filters files, writes checksums and counts, all on one level:

```python
def run(folder, settings, store, checksummer):
    done = 0
    for path in folder.rglob("*"):
        if path.is_file():
            if not (settings.skip_hidden and path.name.startswith(".")):
                if not path.name.endswith(".sha256"):
                    digest = checksummer.digest(path)
                    path.with_name(path.name + ".sha256").write_text(f"{digest}  {path.name}\n")
                    done += 1
    return done
```

After, each level named, the main path flat, the facts from the domain, the I/O behind the module's ports:

```python
def checksum_folder(
    folder: Path, files: FileStore, checksummer: Checksummer, *, skip_hidden: bool
) -> int:
    """Writes a checksum file next to every file below `folder` that needs one.

    Returns:
        How many checksum files were written.
    """
    written = 0
    for path in _files_to_check(files.files_below(folder), skip_hidden=skip_hidden):
        files.write_text(sidecar_of(path), checksum_line(checksummer.digest(path), path.name))
        written += 1
    return written


def _files_to_check(paths: Iterator[Path], *, skip_hidden: bool) -> Iterator[Path]:
    for path in paths:
        if is_sidecar(path):
            continue
        if skip_hidden and path.name.startswith("."):
            continue
        yield path
```

The template's real job (`checksum_files.py`) goes further: items one at a time, a port for the files, settings read
per run. The point here is the shape: the loop says what, the generator says which, the domain says how a line looks.

### Guard clauses

```python
# Before
def describe(job: JobSummary | None) -> str:
    if job is not None:
        if job.state is not JobState.FAILED:
            return job.command
        else:
            return f"{job.command} (failed)"
    else:
        return ""


# After
def describe(job: JobSummary | None) -> str:
    if job is None:
        return ""
    if job.state is JobState.FAILED:
        return f"{job.command} (failed)"
    return job.command
```

(A text the user sees comes from i18n, never from an f-string; this only shows the shape.)

### Arguments

- **More than three** usually means values that travel together: a frozen dataclass, or the settings object the use
  case already receives.
- **A flag that switches behavior** becomes two functions, or a `StrEnum` when the choice is data the user picks
  (`--format csv`). `render(report, as_pdf=True)` is two functions: `render_pdf`, `render_html`.
- **Options after `*`**: `def create(self, name: str, password: str, *, role: str, first: bool = False)`. The call
  reads `create(name, password, role="admin")`; a swapped positional argument is impossible.
- **No output arguments**: return the new value. A function that fills a list it was given hides its effect.
- **Defaults are not configuration.** A parameter whose default no caller changes is not an option; remove it.

### Size

ruff stops a function at complexity 10, 5 arguments, 10 branches, 40 statements, 3 nested blocks. Those are alarms,
not goals. A function of 30 clear lines that reads top to bottom is better than five of six lines the reader must
chase. Extract when the new name explains something the reader would otherwise have to work out.

## 3. Types

### Narrow, do not assert

```python
# Before: removed by `python -O`, refused by ruff (S101)
assert job.ended is not None
age = now - job.ended

# After: the case exists, so the code says what it means
if job.ended is None:
    raise JobRunningError(f"job_{job.state.value}", job=job.id)
age = now - job.ended
```

Where the type system cannot see an invariant that the caller guarantees, restructure: pass the narrowed value as an
argument, or return a separate type for each state (as `EndedRun` beside `JobSummary`), so the check happens once.

### Too wide a type from a library

```python
# Preferred: says what we expect and silences nothing else on the line
choices = cast(list[tuple[str, str]], field.choices)

# Only when cast cannot express it (a library without types, a checker limit), with the code and the reason
class Consent(AuthorizationView):  # type: ignore[misc]  # the toolkit has no types
```

A library without types gets an `ignore_missing_imports` override in `pyproject.toml` with a comment naming it, as
for `diskcache`; what the program takes of it counts as `Any` there and is given a type at the adapter's edge.

### Which type to accept and return

| Situation | Type |
| --- | --- |
| the function only reads a sequence | `Sequence[T]` or `Iterable[T]`, not `list[T]` |
| the function only reads a mapping | `Mapping[K, V]` |
| a value is only passed on, never inspected | `object` |
| a value can be one of several shapes | a union, narrowed by `isinstance` or `match` |
| a fixed set of choices | a `StrEnum` (stored and sent as its string) |
| something the function needs to call | a `Protocol` with that one method, or `Callable[[A], R]` |
| JSON as it arrives | the program's `JsonValue`, then a dataclass at the boundary |
| a return of "nothing found" | `T \| None`; an empty collection for "no results" |

`Any` is for the places no type can describe (a library without types, introspecting type hints in the catalog's
schema). Each one carries a comment with the reason, or sits in a module whose docstring states it.

### Imports for types only

`if TYPE_CHECKING:` imports a type the module needs for checking only, for example to break an import cycle. Python
evaluates annotations lazily, so `from __future__ import annotations` is not needed in `src/`.

## 4. Comments and docstrings

A public function's docstring in the template's style:

```python
def checksum_line(digest: str, name: str) -> str:
    """Returns one line in the format of `sha256sum`, so that `sha256sum -c` can check the file.

    A name with a backslash or a line break is escaped and the line starts with a backslash, as
    GNU coreutils does it.

    Args:
        digest: The SHA-256 in lowercase hexadecimal.
        name: The file name, without folder: the checksum file lies next to the file.

    Returns:
        The line, with its line break.
    """
```

The first line says what it does and for what; the paragraph says what a caller could not guess; `Args`, `Returns`,
`Raises` give the contract. A dataclass documents its fields under `Attributes:`; constructor arguments stand in the
class docstring, not in `__init__` (ruff `D107` is off for that).

Comments that earn their line:

```python
except Exception as error:  # the next interval tries again
if len(parts) != 3 or key is None:  # noqa: PLR2004 - /calls/<id>/<step>
# The cache is filled after the first sign-in, so a miss right after it is normal.
```

Comments that go:

```python
# Get the exclusion                         ← says what the next line says
# Changed to use the new store (agent)       ← history; belongs in the commit message
# ===== Helpers =====                        ← a banner; split the module if it needs sections
# old_value = store.load(name)               ← commented-out code; Git remembers it
```

## 5. Errors in a function

| Situation | Do |
| --- | --- |
| a business rule refuses | raise the module's `DomainError` subclass with a message key and its values |
| a foreign exception at the edge (`OSError`, `sqlite3`, `CalledProcessError`, `httpx2`) | the adapter translates it: `AdapterError` when trying again may help, `RefusedError` when not |
| the use case can do something meaningful about an error | catch that one class, at the line that raises it, and do it |
| the use case cannot | let it pass; the entry point turns it into message, exit code and error ID |
| the program must go on after any error (an upkeep loop, a status that shows the rest) | `except Exception as error:` with a comment saying why, and the error logged as its event |
| an error that is really expected and harmless | catch the narrow class and say in a comment why ignoring it is right |

Never return a default on failure (`return []` when the store failed): the caller cannot tell "nothing" from "broken".
Never log and re-raise the same error at every layer: it appears five times in the log. Never wrap an error in a new
one without its cause (`raise … from error`).

## 6. Constants and where facts live

| The value is … | It lives |
| --- | --- |
| a list, mapping or table of facts (codes, units, media types, categories, a translation table, allowed transitions), however small | rows in the database, read through the module's store (PRI-14, DAT-15); never a constant |
| a collection that is logic (the states a use case branches on, a dispatch from a kind to a function) | a constant at the top of its module, with its entry in `config/build/facts_in_code.toml` (DAT-15) |
| a limit or format of a domain value (`NAME_MOST = 64`) | a public constant in that domain module |
| used only inside one module (`_PIECE = 1 << 20`) | a private constant at the top of that module |
| one of a fixed set of states or kinds | a `StrEnum` in the domain |
| something an operator or user may change | a setting (FMT-07) with its default in the definition |
| a text the user reads | an i18n key (UI-15) |
| a path of the program | `AppPaths` and `/config`, `/data` (ARC-12) |
| a version, an image, a tool | `config/build/targets.toml` |
| a small number whose meaning is plain in place (`len(parts) != 3` for a three-part path) | in place, with its meaning in the `noqa` reason |

Never a `constants.py` that gathers the facts of many modules: it couples them all to one file and separates each
value from the code that gives it meaning.

## 7. Data, objects and state

- **Plain data stays plain**: a frozen, slotted dataclass with public fields. No getters and setters that only forward
  to a field; a derived value is a property or a function.
- **No class without state**: a class of only static methods is a module of functions.
- **Behavior lives with its data**: a function that mostly reads an `Exclusion`'s fields belongs in `exclusion.py`.
- **No state at module level** that changes (a dict as a cache, a counter, a singleton holding data): it is shared by
  every thread of a worker and lost on restart (ARC-01, a structural test checks it). State goes to the database or
  the cache of its kind.
- **Ask direct collaborators**: `job.owner.account.settings` from a use case is a sign that a port or the result value
  should provide the answer (`aquarium-architecture` guide-design §6).

## 8. Readable expressions

```python
# Before
if a.age >= 18 and a.country in ("DE", "AT", "CH") and not a.blocked and a.verified is not None:
    return True
return False

# After
is_adult = account.age >= ADULT_AGE
ships_to_account = account.country in delivery_countries  # rows of the module's table, read through its store (DAT-15)
in_good_standing = not account.blocked and account.verified is not None
return is_adult and ships_to_account and in_good_standing
```

- **Explanatory variables** for a long condition; an encapsulated condition (`if _should_retry(error):`) when it is
  used twice or needs a docstring.
- **Positive conditions**: `if is_visible` over `if not is_hidden`; never `if not x.is_not_…`.
- **One comprehension level.** A nested comprehension, a chained walrus or a lambda with logic is a named function
  (QUA-05).
- **`match`** for a decision over the shape or the kind of a value; a dict from kind to function when the kinds are data.
  The same `match` in several places is a missing concept (`aquarium-architecture` guide-design §6).
- **`pathlib`** for every path (ruff `PTH`), `datetime` with a time zone (UTC inside, the user's zone only for
  display), `Decimal` for money, never `float`.

## 9. When a rule bends

Say why in one line, in the code or the report:

- **A measured hot path** (a loop over every row of a large table, per-item work in a job): a flat `match` instead of
  dispatch, one longer function instead of calls. Names, types and errors still follow the rules; only allocation
  and dispatch give way. Measure first (QUA-08).
- **Generated code**: Django writes the migrations (`scripts/migrations.py new`), the generator writes the API client;
  change the source, never the output.
- **Files of others**: `src/app/entrypoints/web/static/vendor/`, `docs/reference/`; never edited.
- **The playground** (PLN-20): lighter standards are fine for code that is thrown away; it never moves into the program.
- **A pattern the file already uses**: a new function follows it; a better pattern for the whole program is a
  proposal to the user, not a variant in one place (ARC-08).
