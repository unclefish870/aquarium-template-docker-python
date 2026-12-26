# Architecture

## Overview

For developers and agents who change the program: how it is built, with its layers and modules, the ports and
their adapters, the wall between its own data and the user's, the processes of the container, how a call travels
through them, and which tool serves which purpose. The rules behind it are in the Aquarium skills
`aquarium-architecture` (ARC), `aquarium-container` and `aquarium-operations` (CTR) and `aquarium-stack` (STK) in
`.agents/skills/`; this document describes what this program does with them. How the program is installed is in
[installation.md](installation.md), how it is run in [operations.md](operations.md), where its data lives in
[data.md](data.md).

<!-- aquarium:begin template -->
In Aquarium's own repository, a few of the files named here lie below `variants/reef/`: they are what the variant Reef
has for itself ([development.md](development.md#variants)). In a project they are at the place given here.
<!-- aquarium:end template -->

## The Aquarium Principles

The program is built on the Aquarium Principles (ARC-15), and each choice below follows from one of them: **The Glass
Wall** (internal data inside, external data only through the gateways), **One way** (one tool per purpose
and per world of data), **Build on what is there**, **Proven before new**, **Nothing grows unchecked** (every internal
store has a bound, the Regulator fits the program to the machine), **Everything in the image**, **Data is not code**
and **Shown, not claimed**. ARC-15 states each with what follows from it and how it is checked.

Aquarium Core's own parts carry names, used the same way in the code, the logs, `status` and this document: the
**Steward**, the **Watcher**, the **Regulator**, **Aquarium Halo**, the **Aquarium Gateways** and the **Aquarium CLI**.
The process that writes the program's documents is the **Scribe**. <!-- aquarium:variant reef -->
Everything else is a proven package used by its rule of use.

## Layers

The program is a modular monolith with hexagonal layers (ARC-01, ARC-02). Business logic sits in the modules and knows
nothing of Django, SQLite, the file system or HTTP; those come in through ports, which adapters fulfill. One place,
`src/app/bootstrap.py`, knows every part and wires them together; the program's own modules it wires through
`src/app/wiring.py`, which gets the parts it may use as `ProjectParts` (`src/app/project_parts.py`).

```mermaid
flowchart TB
    subgraph entry["Entry points: app.entrypoints"]
        cli["cli, shell"]
        web["web: Django, API, pages"]
        jobs_ep["jobs, schedules"]
    end
    catalog["Command catalog: app.catalog"]
    subgraph module["A module: app.modules.&lt;name&gt;"]
        application["application: use cases, ports"]
        domain["domain: values, rules"]
        adapters["adapters: Django models, files, tools"]
    end
    platform["Platform services: app.platform"]
    kernel["Kernel: app.kernel"]
    bootstrap["Composition root: app.bootstrap"]

    entry --> catalog
    entry --> application
    application --> domain
    adapters -. fulfill the ports of .-> application
    adapters --> platform
    catalog --> kernel
    platform --> kernel
    domain --> kernel
    bootstrap --> entry
    bootstrap --> adapters
```

| Package | Holds | May import |
| --- | --- | --- |
| `app.kernel` | errors, exit codes, events, settings, paths, the requester; the standard library only | the standard library |
| `app.platform` | services every module shares: loading files, settings, logging, i18n, secrets, the writers of `/config`, the databases, Aquarium Halo, the gateways to the outside, the tool runner, notifications, the Regulator | `app.kernel`, third-party libraries |
| `app.modules.<m>.domain` | the module's values and rules, as frozen dataclasses (ARC-07) | `app.kernel` |
| `app.modules.<m>.application` | use cases and the ports they need (`Protocol`, ARC-06) | its own domain, `app.kernel` |
| `app.modules.<m>.adapters` | what fulfills the ports: Django models, files, external programs | its ports and domain, `app.kernel`, `app.platform`, libraries |
| `app.catalog` | every command, defined once (CLI-02) | `app.kernel`, the modules' public interfaces |
| `app.entrypoints.*` | CLI, shell, web and API, the job runner, the schedules' clock | `app.catalog`, `app.kernel`, `app.platform`, what a use case returns |
| `app.bootstrap` | the composition root | everything |

The table is enforced: each line is a contract of import-linter in `pyproject.toml`, checked in the fast gate (ARC-05).
Modules use each other only through the names their `__init__.py` exports (ARC-04), and they are independent of each
other until the plan declares a dependency. Structural tests keep Django and SQLAlchemy in adapters, platform and
entry points (DAT-14), and each tool of a gateway in that gateway (ARC-14).

## Modules

| Module | Purpose | Kind |
| --- | --- | --- |
| `system` | health, status, settings, measurements, the audit log, the tool directory with the system profile | base |
| `accounts` | users, passwords, preferences, and the second factor where the program has one | base |
| `jobs` | the one queue of long-running work, each job in a process of its own, resumable batch work (DAT-10) | base |
| `schedules` | command lines at times given as cron strings, run as jobs (DAT-16) | base |
| `backup` | backup, verify, list, restore and clean-up (BAK) | base |
| `transfer` | every upload and download over HTTP, in pieces and as streams, each for a registered purpose (DAT-01) | base |
| `protection` | originals kept before a job changes files, the undo log, `undo job` (DAT-12) | base |
| `connections` | the services the program calls, with their addresses and secrets, and the webhooks with their deliveries (UI-20) | base |
| `example` | the reference for a business module: domain, use case, port, adapter, fake, contract test, a job, a tool, its own tables | reference, removed in the setup step | <!-- aquarium:block example -->
| `dashboard` | where each account put the tiles of the dashboards, kept with the documents and with the account's preferences | building block | <!-- aquarium:block dashboard -->
| `vault` | what each user signs in with at other services, sealed for this user alone | building block | <!-- aquarium:block user-secrets -->

A program adds its own business modules beside these, each with its own domain, use cases and data (ARC-03). Until
they are built, the modules the plan names are listed here as "planned, not built yet" (PLN).

## Ports and adapters

Ports exist only at the edges of the system: storage, the clock, processes, external programs (ARC-06). Each port has
one adapter for the program and a fake for the tests; a contract test runs the same cases against both (QUA-09).

| Module | Ports | Adapters |
| --- | --- | --- |
| `system` | settings repository and transfer, audit trail, activity, metrics, probes, tool directory | Django models in the core database, JSON settings documents, the program's documents, the machine (`/proc`, cgroups) |
| `accounts` | user store, preference store | Django's users and sessions, preferences as settings of the user |
| `jobs` | queue and job store, output store, processes, capacity, workers, task | Django models, child processes, the container's cgroup |
| `schedules` | schedule store, command lines, cron, owners, runs | Django models; the catalog and the queue through the entry points |
| `backup` | archive store, data source, its own key, running jobs, maintenance | tar archives with a signed manifest, the files of `/config`, the maintenance flag |
| `backup` with `external-db` | external data | the external database's export | <!-- aquarium:block external-db -->
| `transfer` | upload store, exports, the purposes modules register | files on `/config` (unfinished uploads, `outbox/downloads/`) |
| `protection` | undo log, originals | Django models, copies below `/data/originals` |
| `example` | file store, checksummer, exclusion store, fingerprint store, run history, foreign catalog, change guard | the file gateway, `sha256sum` through the tool runner, Django models, SQLAlchemy models | <!-- aquarium:block example -->
| `dashboard` | layout store | the program's documents, one per account | <!-- aquarium:block dashboard -->
| `vault` | user secret store | Django models in the core database, the secrets sealed | <!-- aquarium:block user-secrets -->

An external program opens only local paths, and a file on a WebDAV or SFTP server has none. So a program's file reaches
a tool, and a tool's result reaches its area, only through the file gateway's port `ToolFiles`
(`src/app/platform/gateways/file_gateway/tool_files.py`): a local file is given as it lies there, a remote one as a
private copy in a place of large intermediate data (DAT-08), gone after the call; a result enters its area as one atomic
write once the tool ended well (SEC-02). The use case is the same for every area.

## The Glass Wall

Every piece of data the program keeps or reads is internal or external, and the wall between the two is never crossed
(ARC-14). The program's own data, its state, accounts, settings, jobs, caches, sessions and locks, live in the
**Sanctum** on `/config` and in memory; external data passes only through the **Aquarium Gateways**. Each world of
data has exactly one tool, and nothing reaches its data past that tool:

| World | Side | Tool | Place |
| --- | --- | --- | --- |
| `core.sqlite`, `program.sqlite` | Sanctum | Django's ORM on SQLite with multiwriter, many writers at once | the Django adapters of the modules and the platform | <!-- aquarium:variant reef -->
| the program's documents in `/config/documents/` | Sanctum | TinyDB, read in every process, written only by the Scribe | `variants/reef/src/app/platform/documents.py`, `variants/reef/src/app/platform/document_writer.py` | <!-- aquarium:variant reef -->
| every other file on `/config` | Sanctum | `ConfigFiles`: atomic writes with `fsync` | `src/app/platform/config_files.py` |
| the cache of each process | Sanctum | Aquarium Halo (below): Halo 1, the blade cache | `src/app/platform/cache_blade.py` |
| the cache the processes share | Sanctum | Aquarium Halo (below): Halo 2, the rack cache | `src/app/platform/cache_backend.py` | <!-- aquarium:part rack-cache -->
| the temporary databases of large intermediate data, in `/tmp`, `/config/work/` or `/data/.work/` | Sanctum | SQLite through scratchvfs, Aquarium's extension: a VFS for each place keeps the sort files beside the database and stops every file at the place's line, give or take a MiB for each file that grows at the same time (DAT-08) | `src/app/platform/scratch.py`, `src/native/scratchvfs.c` |
| `/data` and the external folders | gateway | the **file gateway**: fsspec, boltons for atomic writes, pathvalidate for names | `src/app/platform/gateways/file_gateway/` |
| external folders on a file server | gateway | the **file gateway** through the server's connection: webdav4 on the one way out for WebDAV, sshfs and asyncssh for SFTP with the host checked first (STK-06) | `src/app/platform/gateways/file_gateway/remote.py`, `src/app/platform/gateways/file_gateway/webdav.py`, `src/app/platform/gateways/file_gateway/sftp.py` |
| the external database | gateway | the **relational database gateway**: SQLAlchemy, Alembic and the driver of the database | `src/app/platform/gateways/relational_gateway/`, the modules' `adapters/sql_*.py` | <!-- aquarium:block external-db -->
| services outside the program | way out | httpx2, the one way out, with bridges for `requests` and classic `httpx` libraries (UI-20, STK-06) | `src/app/platform/outgoing.py`, `src/app/platform/outgoing_requests.py`, `src/app/platform/outgoing_httpx.py` |
| notifications | way out | Apprise | `src/app/platform/notify.py` |

Modules reach the gateways only through ports, `FileArea` for files and their own ports for a database; their domain
and use cases never see a path or a driver. A new target, another database or another kind of storage, comes only as an
adapter behind its gateway, with its capabilities and the contract tests of that gateway
(`tests/contract/test_file_area_contract.py`, in the image gates also against real servers, and for a database the
relational gateway's in `tests/contract/`). Structural tests check every boundary:
`tests/structure/test_data_worlds.py`, `tests/structure/test_writers.py` and
`tests/structure/test_working_data_paths.py`.

## Processes

One container runs the whole program, as one container per `/config` (CTR-10, CTR-15).
Every process of it writes the databases at the same time through sqlite-multiwriter (DAT-11); <!-- aquarium:variant reef -->
none waits for another to finish its transaction. <!-- aquarium:variant reef -->

```mermaid
flowchart TB
    caller["browser, API client"]
    terminal["command line: docker exec … aquarium &lt;command&gt;"]
    serve["serve (PID 1): instance lock, starts and restarts the children"]
    watcher["Watcher: watches every process, runs the Regulator"]
    steward["the web's Steward: port 8080"]
    web["web-1, web-2 …: Granian with Django, 32 threads each"]
    worker["worker process: job runner, clock of the schedules, upkeep"]
    job["job processes"]
    %% aquarium:begin variant reef
    scribe["Scribe: writes the documents"]
    %% aquarium:end variant reef
    cli_steward["the command line's Steward"]
    db[("core.sqlite, program.sqlite")]

    caller --> steward
    steward --> web
    terminal -. announces .-> cli_steward
    serve --> watcher
    serve --> steward
    serve --> web
    serve --> worker
    %% aquarium:begin variant reef
    serve --> scribe
    %% aquarium:end variant reef
    serve --> cli_steward
    worker --> job
    web <--> db
    worker <--> db
    job <--> db
    terminal <--> db
    watcher -. watches .-> web
    watcher -. watches .-> worker
    watcher -. watches .-> job
```

| Process | Does | Code |
| --- | --- | --- |
| `serve` | PID 1: holds the instance lock on `/config/.instance.lock`, starts the Watcher, lets a short-lived child migrate the databases and make the setup code, then starts the others; restarts a child that crashed with a growing pause and ends after five restarts within ten minutes, so that Docker's restart policy takes over; starts and drains web workers as the Regulator decides; switches the files of a restore. It never loads Django | `src/app/entrypoints/web/serve.py`, `variants/reef/src/app/entrypoints/web/supervisor.py` |
| the **Watcher** | watches every process that opens a database: by `pidfd`, by a look every tenth of a second, by a heartbeat every two seconds and by the marks of the requests; ends a process that froze or a request that runs longer than ten seconds, with its stacks in the log. It runs the Regulator every second and opens no database itself | `src/app/entrypoints/watcher.py`, `src/app/platform/watched.py` |
| the web's **Steward** | the one listener on the published port 8080: takes each request whole (at most 8 MiB), gives it a request ID, sends it to the web worker with the fewest short requests open and holds it while none has a place, first come, first served; sends it again to another worker when one ends in the middle, and continues an answer that flows. It never opens a database | `src/app/entrypoints/web/steward.py` |
| `web-1`, `web-2` … | one Granian with Django per web worker, on a Unix socket of its own, each with up to 32 threads; the Regulator runs between two and one per usable core | `src/app/processes.py` (`web`) |
| the worker process | the job runner, the clock of the schedules, the upkeep of the databases at intervals, and the events of the processes that write no database | `src/app/processes.py` |
| job processes | one per running job, started by the job runner with a lower priority, so that the web stays quick | `src/app/processes.py` (`job`) |
| the **Scribe** | the one writer of the documents: every process sends its changes over a Unix socket, and the Scribe writes each file once for all that wait | `variants/reef/src/app/platform/document_writer.py` | <!-- aquarium:variant reef -->
| the command line's **Steward** | gives every command line, shell line, job and run of a schedule its request ID, so that a command that changes data runs exactly once | `src/app/entrypoints/cli/steward.py` |
| MCP and MCP's Steward | MCP over the network: a Granian on its own socket, and MCP's Steward on port 8081 | `src/app/entrypoints/mcp/` | <!-- aquarium:block external-access -->

**The Steward** makes the end of a web worker invisible to the caller. A request that may change data runs as one
transaction with its answer, which is stored under its request ID (`src/app/platform/once.py`); a request the Steward
sends again finds its answer and gets it as it was, without running twice. When no worker answers for 60 seconds the
caller gets 503 with `Retry-After`; a request that ended a worker twice is a poison request and gets 500.

**The Regulator** fits the program to the machine every second (CTR-16): the capacity regulator
(`variants/reef/src/app/platform/regulator.py`) adds a web worker when requests wait or the places fill, removes one when the load
fits into one fewer, and gives the jobs the cores the web does not use; the memory regulator
(`src/app/platform/memory_regulator.py`) gives every cache its budget, so that the memory used stays between 75 and
80% of the limit. Only when every cache holds its least does the emergency mode follow, in three stages.
The optional cap `JOBS_MAX_PARALLEL` only lowers the most jobs at a time.
A second one, `WEB_MAX_WORKERS`, does the same for the web workers. <!-- aquarium:part worker-limit -->

**A command in a terminal** (`docker exec … aquarium <command>`) is a parent and its child: the parent announces the
command to the command line's Steward and runs it as its child in the same terminal, and starts it again with the same
request ID when the child is killed in the middle. While `serve` does not run, as with `docker compose run --rm app
<command>`, the parent starts a **deputy** for the length of the command: the command line's Steward, the Watcher and
the writer of the documents. A second container on the same `/config` is refused while the first works with the
databases.

The processes share the run folder on the tmpfs `/run/aquarium`: the sockets, the marks of running requests, the state
files of `serve` and the Watcher and the spools of events.
Halo 2, the rack cache, lies there as well. <!-- aquarium:part rack-cache -->
`status`, `health` and `/metrics` read the state files; [operations.md](operations.md) explains what they show.

## Caches: Aquarium Halo

The program's caches are Aquarium Halo (DAT-18). **Halo 1, the blade cache,** lives in each process, shared by its
threads (cachetools).
**Halo 2, the rack cache,** is shared by every process of the container: diskcache on the tmpfs `/run/aquarium/cache`. <!-- aquarium:part rack-cache -->
Each kind of data has exactly one cache, fixed in the code: the settings and the accounts in Halo 1, the last checks of
backups and tools with the kept results among the documents, the other documents in their own query caches, every other
table in SQLite's page cache.
The sessions and the counts of the API calls are in Halo 2, which takes plain JSON and raw numbers only. <!-- aquarium:part rack-cache -->
Nothing is pickled, and a cache is never the only copy: records go to the database at once, and a missing entry is read
anew. Version counters in the database keep every copy current, so that a change in one process counts at once in all.

## Data flow per use case

Every function of the program is a command of the catalog (ARC-13). The CLI, the shell, the HTTP API, the pages of the
Vue app and the schedules all read the same entry, check the same arguments and call the same use case through
`perform` (`entrypoints/application.py`), which writes the audit log for every command that changes data.

**A command that answers at once**, for example `set web.allowed_hosts nas.local`:

```mermaid
sequenceDiagram
    participant U as Terminal or browser
    participant E as Entry point (CLI or API)
    participant C as Catalog
    participant P as perform
    participant UC as Use case
    participant A as Adapter
    U->>E: command line or POST /api/v1/set
    E->>C: find the command, check the arguments
    E->>P: call with way and account
    P->>UC: run
    UC->>A: port: store the value with its version
    A-->>UC: stored
    UC-->>P: result
    P->>P: audit entry (before, after)
    P-->>E: result
    E-->>U: text or JSON, exit code or HTTP status
```

In the browser and the API the request passes the web's Steward first, which gives it its request ID and picks the
web worker; in a terminal the command line's Steward does the same for the command.

**A long-running command**, for example `backup`: the entry point puts a job into the queue and returns it (`202` in
the API); the CLI waits for it and shows its result. The worker process starts the job in a process of its own when the
container has room for it (DAT-10); the job runs the use case through `perform` as well, writes its progress and output
to the core database, and ends with the exit code of the command. Polling with `after` and ETag shows the browser every
change (UI-08).

**A schedule**: the clock in the worker process reads the due schedules every 30 seconds, checks the command line
against the catalog and the owner's rights, and queues it as a job like any other.

**An upload**: the browser sends the file in pieces after the tus protocol to `/api/v1/uploads` (module `transfer`);
the pieces collect on `/config`, and when the file is complete its purpose takes it, for example the backups a restore
reads (DAT-01).

## A new function

A new function of the program is one entry in the catalog and one use case; the CLI, the API and the other ways get it
from there. Step by step:

1. **The use case** in its module, `src/app/modules/<module>/application/use_cases/`, with its ports and, where it
   needs one, an adapter (Ports and adapters, above). It returns a dataclass, which is the command's `--json` result.
2. **The catalog entry** in `src/app/catalog/commands.py`, added to `COMMANDS`: verb and object (`type job`), the
   arguments, the result, the exit codes, the permission level (`read`, `operate`, `admin`), and what the command
   does: `changes_data`, `deletes_data`, `confirm`, `queued` for one that runs as a job, `calls_per_minute` for an
   expensive one.
3. **The wiring** in `src/app/wiring.py`: in the module's `wire_<module>(parts)` the use case under the command's key
   (`parts.actions["dir_invoice"] = ListInvoices(…)`), and its text output in
   `src/app/entrypoints/cli/render_project.py` (`PROJECT_RENDERERS`). Aquarium Core's own commands, such as
   `type job`, are wired in `src/app/bootstrap.py` and rendered in `src/app/entrypoints/cli/render.py`.
4. **The texts** in `config/frontend/i18n/en.json` and every other language: `command.<key>` with `summary`,
   `description` and the arguments, and the messages of its errors.
5. **The generated files:** `scripts/dev scripts/generate_docs.py` writes `docs/cli.md`, `docs/openapi.json` and the
   browser's client `frontend/src/api/generated.ts`.

Without another line of code the command then is:

| Way | How it appears |
| --- | --- |
| CLI and shell | `aquarium type job 7`, with `--json` and `--help` |
| `--help --json` and `/llms.txt` | in the list for scripts and AI agents (CLI-11) |
| HTTP API | `GET /api/v1/type/job?job=7`, in the OpenAPI document; `POST` for a changing command, `202` with a job for a queued one |
| MCP | the tool `type_job` in the profiles that reach its level (MCP-01) | <!-- aquarium:block external-access -->
| Access from outside | callable with a token whose role grants it, unless `inside_only` | <!-- aquarium:block external-access -->
| Schedules | `new schedule … --command "…"` when it is `schedulable` |
| Audit and rights | a changing command is in the audit log; roles grant it by its key |

What stays to build: its place in the web interface where people use it, a view or a button in `frontend/src/` that
calls the generated client (its route in `frontend/src/project/routes.ts`, its address in
`tests/support/project_pages.py`), and the tests on the levels the rules ask for (unit tests of the use case; the catalog's own
tests run for every command anyway). `type job` shows each step: `ShowJob` in
`src/app/modules/jobs/application/use_cases/show_jobs.py`, `TYPE_JOB` in the catalog, its line in `bootstrap.py`,
`render_job` in `render_jobs.py`, and the texts `command.type_job`.

## The interface

The web interface is one Vue app, `/app/`, built by Vite into hashed files that the image serves (UI-05, UI-10). It
reads and changes everything through the HTTP API with the generated client (`frontend/src/api/generated.ts`, UI-18).
Three small Vue islands of their own bundle serve the setup, the sign-in and the signed-out page; Django renders only
these frames and the error and maintenance pages (UI-03).

| Folder of `frontend/src/` | Holds |
| --- | --- |
| `api/` | the generated client and the one HTTP function under it |
| `app/` | the app's frame, router, the base views (`views/`), the command palette, connection and new versions, signals |
| `components/` | the template's own components on Tabler's parts |
| one folder per module of the program | the module's views, components and composable, like `connections/` |
| `pages/` | the script of the Django error and maintenance pages |
| `charts/`, `logview/`, `transfer/` | charts, the log view, uploads and downloads |
| `islands/` | the setup, sign-in and signed-out pages |
| `styles/` | Tabler's Sass, the tokens of `ui.json` and the modern layer |
| `workbench/` | the style guide, only in a development build (UI-12) |
| one folder per building block | the block's part of the interface, removed with it |

## Base and building blocks

Everything the template ships is either **base**, always present, or a **building block**, shipped and tested and
removed when the program does not use it (STK-02, BLK-02). A building block is chosen in one of two ways: it is
**asked** for in every planning, or it is kept **by need** of the interface concept. `config/build/blocks.toml` lists
every block with its files, packages and the one sentence it is explained with; the setup step removes a block with
all of that (SET-03), and a structural test assigns every file of the repository to exactly one owner.

| Block | Kind | What it is |
| --- | --- | --- |
| `two-factor` | asked | sign-in with a second factor: a code from an authenticator app, with recovery codes | <!-- aquarium:block two-factor -->
| `backup-encryption` | asked | backups are encrypted with a password, so that nobody else can read them | <!-- aquarium:block backup-encryption -->
| `external-access` | asked (question `external_access`) | other programs reach the program from outside: the external API with access tokens, MCP for AI agents and the API reference | <!-- aquarium:block external-access -->
| `installable-app` | asked | the program can be installed from the browser like an app, with its own icon and window | <!-- aquarium:block installable-app -->
| `feedback` | asked | a tone, a spoken sentence or a notification of the system when one of the user's jobs has ended | <!-- aquarium:block feedback -->
| `external-db` | asked (question `working_data`) | the program keeps working data in an external database | <!-- aquarium:block external-db -->
| `sortable` | by need | a list the user reorders by dragging or with the keyboard | <!-- aquarium:block sortable -->
| `dashboard` | by need | a view whose tiles the user arranges and resizes | <!-- aquarium:block dashboard -->
| `panes` | by need | two resizable panes side by side, such as a list and its details | <!-- aquarium:block panes -->
| `user-secrets` | by need | each user stores what they sign in with at another service, and the program uses it only for them | <!-- aquarium:block user-secrets -->
| `example`, `example-db` | reference | the reference business module and its table in the external database; no choice, removed in the setup step | <!-- aquarium:block example -->

## Calls to other services

Every call to another service goes through `src/app/platform/outgoing.py` (UI-20). The adapter of a need gets its
caller from `src/app/wiring.py`, asked at each use so that a changed address or secret applies at once:
`lambda: caller_of(parts.connections.reach("shop", need="shop"))` (`caller_of` in
`src/app/modules/connections/adapters/http_outside.py`).

- **`Outgoing.call`** for ordinary API calls up to 10 MiB (`BUFFER_BYTES`), buffered with a whole-answer deadline;
  inside a web or MCP request 3 s to connect and 8 s in all, its tries included (`outgoing_request_too_long`).
- **`Outgoing.stream`** for large downloads and uploads (above 10 MiB in jobs and CLI; refused in web and MCP workers
  with `outgoing_stream_in_request`). A job streams a large download straight into the file gateway without buffering it
  in memory: `with caller.stream("GET", "archive") as answer: area.write("archive.bin", answer.chunks())`
  (`FileArea.write` writes atomically via a `.part` file, checks the disk reserve and renames on completion).
- **`Multipart`** for a form of fields and files (`multipart/form-data`), as many services take documents: it reads
  its files as it is sent, so `stream(..., content=form, headers=form.headers)` sends a large one piece by piece and
  tries it again when every file can seek; `call(..., content=form.to_bytes(), headers=form.headers)` sends a small one.
- **`Outgoing.relay` and the three library bridges (STK-06)** for protocol or SDK libraries with their own HTTP client:
  - `httpx2_transport(caller)` / `httpx2_async_transport(caller)` (`src/app/platform/outgoing.py`) for `httpx2` clients;
  - `RequestsAdapter(caller)` (`src/app/platform/outgoing_requests.py`) mounted on `"https://"` and `"http://"` of a
    library's `requests.Session` (for example a protocol library whose connection keeps it as
    `client.connection.session`: mount the adapter there before sending messages);
  - `HttpxTransport(caller)` / `AsyncHttpxTransport(caller)` (`src/app/platform/outgoing_httpx.py`, imported only by
    module adapters whose library brings classic `httpx` into the image; with `httpx`, client `verify`, `cert` and
    `proxy` options do not take effect when a custom `transport=` is set, so `Outgoing`'s checks always apply).

### Companion services

A companion service is a container of another vendor that runs beside the program and offers a service through its
API: Gotenberg turns HTML and office documents into PDF, Apache Tika reads the text of documents, Ollama runs a language
model. The program calls it as a connection of a need, through `outgoing`, and never manages it; it is no building
block and no gateway. Its Compose file `compose.<service>.yaml` comes from the template in the skill `aquarium-main`
(`assets/templates/compose.companion.yaml`): a profile of its own, the image pinned by digest and named again in
`config/build/targets.toml`, read-only without privileges, no published port, a network without a way out, and a
health check the program waits for without needing it (`tests/structure/test_companions.py` holds every such file to
that). Its data is not the program's and stays out of the program's backup.

With Gotenberg as the example (tried with 8.40.0, Chromium and LibreOffice): its image in
`config/build/targets.toml`, the same as in `compose.gotenberg.yaml`, the need in `config/backend/app_config.yaml`
and the adapter of the module:

```toml
[gotenberg]
# The Gotenberg of compose.gotenberg.yaml by digest (CTR-02); not mirrored, Docker takes it from its vendor.
image = "gotenberg/gotenberg"
version = "8.40.0"
index_digest = "sha256:53073e798c8ef39ea2187e44cb67bab77894ea2509100b94c4fe3b461f7b2996"
```

```yaml
connections:
  needs:
    pdf: {purpose: "turns the letters into PDF", auth: [none], probe: "health"}
```

```python
class PdfRenderer:
    """Adapter: HTML into PDF through Gotenberg (need `pdf`)."""

    def __init__(self, caller: Callable[[], Outgoing]) -> None:
        self._caller = caller

    def render(self, html: bytes) -> bytes:
        form = Multipart(files=[FilePart("files", "index.html", html, "text/html")])
        answer = self._caller().call(
            "POST", "forms/chromium/convert/html", content=form.to_bytes(), headers=form.headers
        )
        return answer.body
```

The administrator sets the connection's address to `http://gotenberg:3000/`, the service's name in the network of the
companions (`localhost` is the program's own container). Rendering may take long: the command that renders is a job,
and the connection's time limit may go up to 600 seconds.

## Purpose table

The package gives one tool per purpose, each with its rule of use (STK-01). The full table, with the tool, the rule of
use, what it is not for and its kind, is STK-02 in `.agents/skills/aquarium-stack/references/rules-stack.md`; this
program uses it as it is.

A tool this program adds for a purpose the package does not cover (STK-06) gets an ADR (DOC-03) and a row here,
so that the next agent uses it the same way:

| Purpose | Tool | Rule of use / not for | ADR |
| --- | --- | --- | --- |
| – | – | no additions yet | – |

## See also

- [data.md](data.md): the databases, their tables and migrations.
- [security.md](security.md): the threat model, input by input, with code and tests.
- [build.md](build.md): how the image is built and checked.
- [api.md](api.md): the HTTP API on top of the use cases.
- [README.md](README.md): every document with one sentence.
