# Guide: the passes of a review

What a reviewer looks for, one kind of failure at a time, and where to look for it in an Aquarium program. Not binding
by itself; the rules are REV-01 to REV-03 in [rules-review.md](rules-review.md). How a finding is written, checked
and scored is in [guide-findings.md](guide-findings.md).

A pass asks one question of the whole review range. One question at a time finds what a general read-through misses,
because a general read-through looks at what the code does, not at what it fails to do.

## 1. Context first

Before the first pass, write down without judging: the commands of the range (`git diff <base> -- src/app/catalog
src/app/modules/*/commands.py`), the modules and their ports, the tables, document groups and files they keep, the
jobs and schedules, the calls outside (`outgoing`, the tool runner, the external database), the screens, and the
tests of the range. The picture decides which passes apply and where each one starts. Base: the previous version tag
(`git describe --tags --abbrev=0 --match 'v[0-9]*'`), with GitHub the branch against `main`.

## 2. Which passes

| The range contains | Passes |
| --- | --- |
| any milestone | 1, 2, 16, and every pass the rows below add |
| a new or changed command, use case or store | 4, 6, 9, 13, 14, 15 |
| a command that changes data, a job, a schedule, a webhook | 5, 6, 7 |
| input from outside, files, tools, accounts, roles, settings, a dependency | 3 |
| a call to a service, a tool, the external database | 12, 4, 5 |
| a list, an import, a job over many items, a page users open often | 9, 10, 11 |
| a cache, a collection kept between calls, a thread | 11, 7, 8 |
| a screen or a component | 17, 13 |
| a dependency of the shipped package or beyond it | 3 (pass 6 there), and the licenses in `aquarium-stack` |
| the closing milestone, a release | all of them, over the whole program |

