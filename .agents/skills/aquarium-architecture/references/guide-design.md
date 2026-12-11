# Guide: designing inside the shape

Where a piece of code goes, how ports and interfaces are given depth, what the kernel, the platform and the
composition root are for, and how errors cross the layers. Not binding by itself; the rules are ARC-01 and ARC-04 to
ARC-13 in [rules-architecture.md](rules-architecture.md). The steps of a program function are in `aquarium-backend`.

## 1. The layers, by what they may know

| Layer | Knows | Never knows |
| --- | --- | --- |
| `domain/` | its own values and rules, the kernel, the standard library | a port, a use case, the clock, I/O, Django, a path on disk |
| `application/use_cases/` | its domain, its ports, the kernel, the standard library; with a declared dependency the other module's public interface | an adapter, the platform, Django, SQLAlchemy, a path, HTTP, `print` |
| `application/ports/` | the domain values that cross the edge | how the adapter does it |
| `adapters/` | its ports and domain, the kernel, the platform, libraries | a use case, the catalog, an entry point, `bootstrap.py`, `wiring.py` |
| `catalog/`, `entrypoints/` | the public interfaces, the kernel; the entry points also the platform | a module's inside, a store, a business rule |
| `bootstrap.py`, `wiring.py` | everything (`wiring.py` neither `bootstrap.py` nor an entry point) | nothing it should not: they build and connect, they decide no business |

**Domain or use case?** A rule that needs only values goes into the domain: `check_name()`, `excluded()`, the state
machine of `PendingApproval` (`approve()`, `reject()`, `lapse()` each return a new value with `replace`). A use case
reads what it needs through its ports, lets the domain decide, stores the result through its ports, and returns a
result value. If a use case holds an `if` that a person who knows the business could explain without knowing the
program, that `if` belongs into the domain, where a unit test reaches it without fakes.

**A domain value** is a frozen, slotted dataclass (ARC-07). It checks what must always hold in `__post_init__` when
the check is cheap and has no exception (`connections/domain/connection.py`), or the module offers a `check_*()`
function the use case calls before it builds the value. A changed value is a new value, never a set attribute.

## 2. The kernel and the platform

Both are shared by every module, and a program adds almost nothing to them.

- **The kernel** is the vocabulary everyone must agree on: the error hierarchy, the exit codes, the event enum,
  `Settings`, `AppPaths`, `Requester`, paging (`position`, `cut`), `Change` for the audit, `FileArea` with its
  capabilities, `DatabaseCapabilities`. Standard library only (ARC-05). A program's own values stay in its modules,
  even when two modules use them: one owns them, the other declares the dependency or gets them through a port.
- **The platform** is the program's machinery: loaders, logging, i18n, secrets, `ConfigFiles`, the Scribe and the
  documents, the database with multiwriter and `orm.py`, Halo, the gateways, the tool runner, `outgoing`, `notify`,
  the regulators. A module uses it only in its adapters. Before writing anything that loads, caches, retries, writes
  a file, starts a process or calls out, look for it there: the second implementation is a finding (ARC-08).
- **A program never puts business into either.** A helper used by two modules belongs to the module whose concept it
  is; a tool both need is wrapped once, in the adapters of the module that owns the work, and the other asks that
  module through a port.

## 3. Ports with depth

A port is the module's statement of what it needs from outside, in its own words (ARC-06). Good ports share a few
traits:

- **Named after the need, not the means.** `Checksummer.digest(path)`, not `ShellRunner.run(argv)`; `ChangeGuard`,
  not `ProtectionModule`. The adapter's name says the means (`Sha256sumTool`).
- **Shaped by the caller.** Methods are what the use cases call: `ExclusionStore.patterns()` returns exactly the
  patterns `run checksum` needs, so the use case does not page through rows.
- **Small and complete.** Few methods, each doing a whole thing: one transaction, one file written atomically, one
  call answered. A port where the caller must call `begin()`, `put()` and `commit()` in order hands its inside to the
  caller.
