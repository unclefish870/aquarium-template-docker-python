# Architecture (ARC)

The shape of every Aquarium program: a modular monolith of business modules, each built in hexagonal layers, wired
together in one composition root, with dependency rules that are checked, not just intended. Load this file when
writing the plan (module cut) and throughout the build.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## ARC-01 Hexagonal architecture with a composition root

**Rule.** Inside every business module the code is split into layers:

```text
domain/        models, rules, errors       pure Python, no I/O
application/   use_cases/ + ports/         use cases and the Protocols they need
adapters/      persistence/ tools/ ...     implement the ports
```

The driving side is shared by all modules: `entrypoints/` (CLI, shell, web, MCP) call use cases through the catalog
and stay thin (ARC-13). The driven side reaches data only through the writer of `/config` and the two gateways (ARC-14).
`bootstrap.py` is the composition root: it builds `Settings` and `AppPaths`, creates the adapters, wires them into the
use cases and hands the result to the entry point. The program's own modules it wires through `src/app/wiring.py`, a
file of the project: `bootstrap.py` hands each `wire_<module>` function the `ProjectParts` (`src/app/project_parts.py`),
the registers a module adds to and the parts of Aquarium Core it uses, so a new module never changes a file of Aquarium
Core (QUA-14). Only these two know every part.

The program runs in several processes (UI-02, CTR-15). No state that must hold for all users lives in a process's
memory: sessions, sign-in protection, events, the queue, schedules and settings are in the database, which is the
shared state of all processes. Module-level mutable state in `entrypoints/` and `modules/` is allowed only for caches
of data that can be read again, each with its reason recorded in the structural test (QUA-13).

**Why.** Business logic that does not know where its data comes from can be tested without I/O, reused by every
interface and kept stable while tools, storage and frameworks change around it.

**Rejected alternatives.** "Framework-centered layout (Django apps own the logic)": the logic would
be tied to one interface, and CLI–web parity (CLI-01) would need duplicate code. "A service locator or global registry
instead of a composition root": it hides dependencies and couples tests. "State in memory with one process": the
program would lose the protection of several processes and could never grow beyond one.

---

## ARC-02 Modular monolith: business modules with their own layers

**Rule.** The program consists of business modules under `src/app/modules/<name>/`, each with its own `domain/`,
`application/` and `adapters/`. They share the entry points, the kernel and the platform services (ARC-12). It is one
program, one image and one process model; there is no plugin system.

**Why.** Larger programs need boundaries that keep one business area from leaking into another. Modules give these
boundaries without the operational cost of separate services.

**Rejected alternatives.** "One hexagon for the whole program": in larger programs `domain/` becomes a grab bag with
hidden couplings. "Microservices": network calls, separate deployments and distributed failure modes are not justified
for programs that run as one container on a NAS. "A plugin system": a speculative extension point (PRI-11).

---

## ARC-03 Cutting modules: one business area, its own use cases and data

**Rule.** A module is a business area with its own use cases and its own data, for example `import`, `library`,
`backup`, `jobs`. It is never a technical category such as `utils`, `models`, `database` or `services`. The module cut
is part of the plan (PLN-10) and changes only through a plan change.

**Why.** Technical categories cut across every feature; any change touches all of them. A business cut keeps a change
to one feature inside one module.

**Rejected alternatives.** "Cut by technical layer": that is what the layers inside each module are for. "Cut later,
when the program has grown": cutting a grown program means moving code that every test depends on.

**Applies when.** Planning; every new feature that does not fit an existing module.

---

## ARC-04 Module boundaries: public interface only, acyclic dependencies

**Rule.** Other modules use a module only through its public interface: the package root `app.modules.<name>` (its
`__init__.py`), which exports the use cases and domain types other modules may use. Nobody imports another module's
`domain`, `application` or `adapters` directly. Dependencies between modules are declared in the plan and in the
import-linter contracts, and they are acyclic.

**Why.** A small public interface lets a module change its inside freely. Cycles make two modules effectively one,
without the benefits of either.

**Rejected alternatives.** "Allow imports of anything that is convenient": boundaries erode one import at a time, and
nobody notices until a change breaks a distant module.

---

## ARC-05 Dependency rules enforced by import-linter

**Rule.** The dependency rules are contracts in `pyproject.toml`, checked by import-linter in the fast gate:

| Package | May import |
| --- | --- |
| `app.kernel` | the standard library |
| `app.platform` | `app.kernel`, third-party libraries for its services |
| `app.modules.<m>.domain` | the standard library, `app.kernel` |
| `app.modules.<m>.application` | its own `domain`, `app.kernel`, the public interface of declared modules |
| `app.modules.<m>.adapters` | its own `application.ports` and `domain`, `app.kernel`, `app.platform`, third-party libraries |
| `app.catalog` | `app.kernel`, the public interfaces of the modules |
| `app.entrypoints.*` | `app.catalog`, `app.kernel`, `app.platform`, from the public interfaces of the modules only what a use case returns (ARC-13) |
| `app.bootstrap` | everything |
| `app.wiring`, `app.project_parts` | everything but `app.bootstrap` and `app.entrypoints` |

Each building block brings its own contracts (BLK-03). Structural tests keep Django and SQLAlchemy in the adapters,
the platform and the entry points (DAT-14), and each tool of the gateways in its gateway (ARC-14). A contract is never
weakened to make a gate green (AUT-08).

**Why.** Rules that are only written down are broken under time pressure. A red gate is not.

**Rejected alternatives.** "Code review catches violations": reviewers miss indirect imports; import-linter does not.

---

## ARC-06 Ports as `Protocol`, only at system boundaries; the program's standard language, translated in the adapter

**Rule.** Ports are `typing.Protocol` classes in `application/ports/`. They exist only at system boundaries: external
tools, packages that do a task for the program, storage, file system, clock, network, notification services. The use
cases never know a concrete tool, database or library.

**The program's standard language.** The business code speaks only its own language through its ports: standardized
commands and values ("set field X to value Y", "read the metadata of this file"), in the program's own terms.
Everything that belongs to a tool or package stays in its adapter: its name, options, syntax, call order, output
format, error texts and quirks. The adapter (wrapper, translator, connector) translates in both directions.

1. **One adapter per tool and per package**, also when there is only one: each external program, each library that
   does a task for a module (an EXIF reader, a PDF generator, a weather protocol), each service behind its port.
2. **Translation tables are data.** Where standard terms map to the tool's terms (field names, codes, units, options),
   the table is rows in the reference database (DAT-15, DAT-09), read by the adapter through its store; never a
   `dict` in the adapter.
3. **One contract test per port** runs against every adapter and the fake (QUA-09): each must give the same result.
4. **Choosing the tool** is a setting (`auto` or a named tool) together with the tool directory (SEC-02); which tool
   serves which case is the program's logic, not a rule of the template.
5. **A new tool** means a new adapter, its rows in the translation tables and a green contract test; the business code
   does not change.

The rules fix the structure, never the program's business language: which terms the standard language uses is the
program's matter (field names exactly as the EXIF, IPTC or XMP standard names them are allowed and often right), and
so is whether a translation table is needed at all.

**Why.** Boundaries are where tests need fakes and where implementations change. Inside the core, an extra interface
only adds indirection (PRI-11). A business code that speaks each tool's language grows a variant for every tool and
breaks with every tool update; with one standard language and one translator per tool, a tool is replaced, added or
updated in one place, and the contract test proves that nothing above it noticed.

**Rejected alternatives.** "Abstract base classes": `Protocol` needs no inheritance, so fakes in tests stay simple.
"An interface for every class": indirection without a second implementation. "Call the library where it is needed,
it has a good API": its types, errors and terms spread through the business code, and the next tool means a rewrite.
"Mapping tables in the adapter's code": they are facts, which live in the database (DAT-15).

---

## ARC-07 Domain models as frozen, slotted dataclasses

**Rule.** Domain models are `@dataclass(frozen=True, slots=True)`. Changes produce new instances
(`dataclasses.replace`).

**Why.** Immutable values can be passed between threads, processes and layers without defensive copies, and they make
accidental shared state impossible.

**Rejected alternatives.** "Pydantic models in the domain": a third-party dependency in the innermost layer, and
validation belongs at the boundaries. "Mutable classes": shared mutable state is the most common source of bugs in
concurrent batch work.

**Applies when.** Domain models in every module.

---

## ARC-08 One canonical pattern per concept; the template code is the reference

**Rule.** For every recurring concept there is exactly one pattern, and the template code is its reference: tool
adapter (call, timeout, error translation), call of another service (UI-20), repository, config loader, catalog
command, API endpoint, Django view, Vue component, job processing, logging setup, progress display, migration. New code follows the reference. `docs/patterns.md` contains
only the project's own patterns. If a second, different variant appears, a rule is missing; in a review it is a
finding.