A milestone review that is "per milestone" by the working agreement (AUT-04) runs the passes over the commits of the
milestone and over every place those commits touch. A pass that does not apply is named with its reason ("no call
outside in this range"); a pass that is silently left out reads as clean when nobody looked.

## 3. The passes

Each pass reports what it inspected, also where it found nothing: "pass 5: `send invoice`, `run reminder`,
`import invoice` inspected; `run reminder` unsafe, the others protected".

### Pass 1. Plan and criteria

Does the range do what the approved plan says, and nothing else? For every acceptance criterion of the range: the
test that names its ID, whether the test really decides the criterion (not only that something runs), and whether the
entry in `docs/functional-spec.md` matches the behavior. What the plan does not carry is a finding too (PLN-13).
Where a criterion is visible to the user (a screen, a command's output), look at it running: the browser test's
screenshot, or the command in the dev container; if that was not possible, say so. The acceptance review
(`review-acceptance.md`) is this pass.

### Pass 2. Rules and patterns

Do the changes follow the rules of the skills that cover them, the project rules and recorded deviations in
`AGENTS.md`, and the canonical example of the template (ARC-08)? A second way of doing what the template already does
(paging, calling a tool, loading a file, retrying, a form) is a finding even when it works: the next step copies it.
The signals of a hard-to-change structure are in `aquarium-architecture` guide-review.md §3, the code smells with
Aquarium eyes in `aquarium-code-quality` guide-refactoring.md §4. A finding cites the rule's ID and the place. The
rule review (`review-rules.md`) is this pass with the passes the range needs.

### Pass 3. Security

The seven security passes (input to sink, sign-in and sessions, who may do what, secrets and sensitive data,
configuration, dependencies, traces) are in `aquarium-security` guide-review.md §3, with the searches for the sinks.
Run them there, in that order; their findings join the others.

### Pass 4. Failure paths

What is left when the last step fails after the earlier ones succeeded? For every use case, job item and ending that
does more than one thing, list the steps 1 to N and let N fail:

| Steps | What can be left behind | The template's way |
| --- | --- | --- |
| a record and a file on `/data` | a record without its file, a file without its record | an order chosen on purpose, and what the next run does with the rest; a job's `ChangeGuard` keeps the original (DAT-12) |
| a record and a call outside | the call made, the record not written, so it is made again; or the record says done, the call never went out | the outside call keyed (pass 5), the record checked before the call |
| several records | half of them changed | one store method, one transaction (DAT-11) |
| an export, a backup | a half-written file on the share | the outbox: written whole on `/config`, copied, read back (DAT-01) |
| a job's items | an item half done | `process` atomic and idempotent (`aquarium-backend` guide-jobs.md §3) |

Then look for the ways an error disappears: `except Exception:` or a bare `except:` that goes on (ruff does not refuse
the first), an error logged and the work continued with a half state, an `AdapterError` that will fail the same way
again (it must be a `RefusedError`, or the queue retries it), an item that catches everything so the job looks green,
a thread whose exception nobody sees. And whether the caller can still tell the kinds apart: not found, not allowed,
changed meanwhile, refused by the business, blocked, failed outside (`aquarium-backend` guide-commands.md §5); one
class for all of them makes every caller guess.

### Pass 5. Duplicate delivery

Assume every command that changes something arrives twice: a double click, a retried request, `retry job`, `cont job`
after a crash, a schedule that overlaps itself, a timeout after the work was done. Class each such command or item:

| Class | Means | Example |
| --- | --- | --- |
| idempotent by nature | the second call finds the work done | setting a value, deleting a record, `set` |
| protected | a version, a unique key, a state check or a key the other side knows refuses the second | `versioned` with `If-Match`; `process` that skips a reminded invoice; `outgoing` with `idempotency_key` |
| unsafe | the second call does it again | a `new` that creates a second record, a mail sent again, a counter raised twice |

For each unsafe one, write the sequence that runs it twice and the result. Then check the catalog flag: `idempotent`
must be true exactly when the second call changes nothing more (MCP-03), and `repeatable` only when running it again
after an interruption does no harm (DAT-10). A flag that promises more than the use case keeps is a finding of its own,
because agents and the queue act on it.

### Pass 6. Consistency boundaries

Which changes must hold together, and what holds them together?

- **Inside `retrying()`** the block runs again after a conflict: a mail, a file, a call outside or a cache entry
  inside it happens once per try. It belongs after the loop or in `transaction.on_commit()` (`platform/orm.py`).
- **A cache entry or an event before the commit** describes a change that may roll back: after the commit only.
- **The database and a file, a document, a service:** no transaction spans them. Name the order and what a failure
  between them leaves (pass 4); a document written through the Scribe and a table of the same change are two writes.
- **A call outside inside a transaction** holds the write lock of the database for every other writer while it waits
  (DAT-11): the call before the transaction, the transaction only the writes.
- **Read, then write later** (a version read in one request and compared in another, a count checked before an
  insert): the compare happens inside the write (`versioned`, a conditional update, a unique constraint).

For each gap: the inconsistent state, who sees it, and how long.

### Pass 7. Concurrency

Two requests, two workers, a job and a request, two job processes: find the state both may change and the order of
their steps that breaks it. The method, the usual fixes in the database and why a lock in memory protects nothing here
are in `aquarium-operations` guide-performance.md §7; the processes and threads of the program in guide-runtime.md §5.
A category the runtime rules out is named and skipped.

### Pass 8. Resources

Every file, socket, subprocess, temporary file, connection, timer and listener is released on every way out: success,
error, stop, timeout, early `return`. Where to look and the template's means (the tool runner, `ProgramThread`,
`TemporaryDirectory`): `aquarium-operations` guide-performance.md §6. In the Vue app: timers, listeners and
subscriptions end with their component.

### Pass 9. Data access

A query per item, a list without a page, a filter or an order without an index, a long write transaction, the same
rarely changing rows read on every request: `aquarium-operations` guide-performance.md §4. Estimate the number of
queries as a function of the input ("1 + n per page"); an index observation without the table's migration at hand is
unverified.

### Pass 10. Hot paths

The pages users open most and the jobs over the most items, with the workload of the plan (`data_amount`, the users):
a loop inside a loop, a search in a list inside a loop, work repeated per item, everything built before anything is
used. `aquarium-operations` guide-performance.md §3. Each finding names the scale at which it hurts; below that scale
it is a note.

### Pass 11. Memory and growth

A collection at module level or in a long-lived object that grows per request, user, job or item; a cache without a
bound; a queue or a list of retries without a maximum; a file read whole to use a part. Growth driver, what is kept
and how it ends: `aquarium-operations` guide-performance.md §5. Data the module keeps in memory instead of in its
store is pass 15 as well.

### Pass 12. Calls outside the program

A table per call: call site, what it calls, timeout, tries, bound, what the user sees when it fails. The template's
answers (`outgoing`, the tool runner, the external database) and the ten seconds of a request:
`aquarium-operations` guide-performance.md §8 and guide-runtime.md §3. A module's own HTTP client, a `time.sleep` in a
retry, a retry on top of the retries of `outgoing` or the queue (each layer multiplies the others), or a call without
a timeout is a finding whatever it measures.

### Pass 13. The catalog as a contract

The catalog makes the API, the CLI and the MCP tools, so the envelope is the same everywhere: errors, status codes,
`schema_version`, pages with `--limit` and `--after`, `null` for an empty value (`catalog/schema.py`). What a module
still decides, and where callers break when it is wrong, is in its catalog entries and results. Read them as a
consumer, against the other modules of the program:

- **The same concept, the same name and type** across commands: an invoice is `number` everywhere, not `number` here
  and `id` there; a size in bytes, money in the smallest unit, a time aware and in UTC (`aquarium-backend`
  guide-commands.md §2). Findings come as pairs: "`dir invoice` returns `created`; `type payment` names the same thing
  `date`".
- **Empty values:** a list is an empty tuple, never `None`; `None` means "not known" or "not set" and says which in the
  field's docstring.
- **Choices** come from an `Enum` of the domain, so the domain and the catalog cannot drift.
- **Exit codes** list every error the use case can raise (a `NotFoundError` needs `ExitCode.INPUT` in the entry);
  one cause, one message key, the same key wherever the cause is the same.
- **Flags tell the truth:** `changes_data`, `deletes_data`, `confirm`, `idempotent` (pass 5), `versioned`,
  `open_world`, `level`; the outside acts on them (MCP-03).
- **A `dir` pages** through `position` and `cut` with a stable sort key, and its `export` follows it.
- **Changes since the last version:** `git diff <tag> -- docs/openapi.json docs/cli.md`. A field removed, renamed or
  changed in type or meaning raises `schema_version` and is a breaking change; from `1.0.0` on the fast gate refuses
  it (`aquarium-release` guide-compatibility.md, `aquarium-external-access` guide-commands.md §5).

Style alone is no finding; a difference a script, an agent or the Vue app would trip over is.

### Pass 14. Module boundaries

At each boundary where both sides are visible (a port and its adapter, a module that uses another through a port
filled in `wiring.py`, the Vue app and the API), write down who does what, from both sides:

| Question | Where Aquarium puts it |
| --- | --- |
| who checks the input's form | the catalog's check of the call; the domain's value objects |
| who decides whether the caller may | the role, before the use case; the owner, in the use case (`aquarium-security` guide-access.md) |
| who owns the transaction | the store method (DAT-11) |
| who retries | `outgoing` and the queue (`retries`), never a second layer in the module |
| who escapes and translates | the renderers and the Vue app; texts from i18n (UI-15) |
| which errors cross | the port's own error classes, translated at the adapter's edge |
| which order and which `None` each side assumes | the port's docstring, its fake and its contract test |

Then hunt the gaps: a check both sides leave to the other, a retry or a cache on both sides, an error the consumer
catches that the producer never raises (and the one it does raise, uncaught), a fake that answers differently from the
real adapter, an ordering one side assumes and the other does not keep. A finding names both sides and both places.
Where only one side is visible (a service outside, a module of another program), the finding stays unverified. The
imports themselves are checked by import-linter; a planned `ignore_imports` line is an ADR, an unplanned one a finding.

### Pass 15. Data in the right place

Facts that belong in a table, a document or a setting, kept in code: lists and mappings at module level, files read by
hand, caches made of dictionaries, state transitions decided by `if` chains over states, paths into `/data` or
`/config` written into a module. The searches and the questions are in `aquarium-data` guide-placement.md §8; a
finding is fixed by moving the data, never by a new exception.

Then the register `config/build/facts_in_code.toml` (DAT-15), every entry the range adds or whose code it changes:

- `logic`: is the sentence true? The named code depends on it, and a person who knows the subject but not the code
  could not want another value. Otherwise it is a fact, and the finding is to move it.
- `exception`: the review **agrees or refuses**, in one sentence with its reason. It agrees only when one of the two
  reasons of DAT-15 is shown in the ADR: that it cannot work, or all four proofs, with the measurement repeated or its
  numbers checked. A refused exception is a finding that blocks.
- `user`: the user's own words stand in the ADR, cover this one thing in a module of the project, and nothing that
  always stays in the databases. An instruction the agent asked for or suggested does not count.
- `pending`: only what an update found; none for code of the range.

The test does not see facts in a class, an `Enum`, a function or a long string: look for them by hand.

### Pass 16. Tests that would catch it

Not the coverage, but whether the tests would fail when the code goes wrong:

- every confirmed finding of the other passes: is there a test that fails on it? If not, that test is part of its fix;
- the failure paths, duplicate deliveries, races, timeouts, a wrong account or role, the empty input, the boundary
  value, the large input, the rollback of the range: tested where they matter;
- assertions on what the caller sees (the result, the record, the event), not on how the code got there; no test that
  only checks that nothing was raised;
- the surviving mutants of the changed modules (`scripts/gates mutation`, when the project keeps it): each survivor
  is a change of the code no test noticed (`aquarium-testing` guide-gates.md §4);
- shared state or an order between tests, a fixed `sleep`, a mock of the module's own class
  (`aquarium-testing` guide-writing-tests.md).

The result is a ranked list of the missing tests, at most ten, each with its setup, its action and its assertion:
"two `edit invoice` with the same version at once: one answers 412, the record holds one change".

### Pass 17. What the user sees

For every screen and every command output of the range: the empty state, the loading state, the error state with its
message from i18n, a second click while the first is running (the button disabled while the change runs,
`aquarium-frontend` guide-web-app.md §3), the keyboard, a long text, the other UI language, the dark theme. The rules
are in `aquarium-ui` (UI-14 and the browser checks) and `aquarium-frontend`; the accessibility test of the browser
tests covers what a tool can see, not whether the screen makes sense.

## 4. After the passes

The candidates of all passes go together into one verification (guide-findings.md §3): duplicates merged, each one
tried against the code once more. Only then are they scored and reported.
