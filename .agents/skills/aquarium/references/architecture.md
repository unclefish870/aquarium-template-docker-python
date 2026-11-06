# Architecture (ARC)

The shape of every Aquarium program: a modular monolith of business modules, each built in hexagonal layers, wired
together in one composition root, with dependency rules that are checked, not just intended. Load this file when
writing the plan (module cut) and throughout the build.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## ARC-01 Hexagonal architecture with a composition root

**Rule.** Inside every business module the code is split into layers:

```text
domain/        models, rules, errors       pure Python, no I/O
application/   use_cases/ + ports/         use cases and the Protocols they need
adapters/      persistence/ tools/ ...     implement the ports
```

The driving side is shared by all modules: `entrypoints/` (CLI, shell, web, MCP) call use cases. `bootstrap.py` is the
composition root: it builds `Settings` and `AppPaths`, creates the adapters, wires them into the use cases and hands
the result to the entry point. Only `bootstrap.py` knows every part.

The program runs in several processes (UI-02, CTR-15). No state that must hold for all users lives in a process's
memory: sessions, sign-in protection, events, the queue, schedules and settings are in the database, which is the
shared state of all processes. Module-level mutable state in `entrypoints/` and `modules/` is allowed only for caches
of data that can be read again, each with its reason recorded in the structural test (QUA-13).

**Why.** Business logic that does not know where its data comes from can be tested without I/O, reused by every
interface and kept stable while tools, storage and frameworks change around it.

**Rejected alternatives.** "Framework-centred layout (Django apps own the logic)": the logic would
be tied to one interface, and CLI–web parity (CLI-01) would need duplicate code. "A service locator or global registry
instead of a composition root": it hides dependencies and couples tests. "State in memory with one process": the
program would lose the protection of several processes and could never grow beyond one.

**Applies when.** Always.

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

**Applies when.** Always.

---

## ARC-03 Cutting modules: one business area, own use cases and data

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

**Applies when.** Always.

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
| `app.entrypoints.*` | `app.catalog`, `app.kernel`, `app.platform`, the public interfaces of the modules |
| `app.bootstrap` | everything |

Each building block brings its own contracts (BLK-03). A structural test keeps Django and SQLAlchemy in the adapters,
the platform and the entry points (DAT-14). A contract is never weakened to make a gate green (AUT-08).

**Why.** Rules that are only written down are broken under time pressure. A red gate is not.

**Rejected alternatives.** "Code review catches violations": reviewers miss indirect imports; import-linter does not.

**Applies when.** Always.

---

## ARC-06 Ports as `Protocol`, only at system boundaries

**Rule.** Ports are `typing.Protocol` classes in `application/ports/`. They exist only at system boundaries: external
tools, storage, file system, clock, network, notification services. The use cases never know a concrete tool, database
or library.

**Why.** Boundaries are where tests need fakes and where implementations change. Inside the core, an extra interface
only adds indirection (PRI-11).

**Rejected alternatives.** "Abstract base classes": `Protocol` needs no inheritance, so fakes in tests stay simple.
"An interface for every class": indirection without a second implementation.

**Applies when.** Always.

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
adapter (call, timeout, error translation), repository, config loader, catalog command, API endpoint, Django view, Vue component, job
processing, logging setup, progress display, migration. New code follows the reference. `docs/patterns.md` contains
only the project's own patterns. If a second, different variant appears, a rule is missing; in a review it is a
finding.

**Why.** Pattern drift (five ways to call a tool, three ways to load a file) makes code expensive to read and to
change. A working reference in the repository is followed more reliably than a description.

**Rejected alternatives.** "Describe the patterns in prose": descriptions are interpreted; code is copied. "Let each
module find its own style": every agent session would invent another one.

**Applies when.** Always.

---

## ARC-09 Error hierarchy; adapters translate foreign exceptions

**Rule.** All errors of the program derive from one hierarchy in `app.kernel`:

```text
AppError
├── DomainError
├── ConfigError
├── SettingsError
└── AdapterError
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

**Applies when.** Always.

---

## ARC-10 Errors at the entry point: message, error ID, exit code

**Rule.** At the entry point an `AppError` becomes an understandable message (texts from i18n) and a defined exit code
(ARC-11). Anything unexpected is logged with its traceback and an error ID (LOG-05); the message names the error ID
and where to find the log: `docker logs <container>`, or `/data/logs/` if file logging is enabled (LOG-08).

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

**Applies when.** Always.

---

## ARC-12 Repository layout

**Rule.** Every project has this layout (building blocks add or remove their parts):

```text
src/app/
  bootstrap.py              composition root
  kernel/                   errors, exit codes, log events, Settings, AppPaths
  platform/                 config loaders, logging, i18n, secrets reader, system services
  catalog/                  command catalog (CLI-02)
  entrypoints/              cli/ shell/ web/ (Django, API, serve) mcp/
  modules/<name>/           domain/ application/ adapters/
config/
  build/                    targets.toml, blocks.toml
  backend/                  app_config.yaml, logging.yaml
  frontend/                 ui.json, i18n/
  settings/                 settings.xml, settings.xsd (FMT-07)
data/
  migrations/               program/, reference/
  seed/                     reference data as CSV
frontend/                   the Vue app: sources, Sass, generated client and schemas, build helpers (UI-05, UI-10)
deploy/                     deployment target templates
docs/                       program documentation (DOC-03), adr/
records/                    project records (DOC-02), never in the image
playground/                 only while variants are compared (PLN-20), never in the image
chat/                       chat package: core instruction and generated knowledge file (DOC-13)
scripts/                    dev, gates, prune, update_toolchain, mirror_images, update_standards, generators,
                            vue.py
tests/                      unit/ contract/ integration/ e2e/ structure/ fakes/ fixtures/ browser/
.agents/skills/aquarium/    the rule set
.github/  .devcontainer/  Dockerfile  compose.yaml  compose.dev.yaml  .dockerignore
pyproject.toml  uv.lock  cliff.toml
AGENTS.md  README.md  LICENSE  SECURITY.md  CHANGELOG.md  THIRD_PARTY_NOTICES.md
```

`AppPaths` knows the fixed program paths `/app` (program, read-only), `/data`, `/storage` (working data, and the
backups in `/storage/backups`) and `/run/secrets` (CTR-13).

**Why.** A fixed layout lets every agent find everything without searching, and lets tests and scripts rely on paths.

**Rejected alternatives.** "Flat `src/app/` with modules at the top level": kernel, platform and business modules
would mix. "Configurable program paths": every tool and test would need to read them first; the user chooses what is
mounted at `/storage`, not the path (CTR-13).

**Applies when.** Always.
