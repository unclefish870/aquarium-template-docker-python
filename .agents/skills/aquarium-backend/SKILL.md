---
name: aquarium-backend
description: "The Python side of an Aquarium program and how its code is written: a program function as use case and catalog command, naming the command with the fixed verbs, the catalog entry and its flags, the wiring in wiring.py, CLI output and texts, errors and exit codes, the HTTP API that follows from the catalog, long work as jobs and tasks, schedules, waiting approvals, uploads and downloads through transfer, calls to other services, module settings, notifications. Use when: adding or changing a program function, a command, its arguments or result, an error message, a job, a task, a schedulable command, an upload or download, a call to another service, a setting of a module, or a backend check fails. Not for: where files and data live, tables, migrations, formats and backups (aquarium-data), the Vue app (aquarium-frontend), module boundaries and layers (aquarium-architecture), test levels and gates (aquarium-testing)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-backend

Every function of an Aquarium program is one use case and one entry in the command catalog. The CLI, the shell, the
HTTP API, MCP, the schedules and the Vue app all reach it through that entry; nothing is written twice, and no function
exists in one way only (CLI-01, CLI-02, ARC-13).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The layers, ports and module boundaries are in `aquarium-architecture`; stores,
tables, migrations, formats and the external database in `aquarium-data`; the view that calls the command in
`aquarium-frontend`; processes, logging and the Regulator in `aquarium-operations`.

## 1. Where things are

| Place in `src/app/` | Holds | You add there |
| --- | --- | --- |
| `modules/<module>/domain/` | values, rules, results and errors as frozen dataclasses and `AppError` subclasses | the result of every command, the module's errors |
| `modules/<module>/application/use_cases/` | one class per command (or a few close ones per file), called with the command's arguments | **every program function** |
| `modules/<module>/application/ports/` | `Protocol`s at the edges: a store, a tool, a service | a port only where storage, a tool or a service is behind it (ARC-06) |
| `modules/<module>/application/settings.py` | the module's settings dataclass | a setting the user changes (§9) |
| `modules/<module>/adapters/` | what fulfills the ports: Django models, files, tools, calls out | `aquarium-data` (stores), §8 (calls out) |
| `modules/<module>/__init__.py` | the public interface (ARC-04) | every name the catalog and `wiring.py` import |
| `catalog/commands.py` | every command, `COMMANDS`; `verbs.py` the verbs (`OWN`) | the catalog entry (§4) |
| `wiring.py` | the project's wiring: `wire_<module>(parts)` puts every use case under its command's key; `SETTINGS`, `DJANGO_APPS`, `EXTERNAL_MODELS` | the wiring (§2 step 6) |
| `bootstrap.py`, `project_parts.py` | Aquarium Core's composition root and the `ProjectParts` it hands `wiring.py` | nothing; a part `ProjectParts` lacks is a change of Core |
| `entrypoints/cli/render_project.py` | `PROJECT_RENDERERS` (the text output per command), `PROJECT_FOOTERS` (the line below a `dir`) | the renderer of every command; `render.py` is Core's |
| `kernel/` | errors, exit codes, paging, the requester, events | nothing for a program function |
| `platform/` | shared services: outgoing calls, notifications, cron, tools, files | nothing; a module uses them through its adapters |
| `entrypoints/` | CLI, shell, web, API, MCP, job runner, clock | nothing for a program function (ARC-13) |

Outside `src/app/`: texts in `config/frontend/i18n/<lang>.json` (every UI language), user settings in
`config/settings/settings.xml`, developer values and connection needs in `config/backend/app_config.yaml`, and the
generated `docs/cli.md`, `docs/openapi.json` and `frontend/src/api/generated.ts`. A new module gets its owner in
`config/build/blocks.toml` `[project]` and its line in the import-linter contract "modules are independent" of
`pyproject.toml` (`aquarium-architecture`).

## 2. A program function, step by step

The plan names the function with its ID and acceptance criteria (`aquarium-planning`). Then:

1. **Name the command** by CLI-10 (§3): action and object, the verb, the object type, the arguments and options.
2. **Domain:** the result dataclass (its fields are the `--json` output), the errors the function can raise, the
   rules that need no port (`check_name()`, a state machine). Frozen and slotted (ARC-07).
3. **Port and adapter** where the function stores, reads files, runs a tool or calls a service: the port in
   `application/ports/`, its adapter, its fake in `tests/fakes/` and the contract test of both (`aquarium-data`).