- **Domain values in and out.** Never a Django model, a SQLAlchemy row, a `Path` to working data, a response object,
  a cursor. The errors are the program's (ARC-09); the docstring names which ones (`Raises:`).
- **Real, because it has two adapters.** The real one and the fake in `tests/fakes/`, held equal by a contract test
  (QUA-09). A port with no fake is an indirection nobody needed; a fake without a contract test drifts until the
  tests prove nothing.
- **Not between two classes of one module.** Inside a module, classes call each other directly. An interface with one
  implementation and no edge behind it is speculation (PRI-11).

**Depth.** An interface is deep when it is much smaller than what it hides: `FileArea.write(path, content)` hides
the part file, `fsync` of the file and the folder, the disk reserve, the checksum and the rename. It is shallow when it
is nearly as large as its body: a use case whose `__call__` only forwards to one store method, a port that repeats a
library's methods one by one, a class that renames. Ways to deepen:

- fewer methods that each do more, instead of many that each do a step;
- defaults inside instead of options every caller must pass (a parameter no caller ever changes is not a parameter);
- the common case trivial, the rare case possible;
- errors handled where they arise, when a caller could do nothing else with them.

**The deletion test.** Imagine the piece gone. If its callers would each have to do its work themselves, it earns its
place; if they would just call one level further down, it does not.

**Design the interface twice** when it will carry weight: the public interface of a new module, a port several use
cases share, an extension point. Sketch three shapes before writing one: the smallest that could work, one that makes
the most common caller trivial, one that serves every caller you know of. Compare them by what callers must know,
where future changes would land, and how a test would reach them; take the deepest one that keeps callers simple,
or combine. Write the comparison into the plan or an ADR only when the choice is hard to reverse.

**The standard language and its translator** (ARC-06). A photo program reads and writes metadata with ExifTool today
and may add Exiv2 tomorrow:

| Place | What it holds |
| --- | --- |
| port `MetadataEditor` in `application/ports/` | `read(path) -> Metadata`, `write(path, changes: Mapping[Field, str])`; `Field` and `Metadata` are the program's own terms |
| adapter `adapters/exiftool.py` | builds `-TagName=value` arguments, calls the tool runner, parses its JSON, maps its errors to `AdapterError` or `RefusedError` |
| table `metadata_field` in the reference database, seed `reference/seed/metadata_field.csv` | one row per standard field and tool: `field`, `tool`, `tool_name`, `conversion` |
| `tests/contract/test_metadata_editor_contract.py` | the same cases against the fake, ExifTool and later Exiv2 |
| setting `metadata.tool` | `auto` or a named tool; the tool directory says what is there |

Adding Exiv2 is a second adapter, its rows in `metadata_field` and the contract test green; no use case changes. The
signs that the language leaks: a tool's option or tag name in a use case, a branch on the tool's name outside the
adapter, a use case that parses a tool's output, a mapping `dict` in the adapter.

## 4. The composition root

`bootstrap.py` is the only place that creates the parts and connects them (ARC-01). The program's own modules it
leaves to `src/app/wiring.py`, a file of the project: it builds Aquarium Core, collects the `ProjectParts` and calls
each `wire_<module>` of `WIRINGS` with them, so a new module changes the project's file, never Core's (QUA-14).

- **Adapters once, then handed in.** `exclusions = DjangoExclusionStore()`, then `ListExclusions(exclusions)`,
  `CreateExclusion(exclusions, parts.now)`, `ForgetAccountExclusions(exclusions)`. A use case never builds what it
  needs.
- **What changes while the program runs is handed in as a callable** and read at each use: the clock (`parts.now`), a
  module's settings (`SettingsOf(parts.live, ExampleSettings)`), a caller whose address the user may change
  (`lambda: caller_of(...)`). A value read once at the start would be stale after a change in the app.
- **Use cases under their command key:** `parts.actions["new_exclusion"] = CreateExclusion(...)`. The catalog's tests check
  that every command has its use case.