**Why.** Pattern drift (five ways to call a tool, three ways to load a file) makes code expensive to read and to
change. A working reference in the repository is followed more reliably than a description.

**Rejected alternatives.** "Describe the patterns in prose": descriptions are interpreted; code is copied. "Let each
module find its own style": every agent session would invent another one.

---

## ARC-09 Error hierarchy; adapters translate foreign exceptions

**Rule.** All errors of the program derive from one hierarchy in `app.kernel`:

```text
AppError
├── DomainError
├── ConfigError
├── SettingsError
└── AdapterError             # temporary: a job with retries is tried again
    ├── RefusedError         # would be refused again: no retry
    ├── ToolNotFoundError
    └── ToolExecutionError   # return code + stderr
```

Projects extend it below these classes. Adapters translate foreign exceptions (for example `CalledProcessError`,
`sqlite3.Error`, Django's database errors through `platform/orm.py`) into their own. The core never sees a
tool-specific exception.

**Why.** Entry points can then map every error to a message and an exit code in one place, and use cases are
independent of the libraries behind the adapters.

**Rejected alternatives.** "Let library exceptions propagate": the core would depend on every library, and the entry
points would need to know them all.

---

## ARC-10 Errors at the entry point: message, error ID, exit code

**Rule.** At the entry point an `AppError` becomes an understandable message (texts from i18n) and a defined exit code
(ARC-11). Anything unexpected is logged with its traceback and an error ID (LOG-05); the message names the error ID
and where to find the log: `docker logs <container>`, or `/config/logs/` if file logging is enabled (LOG-08).

**Why.** Users need to know what went wrong and what to do; support needs the traceback. The error ID connects the two
without showing a traceback to the user.

**Rejected alternatives.** "Show the traceback": unreadable for users and possibly revealing internals. "Catch
everything and print a generic message": the cause is lost.

**Applies when.** Every entry point.

---

## ARC-11 Fixed exit codes

**Rule.** Exit codes are one `Enum` in `app.kernel`, documented in `docs/operations.md`:

| Code | Meaning |
| --- | --- |
| 0 | success |
| 1 | unexpected error; for `health`: unhealthy |
| 2 | wrong invocation, or a confirmation was needed without a terminal and without `--yes` (CLI-07) |
| 3 | configuration or settings error |
| 4 | error of an external tool or another system boundary (adapter error, for example the file system) |
| 5 | invalid input data |
| 6 | data version not supported (for example a backup or database from a newer program version, BAK) |
| 7 | blocked: the operation cannot run now (for example a restore while jobs are running, maintenance mode) |
| 130 | aborted by the user (Ctrl+C, SIGINT) |

Projects add their own codes from 10 upwards only.

**Why.** Scripts, schedulers and container health checks act on exit codes. Fixed codes make every Aquarium program
automatable in the same way.

**Rejected alternatives.** "0 and 1 only": a script cannot tell a typo from a broken tool. "Free codes per project":
every program would need its own handling.

---

## ARC-12 Repository layout

**Rule.** Every project has this layout (building blocks add or remove their parts):

```text
src/app/
  bootstrap.py              composition root of Aquarium Core
  project_parts.py          what bootstrap.py hands the project's wiring
  wiring.py                 the project's wiring of its own modules (a file of the project, QUA-14)
  __main__.py  processes.py  stewards.py  scribing.py  watching.py
                            the entries of the processes, part of the composition root (CTR-15)
  kernel/                   errors, exit codes, log events, Settings, AppPaths
  platform/                 config loaders, logging, i18n, secrets reader, system services, the writer of /config,
                            the gateways (gateways/: file_gateway/ and relational_gateway/, ARC-14)
  catalog/                  command catalog (CLI-02)
  entrypoints/              cli/ shell/ web/ (Django, API, serve) mcp/
  modules/<name>/           domain/ application/ adapters/
config/
  build/                    targets.toml, blocks.toml
  backend/                  app_config.yaml, logging.yaml
  frontend/                 ui.json, i18n/
  settings/                 settings.xml, settings.xsd (FMT-07)
reference/
  seed/                     reference data as CSV; the reference database is built from it
frontend/                   the Vue app: sources, Sass, generated client and schemas, build helpers (UI-05, UI-10)
deploy/                     the files for the deployment targets, written in the setup step (CTR-12)
docs/                       program documentation (DOC-03), adr/
records/                    project records (DOC-02), never in the image
playground/                 only while variants are compared (PLN-20), never in the image
chat/                       chat package: core instruction, guide and generated knowledge files (DOC-13)
scripts/                    dev, gates, prune, update_toolchain, mirror_images, update_standards, generators,
                            vue.py
tests/                      unit/ contract/ integration/ e2e/ structure/ browser/ fakes/ support/ steady/
.agents/skills/aquarium-*/  the Aquarium skills with the rule set
.github/  .devcontainer/  Dockerfile  compose.yaml  compose.dev.yaml  .dockerignore
pyproject.toml  uv.lock  cliff.toml
AGENTS.md  README.md  LICENSE  SECURITY.md  CHANGELOG.md  THIRD_PARTY_NOTICES.md
```

`AppPaths` knows the fixed program paths `/app` (program, read-only), `/config`, `/data` (working data, and the
backups in `/data/backups`) and `/run/secrets` (CTR-13).

**Why.** A fixed layout lets every agent find everything without searching, and lets tests and scripts rely on paths.

**Rejected alternatives.** "Flat `src/app/` with modules at the top level": kernel, platform and business modules
would mix. "Configurable program paths": every tool and test would need to read them first; the user chooses what is
mounted at `/data`, not the path (CTR-13).

---

## ARC-13 Entry points are thin; program functions come through the catalog

**Rule.** An entry point (Django view, API handler, CLI, shell, MCP tool, job, schedule) does four things: it takes the
input, calls a use case through the catalog, shows the result and translates errors (ARC-10). Everything else is the
module's: the business checks in the domain, the work in the use case (`application/use_cases/`, the name stays "use
case", there is no `services.py`, ARC-08). Django forms and serializers check only the form of the input; templates and
Vue pages call no logic, they show what the use case returned.

A program function is always a use case and a catalog command (CLI-02), never a route or a view of its own: `urls.py`
makes one address per catalog command (UI-18), and the CLI, the HTTP API and MCP follow from the same entry, so the
interfaces stay equal (CLI-01). Every call goes through `perform` (`Site.call`, `call_command`), which writes the audit
log (LOG-14). Structural tests (`tests/structure/test_entry_points.py`, each with its counterproof) enforce it:

| Check | What it refuses |
| --- | --- |
| Fixed routes | any route besides the template's and the catalog's, and URL configurations elsewhere |
| Only results from modules | importing a use case, a store or a function from a module: entry points take dataclasses, enums, errors, protocols and constants |
| Calls through `perform` | `app.actions` outside the one function of each call path, also kept in a variable first |
| Fixed web parts | any field of `WebParts` besides the template's |
| No parsing or calculating | `csv`, `decimal`, `fractions`, `statistics`, `sqlalchemy` and the libraries the project adds under `[tool.app.entry_points]` in `pyproject.toml` |

The template names its exceptions in the tests, each with its reason. Imported from their module: uploads and
downloads in pieces (module `transfer`), the job process and the clock (module `jobs`). Handed in by `bootstrap.py` as
the fixed fields of `WebParts`: the sign-in (Django's session, the second factor, the password confirmation, whether an
account exists) and the process infrastructure (clock, upkeep, metrics, call limit). A program adds none, neither an
import nor a field; the library the program parses with goes into the list of forbidden imports. `re`, `json` and `math` stay allowed for the
form of input and output, never for the program's own work.

**Why.** Logic in a view is bound to one interface: the CLI, the API and MCP lack it, its tests need a browser, and the
next variant of the program (other pages, a worker, another interface) has to write it again. A use case behind the
catalog is reached by every interface at once and tested without any.

**Rejected alternatives.** "Stricter complexity limits for the entry points": they warn late and are dodged with helper
functions in the same file; a function that has no route cannot hold logic at all. "A `services.py` beside the views":
a second pattern for the use case (ARC-08). "Write the rule down and trust the review": an agent under time pressure
puts the parser where the request arrives.

---

## ARC-14 The Glass Wall: the Sanctum inside, the gateways outside

**Rule.** Every piece of data the program keeps or reads is internal or external, and The Glass Wall between the two
is never crossed. Internal data (the program's state, accounts, settings, jobs, caches, sessions, locks, coordination)
live in the **Sanctum**; external data (the working data on `/data`, the external paths, an external database) pass
only through the **Aquarium Gateways**. Internal data never goes through a gateway, and external data never into the
Sanctum (DAT-01). Each world of data has exactly one tool, and nothing reaches its data past that tool:

| World | Side | Tool | Place |
| --- | --- | --- | --- |
| `core.sqlite`, `program.sqlite` | Sanctum | Django's ORM on SQLite with multiwriter (DAT-11, DAT-14) | the Django adapters of the modules and the platform |
| the program's documents | Sanctum | TinyDB with smartcache, written by the Aquarium Scribe (DAT-07) | `platform/documents.py`, `platform/scribe.py` |
| every other file on `/config` | Sanctum | `ConfigFiles` | `platform/config_files.py` |
| the caches | Sanctum | Aquarium Halo: Halo 1, the blade cache, and Halo 2, the rack cache (DAT-18) | `platform/cache_blade.py`, `platform/cache_backend.py` |
| files on `/data` and the external paths | gateway | the file gateway: fsspec, boltons (atomic writes), pathvalidate (names); webdav4, sshfs and asyncssh for a remote area | `platform/gateways/file_gateway/` |
| an external relational database | gateway | the relational database gateway: SQLAlchemy, Alembic, psycopg, PyMySQL (block `external-db`) | `platform/gateways/relational_gateway/`, the modules' `adapters/sql_*.py` |
| services outside the program | way out | httpx2, the one way out, with bridges for `requests` and classic `httpx` libraries (UI-20, STK-06) | `platform/outgoing.py`, `platform/outgoing_requests.py`, `platform/outgoing_httpx.py` |
| notifications | way out | Apprise (UI-16) | `platform/notify.py` |

**The Gateway Rule.** Every access to external data goes through the gateway of its world. A new target, another
database or another kind of storage, comes only as an adapter behind its gateway: a dialect and its driver behind
SQLAlchemy, an area behind the port `FileArea`. There is never a direct path, a fast path, a special case or a fallback
beside a gateway, neither for speed nor to save work. Local storage (`/data` and mounted shares) is the file gateway's
own adapter (fsspec to list, boltons to write atomically, a walk that never follows a link); every remote target is an
fsspec backend behind the same port (WebDAV and SFTP in `remote.py`, `webdav.py`, `sftp.py`). An external program gets
the files of any area, and gives its results back, only through the gateway's port `ToolFiles` (SEC-02). A tool is built around, not into (a change inside only as the controlled exception of STK-08): subclasses and
wrappers are fine; a private
part of a package only with its version pinned exactly and a test that turns red with another version; code is copied
only from a small helper package that has no wheel, never from the tool of a data world.

Modules reach the gateways only through ports: `FileArea` (`app.kernel.files`) for files, their own ports for the
database (ARC-06); `domain/` and `application/` never see a path or a driver. The guarantees are the ports', not the
libraries': atomic writes with `fsync` of the file and the folder, never following a symbolic link, paths relative to
the area (no absolute path, no `..`, names checked), the checksum of what was written, retries with `stamina` on the way
out. Every place where the program keeps something is an entry of the data map, `config/build/data_map.toml` (DAT-17);
a new place is added there first.

**Adding a target.** The template supports what DAT-01 (storage) and DAT-13 (databases) name. A program that needs
another target (`further_targets`, PLN-05) gets it as an adapter, in this order: the driver or fsspec backend chosen
by its license (LIC-02) and the package rules (STK-06); the adapter behind the gateway, with nothing outside the
gateway changed; its capabilities (`StorageCapabilities` in `app.kernel.files`, `DatabaseCapabilities` in
`app.kernel.databases`) stated as the target has them, and every behavior that differs follows the capabilities,
never the name of the target; the contract tests (`tests/contract/test_file_area_contract.py`,
`tests/contract/test_relational_gateway_contract.py`) green with the new target as one more case of their fixture;
the data map and `docs/data.md`. A target that cannot be mapped correctly behind its gateway is not built: the agent
says why (STK-06) and asks the user, instead of building a way around.

Structural tests check each boundary: each world's packages are imported only in its place, every storage target is
an area of the file gateway, every external database a backend of the relational database gateway, and the steward
uses httpx2 only to reach its own web workers over their Unix sockets (`test_data_worlds.py`); no call writes, moves
or removes a file outside `ConfigFiles`, the Scribe and the file gateway (`test_writers.py`, exceptions named with
their reason); the folders of working data are read only in the file gateway and where the program is wired, also for
reading (`test_working_data_paths.py`); Django never enters a gateway (`test_repository.py`).

**Why.** The two sides need different things. The Sanctum holds what the program needs to run, small and its own:
many processes write it at once, every process reads it at every request, and it moves with every backup and update.
External data is the user's: often large, valuable without the program, and read by other tools. So each side has
the tool made for it, Django's ORM inside and SQLAlchemy outside, and the wall keeps either from becoming the other.
One tool per world gets each world's guarantees right once; a writer of its own makes its own mistakes (a missing
`fsync`, a followed symbolic link, a full disk that breaks the databases), and the tests keep every agent on the one
path.

**Rejected alternatives.** "Each module writes its files with `pathlib`": the guarantees would be as good as the
weakest module. "One way for everything, internal data through a gateway too": the Sanctum's guarantees (many writers,
versions, caches, a backup in one piece) are not those of a user's database or share. "One ORM for both sides": the
working data would be tied to the web framework, and the program's own database to the user's server. "A direct path
for one fast case": every guarantee the gateway gives would have to be given there again, and would not be. "An object
store client (obstore, boto3) beside the gateway": a second way to storage with guarantees of its own; a remote store
is an fsspec backend behind the file gateway.