4. **Use case** in `application/use_cases/` (§5). Export it, its result and its errors in the module's
   `__init__.py`.
5. **Catalog entry** in `catalog/commands.py`, added to `COMMANDS` (§4); a `dir` gets its `export_of(...)` right
   after it (DAT-06).
6. **Wiring** in `src/app/wiring.py`, the project's file (QUA-14): `wire_invoices(parts)` in `WIRINGS` with
   `parts.actions["new_invoice"] = CreateInvoice(store, parts.now)`; a module with data for an account appends its
   cleanup to `parts.account_cleanups` (DAT-03); a new task, purpose or need as §7–§8 say. Never `bootstrap.py`.
7. **Output:** a renderer `render_invoice(report, t) -> list[str]` in `PROJECT_RENDERERS` of `render_project.py` under
   the command's key, and for a `dir` a line in `PROJECT_FOOTERS`. No `print`, no `rich` outside the output module
   (CLI-12).
8. **Texts** in every UI language: `command.<key>` with `summary`, `description` and `arguments.<name>`; each error
   message `error.<message_key>`; the renderer's lines below the module's own prefix (`invoices.created`); a verb
   the program adds itself: `verb.<name>` (UI-15).
9. **Generate:** `scripts/dev scripts/generate_docs.py` writes `docs/cli.md`, `docs/openapi.json` and the browser's
   client. A drift test fails without it.
10. **Tests first,** with the criterion IDs: the use case against the fake, the contract test of a new store, the
    renderer; the catalog's tests check every entry by themselves (names, verbs, flags, examples, result schema,
    renderer, use case, export). Then the view in the app (`aquarium-frontend`) and the tests the step's level asks
    for (`aquarium-testing`).

`type job` shows each piece in the template: `ShowJob` (`modules/jobs/application/use_cases/show_jobs.py`), `TYPE_JOB`
in the catalog, its line in `bootstrap.py`, `render_job` in `render_jobs.py`, the texts `command.type_job`. The full
example of a module with list, show, new, edit, delete and a job: [guide-commands.md](references/guide-commands.md).

## 3. Naming the command

`myprog <verb> [<object>] [<arguments>] [--options]`, lowercase, words joined by hyphens (CLI-03). The verb comes
from this order, and the first that fits exactly is taken (CLI-10):

1. a verb of CLI-04 with exactly this meaning: the template's (`dir`, `type`, `new`, `edit`, `del`, `copy`, `move`,
   `ren`, `find`, `set`, `run`, `stop`, `cont`, `retry`, `hold`, `undo`, `import`, `export` …), then those for
   functions a program adds (`archive`, `approve`, `send`, `merge`, `compute`, `render`, `check` …); where two seem
   to fit, the column "Not the same as" decides;
2. an **object** instead of a verb: a booking, a loan, a comment is an object type with `new`, `edit`, `del`, `close`;
3. a **task** instead of a verb: a process of several steps is `run <task>`, a job;
4. a verb of the program's own (`OWN` in `catalog/verbs.py`);
5. only then a new verb, with the full check for doubles, recorded in `OWN` and in `verb.<name>`.

The object type is singular and reused across modules with one meaning. Identifiers and paths are positional, at most
two; everything else is an option, reusing the existing names (`--since`, `--until`, `--status`, `--sort`, `--input`,
`--output`, `--user`, `--reason` …). Never a forbidden word (`list`, `show`, `get`, `create`, `update`, `delete`,
`remove`, `start`, `cancel`, `sync` …), never an alias, never `--force`, never an option that changes the action. A
function is never left out because no word seemed to fit. The full tables: [rules-cli.md](references/rules-cli.md)
CLI-04 and CLI-10.

## 4. The catalog entry

`Command(verb, object, arguments, examples, result, exit_codes, level, …)`; arguments are `Argument(name, Kind, …)`
(`TEXT`, `INTEGER`, `PATH`, `CHOICE`, `FLAG`, `SECRET`). The flags say what the command does, and every way reads them:

| Flag | Set when | What follows |
| --- | --- | --- |
| `level` | `read` shows, `operate` changes, `admin` manages the program | the fixed roles and MCP profiles (UI-04, MCP-02) |
| `grant=Grant.OWN` | every account does it for itself (its own password, its own preferences) | the use case lets only administrators reach others |
| `requester=True` | the use case needs who asks: an owner, a check on records of others | it gets `requester: Requester` |
| `changes_data` | it changes anything | `--dry-run`, the audit log (LOG-14), `POST` |
| `deletes_data`, `confirm` | it deletes or overwrites | the question or `--yes`, the dry run before `confirm: true` (CLI-07) |
| `idempotent` | calling it again changes nothing more | MCP annotation (MCP-03) |
| `open_world` | it reaches a tool, a file outside `/config` or the network | MCP annotation |
| `versioned` | several people may change the record | `version` in the use case, `If-Match`, 412 (UI-18) |
| `long` | no job, but a command line call may take more than ten seconds | the request watch gives the command line 600 seconds; the web and the API keep their ten |
| `queued`, `time_limit`, `repeatable`, `retries`, `exclusive` | it can run longer than a request, or transfers more than 10 MiB | a job (§7, DAT-10) |
| `approval` | a person must confirm the job's work or enter a code for it | `approval` in the use case, the job waits, `approve job` and `reject job` (§7, DAT-10) |
| `schedulable` | a schedule may run it | never with a secret argument or for the one who asks (DAT-16) |
| `calls_per_minute` | it is expensive to answer | 429 with `Retry-After` per account |
| `reauthenticate` | the password must be confirmed first in the web and the API | never through an access from outside (SEC-09) |
| `inside_only` | never through an access from outside or MCP | block `external-access` (UI-18) |

`exit_codes` lists every code the command can end with, starting from the module's common tuple. `examples` are real
calls without the program name; the catalog test parses each one.

## 5. The use case

A class: the ports and the clock in `__init__`, the command's arguments in `__call__` by the catalog's parameter
names (`keep-last` → `keep_last`, `from` → `from_`), keyword-only after the positional ones.

```python
class CreateInvoice:
    """`new invoice <customer>`."""

    def __init__(self, store: InvoiceStore, now: Callable[[], datetime]) -> None:
        self._store, self._now = store, now

    def __call__(self, customer: str, *, amount: int, requester: Requester, dry_run: bool = False) -> InvoiceReport:
        check_customer(customer)                                 # domain rule, raises InvocationError
        invoice = Invoice.draft(customer, amount, requester.account, self._now())
        if dry_run:
            return InvoiceReport(invoice)                        # tells what would happen, changes nothing
        return InvoiceReport(self._store.add(invoice), changed=True)
```

- It returns a dataclass, never a dict, a model of Django or text. A changing result carries `changed` and
  `audit_changes()` (before and after, LOG-14); `perform` writes the audit entry.
- `dry_run` checks everything the real call checks and changes nothing (CLI-07). `requester.account` is `None` for
  the terminal, which counts as an administrator.
- A list takes `limit` and `after` and answers `next` (keyset with `position()` and `cut()` from `kernel/paging.py`,
  CLI-06); the store reads only the page.
- A versioned change takes `version: int | None` and hands it to the store, which compares and writes in one step.
- It knows no Django, no path, no HTTP, no `print`; it logs only events of the event enum (LOG-06).
- Settings come as a callable (`SettingsOf`), read anew per call (§9). Time comes as `now`, never `datetime.now()`.

## 6. Errors, exit codes and messages

Raise an `AppError` subclass with a message key and its values: `raise InvoiceNotFoundError("invoice_not_found",
number=number)`. The entry point turns it into the message, the exit code and the HTTP status (ARC-10):

| Raise | Exit code | HTTP |
| --- | --- | --- |
| `InvocationError` (wrong call, invalid name) | 2 | 400 |
| `NotFoundError` | 5 | 404 |
| `NotAllowedError` | 5 | 403 |
| `ChangedMeanwhileError` | 5 | 412 |
| `DomainError` (a business rule refuses) | 5 | 422 |
| `BlockedError` (cannot run now) | 7 | 409 |
| `AdapterError`, `ToolExecutionError` (a tool, the file system, a service); `RefusedError` when trying again cannot help | 4 | 502 |
| anything unexpected | 1, with an error ID | 500 |

A module subclasses these (`InvoiceNotFoundError(NotFoundError)`), never `Exception`. An adapter catches the foreign
exceptions of its library and raises the program's (ARC-09); nothing above it sees `sqlite3`, `httpx2` or `OSError`.
No `except Exception` that hides a failure, no default value on failure. **The message** in `error.<key>` says what is
wrong, with the value that caused it, then what to do where that is known: "There is no invoice {number}." / "{user} is
the last administrator and cannot be deleted; make another user an administrator first." Never the cause in two
words ("Invalid input"), never a traceback, never a secret. Guide: [guide-commands.md](references/guide-commands.md)
§5.