- **Registers for the extension points** (`parts.tasks`, `starts`, `endings`, `uploads`, `downloads`, `wrappers`,
  `account_cleanups`, `cleanups`): a module joins them in its `wire_<module>`, never by importing the base module
  (guide-modules.md §5.2). A part `ProjectParts` lacks is a change of Aquarium Core, not a reach into `bootstrap.py`.
- **Block markers** around everything a building block wires (guide-blocks.md).
- **No decisions.** `bootstrap.py` and `wiring.py` read settings to build the parts; they hold no business rule. A
  growing function gets a helper, as `_wire_exports` and `_wire_schedules` in `bootstrap.py` and `_saved` in
  `wiring.py` show.
- **No state shared by all users in memory.** The program runs in several processes (CTR-15); sessions, queues,
  schedules, settings and sign-in protection are in the database. A module-level name that changes at run time is
  allowed only as a cache of data that can be read again, named with its reason in
  `tests/structure/test_memory_state.py`.

## 5. Errors across the layers

The hierarchy in `app.kernel.errors` (ARC-09); a module subclasses it in its domain, never `Exception`:

```text
AppError                       1  unexpected; every error carries a message key and its values
├── InvocationError            2  the call asks for something that does not exist
├── DomainError                5  a business rule refuses
│   ├── NotAllowedError        5  the requester may not
│   ├── NotFoundError          5  the named object does not exist
│   ├── ChangedMeanwhileError  5  the version read is no longer the stored one
│   ├── PathNotAllowedError    5  a path outside the allowed roots
│   ├── UnsupportedVersionError 6 data from a newer program version
│   └── BlockedError           7  cannot run now
├── UpdateFailedError          6  migrating older data failed; the data is as it was
├── ConfigError                3  a shipped file is missing or invalid
├── SettingsError              3  a setting is unknown or invalid
└── AdapterError               4  a system edge failed; a job tries again
    ├── RefusedError           4  the other side refuses and would refuse again
    ├── ToolNotFoundError      4
    └── ToolExecutionError     4  with the return code and stderr
```

- **The domain raises** the program's errors with a message key: `raise ExclusionExistsError("exclusion_exists",
  exclusion=name)`.
- **The adapter translates** every foreign exception at the edge, so nothing above it sees `sqlite3`, Django's
  database errors, `OSError`, `CalledProcessError` or `httpx2`: Django's through `translated()` of `platform/orm.py`, a
  tool's through the tool runner. Choose `AdapterError` when trying again may help, `RefusedError` when it cannot.
- **The use case lets errors pass** unless it can do something meaningful about one; it never catches to log and go
  on, never returns a default on failure.
- **The entry point translates** once, by the class: message from i18n, exit code, HTTP status, error ID for the
  unexpected (ARC-10, ARC-11). The mapping to HTTP statuses is in `aquarium-backend` §6.

A program's own exit codes start at 10 (ARC-11); a new code is a change of the program's interface and is documented
in `docs/operations.md`.

## 6. Coupling, cohesion and the small rules

- **One reason to change** per class. A use case that creates an invoice and also mails it and exports a CSV has three;
  the mail is a port, the export is the base's `export_of`.
- **Ask direct collaborators.** A use case calls its ports; it does not reach through a returned object into a third
  (`job.owner.account.settings`). If it needs that value, a port or the result value provides it.
- **Logic lives with its data.** A function that mostly reads another value's fields belongs on that value, or in the
  domain module that owns it.
- **Branching on a kind in several places** is a missing concept: one `match` over an `Enum` in the domain is fine; the
  same `match` in three use cases means the kind should carry the behavior, or the decision belongs to one function.
- **No speculative generality** (PRI-11): no option nobody sets, no second implementation "for later", no hook for a
  plugin. The second real case brings the abstraction, shaped by what the two cases actually share.
- **Consistency first.** Inside the program, the pattern the template uses wins over a cleaner idea of your own
  (ARC-08); a better idea for the whole program is a proposal to the user, not a variant in one module.
