# Architecture

How the program is built: its layers and modules, the ports and their adapters, the processes of the container, how a
call travels through them, and which tool serves which purpose. The rules behind it are in
`.agents/skills/aquarium/references/architecture.md` (ARC) and `stack.md` (STK); this document describes what this
program does with them.

## Layers

The program is a modular monolith with hexagonal layers (ARC-01, ARC-02). Business logic sits in the modules and knows
nothing of Django, SQLite, the file system or HTTP; those come in through ports, which adapters fulfil. One place,
`src/app/bootstrap.py`, knows every part and wires them together.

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
    adapters -. fulfil the ports of .-> application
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
| `app.platform` | services every module shares: loading files, settings, logging, i18n, secrets, the one writer of `/config`, the gateways to the outside, the tool runner, notifications, capacity | `app.kernel`, third-party libraries |
| `app.modules.<m>.domain` | the module's values and rules, as frozen dataclasses (ARC-07) | `app.kernel` |
| `app.modules.<m>.application` | use cases and the ports they need (`Protocol`, ARC-06) | its own domain, `app.kernel` |
| `app.modules.<m>.adapters` | what fulfils the ports: Django models, files, external programs | its ports and domain, `app.kernel`, `app.platform`, libraries |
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
| `example` | the reference for a business module: domain, use case, port, adapter, fake, contract test, a job, a tool, own tables | reference, removed in the setup step | <!-- aquarium:block example -->

A program adds its own business modules beside these, each with its own domain, use cases and data (ARC-03). Until
they are built, the modules the plan names are listed here as "planned, not built yet" (PLN).

## Ports and adapters

Ports exist only at the edges of the system: storage, the clock, processes, external programs (ARC-06). Each port has
one adapter for the program and a fake for the tests; a contract test runs the same cases against both (QUA-09).

| Module | Ports | Adapters |
| --- | --- | --- |
| `system` | settings repository and transfer, audit trail, activity, metrics, probes, tool directory | Django models in the core database, JSON settings documents, the machine (`/proc`, cgroups), TinyDB |
| `accounts` | user store, preference store | Django's users and sessions, preferences as settings of the user |
| `jobs` | queue and job store, output store, processes, capacity, workers, task | Django models, child processes, the container's cgroup |
| `schedules` | schedule store, command lines, cron, owners, runs | Django models; the catalog and the queue through the entry points |
| `backup` | archive store, data source, own key, running jobs, maintenance | tar archives with a signed manifest, the files of `/config`, the maintenance flag |
| `backup` with `external-db` | external data | the external database's export | <!-- aquarium:block external-db -->
| `transfer` | upload store, exports, the purposes modules register | files on `/config` (unfinished uploads, `outbox/downloads/`) |
| `protection` | undo log, originals | Django models, copies below `/data/originals` |
| `example` | file store, checksummer, exclusion store, run history, foreign catalogue, change guard | the file gateway, `sha256sum` through the tool runner, Django models, SQLAlchemy models | <!-- aquarium:block example -->

Inside, `/config` has one writer, `ConfigFiles` (`platform/config_files.py`). Gateways reach outside the container
(ARC-14): the **file gateway** (`platform/gateways/file_gateway/`) for `/data` and the external folders.
<!-- aquarium:begin block external-db -->
The **relational database gateway** (`platform/gateways/relational_gateway/`) reaches the external database.
<!-- aquarium:end block external-db -->

## Processes

One container runs the whole program (UI-02, CTR-15).

```mermaid
flowchart TB
    serve["serve (PID 1): supervisor, instance lock, memory emergency mode"]
    prepare["prepare: migrates the core database, makes the setup code, ends"]
    granian["Granian: 2 to 4 web workers, up to 32 threads each, Django"]
    worker["worker process: job executor, clock of the schedules, upkeep"]
    job1["job process"]
    job2["job process"]
    db[("core.sqlite, program.sqlite")]

    serve --> prepare
    serve --> granian
    serve --> worker
    worker --> job1
    worker --> job2
    granian <--> db
    worker <--> db
    job1 <--> db
    job2 <--> db
```

The processes talk through the database, the cache they share in `/tmp` (sessions, counters) and the state file of
`serve`: a web worker puts a job into the queue, the worker process starts it in a process of its own, and the web
reads its state and output back. `serve` itself never loads Django; it measures
the cores and the memory, restarts a child that ended with a growing pause, and stops after too many restarts, so that
Docker's restart policy takes over. Every command in a terminal (`docker exec … <program> <command>`) is a process of
its own that builds the program the same way and uses the same databases.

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
3. **The wiring** in `src/app/bootstrap.py`: the use case under the command's key (`"type_job": ShowJob(…)`), and its
   text output in `src/app/entrypoints/cli/render.py` (`RENDERERS`).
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
calls the generated client, and the tests on the levels the rules ask for (unit tests of the use case; the catalog's own
tests run for every command anyway). `type job` shows each step: `ShowJob` in `src/app/modules/jobs/application/use_cases/show_jobs.py`,
`TYPE_JOB` in the catalog, its line in `bootstrap.py`, `render_job` in `render_jobs.py`, and the texts
`command.type_job`.

## The interface

The web interface is one Vue app, `/app/`, built by Vite into hashed files that the image serves (UI-05, UI-10). It
reads and changes everything through the HTTP API with the generated client (`frontend/src/api/generated.ts`, UI-18).
Three small Vue islands of their own bundle serve the setup, the sign-in and the signed-out page; Django renders only
these frames and the error and maintenance pages (UI-03).

| Folder of `frontend/src/` | Holds |
| --- | --- |
| `api/` | the generated client and the one HTTP function under it |
| `app/` | the app's frame, router, views, the command palette, connection and new versions, signals |
| `components/` | the template's own components on Tabler's parts |
| `pages/` | the views of the router |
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
| `external-db` | asked (question `working_data`) | the program keeps working data in an external database (PostgreSQL) | <!-- aquarium:block external-db -->
| `sortable` | by need | a list whose order the user decides, by dragging or with the keyboard | <!-- aquarium:block sortable -->
| `dashboard` | by need | a view whose tiles the user arranges and resizes | <!-- aquarium:block dashboard -->
| `panes` | by need | two areas side by side whose sizes the user changes, such as a list and its details | <!-- aquarium:block panes -->
| `example`, `example-db` | reference | the reference business module and its table in the external database; no choice, removed in the setup step | <!-- aquarium:block example -->

## Purpose table

The package gives one tool per purpose, each with its rule of use (STK-01). The full table, with the tool, the rule of
use, what it is not for and its kind, is STK-02 in `.agents/skills/aquarium/references/stack.md`; this program uses it
as it is.

A tool this program adds for a purpose the package does not cover (STK-06) gets an ADR (DOC-03) and a row here,
so that the next agent uses it the same way:

| Purpose | Tool | Rule of use / not for | ADR |
| --- | --- | --- | --- |
| – | – | no additions yet | – |