## 7. Long work

| The work | Is |
| --- | --- |
| answers within a request | a plain command |
| must answer at once but may take more than ten seconds on the command line (an administrator's migration, a test call that waits for a service) | `long=True`; in the web and the API it still has ten seconds, so a heavy read is made cheap (an index, a page, a value a job computed) or becomes a job |
| can run longer than a request, or moves more than 10 MiB to or from a service | `queued=True`: a job; the CLI waits, the API answers `202` with the job, a dry run answers at once |
| many items of the same kind (files, rows) | a **task**: `run <task>`, items listed one at a time, each atomic and idempotent, failed items retried with `retry job` |
| must wait for a person (a TAN, an approval) | a `queued` command marked `approval`: the job waits without a process until `approve job` or `reject job`; **program data** with `submit` and `approve`/`reject` when the request itself is something the program works with |
| repeats at times | a `schedulable` command; the user makes the schedule (`new schedule`), never the code |

Every job is a child process of the worker process, with a fair slot, its output kept, a time limit and a clean stop
(DAT-10). Never a thread, never Celery, never a loop that waits. How each kind is built, with the task protocol,
`JobStart`, `JobEnding`, retries and the approval pattern: [guide-jobs.md](references/guide-jobs.md).

## 8. Files and other services

- **Uploads and downloads** of the browser go only through the module `transfer`: a module registers an
  `UploadPurpose` (its `take` writes the checked file through the file gateway and answers what the browser learns) or a
  `DownloadPurpose` in `parts.uploads` / `parts.downloads` of `wiring.py`. Never `request.FILES`, `FileResponse` or a static link (UI-19). The CLI takes a
  path in `/data` or standard input and writes an export to standard output.
- **Calls to another service** (UI-20): the need in `connections.needs` of `app_config.yaml`
  with its text `status.connection_name.<need>`; `wiring.py` hands the adapter
  `lambda: caller_of(parts.connections.reach("<need>", need="<need>"))`, and the adapter builds the other API's request and
  sends it with that `Outgoing` (`call`, `stream`, `relay`), never with its own client. When it signs in as the user it
  runs for, the secret is theirs, from the block `user-secrets` (SEC-05). A `POST` that must not be sent
  twice carries an `Idempotency-Key`; a transfer above 10 MiB is a job (UI-20).
- **A companion service** (UI-20), a container of another vendor beside the program such as Gotenberg, is such a call:
  `compose.<service>.yaml` from the template `compose.companion.yaml` of `aquarium-main`, its image pinned in
  `targets.toml`, its address the service's name; documents go as a `Multipart` form, long calls in jobs.
- **Notifications** go through Apprise to the user's service for the events in `notifications.events` (UI-16); a
  module that reports something new adds an event to the event enum (LOG-06) and offers it there.

Guide: [guide-outside.md](references/guide-outside.md).

## 9. Settings of a module

A value the user changes is a setting (FMT-07): a frozen dataclass in `application/settings.py`, its group
`<module>` in `config/settings/settings.xml` with keys `<module>.<name>`, labels and help as text keys, its entry in
`SETTINGS` of `wiring.py`, and the use case reads it through `SettingsOf(parts.live, InvoiceSettings)`, so a
change applies at once. A value only developers set goes to the section `<module>:` of `app_config.yaml`. A secret is a
Docker secret read through the platform (SEC-05), never a setting. Never `os.environ`, `.env` or a settings class of
a library (FMT-10, FMT-11). Reference: `ExampleSettings`.

## 10. What the server does by itself

The agent builds no route, view, serializer or admin page: `urls.py` makes one address per catalog command, Django
renders only the islands, the error and the maintenance pages (UI-03, UI-04), `/llms.txt` and the OpenAPI document are
generated (UI-17, UI-18), the web server and its workers are fixed (UI-02). What the code must respect:

- It runs in up to 32 threads per web worker and in several workers and processes: no module-level state that
  changes, no cache in memory as the truth, nothing a second process must see unless it is in the database (ARC-01,
  DAT-18).
- A request has ten seconds before its answer begins, whatever the flags: longer work is `queued`, never a wait in a view;
  `long` only gives a command line call longer.
- Live updates are polling with `after` and ETag; never WebSockets or Server-Sent Events.

## 11. Commands and checks

All in the dev container through `scripts/dev`:

| Command | Does |
| --- | --- |
| `scripts/dev scripts/generate_docs.py` | `docs/cli.md`, `docs/openapi.json`, `frontend/src/api/generated.ts` after a catalog change |
| `scripts/dev pytest tests/unit/modules/<module>` | the module's unit tests |
| `scripts/dev pytest tests/unit/catalog tests/structure` | the catalog's and the structure's checks of every command |
| `scripts/dev pytest tests/contract/test_<store>_contract.py` | a store against its fake |
| `scripts/dev pytest tests/integration/test_<module>_program.py` | the commands as a user calls them, through the fixture `cli` (`cli("new", "invoice", "acme", "--json")`) against temporary volumes |
| `scripts/gates fast` / `check` | the gate of the step (`aquarium-testing`) |

## 12. Rules of this area

| Rule | In one sentence |
| --- | --- |
| CLI-01 | Every program has a complete CLI; everything any interface does is a command, each with `--json` |
| CLI-02 | One catalog defines every command; parser, shell, API, MCP, help and docs come from it |
| CLI-03 | `myprog <verb> [<object>] [<arguments>] [--options]`, lowercase, singular object |
| CLI-04 | The fixed verbs and their meanings, also for functions a program adds |
| CLI-05 | The global options, the only short forms; `--version` with the banner |
| CLI-06 | Data on stdout, the rest on stderr; versioned `--json`; exit codes; lists in pages by cursor |
| CLI-07 | Deleting or overwriting asks or takes `--yes`; `--dry-run`; never `--force` |
| CLI-08 | One name per thing: no aliases, lowercase only |
| CLI-09 | `myprog shell` with the same commands, `cls` and `exit` |
| CLI-10 | How a new command is made: verb order, new verbs with the check for doubles, forbidden words |
| CLI-11 | The discovery chain for agents: README, `docs/cli.md`, `--help --json`, labels, `/llms.txt`, MCP |
| CLI-12 | A modern Linux CLI in the Aquarium tone; `rich` only in the output module |
| UI-02 | `serve` with Granian per web worker, the Steward, the worker process; polling |
| UI-03 | Outside the Vue app only the islands, the error and the maintenance pages |
| UI-04 | Django for accounts with one role, ORM, security, static files; no admin, no `manage.py` |
| UI-16 | Notifications through Apprise to the user's service, from a Docker secret |
| UI-17 | `/llms.txt` generated from `pyproject.toml` and the catalog |
| UI-18 | The HTTP API generated from the catalog; versions, pages, jobs, the access from outside |
| UI-19 | Every upload and download through `transfer` and its purposes |
| UI-20 | Calls to other services only through `outgoing`, set up in the app |
| DAT-10 | One queue, jobs in child processes, tasks with items, a job that waits for approval |
| DAT-16 | Schedules as data, cron strings, only `schedulable` commands |

All in [rules-cli.md](references/rules-cli.md), [rules-server.md](references/rules-server.md) and
[rules-jobs.md](references/rules-jobs.md). Close by: ARC-04, ARC-06–ARC-11, ARC-13 (in `aquarium-architecture`);
DAT-03, DAT-06, DAT-11–DAT-13, FMT-07, FMT-10 (in `aquarium-data`); LOG-06, LOG-14, CTR-15, CTR-16 (in
`aquarium-operations`); SEC-02, SEC-03, SEC-05, SEC-09 (in `aquarium-security`); MCP-01–MCP-03 (in
`aquarium-external-access`).

## 13. Traps

| Habit from elsewhere | Here |
| --- | --- |
| typer, click, `argparse` written by hand, a `cli_<domain>.py` | a catalog entry; the parser is generated (CLI-02) |
| `@app.get`, `APIRouter`, a Django view, DRF or Ninja for an endpoint | the catalog entry; the API follows (UI-18) |
| `GET /invoices/{id}`, `PUT`, `PATCH`, `201`, `204` | `GET /api/v1/type/invoice?number=…`; every change `POST`, `del` `DELETE`; the status from the exit code |
| `HTTPException(404)`, `sys.exit(1)`, `raise typer.Exit(1)` | an `AppError` subclass; the entry point gives code and status |
| Pydantic models for input and output, `Depends()` | the catalog's arguments in, a frozen dataclass out; ports through `wiring.py` |
| a `services.py`, logic in a view or a model's `save()` | a use case in `application/use_cases/` (ARC-08, ARC-13) |
| Django signals (`post_save`) for follow-up work | the use case does it, or registers it in `wiring.py` (`parts.account_cleanups`) |
| `list`, `show`, `create`, `update`, `delete`, `sync` as verbs; an alias | `dir`, `type`, `new`, `edit`, `del`, `synchronize`; one name (CLI-08, CLI-10) |
| `--force`, `--yes/--no` pairs, `--mode copy\|move` | `--yes`; one verb per action (CLI-07, CLI-10) |
| `offset`/`page` in a list | `--after <cursor>` and `next` (CLI-06) |
| Celery, `@shared_task`, `.delay()`, a Django `@task` of its own, a thread, `asyncio.run` in a task | a `queued` command or a task with items (DAT-10) |
| third-party `django_tasks` backport (`from django_tasks import task`) | Django 6.1 built-in `from django.tasks import task, TaskResult` on `QueueBackend`, only for Django libraries; program functions use queued commands (DAT-10) |
| Celery beat, APScheduler, cron on the host, a loop with `sleep` | a `schedulable` command; the user schedules it (DAT-16) |
| `croniter(...)` in a module, 6-field cron strings | `app.platform.cron` (`normalize`, `next_after`, `local_zone`), the only module that imports croniter 7 (`is_valid(..., strict=True)`, 5 fields, `zoneinfo`/DST `fold`, DAT-16) |
| `requests.get`, `httpx.Client`, `urllib`, a retry loop of your own | `app.platform.outgoing` with its need (UI-20) |
| classic `httpx` or direct `import stamina` | `httpx2` through `app.platform.outgoing` (`httpx2_transport`; `HttpxTransport` only as a bridge for third-party libraries); retries only through `app.platform.retries` (logs `retry_scheduled` without call arguments, STK-02) |
| `verify=False`, `trust_env`, a proxy from the environment | refused; a self-signed service gets `connection_<name>_ca` |
| `request.FILES`, `FileResponse`, a link to a static folder | an `UploadPurpose` or `DownloadPurpose` (UI-19) |
| pydantic-settings, `.env`, `os.environ["X"]`, values in `settings.py` | `settings.xml` or `app_config.yaml`; secrets as Docker secrets (FMT-07, SEC-05) |
| Django admin, `createsuperuser`, `changepassword` | catalog commands; `manage` refuses them (UI-04) |
| `print()`, `rich` in a module, an f-string message | a renderer in `PROJECT_RENDERERS`, texts from i18n (CLI-12, UI-15) |
| a dict as the result, `return None` on failure | a dataclass result; an error that names its cause |
| `datetime.now()` in a use case | `now` handed in by `wiring.py` (`parts.now`) |
| WebSockets, Server-Sent Events, a `StreamingHttpResponse` for progress | polling with `after` and ETag (UI-02) |

## 14. Never

- A function that exists in one way only, or a route, view or endpoint written by hand.
- A verb outside CLI-04 and `OWN`, an alias, `--force`, a forbidden word.
- A use case that imports Django, knows a path or HTTP, prints, or returns something other than its dataclass.
- An exception that leaves an adapter unchanged, a swallowed error, a message that does not say what is wrong.
- Work that may outlast a request inside the request; a job that waits for a person (the one exception: a session of
  the other service that lives only in memory, DAT-10).
- An outgoing call, an upload or a download past the one way of the program.
- A secret on the command line, in a setting, in a log line, a result or an error.
- Changed generated files (`docs/cli.md`, `docs/openapi.json`, `generated.ts`) by hand.

## 15. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-cli.md](references/rules-cli.md) | naming a command, a verb, an option; output, exit codes, confirmation, the shell, the CLI's look |
| [references/rules-server.md](references/rules-server.md) | the API's mapping, versions and pages, the access from outside, Django pages, notifications, uploads and downloads, calls to other services |
| [references/rules-jobs.md](references/rules-jobs.md) | a job, a task, retries, time limits, waiting approvals, schedules |
| [references/guide-commands.md](references/guide-commands.md) | writing a module's commands: domain, use cases, catalog, wiring, renderer, texts, tests, error messages |
| [references/guide-jobs.md](references/guide-jobs.md) | a queued command, a task with items, `JobStart`/`JobEnding`, a waiting approval, a schedulable command |
| [references/guide-outside.md](references/guide-outside.md) | an upload or download purpose, a call to another service or a companion service beside the program, a form with files, a webhook event, a notification |