**Applies when.** Always; the relational database gateway when the program has an external database.

---

## ARC-15 The Aquarium Principles

**Rule.** These are the principles every Aquarium program is built on. The stack and the layout follow from them, and
every one is checked, not just stated:

| Principle | What follows | How it is checked |
| --- | --- | --- |
| **The Glass Wall.** Internal data lives in the Sanctum, external data passes only through the gateways; no way crosses. | Django's ORM inside, SQLAlchemy outside, each made for its side; a new target is an adapter behind its gateway. | ARC-14, DAT-01, DAT-13; `test_data_worlds.py`, `test_writers.py`, the contract tests |
| **One way.** One tool per purpose and per world of data, used by its rule of use. | The purpose table; never a second client, cache or writer beside the first. | STK-01, STK-02, STK-05, ARC-08; the structural tests of each tool |
| **Build on what is there.** A new need extends the mechanism the program has. | An external backup copies the built-in backup through the file gateway; schedules are jobs; messages go through `notify`. | STK-01, PLN-10, ARC-14; the review |
| **Proven before new.** A solved problem is solved with a finished package, made to fit with wrappers and glue even at considerable effort; custom parts exist only where a package is missing, unsuitable, out of all proportion or harmful elsewhere, and they carry a name. | Django, SQLite, TinyDB, diskcache and the like beside the parts of Aquarium Core: Steward, Watcher, Regulator, Scribe, Halo, the gateways and the CLI. | STK-06, STK-08, PRI-12; the ADRs of custom code, the tests of every custom part |
| **Nothing grows unchecked.** Every internal store has a bound and a clean-up; the regulators fit workers, jobs and caches to the machine. | The program after a year runs as on its first day; external data grows as the user decides. | DAT-17, DAT-18, UI-02, CTR-16; `test_internal_stores.py`, the data map tests |
| **Everything in the image.** The image brings all it runs; nothing is installed or fetched while it runs. | Pinned packages, a bundled toolchain, no download at start. | PRI-15, CTR-04, CTR-05; the build gates |
| **Data is not code.** Every fact the program works with lives in its databases, never in the code; and data the program reads never runs as code. | Lookup tables, mappings, texts and allowed transitions are rows, shipped as seeds in Git; the code keeps only logic. No `pickle`, `eval` or YAML tags on anything the program reads. | PRI-14, DAT-15, DAT-09, SEC-04; the review's check for facts in code, `test_cache.py`, the security gate |
| **Shown, not claimed.** Every promise rests on a test, a gate or a measurement. | `docs/security.md` names the test of every protection; a figure names its measurement. | QUA-13, QUA-14, SEC-13 |

The principles are written once, here; the docs and the README cite them (PRI-13). They never stand above the rules:
each one is carried by the rules it names, and a conflict is settled by PRI-01.

**Why.** Without the principles the stack looks like taste ("two ORMs?"); with them each choice is a consequence that
can be checked. Agents and reviewers judge a new idea against eight sentences instead of a whole rule book.

**Rejected alternatives.** "The principles only in the README": the rules would not carry them, and the README would
promise what nothing checks. "The principles in `rules-principles.md`": that file holds the rules of how agents work (PRI),
not what a program is.

**Applies when.** Always; when a decision is not covered by a rule, the agent weighs it against these principles and
says which one it follows.
