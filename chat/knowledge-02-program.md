# Aquarium Knowledge 2: Architecture, Backend, Data and Interface

> Aquarium v1.5.0-rc.2 — Generated from `.agents/skills/` (`scripts/chat_package.py`); do not edit.
> Architecture and building blocks, backend commands and jobs, persistence and backup, frontend Vue app and UI design.

## Contents

- `aquarium-architecture`: what the program consists of and where every piece of code belongs (`SKILL.md`, `rules-architecture.md`, `rules-blocks.md`, `guide-blocks.md`, `guide-design.md`, `guide-modules.md`, `guide-review.md`)
- `aquarium-backend`: every program function as a use case and a catalog command, served by CLI, API, jobs and schedules (`SKILL.md`, `rules-cli.md`, `rules-jobs.md`, `rules-server.md`, `guide-commands.md`, `guide-jobs.md`, `guide-outside.md`)
- `aquarium-data`: where every piece of data lives, how it is stored, kept, bounded and backed up (`SKILL.md`, `rules-backup.md`, `rules-data-formats.md`, `rules-persistence.md`, `guide-documents.md`, `guide-outside.md`, `guide-placement.md`, `guide-tables.md`)
- `aquarium-frontend`: how the one Vue app is written (`SKILL.md`, `rules-web-app.md`, `guide-languages.md`, `guide-tables.md`, `guide-web-app.md`)
- `aquarium-ui`: how the interface looks and how people use it (`SKILL.md`, `rules-look.md`, `guide-design.md`, `guide-screens.md`)

---

# Skill: aquarium-architecture
> **When to use:** Where code belongs in an Aquarium program: the modular monolith (business modules with domain, application and adapters; kernel; platform), the composition root bootstrap.py, cutting modules, public interfaces, modules working together without imports, ports and their depth, import-linter contracts, one canonical pattern per concept, the error hierarchy, the Glass Wall, the Aquarium Principles as measure of a new idea, building blocks (kept, pruned, restored, markers), reviewing the structure. Use when: planning the module cut, adding or splitting a module, deciding where code goes, letting one module use another, designing a port, wiring in wiring.py, an import-linter contract or layout test fails, keeping, pruning or restoring a building block, editing a file with block markers, reviewing the architecture. Not for: writing a command, use case or job (aquarium-backend), tables, documents and the gateways' use (aquarium-data), the Vue app's folders (aquarium-frontend), tests and gates (aquarium-testing).
> **Files:** `SKILL.md`, `references/rules-architecture.md`, `references/rules-blocks.md`, `references/guide-blocks.md`, `references/guide-design.md`, `references/guide-modules.md`, `references/guide-review.md`

> **File:** `.agents/skills/aquarium-architecture/SKILL.md`

# aquarium-architecture

Every Aquarium program has the same shape, and the shape is checked, not just described:

1. **Business modules** under `src/app/modules/<name>/`, each a hexagon of `domain/`, `application/` and `adapters/`
   (ARC-01, ARC-02). A module is a business area with its own use cases and data, never a technical category (ARC-03).
2. **Shared below, wired above.** The kernel and the platform serve every module; the catalog and the entry points
   reach the modules only through their public interfaces; `bootstrap.py` alone knows every part and wires them, the
   program's own modules through `wiring.py` (ARC-04, ARC-05, ARC-13).
3. **Modules never import each other** unless the plan declares it. They work together through ports that
   the wiring fills, so each module can change its inside freely (ARC-04).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. How a program function is written inside this shape is in `aquarium-backend`; how
data is stored behind the ports in `aquarium-data`.

## 1. The map of `src/app/`

| Place | Holds | Imports (import-linter, ARC-05) | A program adds there |
| --- | --- | --- | --- |
| `kernel/` | the shared vocabulary: errors, exit codes, events, `Settings`, `AppPaths`, `Requester`, paging, `FileArea` | the standard library | nothing |
| `platform/` | services every module shares: loaders, logging, i18n, secrets, `ConfigFiles`, the documents and their writer, the databases, Halo, the gateways, the tool runner, `outgoing`, `notify` | `kernel`, libraries | nothing for its business |
| `modules/<m>/domain/` | values, rules, results and errors as frozen dataclasses and `AppError` subclasses | `kernel`, the standard library | the module's rules |
| `modules/<m>/application/` | `use_cases/`, `ports/` (`Protocol`s), `settings.py` | its own `domain`, `kernel`, the standard library | every program function |
| `modules/<m>/adapters/` | what fulfills the ports: Django models and stores, SQLAlchemy stores, file stores, tool wrappers, calls out | its ports and domain, `kernel`, `platform`, libraries | the module's I/O |
| `modules/<m>/__init__.py` | the public interface: the names others may import, in `__all__` | – | every name `wiring.py` and the catalog need |
| `catalog/` | every command, defined once (CLI-02) | `kernel`, public interfaces | the catalog entries |
| `entrypoints/` | CLI, shell, web, API, MCP, the job runner, the clock; thin (ARC-13) | `catalog`, `kernel`, `platform`, what a use case returns | nothing |
| `bootstrap.py` | the composition root of Aquarium Core: builds settings, adapters and use cases and hands them to the entry points | everything | nothing (QUA-14) |
| `project_parts.py` | `ProjectParts`: the registers a module adds to and the parts of Core it uses | everything but `bootstrap` and `entrypoints` | nothing; a part it lacks is a change of Core |
| `wiring.py` | the project's wiring: `wire_<module>(parts)` in `WIRINGS`, `SETTINGS`, `DJANGO_APPS`, `EXTERNAL_MODELS` | everything but `bootstrap` and `entrypoints` | the wiring of every use case and adapter of its modules |
| `__main__.py`, `processes.py`, `stewards.py`, `watching.py` and the like | the entries of the processes, part of the composition root | – | nothing |

Domain and application import no third-party package at all
(`test_kernel_domain_and_application_use_only_the_standard_library`). Structural tests keep Django and SQLAlchemy in
the adapters, the platform and the entry points, and each tool of a data world in its place (ARC-14).

## 2. Where does this code go?

Ask in this order; the first answer that fits decides.

| The code … | Goes to |
| --- | --- |
| decides a business rule, checks a value, computes a result without I/O | the module's `domain/` |
| carries out one program function, in the order of its steps | a use case in `application/use_cases/` (`aquarium-backend`) |
| needs something from outside the module: storage, files, a tool, a service, the clock, another module | a port in `application/ports/`, named after what the module needs (§5) |
| talks to Django, SQLite, SQLAlchemy, a file, a process, the network | an adapter in `adapters/`, behind that port |
| takes input from a person or a program and shows a result | nothing new: the catalog entry; the entry points follow (ARC-13) |
| creates objects and connects them | `bootstrap.py`; for the program's own modules `wiring.py` |
| is a service every module needs in the same way and holds no business | already in the platform; a program uses it, never writes a second one (ARC-08) |
| is a type every module and entry point must agree on | already in the kernel; a program's own types stay in its modules |
| belongs to no business area | a missing business area, or code nobody needs; never `utils`, `helpers`, `common` |

Cases, the borderline ones and the kernel and platform in detail: [guide-design.md](references/guide-design.md).

## 3. A new module, step by step

The plan's module cut names it (ARC-03, PLN-10). A module that the plan does not name is a plan change first.

1. **Folders:** `src/app/modules/<name>/` with `__init__.py`, `domain/`, `application/use_cases/`,
   `application/ports/`, `adapters/`, each with its `__init__.py`. The name is the business area, singular or plural
   as the domain says it (`invoices`, `library`), lower case.
2. **Independence:** its line `"app.modules.<name>"` in the contract "modules are independent" in `pyproject.toml`;
   `test_every_module_is_in_the_independence_contract` fails without it.
3. **Owner:** `"src/app/modules/<name>/**"` and its tests in `[project].files` of `config/build/blocks.toml` (BLK-03).
4. **Domain, ports, use cases** for the first function, as `aquarium-backend` §2 walks it; the module's docstring in
   `__init__.py` says what the module is for, and `__all__` lists what others may import (ARC-04).
5. **Tables:** with its own tables an app in `adapters/apps.py` derived from `ProgramApp`, its line in `DJANGO_APPS`
   of `wiring.py` (`aquarium-data` §4). **Settings:** `application/settings.py` and its entry in `SETTINGS` of
   `wiring.py`.
6. **Wiring** in `src/app/wiring.py`: a function `wire_<name>(parts)` in `WIRINGS`, adapters built once, use cases
   under their command keys in `parts.actions`, its cleanups, tasks, purposes and wrappers in their registers of
   `ProjectParts` (§4). Never in `bootstrap.py`, which belongs to Aquarium Core (QUA-14).
7. **Tests** mirror the code: `tests/unit/modules/<name>/`, fakes in `tests/fakes/<thing>.py`, contract tests in
   `tests/contract/` (QUA-09).
8. **Docs:** its row in "Modules" and in "Ports and adapters" of `docs/architecture.md`.
9. **Check:** `scripts/gates check`; import-linter and the structural tests run in it.

The full walk with every file and the shape of the public interface: [guide-modules.md](references/guide-modules.md).

## 4. Modules working together

The template's own modules do not import each other at all. A module that needs another reaches it one of three ways,
in this order of preference:

| Way | When | How |
| --- | --- | --- |
| **Its own port**, filled by the wiring | a module needs something done that another module can do | the port in the consumer, named after its need (`ChangeGuard` in `example`); the wiring hands in the provider's use case (`parts.protect`, `ProtectChange` of `protection`) |
| **An extension point of the base**, matched by shape | the base runs a kind of work for every module: tasks, job starts and endings, account cleanups, checks after a restore, upload and download purposes, tool wrappers | the module's class has the shape of the `Protocol` (`Task`, `AccountCleanup`, `RestoreCheck`) without importing it; `wiring.py` registers it (`parts.tasks`, `parts.account_cleanups`, `parts.restore_checks`, `parts.uploads`, `parts.wrappers`) |
| **A declared dependency** | a module works with another's values themselves (an `Invoice` reads an `Order`) | the plan's module cut names it under "Depends on"; one line `ignore_imports` in the independence contract lets only the application import only the public interface; never in a cycle |

A declared dependency, in `pyproject.toml`:

```toml
ignore_imports = ["app.modules.invoices.application.** -> app.modules.orders"]
```

A deep import (`app.modules.orders.domain`) stays red, and a line nobody uses fails too. Examples and the reasons:
[guide-modules.md](references/guide-modules.md) §5.

## 5. Ports and depth

- **A port sits at an edge** of the module: storage, files, a tool, a package that does a task, a service, the clock,
  another module (ARC-06). Never between two classes inside one module.
- **The business code speaks the program's standard language** (ARC-06): standardized commands and values in its own
  terms. One adapter per tool and per package translates both ways; the tool's names, options, syntax and output
  formats exist only there. Translation tables are rows of the reference database (DAT-15), never a `dict` in the
  adapter. A new tool is a new adapter, its rows and a green contract test; the business code does not change.
- **Every port has two adapters**: the real one and the fake in `tests/fakes/`, held equal by one contract test
  (QUA-09). A port nobody fakes is indirection; a fake that drifts is a lie.
- **Named after the need, shaped by the caller:** `ExclusionStore.patterns()`, not `Repository.query(filter)`. Few
  methods, each one transaction, domain values in and out, never a model, a row, a path or a driver.
- **Deep, not shallow:** an interface much smaller than what it hides. A use case that only forwards to one port
  method, a port that mirrors a library, a wrapper that renames: each adds a name without hiding anything. The test:
  delete it in your head; if nothing becomes harder for its callers, it was not needed.
- **Dependencies come in, never get made:** a use case takes its ports, the clock (`now`) and its settings
  (`SettingsOf`) in `__init__`; it never constructs an adapter, calls `datetime.now()` or reads a file.
- **Design the interface twice** when it will carry weight (a module's public interface, a port several use cases
  share): sketch a minimal one, one for the most common caller, and a flexible one; compare and take the deepest
  that keeps callers simple.

Guide: [guide-design.md](references/guide-design.md).

## 6. One pattern per concept

The template code is the reference, and new code copies it (ARC-08). Before writing a concept, open its reference:

| Concept | Reference |
| --- | --- |
| a business module with domain, ports, use cases, adapters, fakes, contract tests | `modules/example/` with `tests/unit/modules/example/`, `tests/fakes/exclusions.py`, `tests/contract/test_exclusion_store_contract.py` |
| a store of the program's own table | `modules/example/adapters/django_exclusions.py` |
| a document store | `modules/dashboard/adapters/document_layouts.py` |
| files on `/data` | `modules/example/adapters/area_files.py` |
| a tool adapter | `modules/example/adapters/sha256sum.py` with `platform/tools.py` |
| a table in the external database; a foreign database | `modules/example/adapters/sql_run_history.py`; `sql_foreign_catalog.py` |
| a job with items | `modules/example/application/use_cases/checksum_files.py` |
| a job that waits for a person's approval | `modules/example/application/use_cases/archive_file.py` |
| a request that waits as data of the program | `modules/example/domain/pending_approval.py` |
| a module's settings | `modules/example/application/settings.py` |
| a call to another service | `modules/connections/adapters/http_outside.py` with `platform/outgoing.py` |
| a catalog command, its rendering, its texts | `catalog/commands.py`, `entrypoints/cli/render*.py`, `config/frontend/i18n/en.json` |

A second way for a concept the template has is a finding, not a variant. A concept the template lacks gets one
pattern in the project, recorded in `docs/patterns.md` (DOC-03), and every later use follows it.

## 7. The Glass Wall and the Principles

Internal data lives in the Sanctum, external data passes only through the gateways, and each world of data has
exactly one tool (ARC-14). For the architecture this means: a module never holds a path, a driver or a connection; it
gets a port, and the adapter behind it uses the world's tool. The worlds, their tools and how to use them are in
`aquarium-data`.

The eight Aquarium Principles (ARC-15) are the measure of every idea the rules do not settle: The Glass Wall, One
way, Build on what is there, Proven before new, Nothing grows unchecked, Everything in the image, Data is not code,
Shown, not claimed. Weigh the idea against them and say which one it follows; an idea that needs a second way, a
copy of an existing mechanism or a promise without a test is the wrong idea.

## 8. Building blocks

Optional parts of the template are building blocks: **asked** (the user decides in planning) or **by need** (the plan
has a function that needs it). `config/build/blocks.toml` lists each with its files, packages, texts and contracts,
and assigns every file of the repository to exactly one owner (BLK-02, BLK-03).

- **Which stay** is decided in the plan (BLK-04); the setup step removes the rest; the closing milestone removes what
  turned out unused (FIN-06).
- **Remove:** `scripts/prune <block>…` (`--dry-run` first). **Bring back:** `scripts/prune --restore <block>`, from
  the template version the project is on, never from a newer one (BLK-05). Then adapt it like any code, in a planned
  step.
- **Every new file gets its owner**, almost always `[project]` (or the kept block it belongs to); a program adds no
  block of its own.
- **Markers in shared files** belong to the block and go with it: `# aquarium:block <name>` at the end of one line,
  `# aquarium:begin block <name>` … `# aquarium:end block <name>` around several, `<!-- aquarium:block <name> -->` in
  Markdown. Keep them when you edit around them.

Guide: [guide-blocks.md](references/guide-blocks.md).

## 9. Reviewing and improving the structure

At the end of a milestone, when a change was harder than it should have been, or when the user asks: look where the
code changed most (`git log --stat`), find the friction (logic in an entry point, a shallow pass-through, a module
reaching into another, a second pattern, a port without a fake, state at module level, a module named after a
technique), test each suspect by deleting it in your head, and present the candidates with what they would gain.
The user chooses; a change of the module cut or of a public interface is a plan change (ARC-03), carried out under the
tests that pin today's behavior. A decision that is hard to reverse, surprising without its reason and the result
of a real choice gets an ADR; an architectural mistake of the agent becomes a project rule (DOC-14).

Guide: [guide-review.md](references/guide-review.md).

## 10. Commands and checks

All in the dev container through `scripts/dev`:

| Command | Does |
| --- | --- |
| `scripts/dev lint-imports --no-cache` | the import-linter contracts: layers, the inside of modules, independence (ARC-05) |
| `scripts/dev pytest tests/structure/test_repository.py` | layers use only the standard library, every module in the independence contract, the gateways, process starts, parsers in their loaders |
| `scripts/dev pytest tests/structure/test_entry_points.py` | thin entry points: fixed routes, results only, calls through `perform`, no parsing (ARC-13) |
| `scripts/dev pytest tests/structure/test_memory_state.py` | no shared mutable state at module level (ARC-01) |
| `scripts/dev pytest tests/structure/test_data_worlds.py tests/structure/test_writers.py` | each data world through its tool; writes only through the writers (ARC-14) |
| `scripts/dev pytest tests/structure/test_module_settings.py` | each module's settings registered and in their group (FMT-07) |
| `scripts/dev pytest tests/structure/test_forced_duplicates.py` | every forced duplicate held by its consistency test (PRI-13) |
| `scripts/prune <block> --dry-run` | what removing a block would change |
| `scripts/gates check` | all of the above with the tests the change touches |

## 11. Rules of this area

| Rule | In one sentence |
| --- | --- |
| ARC-01 | Hexagonal layers in every module, one composition root, no shared state in a process's memory |
| ARC-02 | A modular monolith: business modules with their own layers; one program, one image, no plugins |
| ARC-03 | A module is a business area with its own use cases and data; the cut is part of the plan |
| ARC-04 | Only the public interface of a module is used from outside; dependencies declared and acyclic |
| ARC-05 | The dependency rules are import-linter contracts in the fast gate, never weakened |
| ARC-06 | Ports are `Protocol`s at the system's edges only; the business code speaks its standard language, one adapter per tool or package translates |
| ARC-07 | Domain models are frozen, slotted dataclasses |
| ARC-08 | One canonical pattern per concept; the template code is the reference |
| ARC-09 | One error hierarchy; adapters translate foreign exceptions |
| ARC-10 | At the entry point an error becomes message, error ID and exit code |
| ARC-11 | Fixed exit codes; a program's own from 10 upwards |
| ARC-12 | The fixed repository layout and the program paths |
| ARC-13 | Entry points are thin; every program function is a use case and a catalog command |
| ARC-14 | The Glass Wall: Sanctum inside, gateways outside, one tool per world of data |
| ARC-15 | The Aquarium Principles, each carried by rules and checks |
| BLK-01 | The core is always there and never pruned |
| BLK-02 | Building blocks, asked or by need, and what each contains |
| BLK-03 | `blocks.toml` assigns every file to exactly one owner |
| BLK-04 | Blocks follow the plan; unused ones go in the setup step or at the end |
| BLK-05 | Prune and restore from the same template version |

All in [rules-architecture.md](references/rules-architecture.md) and [rules-blocks.md](references/rules-blocks.md).
Close by: CLI-01, CLI-02 (in `aquarium-backend`); DAT-01, DAT-03, DAT-13, DAT-14, DAT-17 (in `aquarium-data`); QUA-09,
QUA-13 (in `aquarium-testing`); PLN-05, PLN-10 (in `aquarium-planning`); SET-03 (in `aquarium-setup`); FIN-06 (in
`aquarium-closing`); DOC-03, DOC-14 (in `aquarium-documentation`); PRI-11, PRI-13 (in `aquarium-main`); STK-06 (in
`aquarium-stack`).

## 12. Traps

| Habit from elsewhere | Here |
| --- | --- |
| a Django app per feature that owns models, views and logic | a business module; Django stays in its adapters, views come from the catalog (ARC-01, ARC-13) |
| `services.py`, `managers.py`, a service layer beside the use cases | a use case per program function in `application/use_cases/` (ARC-08) |
| `utils/`, `helpers/`, `common/`, `core/` as a module | the business area the code belongs to; shared services are already in the platform |
| `from app.modules.orders.domain.order import Order` in another module | the public interface, and only with a declared dependency; usually a port of its own (§4) |
| one module calling another's use case directly | a port in the caller, filled by the wiring |
| an ABC for a port, a port for every class "for testability" | a `Protocol` at an edge, with a fake and a contract test (ARC-06, QUA-09) |
| a library's or tool's terms, options or errors in a use case ("it has a good API") | the program's standard language at the port; the adapter translates (ARC-06) |
| a `FIELD_MAP = {...}` from standard names to a tool's names in the adapter | rows of a translation table in the reference database, read by the adapter; `test_facts_in_code.py` finds the mapping (ARC-06, DAT-15) |
| a dependency injection container, a service locator, a registry at module level | `bootstrap.py` and `wiring.py` build and connect everything (ARC-01) |
| Pydantic models or Django models as domain objects | frozen, slotted dataclasses; models stay in the adapters (ARC-07) |
| a module-level dict as a cache, a singleton holding state | the database, or the cache of its kind (ARC-01, DAT-18) |
| a plugin system, an entry point group, "extensible later" | the extension points the base has; anything more waits for a requirement (ARC-02, PRI-11) |
| a microservice or a second container for one module | one program, one image (ARC-02) |
| loosening a contract, `# noqa`, an ignore line to get a gate green | find why it fails; contracts are never weakened (ARC-05) |
| `raise Exception(...)`, an error class beside the hierarchy | a subclass of the kernel's errors in the module's domain (ARC-09) |

## 13. Never

- A module cut by technique, or a module the plan does not name.
- A module that imports another module's inside, an undeclared or cyclic dependency between modules.
- Business logic in the kernel, the platform, the catalog, an entry point, a model or a template.
- A port inside a module, a port without a fake and its contract test, an adapter returning a model or a row.
- An object made outside `bootstrap.py` and `wiring.py` that another part depends on; state for all users in a process's memory.
- A second pattern for a concept the template already has.
- A contract, a structural test or an exception list loosened to make a gate green.
- A file without an owner in `blocks.toml`; a block marker removed or moved by hand; a block restored from another
  template version.

## 14. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-modules.md](references/guide-modules.md) | cutting modules in the plan, adding, splitting or merging a module, its public interface, letting modules work together, moving code between modules |
| [references/guide-design.md](references/guide-design.md) | deciding where code goes, designing a port or a public interface, the kernel and the platform, the composition root, errors across layers |
| [references/guide-review.md](references/guide-review.md) | reviewing the structure at a milestone's end, improving it, presenting candidates, recording a decision as an ADR |
| [references/guide-blocks.md](references/guide-blocks.md) | keeping, pruning or restoring a building block, editing a file with block markers, a file's owner |
| [references/rules-architecture.md](references/rules-architecture.md) | the binding rules of layers, modules, contracts, patterns, errors, exit codes, layout, entry points, the Glass Wall, the Principles (ARC) |
| [references/rules-blocks.md](references/rules-blocks.md) | the binding rules of the core and the building blocks (BLK) |

> **File:** `.agents/skills/aquarium-architecture/references/rules-architecture.md`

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
  __main__.py  processes.py  stewards.py  watching.py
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
| `core.sqlite`, `program.sqlite` | Sanctum | Django's ORM on SQLite, through the database engine (DAT-11, DAT-14) | the Django adapters of the modules and the platform |
| the program's documents | Sanctum | the documents, read in every process and written by one writer (DAT-07) | `platform/documents.py`, `platform/document_writer.py` |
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
the files of any area, and gives its results back, only through the gateway's port `ToolFiles` (SEC-02). A tool is built
around first; it is changed inside only by STK-08. Subclasses and wrappers are fine; a private part of a package only
with its version pinned exactly and a test that turns red with another version; code is copied only from a small helper
package that has no wheel, never from the tool of a data world.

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

Structural tests check each boundary: each world's packages are imported only in its place, every storage target is an
area of the file gateway, every external database a backend of the relational database gateway, and the steward uses
httpx2 only to reach its own web workers over their Unix sockets (`test_data_worlds.py`); no call writes, moves or
removes a file outside `ConfigFiles`, the document writer and the file gateway (`test_writers.py`, exceptions named with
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
| **Proven before new.** A solved problem is solved with a finished package, made to fit with wrappers and glue even at considerable effort; custom parts exist only where a package is missing, unsuitable, out of all proportion or harmful elsewhere, and they carry a name. | Django, SQLite, cachetools and the like beside the parts of Aquarium Core: Steward, Watcher, Regulator, Halo, the gateways and the CLI. | STK-06, STK-08, PRI-12; the ADRs of custom code, the tests of every custom part |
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

> **File:** `.agents/skills/aquarium-architecture/references/rules-blocks.md`

# Building blocks (BLK)

What every project keeps, which parts of the template are optional building blocks, of which kind each is, and how
blocks are removed and restored. "Building blocks" are removable parts of the template; "modules" are only the business modules of the
program (ARC-02). Load this file for the start round, discovery, the plan and the setup step.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## BLK-01 Core: always present, never pruned

**Rule.** The core is part of every project and is never removed:

- the modular hexagon with `bootstrap.py` and the import-linter contracts (ARC),
- error hierarchy, exit code enum, log event enum, `AppPaths`, `Settings` (`app.kernel`),
- loaders for TOML, YAML (including `logging.yaml`) and JSON (i18n), logging (logfmt, error ID, stderr), the secrets
  reader (`app.platform`),
- XML user settings with the command `set`,
- the command catalog, the CLI with its output module, `--help`, `--version`, `health`, `status`, `--json`, and the
  interactive shell (CLI),
- the web interface (UI-01): `serve` supervising Granian with Django and the worker process, the sign-in islands and
  the error pages with htmx (UI-03), the Vue app with the base of the package (STK-02), the HTTP API generated from
  the catalog with its OpenAPI document and the TypeScript generator, signed in by the session, the workbench,
  accounts with their roles and sign-in protection, Playwright,
- the core database, the job system with queue and schedules, and backup,
- the reference database (DAT-09), the program's documents with the tool directory (DAT-07), parallel work
  inside a job (DAT-11), the protection of changed data with originals, undo log and `undo job` (DAT-12),
  notifications through Apprise (UI-16), the tool runner with one wrapper per external program (SEC-02), upload and
  download through `transfer` (UI-19), the CSV export of every list (DAT-06), charts and the log view (STK-02),
- the calls out (UI-20): the one way of `app.platform.outgoing` with its library bridges, the connections the program
  needs with their state on the status page, webhooks, the page "Connections", and folders on WebDAV and SFTP servers
  as remote areas of the file gateway (DAT-01),
- tests on four levels with fakes, and the structural tests (doc drift, parity, documentation languages, blocks, pointer files),
- all program documents, Dockerfile, Compose files, dev container, CI, release workflow, Dependabot, pre-commit,
- `AGENTS.md`, the skill and the chat package.

Only the package is part of the template (STK-01); project-specific tools (for example ExifTool) are added in the project
(STK-06).

**Why.** These parts are what makes a program an Aquarium program. Every rule assumes they exist.

**Rejected alternatives.** "Make everything optional": rules would need exceptions for every missing part, and agents
could no longer rely on anything. "The calls out as a block": the file gateway reaches folders on WebDAV and SFTP
servers through their connections, so a program without them would lose kinds of storage every program offers.

---

## BLK-02 Building blocks and what each contains

**Rule.** Everything that is neither a building block nor a part of the variant is the base: it comes with every
program, is never asked for and never removed (BLK-01, STK-02). A part (`[part.<name>]` in `config/build/blocks.toml`:
the rack cache, the cap on the web workers, the database servers of `external-db`) comes with the variant and is never
asked for either. What a rule says about a part or a block holds for the variants that have it. The building blocks are
of two kinds:

- **Asked.** A function that does not depend on what the program is for, like a preference. The agent asks for each of
  them in every planning, through its mandatory item (PLN-05), and the block follows the answer. Only where the
  confirmed requirements already call for the function is the question left out; `external_access` is asked always, in
  every variant that has the block. An asked block can be added or taken out again at any later time (BLK-05).
- **By need.** A tool for one particular function of the interface. It is never offered as a question of its own. The
  agent keeps it when the plan foresees a function that needs it and it fits the interface concept, and lists it with
  that function under `building_blocks` (PLN-05, BLK-04).

| Block | Contains | Kind | Kept when |
| --- | --- | --- | --- |
| `two-factor` | TOTP sign-in with recovery codes, QR code with `segno`, the two-factor step on the sign-in island and in the account | asked | the user chooses two-factor sign-in (`two_factor`) |
| `backup-encryption` | AES-GCM encryption of backups with `cryptography`, password from a Docker secret | asked | the user chooses encryption (`backup`) |
| `external-db` | the relational database gateway (DAT-13): SQLAlchemy, Alembic, `psycopg` (LGPL, LIC-02) on Debian's `libpq5`, `PyMySQL`, its revisions, `migrate external`, the second part of the backup, `compose.database.yaml` with PostgreSQL, MariaDB and MySQL in the profiles `postgres`, `mariadb` and `mysql`, the e2e test against all three; one block for all four databases, so that a backup can move the data between them | asked | the program keeps working data in an external database (`working_data`); keeping it is the user's decision for the LGPL driver |
| `installable-app` | the Vue app as an installable app: the web app manifest (name, description, colors of `ui.json`, icons drawn from `icon.svg`, shortcuts), and the service worker from vite-plugin-pwa, which keeps only the app's shell, never the API, the sign-in or the error pages, and takes a new version only when the user reloads; it works only over HTTPS or on `localhost`; without the block `/app/sw.js` is a service worker that removes itself | asked | the user wants the program as an app (`installable_app`) |
| `feedback` | tones, speech and notifications of the system through native browser APIs when one of the account's jobs ended, each opt-in per account (`ui.sounds`, `ui.speech`, `ui.notifications`) on the account's page; they follow the signals of the base (STK-02) | asked | the user wants accounts to hear or be notified when their jobs end (`feedback`) |
| `external-access` | access from outside as one: `django-oauth-toolkit` with `jwcrypto` (LGPL, LIC-02) and its tables in the core database, the second door with `Authorization: Bearer` below `/api/v1/`, personal access tokens and OAuth clients with their catalog commands and the pages "Accesses" in the signed-in user's profile and the administration (UI-18, SEC-09), the consent island (UI-03); the MCP server, locally over stdio and over the network in a second Granian process (MCP); the administration page "API" with Swagger UI in one wrapper, read-only in operation, its own stylesheet on the tokens (UI-18); and the promise of no breaking change inside `v1`, held by oasdiff in the fast gate (UI-18) | asked | other programs are to reach the program from outside (`external_access`); without it the API answers only the Vue app's session, and nothing of the three is left |
| `sortable` | `SortableList`: a list the user puts in order with `useSortable` and SortableJS, dragged by a handle, the same by keyboard (Space, the arrow keys, Escape), every step announced in a live region (UI-14), sliding on the spring of the modern layer | by need | the interface has a list whose order the user decides |
| `dashboard` | `DashboardGrid`: an arrangeable dashboard with GridStack in one wrapper component, by pointer and by keyboard, every step announced; the layout per account as a document of the module `dashboard` (`type`, `edit`, `del layout`, DAT-07) | by need | the interface has a view whose tiles the user arranges |
| `panes` | `PaneSplit`: resizable panes with splitpanes, the splitters named and moved by keyboard, the sizes kept in the browser, stacked on a narrow screen | by need | the interface has screens with list and detail or log and controls side by side |
| `user-secrets` | the module `vault`: what a user signs in with at another service, per user and sealed for this user in the core database; the catalog commands `dir`, `edit` and `del user-secret`, the page "My access data" in the signed-in user's profile, and `ProjectParts.vault`, with which a module of the program opens the entry of the user it runs for (SEC-05) | by need | a function signs in at another service as the user it runs for, not as the program |

`example-db` is no choice: the example's own table in the external database (`dir checksum-run`) and a reader of a
foreign database by reflection are the reference for both (ARC-08); it goes with `example` in the setup step, or with
`external-db`.

Every block brings its workbench section and its tests (STK-03). AI tool pointer files are entries in the same
manifest; they are kept or removed by SET-05.

**Why.** Larger programs share most of their needs, but not all of them. Shipping every block ready-made and removing
the unused ones is faster and more consistent than building each from scratch. The two kinds put each decision where
it can be made: whether sign-in needs a second factor or the program is installed as an app is the user's wish,
whatever the program does; whether a view needs a dashboard or a function needs a user's own access data follows from
the functions, which the plan knows.

**Rejected alternatives.** "Generate blocks on demand": generated code differs from session to session; shipped blocks
are tested in the template CI. "Tiers instead of blocks": tiers bundle needs that do not belong together. "Ask for
every block": the user would decide on tools for functions the program may not have. "Derive every block from the
concept": a wish that no requirement shows, such as tones at the end of a job, would never be offered.

**Applies when.** Planning (choice) and the setup step (pruning).

---

## BLK-03 `blocks.toml` assigns every file exactly once

**Rule.** `config/build/blocks.toml` is the manifest of all blocks. For each block it lists: its kind and the one
sentence it is explained with (BLK-02), files (paths or globs), its Python packages (for `pyproject.toml`, runtime and
dev group), tests, documentation sections, import-linter contracts, its entries in `targets.toml`, its npm packages
and top-level keys of `package.json`, its texts (prefixes of the i18n keys), the names core files may use only on lines
marked for it, the blocks it requires, and whether it is template-only. A structural test assigns every file of the
repository to exactly one owner: the core (`[core]`), the project (`[project]`: in the template the project's
wiring files it starts from, `src/app/wiring.py` and its kin (QUA-14); the setup step adds the project's own files,
modules and tests), one block, an optional interface language (`[language.<code>]`), the pointer
file of one AI tool (`[pointer.<tool>]`, SET-05), or template-only. `playground/` is outside the manifest and
untouched by `scripts/prune` (PLN-20).

**Why.** Pruning and restoring are only reliable if the manifest is complete. The test turns "complete" from a promise
into a fact.

**Rejected alternatives.** "Folder per block": blocks touch shared files (`pyproject.toml`, `uv.lock`, `package.json`,
documents), which a folder cannot express.

**Applies when.** Always; every file added to the project is assigned (to `[project]`, or to the block it belongs to).

---

## BLK-04 Building blocks follow the plan; unused ones go at the end

**Rule.** Which building blocks stay is decided in planning and recorded in the plan. An asked block follows the
user's answer to its mandatory item. The blocks by need are the agent's list under `building_blocks` (PLN-05), each
with the function that needs it; the user confirms the list with the plan, and the design phase confirms it for the
interface (PLN-16). The setup step removes the blocks that are not needed (SET-03). A block kept for a requirement that
was dropped, or that turned out unused, is removed in the closing milestone (FIN-06) with everything that belongs to
it. A block that becomes necessary later, or an asked block the user wants after all, is restored (BLK-05), never
replaced by another tool (STK-05).

**Why.** Shipping every block ready-made and removing the unused ones keeps programs complete where they need it and
lean where they do not. Removing late leftovers at the end catches what the plan could not foresee.

**Rejected alternatives.** "Keep every block just in case": unused code still has to be understood, secured and
updated. "Remove blocks only in the setup step": requirements change during the build.

**Applies when.** Planning, the setup step and the closing milestone.

---

## BLK-05 Prune and restore from the same template version

**Rule.** `scripts/prune` removes blocks (SET-03) and restores them: `scripts/prune --restore <block>` takes the
block's files and entries from the template version recorded in `[standards]` of `targets.toml`, reading the template
repository (its tag `v<version>`) or a local copy given with `--from <path>`. It never mixes template versions: the
source must name the same version and carry the same `SHA256SUMS` in every `.agents/skills/aquarium-*/` as the project.
A restore is the reverse of the prune: packages go back where they were, texts and keys in the template's order; a
file with marks of the restored block whose own owner is still removed stays away, and the script names it; the files
it changed it formats like the prune (SET-03). Besides
the blocks it takes `--without-language <code>`, `--pointer <tool>` and `--template-only` (not with `--restore`),
`--dry-run` and `--no-lock`; it never follows a link. The restored block is then adapted to the project like any
other code, in a planned step.

**Why.** Needs change; a removed block must come back exactly as it was tested, matching the rest of the project.

**Rejected alternatives.** "Restore from the newest template": the block could depend on core changes the project does
not have yet; updating is a separate step (REL-12). "Rewrite the block by hand": the tested version already exists.

**Applies when.** The setup step and any later need for a removed block.

> **File:** `.agents/skills/aquarium-architecture/references/guide-blocks.md`

# Guide: building blocks in practice

How the agent keeps, removes and brings back building blocks, gives every file its owner, and edits files that hold
parts of several blocks. Not binding by itself; the rules are BLK-01 to BLK-05 in [rules-blocks.md](rules-blocks.md).
Asking for the blocks is PLN-05 in `aquarium-planning`; the setup step that removes them is SET-03 in
`aquarium-setup`.

## 1. The blocks

"Building block" means a removable part of the template; "module" means only a business module (ARC-02). Everything
else is the base, always there (BLK-01).

| Block | Kind | Kept when |
| --- | --- | --- |
| `two-factor` | asked | the user wants sign-in with a second factor |
| `backup-encryption` | asked | the user wants encrypted backups |
| `external-db` | asked (`working_data`) | working data lives in an external database |
| `installable-app` | asked | the user wants the program as an installable app |
| `feedback` | asked | accounts should hear or be notified when their jobs end |
| `external-access` | asked, always | other programs reach the program from outside (API with tokens, MCP) |
| `sortable` | by need | a list the user reorders |
| `dashboard` | by need | a view whose tiles the user arranges |
| `panes` | by need | list and detail side by side, resizable |
| `user-secrets` | by need | a function signs in elsewhere with the access data of the user it runs for |
| `example`, `example-db` | reference | never: they show the patterns and go in the setup step |

Each block's files, packages, texts, contracts and the one sentence it is explained with are in
`config/build/blocks.toml`; `docs/architecture.md` "Base and building blocks" lists the ones the program kept.

## 2. Deciding

- **Asked blocks** follow the user's answer to their mandatory item, in every planning (PLN-05). The agent explains
  each with the block's sentence from `blocks.toml` and its consequence, never with the tool's name.
- **Blocks by need** are the agent's list under `building_blocks` in the plan, each with the function that needs it;
  the user confirms the list with the plan, the design phase confirms it for the interface (BLK-04, PLN-16).
- **Never a replacement.** A function a block covers is built with the block, not with another library; a block the
  plan did not keep and that becomes necessary is restored (§4), not rebuilt.

## 3. Removing

```bash
scripts/prune --dry-run two-factor sortable    # shows every file, line, package, text and contract it would remove
scripts/prune two-factor sortable
```

`scripts/prune` removes the blocks' files, their marked lines and regions in shared files, their texts in every
language, their Python and npm packages (then `uv.lock` and `package-lock.json` follow, unless `--no-lock`), their
toolchain entries and their contracts. It also removes every block that can no longer work without the removed ones
(`requires` in `blocks.toml`). It never touches `playground/` and never follows a link. The setup step runs it with the
plan's list (SET-03); the closing milestone runs it for blocks that turned out unused (FIN-06). Afterward the gates
run as the step's level asks (`aquarium-testing`).

## 4. Bringing one back

```bash
scripts/prune --restore dashboard              # from the template repository at the tag of the project's version
scripts/prune --restore dashboard --from ../aquarium-template   # from a local copy of the same version
```

The source must be the template version in `[standards]` of `config/build/targets.toml`, with the same `SHA256SUMS` in
every skill; a newer template is refused, because the block could need core changes the project does not have
(BLK-05). Blocks the restored one requires come back with it. Packages, texts and keys return to their places; a
marked part whose own file belongs to a block that is still removed stays away, and the script names it. Then the
block is adapted to the program in a planned step: its section of the workbench, its texts, its tests green.

To move to a newer template version first, update the standards (`aquarium-release`), then restore.

## 5. Owners

A structural test (`test_every_file_has_exactly_one_owner`) gives every file of the repository exactly one owner in
`blocks.toml`: the core, the project (`[project]`), one block, an optional interface language, the pointer file of one
AI tool, or template-only (BLK-03). Another test fails for a glob that matches no file.

- A file the program adds belongs to `[project]` almost always: a new module's folder
  (`"src/app/modules/<name>/**"`), its tests, its frontend folder, its docs, `records/` and `deploy/`. A program adds
  no block of its own.
- A file that only makes sense with a kept block (a test of the program's dashboard tiles) belongs to that block, so
  that a later removal takes it along.
- When a glob of `[core]` or `[project]` and a block's glob both match, narrow one of them; never list a file twice.

## 6. Markers in shared files

Shared files (`bootstrap.py`, `wiring.py`, `pyproject.toml`, `compose.yaml`, `Dockerfile`, the docs, Vue and TypeScript files)
carry the parts of each block between markers. `scripts/prune` cuts exactly what the markers enclose:

| Form | Where |
| --- | --- |
| `# aquarium:block <name>` at the end of the line | one line of Python, TOML, YAML, the Dockerfile |
| `# aquarium:begin block <name>` … `# aquarium:end block <name>` | several lines; also every statement that the formatter could break across lines |
| `// aquarium:block <name>`, `// aquarium:begin block <name>` … | TypeScript and Vue scripts |
| `<!-- aquarium:block <name> -->` at the end of the line, `<!-- aquarium:begin block <name> -->` … | Markdown |
| the HTML comments `aquarium:template` at the end of the line, `aquarium:begin template` … `aquarium:end template`, without a name; after a block's marker on the same line | Markdown in `docs/` and section 0 of `AGENTS.md` only: a part that speaks only about the template, which `--template-only` removes (SET-04) |
| `# aquarium:begin template` … `# aquarium:end template`, each alone on its line | `scripts/gates` only: lines that only the template needs; `--template-only` removes them too (SET-04) |
| the key prefixes in `texts` of `blocks.toml` | the i18n files (JSON has no comments) |
| `package_keys` in `blocks.toml` | top-level keys of `frontend/package.json` |
| `settings` in `[template_only]` of `blocks.toml` | keys of the agents' settings files that only the template has (SET-04) |

Working around them:

- **Add the program's own code outside every marker.** Code inside a block's region goes when the block goes.
- **Code that exists only with a kept block** (wiring the program's dashboard tiles) goes inside a region of that
  block, so the closing milestone can still remove it.
- **Never a single-line marker on a line the formatter may break;** use `begin`/`end`. A single-line marker on an
  import inside parentheses needs the marker on every line of it, as `bootstrap.py` shows.
- **After `ruff check --fix` or a formatter run, look at the markers:** the import sorter can move an import of a block
  into another block's region, or out of its own.
- **A string that contains marker text** (a test of the markers, a message) is split in the source
  (`"aquarium" + ":block …"`), or `scripts/prune` would cut it.
- **Never edit a marker by hand** to change what a block owns; the block's content belongs to the template version,
  and a restore brings it back as it was.

> **File:** `.agents/skills/aquarium-architecture/references/guide-design.md`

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
- **The platform** is the program's machinery: loaders, logging, i18n, secrets, `ConfigFiles`, the documents and
  their writer, the databases with `orm.py`, Halo, the gateways, the tool runner, `outgoing`, `notify`, the
  regulators. A module uses it only in its adapters. Before writing anything that loads, caches, retries, writes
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

> **File:** `.agents/skills/aquarium-architecture/references/guide-modules.md`

# Guide: business modules

How to cut a program into business modules, add one, give it a public interface, let modules work together and move
code between them. Not binding by itself; the rules are ARC-02, ARC-03, ARC-04 and ARC-05 in
[rules-architecture.md](rules-architecture.md), the plan's module cut is PLN-10 in `aquarium-planning`.

## 1. Cutting the modules

The module cut is part of the plan, for the whole program, even when the first version builds only part of it
(ARC-03, PLN-10). A good cut keeps a change to one feature inside one module.

**A module is a business area** when most of these hold:

- it has **its own data**: tables or documents no other module writes;
- it has **its own use cases**: commands a user would name with the area's words (`new invoice`, `run import`);
- it has **its own words**: the requirements talk about it with nouns the other areas do not use;
- it **changes for its own reasons**: a new tax rule touches invoices, not the photo import.

**Bad cuts and what they lead to:**

| Cut by … | Example | What goes wrong |
| --- | --- | --- |
| technique | `models`, `database`, `utils`, `api`, `services` | every feature touches every module; the layers inside each module already separate technique |
| entity, one module per table | `customer`, `address`, `phone` | one business change crosses three modules; their use cases need each other's inside |
| screen or page | `dashboard_page`, `settings_page` | the interface changes more often than the business; the catalog, the CLI and the API have no screens |
| role | `admin`, `user` | rights are a matter of the catalog entry (SEC-09), not of the structure |
| step of a pipeline | `read`, `transform`, `write` | one function is spread over three modules; none of them can be tested on its own |

**Size.** A module with a single use case and no data of its own is usually part of another. A module whose use cases
fall into two groups that share no data and no words is two modules. Three to eight modules are common for a
larger program; a small one may have one.

**What the base already has.** `system`, `accounts`, `jobs`, `schedules`, `backup`, `transfer`, `protection` and
`connections` are base modules, and the building blocks `dashboard` and `user-secrets` bring `dashboard` and `vault`. A
program never writes a second one of these: it builds on them (ARC-15 "Build on what is there"). Batch work is a task of the module that owns the work, run
by `jobs`; a timed run is a `schedulable` command, kept by `schedules`; an upload is a purpose of `transfer`.

**Who owns a piece of data.** Each table and each document group belongs to exactly one module, the one whose use
cases change it. Others never read its rows; they ask its use case (§5).

**Example**, a program that imports photos from a NAS folder, tags them and builds albums:

| Module | Business area | Use cases | Depends on | Status |
| --- | --- | --- | --- | --- |
| `library` | the photos the program knows: path, checksum, date, camera | `run import`, `dir photo`, `type photo`, `del photo` | – | in this scope |
| `tagging` | tags and how photos get them | `new tag`, `dir tag`, `run tagging` | `library` | in this scope |
| `albums` | albums the user builds from photos | `new album`, `edit album`, `dir album`, `export album` | `library` | planned, not built yet |

Not modules here: `nas` (a file area behind the `library` port), `exif` (a tool adapter of `library`), `thumbnails`
(working data `library` makes for the user). The column "Depends on" is filled only for a declared dependency (§5.3);
modules that only fill each other's ports do not depend on each other.

## 2. Names

- The module, its objects in the catalog, its texts and its classes use the words of the requirements, one word per
  concept: if the user says "album", it is `albums`, `new album`, `Album`, never `collection` in one place and
  `gallery` in another.
- A module is named after its area, lower case, as the domain says it (`library`, `invoices`). A use case is named
  after what it does for the user (`CreateExclusion`, `ChecksumFiles`), a port after what the module needs
  (`ExclusionStore`, `ChangeGuard`, `Checksummer`), an adapter after the means (`DjangoExclusionStore`,
  `Sha256sumTool`, `AreaFileStore`).
- When a language besides English is a documentation language, the settled terms go into `docs/glossary.md` (DOC-07) the
  moment they are settled.

## 3. Adding a module, every file

For a module `invoices` with one table and its first command:

```text
src/app/modules/invoices/
  __init__.py                       docstring: what the module is for; the public interface in __all__
  domain/__init__.py
  domain/invoice.py                 Invoice, InvoiceList, InvoiceReport, InvoiceNotFoundError, check_customer()
  application/__init__.py
  application/ports/__init__.py
  application/ports/invoice_store.py    InvoiceStore(Protocol)
  application/use_cases/__init__.py
  application/use_cases/manage_invoices.py   ListInvoices, CreateInvoice, …
  application/settings.py           InvoicesSettings, only if the module has settings
  adapters/__init__.py
  adapters/apps.py                  InvoicesConfig(ProgramApp)
  adapters/models.py                the Django models, explicit db_table
  adapters/migrations/              from scripts/migrations.py new
  adapters/django_invoices.py       DjangoInvoiceStore
tests/unit/modules/invoices/test_invoices.py
tests/fakes/invoices.py             InMemoryInvoiceStore
tests/contract/test_invoice_store_contract.py
```

Outside the module:

| File | Entry |
| --- | --- |
| `pyproject.toml` | `"app.modules.invoices",` in the contract "modules are independent until the plan declares a dependency" |
| `config/build/blocks.toml` | `"src/app/modules/invoices/**"`, `"tests/unit/modules/invoices/**"`, the fake and the contract test in `[project].files` |
| `src/app/wiring.py` | `wire_invoices(parts)` with the store and use cases, its name in `WIRINGS`; `"app.modules.invoices.adapters.apps.InvoicesConfig",` in `DJANGO_APPS`; `"invoices": InvoicesSettings` in `SETTINGS` when it has settings (never `bootstrap.py`, QUA-14) |
| `src/app/entrypoints/cli/render_project.py` | its renderers in `PROJECT_RENDERERS`, the line below a `dir` in `PROJECT_FOOTERS` (`aquarium-backend`) |
| `src/app/catalog/commands.py` | the commands (`aquarium-backend`) |
| `config/frontend/i18n/<lang>.json` | the texts of its commands and errors, in every UI language |
| `config/build/data_map.toml` | only a place the module adds on `/config` (`program/<module>/`), on `/data` or in the external database; its tables of `program.sqlite` get their bound in `PROJECT_STORES` or `PROJECT_FIXED` of `tests/support/project_stores.py` instead (DAT-17) |
| `config/build/facts_in_code.toml` | only for a collection at module level that is logic, with the code that depends on it; facts are rows (DAT-15) |
| `docs/architecture.md` | its rows in "Modules" and "Ports and adapters" |

The import-linter contracts for the layers use wildcards (`app.modules.*.domain`) and bind the new module from its
first file; only the independence contract names each module, and a structural test makes sure it does.

## 4. The public interface

`app.modules.<name>` (its `__init__.py`) is everything others may know of the module (ARC-04). It exports:

- the use cases `wiring.py` wires and the catalog names,
- the domain values a use case returns and the errors it raises, because entry points show and translate them,
- the ports another part fills (when the wiring hands in a provider) and the settings dataclass,
- constants others need, such as `ENDED_KEEP` in `example`, which `wiring.py` hands to the clean-up of ended
  approvals.

It does not export the adapters: `wiring.py` imports them from their files
(`app.modules.example.adapters.area_files`), and nobody else needs them. It does not export helpers the use cases
call internally.

```python
"""The invoices module: invoices the program writes for its customers, their numbers and their state.

The names below are its public interface (ARC-04).
"""

from app.modules.invoices.application.ports.invoice_store import InvoiceStore
from app.modules.invoices.application.use_cases.manage_invoices import CreateInvoice, ListInvoices
from app.modules.invoices.domain.invoice import Invoice, InvoiceList, InvoiceNotFoundError, InvoiceReport

__all__ = [
    "CreateInvoice",
    "Invoice",
    "InvoiceList",
    "InvoiceNotFoundError",
    "InvoiceReport",
    "InvoiceStore",
    "ListInvoices",
]
```

Keep it small. Every name in it is a promise: changing it changes `wiring.py`, the catalog, the renderers, and,
through the catalog, the API (UI-18). A name that only a test wants is no reason to export it; tests reach the
module's inside directly.

## 5. Modules working together

The template's own modules import nothing from each other; the independence contract keeps it so until the plan
declares a dependency. That is deliberate: a module that does not know another can be built, tested and changed on
its own, and no cycle can ever form.

### 5.1 A port of its own, filled by the wiring (the usual way)

The consumer says what it needs, in its own words; the wiring hands in the object of the other module that does
it. `example` must make a change reversible before a job writes a file. It does not import `protection`:

```python
# modules/example/application/ports/change_guard.py
class ChangeGuard(Protocol):
    """Makes a change to a user's file reversible before it happens."""

    def before_change(self, path: Path, *, job: int) -> None: ...
    def after_change(self, path: Path, *, job: int) -> None: ...
```

```python
# wiring.py, in wire_example: parts.protect is ProtectChange of module protection, built by bootstrap.py
checksum = ChecksumFiles(files, sha256sum, parts.protect, exclusions, SettingsOf(...))
```

`ProtectChange` (module `protection`) has the shape of `ChangeGuard`; the type checker confirms it at the wiring.
The consumer's tests use a fake guard; `protection` can change everything behind `ProtectChange` without touching
`example`. Use this way whenever one module needs another to **do** something: check, record, notify, look up.

### 5.2 An extension point of the base, matched by shape

The base runs some kinds of work for every module and declares the shape it expects as a `Protocol`. A module
implements the shape **without importing it**; `wiring.py` registers the object in `ProjectParts`:

| Extension point | Shape | Registered in `wiring.py` |
| --- | --- | --- |
| batch work as a job | `Task` (`name`, `items()`, `process()`), `JobStart`, `JobEnding` (module `jobs`) | `parts.tasks[...]`, `parts.starts[...]`, `parts.endings[...]` |
| cleaning up after a deleted account | `AccountCleanup` (`name`, `forget_account()`) (module `accounts`) | `parts.account_cleanups.append(...)` |
| an upload or a download | `UploadPurpose`, `DownloadPurpose` (module `transfer`): a name, who may use it, and a callable around the module's use case | `parts.uploads.append(UploadPurpose("files", Access.ADMIN, _saved(save)))` |
| an external program | `ToolWrapper` (`platform/tools.py`) | `parts.wrappers.append(...)` |

`ChecksumFiles` is a `Task`, `ForgetAccountExclusions` an `AccountCleanup`, and neither file imports `jobs` or
`accounts`. This is how a module joins the program's own machinery; never by importing it.

### 5.3 A declared dependency

When a module works with another module's **values** themselves (an invoice is made from an `Order` with its lines),
a port that copies every field of `Order` would be shallow. Then the dependency is declared:

1. The plan's module cut names it: `invoices` | … | Depends on: `orders`.
2. `pyproject.toml`, in the independence contract, one line:

   ```toml
   ignore_imports = ["app.modules.invoices.application.** -> app.modules.orders"]
   ```

3. `invoices.application` imports only from `app.modules.orders`, the public interface. A deep import
   (`app.modules.orders.domain.order`) stays red; a line in `ignore_imports` no import uses fails as well.

The domain stays without it (ARC-05: the domain imports only the kernel); the adapters stay without it. Never declare
both directions: two modules that need each other's values are one module, or share a part that belongs to a third.

### 5.4 Data and transactions across modules

- A module never reads or writes another module's tables or documents, not even through Django's ORM in an adapter.
  It asks the owner's use case through one of the ways above.
- One use case, one unit of work. A change that must be atomic across the data of two modules is a sign that the data
  belongs to one module. Across `core.sqlite` and `program.sqlite` there is never a transaction (DAT-03): a program
  module refers to an account by its name and cleans up through `AccountCleanup`.
- A module never relies on another module's internal order of events. What must happen after a change is either part
  of the same use case or registered with the base (a `JobEnding`, an `AccountCleanup`).

## 6. Splitting, merging, moving code

A change of the module cut is a plan change (ARC-03), agreed with the user like any other. Then:

1. **Pin the behavior first.** Tests at the public interfaces involved: the use cases, the catalog commands; where
   tests are missing, characterization tests that record today's results, odd ones included. They stay.
2. **Move one owner at a time:** one use case with its domain values, its port and its adapter; run the tests; then
   the next. The program builds and the gates pass after every move.
3. **Keep the outside stable.** Command keys, objects, options and the `--json` fields are the program's interface
   (CLI-08, UI-18); a move inside the program changes none of them. Texts keep their keys.
4. **Tables move with a migration**, in a step of their own: the model moves to the new module's app with its
   `db_table`, and the migrations of both apps record the move (`aquarium-data`). Documents move to the new group
   through their writer (DAT-07).
5. **Tests move with the code** (`tests/unit/modules/<new>/`, the fakes, the contract tests); old tests of the old
   pieces go once the tests at the new interface cover the same behavior. A test that has to change because code
   moved, while the behavior stayed, tested the inside.
6. **Update the rest:** the independence contract, `blocks.toml`, `docs/architecture.md`, the plan's module cut, and
   the ADR when the move follows a decision worth explaining (guide-review.md §6).

> **File:** `.agents/skills/aquarium-architecture/references/guide-review.md`

# Guide: reviewing and improving the structure

How the agent finds where the structure of a program makes change hard, presents what it could do about it, and
carries out what the user chooses. Not binding by itself; the rules are ARC-03, ARC-04, ARC-08 and ARC-13 in
[rules-architecture.md](rules-architecture.md), the reviews are REV-01 in `aquarium-review`, the ADR and the learning
loop DOC-03 and DOC-14 in `aquarium-documentation`.

## 1. When

- **At the end of a milestone,** as part of the rule review (REV-01): are the patterns of the template followed, and
  did the milestone leave a place that is harder to change than it should be?
- **When a change was hard:** a small feature touched five files in three modules, a test needed half the program, a
  bug had to be fixed in two places.
- **When the user asks** to look at the structure, or before a larger extension cycle.

Never in the middle of a step: a structural change is its own step in the plan. While building, note the friction
and name it in the step's report; the review picks it up.

## 2. Where to look

Start with the user's direction when there is one. Otherwise follow the changes, because improving code that never
changes pays nothing:

```bash
git log --since="3 months ago" --format= --name-only -- src/app | sort | uniq -c | sort -rn | head -20
```

The files at the top are the hot spots. Read the plan's module cut, `docs/architecture.md`, the ADRs in `docs/adr/`
and `records/decisions.md` first: a candidate an ADR rejected for a reason that still holds is not raised again; one
whose reason no longer holds is raised with the ADR named.

## 3. Signals

| Signal | How to see it | Usual remedy |
| --- | --- | --- |
| logic in an entry point, a model, a template, a Vue page | an `if` about the business outside `domain/` and `use_cases/`; `test_entry_points.py` catches imports, not every `if` | move it into the use case or the domain (ARC-13) |
| a shallow use case or port | `__call__` forwards to one store method; a port repeats a library's methods | merge into a deeper use case; shape the port by the caller (guide-design.md §3) |
| understanding one concept needs many small pieces | following one command means opening eight files of two lines each | merge the pieces behind one interface |
| a module reaching into another | an `ignore_imports` line nobody planned; a module reading another's table through Django | a port of its own, filled by the wiring (guide-modules.md §5) |
| two modules that always change together | `git log` shows them in the same commits | they are one business area: merge, or move the shared part |
| a second pattern for a concept | a second way to page, to call a tool, to load a file, to retry | the template's pattern (ARC-08); the variant goes |
| a port without a fake or contract test | `tests/fakes/` and `tests/contract/` lack it | write them, or drop the port if nothing is behind it |
| tests that break on every refactoring | tests call private helpers, check internal state, mock a class inside the module | test at the use case through its ports' fakes |
| state at module level | a dict, a list or a counter changed at run time | the database or the cache of its kind (ARC-01) |
| a module named after a technique | `utils`, `common`, `helpers`, `services` | spread its pieces to the business areas they belong to |
| business in the kernel or the platform | a program's own type or rule in `app.kernel` or `app.platform` | into the owning module |

Test each suspect by deleting it in your head: if its callers would each have to do its work, it earns its place; if
they would only call one level deeper, it is a candidate.

## 4. What sits behind a candidate

How a deepened piece is tested depends on what it reaches, and that decides whether a port is needed at all:

| Behind it | Example | Port? | Tested with |
| --- | --- | --- | --- |
| nothing but values | a calculation, a state machine | no | unit tests of the domain, directly |
| the program's own storage | a table of `program.sqlite`, a document group | yes, the store | the fake in unit tests; the real store against SQLite in the contract and integration tests |
| another module | the undo log of `protection` | yes, the consumer's own | a fake of the consumer's port |
| the world outside | a tool, a share, a service, the clock | yes | the fake; the adapter in contract and integration tests |

Merge where nothing is behind it; a port belongs only where something real varies between the program and its tests.

## 5. Presenting candidates

Present them in the reply, most valuable first; each one with:

- **Files:** the modules and files involved.
- **Problem:** one sentence, what makes change hard today.
- **Change:** one sentence, what would be different.
- **Gain:** where future changes would land (one place instead of several), what callers would no longer need to
  know, how the tests would get simpler.
- **Cost and risk:** the step it needs, the tables or public names it touches, whether the module cut changes.
- **Strength:** strong, worth exploring, or speculative.

Then a recommendation: which one first, and why. Propose no interfaces yet; ask the user which candidate to explore
(`aquarium-questions`).

When the user picks one, walk its decisions one at a time: the shape of the new interface (design it twice,
guide-design.md §3), what moves, what the tests will check, what stays as it is. A change of the module cut or of a
public interface is a plan change (ARC-03); it becomes a step with its acceptance criteria, built as
guide-modules.md §6 describes, with the tests that pin today's behavior first.

## 6. Decisions worth an ADR

An ADR in `docs/adr/` (DOC-03, template `adr.md` in `aquarium-main`) records a decision when all three hold:

1. **Hard to reverse:** changing it later would cost a real step.
2. **Surprising without its reason:** the next agent reading the code would wonder why, and might "fix" it.
3. **A real choice:** there were alternatives, and one was taken for reasons that belong to this program.

Typical ones in an Aquarium program: a declared dependency between two modules; a module cut that differs from the
obvious one; a candidate the user rejected for a reason that will still hold (so the next review does not raise it
again); a tool beyond the package (STK-06, always); a deviation under the deviation authority (PRI-03, AUT-07).
Not worth one: following a rule, an easy choice that is easy to undo, a preference of the moment. Settled words go
into `docs/glossary.md` when the program has one (DOC-07), the moment they are settled.

## 7. Mistakes become rules

When the agent itself made an architectural mistake (a second pattern, logic in a view, a module reaching into
another), it says so, with the reasoning that led to it, and the missing rule goes into `AGENTS.md`, "Project rules",
in the rule form (DOC-14, PRI-10). A gap that is not specific to the program goes into
`records/standards-feedback.md` (REV-05). The next session then does not repeat it.

---

# Skill: aquarium-backend
> **When to use:** The Python side of an Aquarium program and how its code is written: a program function as use case and catalog command, naming the command with the fixed verbs, the catalog entry and its flags, the wiring in wiring.py, CLI output and texts, errors and exit codes, the HTTP API that follows from the catalog, long work as jobs and tasks, schedules, waiting approvals, uploads and downloads through transfer, calls to other services, module settings, notifications. Use when: adding or changing a program function, a command, its arguments or result, an error message, a job, a task, a schedulable command, an upload or download, a call to another service, a setting of a module, or a backend check fails. Not for: where files and data live, tables, migrations, formats and backups (aquarium-data), the Vue app (aquarium-frontend), module boundaries and layers (aquarium-architecture), test levels and gates (aquarium-testing).
> **Files:** `SKILL.md`, `references/rules-cli.md`, `references/rules-jobs.md`, `references/rules-server.md`, `references/guide-commands.md`, `references/guide-jobs.md`, `references/guide-outside.md`

> **File:** `.agents/skills/aquarium-backend/SKILL.md`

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

> **File:** `.agents/skills/aquarium-backend/references/rules-cli.md`

# Command line (CLI)

The Aquarium CLI, the command standard of every Aquarium program: one command catalog, Linux structure with fixed
verbs, one name per thing, the same commands in single calls, the interactive shell and the MCP server. Load this file
whenever a command is planned, added or changed. `myprog` stands for the program name (SET-10).

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## CLI-01 The CLI is mandatory and complete

**Rule.** Every program has a CLI, and it is complete: everything the user can do in any interface (web, MCP) can also
be done with a CLI command. A parity test checks that every use case reachable from an interface has its command.
Every command supports `--json`.

**Why.** The CLI is the interface for scripts, schedulers, containers without a browser and AI agents. A function that
exists only in the web interface cannot be automated.

**Rejected alternatives.** "CLI only for batch functions": users then need the browser for tasks that a script could
do. "The web API is the automation interface": it needs a running server, authentication and HTTP; a command needs
none of that.

---

## CLI-02 One command catalog is the single source

**Rule.** Every command is defined once, in the command catalog (`app.catalog`): name, object type, arguments with
type, requirement and default, short and long description, at least one example, JSON output schema, possible exit
codes, permission level, whether it changes or deletes data, whether calling it again changes nothing more
(`idempotent`, MCP-03), whether it changes a record with a version, a
limit of API calls for an expensive command, and whether it is long-running: then it runs as a job (`queued`, with its
time limit and whether an interrupted job may run again, DAT-10). From the catalog are generated: the `argparse` parser, the shell
commands, the HTTP API with its OpenAPI document (UI-18), the MCP tools (MCP-01), `--help`, `--help --json`,
`docs/cli.md` and `docs/openapi.json`.

The parser is always built with `argparse` from the standard library.

**Why.** Five places that describe the same command drift apart within weeks. One catalog makes CLI, shell, MCP and
documentation agree by construction.

**Rejected alternatives.** "click or typer": third-party dependencies for what the standard library does, and their
decorators would become a second place that defines commands. "Hand-written `docs/cli.md`": it drifts (DOC-10).

---

## CLI-03 Command form: Linux structure, fixed verbs

**Rule.** Every command has this form:

```text
myprog [global options] <verb> [<object>] [<arguments>] [--options]
```

- Everything lowercase; names of several words use hyphens (`--keep-last`, `photo-album`).
- The verb comes first, then the object. A verb from CLI-04 whose fixed meaning fits exactly, the verbs for functions
  a program adds included; otherwise the way of CLI-10: an object type, a task or, last, a verb of the program's own.
- The object type is always singular (`job`, `backup`, `user`).
- Options in GNU style: `--name value` or `--name=value`; `--` ends the options; `-` stands for stdin or stdout.

Examples:

```text
myprog dir job --status failed --sort date
myprog type job 42 --json
myprog new user anna --role admin
myprog edit user anna --role viewer
myprog del job 42 --yes
myprog set log.level debug
myprog run import --input /media/scans --dry-run
myprog restore myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz --dry-run
```

**Why.** Linux conventions make the commands work with pipes, scripts and every tool that expects them. Fixed verbs
are short and unambiguous, and they give every program the same vocabulary.

**Rejected alternatives.** "Subcommand per object (`myprog job list`)": the object-first form multiplies verbs per
object and invites different verbs for the same action. "Shell verbs (`ls`, `rm`)": cryptic for users without a
Linux background.

**Applies when.** Every command.

---

## CLI-04 Fixed verbs and their meaning

**Rule.** These verbs have a fixed meaning, which is never reinterpreted:

| Verb | Meaning |
| --- | --- |
| `dir` | list objects of a type, in pages (CLI-06); `--sort name\|date\|size`, `--reverse`, `--limit`, `--after`, `--since`, `--until`, type-specific filters |
| `type` | show one object completely |
| `new` | create an object |
| `edit` | change fields of an object (`--field value`) |
| `del` | delete an object (confirmation) |
| `copy` | duplicate an object |
| `move` | move an object to another place or group |
| `ren` | rename an object |
| `find` | search objects by text or properties |
| `tree` | show a hierarchy |
| `set` | settings: `set` (all), `set <key>`, `set <key> <value>`, `set <key> --reset`; `--role <role>` or `--user <name>` for one role or account (FMT-10) |
| `backup`, `restore`, `verify` | create, restore, verify a backup |
| `run` | start a defined task or pipeline as a job |
| `stop` | cancel a running job |
| `cont`, `retry` | continue a job; retry its failed items |
| `hold`, `unhold` | hold a schedule back, so that it runs at none of its times; let it run again |
| `undo` | reverse the recorded changes of a job (data protection, DAT-12) |
| `import`, `export` | take data in from outside; give data out (`export <object>`: every row of `dir <object>` as CSV, DAT-06) |
| `migrate` | bring a database outside `/config` to the revisions of this version (`migrate external`, DAT-13) |
| `health`, `status` | state for the health check (exit code and a short line only); overview like the status page |
| `serve`, `shell`, `mcp`, `manage` | web server, interactive shell, MCP server (only with the block `external-access`, MCP-01), Django's maintenance commands (UI-04) |

**Verbs for functions a program adds.** The template builds one of these itself: `check`, in its example command
`check file`. A program that adds such a function takes its verb from here, with exactly this meaning, for every
object type alike. A verb is never stretched to do a neighbor's work, and no two verbs share a meaning: "Not the same
as" names the nearest verbs and what they do instead. A pair (`archive`, `retrieve`) is an action and its reversal.

*Recycle bin, versions and archive*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `undelete` | bring an object back from the program's recycle bin | `restore` (a whole backup), `undo` (the changes of a job), `revert` (an earlier version) | `myprog undelete photo 812` |
| `expunge` | empty the recycle bin for good: nothing in it can come back (confirmation) | `del` (one object, into the bin where there is one), `purge` (old versions) | `myprog expunge photo --yes` |
| `purge` | delete the older versions of an object and keep the newest ones (`--keep-last <n>`, confirmation) | `del` (the object itself), `expunge` (the recycle bin) | `myprog purge document 17 --keep-last 5` |
| `revert` | bring an object back to one of its earlier versions; the versions in between stay in its history | `undo` (the changes of a job), `restore` (a whole backup), `undelete` (from the bin) | `myprog revert document 17 --revision 4` |
| `archive`, `retrieve` | take an object out of everyday use: it leaves the default lists and stays readable; bring it back | `del` (gone), `hold` (a schedule), `backup` (a copy of everything) | `myprog archive project apollo` |
| `compact` | give back the space that deleted data of an object type left behind; the content stays exactly as it was | `purge`, `expunge` (delete content), `reindex` (an index) | `myprog compact mailbox inbox` |

*Protection and access*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `guard`, `unguard` | protect an object against changes and deletion; lift the protection | `hold` (the times of a schedule), `grant` (who may see it), `encrypt` | `myprog guard album summer-2026` |
| `grant`, `revoke` | give an account or a role access to one object; take the access back, also a link or a token given out | `edit user --role` (the role of an account), `publish` (people without an account), `assign` (responsibility) | `myprog grant album summer-2026 --user anna --access read` |
| `suspend`, `reinstate` | stop an account, a membership or a subscription from being used, its data kept; let it be used again | `del` (gone), `guard` (an object against changes), `hold` (a schedule) | `myprog suspend user mallory` |
| `encrypt`, `decrypt` | encrypt the content of an object with a key the user holds; decrypt it | `guard` (against changes), `compress` | `myprog encrypt document 17 --key family` |
| `sign` | sign an object with the key of an account; `check` tells whether its signatures still hold | `approve` (a decision in a review), `guard` | `myprog sign contract 2026-07 --key anna` |

*Review and work items*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `submit` | hand an object in for review; it stays unchanged until it is approved or rejected | `send` (a message), `publish` | `myprog submit expense 311` |
| `approve`, `reject` | accept a submitted object; send it back with a reason (`--reason`) | `sign`, `close` | `myprog reject expense 311 --reason "receipt missing"` |
| `close`, `reopen` | finish an open item (a task, a ticket, an order, a loan, a period); open it again | `del` (gone), `archive` (out of everyday use), `resolve` (a conflict) | `myprog close ticket 77` |
| `assign`, `unassign` | make an account responsible for an object; take the responsibility away | `grant` (access), `allocate` (a share of a limited resource) | `myprog assign ticket 77 --user anna` |
| `publish`, `unpublish` | make an object visible to people without an account of the program (a public link, a page, a feed); take it back | `grant` (accounts of the program), `export` (a file), `send` (one recipient) | `myprog publish album summer-2026` |

*Marks and order*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `tag`, `untag` | give objects a tag the user chooses; take it off | `classify` (by rules or a model), `flag`, `move` (into a group) | `myprog tag photo 812 --tag beach` |
| `flag`, `unflag` | mark an object for the attention of the people who review it; clear the mark | `tag` (sorting), `pin` (order) | `myprog flag comment 5120 --reason spam` |
| `pin`, `unpin` | keep an object at the top of its lists; let it take its usual place | `renum` (positions), `guard` | `myprog pin note 12` |
| `rate` | give an object a rating on the scale of its type | `tag`, `flag` | `myprog rate recipe 31 --stars 4` |
| `renum` | give the entries of an ordered list new position numbers, the order unchanged | `ren` (the name), `move` (the place), `swap` | `myprog renum playlist party` |
| `swap` | exchange the places of two entries of an ordered list | `move` (one entry), `renum` | `myprog swap track 4 7` |
| `shuffle` | put the entries of an ordered list in a random order | `renum`, `swap` | `myprog shuffle playlist party` |

*Joining, splitting, comparing*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `merge` | join two objects of one type into one: the second goes into the first, which stays (confirmation) | `collate` (compares, changes nothing), `link` (both stay), `copy` | `myprog merge contact 41 57` |
| `split` | divide one object into several of its type (by pages, by size, by a field) | `extract` (takes a part out, the object stays whole), `merge` | `myprog split document 17 --pages 1-3,4-9` |
| `link`, `unlink` | make a relation between two objects, which both stay as they are; remove the relation | `merge` (one remains), `connect` (an outside service) | `myprog link photo 812 --contact 41` |
| `collate` | compare two sources by a key: the pairs, and what is left on each side; changes nothing | `merge`, `reconcile` (records the pairs), `compare` (two versions) | `myprog collate invoice --input supplier.csv --by number` |
| `compare` | show the differences between two objects of one type or two versions of one object; changes nothing | `collate` (many entries by a key), `check` | `myprog compare document 17 --revision 3 --against 4` |
| `reconcile` | match the entries of two sources by a key and record each pair as settled; what is left stays open | `collate` (only reports), `merge` | `myprog reconcile payment --input payments.csv --by reference` |
| `resolve` | settle a conflict between two versions of an object by choosing the one that stays | `merge`, `close` (an open item), `revert` | `myprog resolve conflict 9 --keep theirs` |

*Many objects and derived data*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `replace` | change one field of every object a filter selects (filters as in `dir`; confirmation with the count, `--dry-run`) | `edit` (one object) | `myprog replace photo --field place --value Berlin --album trip --dry-run` |
| `reindex` | rebuild the index or search index of an object type | `compute` (values), `compact` (space) | `myprog reindex document` |
| `count` | count the objects a filter selects and print the number alone | `dir` (lists them), `sum` | `myprog count photo --album trip` |
| `sum`, `average` | add up one numeric field of the objects a filter selects; their mean; print the number alone | `count` (how many), `compute` (stores values) | `myprog sum expense --field amount --since 2026-01-01` |
| `compute` | calculate the derived values of objects (totals, statistics, scores) and store them | `sum` (prints one number), `reindex`, `render` | `myprog compute invoice --since 2026-11-01` |
| `render` | make the output form of an object (PDF, image, page) as a file; the object stays as it is | `convert` (the object's own format), `print`, `export` (data as CSV) | `myprog render invoice 2026-114 --output invoice.pdf` |
| `classify` | give objects categories by rules or a model | `tag` (chosen by the user) | `myprog classify mail --since 2026-11-01` |
| `summarize` | write a short summary of the text of an object | `sum` (adds numbers), `translate` | `myprog summarize document 17` |
| `translate` | translate the text of an object into another language | `convert`, the global option `--lang` (the language of the messages) | `myprog translate document 17 --into de` |
| `check`, `repair` | check the objects of a type against their own rules and report what is wrong, changing nothing; fix what `check` found | `verify` (a backup), `health` (the program), `reindex` | `myprog check document` |

*Content and formats*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `convert` | change the stored format of an object (an image to PNG, a document to PDF/A) | `render` (a file of the output form), `export` | `myprog convert photo 812 --format png` |
| `compress`, `expand` | make the stored content of an object smaller without loss; give it back its original size | `compact` (the free space of a type), `extract` | `myprog compress scan 17` |
| `extract` | take a part out of an object as an object of its own (a file from an archive, a page, the text of a scan); the object stays whole | `split` (divides all of it), `expand` | `myprog extract archive 3 --path invoices/2026-114.pdf` |
| `strip` | remove the metadata embedded in a file (location, camera, author) and keep its content | `anonymize` (fields of records), `redact` (visible content) | `myprog strip photo 812` |
| `anonymize` | replace the personal data in the fields of objects, so that no person can be named; the objects stay | `del` (gone), `strip`, `redact` | `myprog anonymize customer --until 2019-12-31` |
| `redact` | black out chosen parts of the visible content of a document for good | `strip`, `anonymize`, `edit` | `myprog redact document 17 --pages 2 --pattern IBAN` |
| `rotate`, `scale`, `crop`, `trim` | turn an image or a video; change its size; cut away its edges; cut away the start or the end of audio or video | `convert` (the format), `edit` (fields), `split` | `myprog rotate photo 812 --degrees 90` |

*People and the outside*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `send` | send an object or a message to one recipient (mail, chat, another service) | `wall` (everyone signed in), `publish`, `export` | `myprog send invoice 2026-114 --to customer@example.com` |
| `wall` | send a notice to every signed-in user | `send` (one recipient), a notification over the user's services (UI-16) | `myprog wall --text "Maintenance at 18:00"` |
| `invite` | invite a person to the program; the account comes when they accept | `new user` (made at once), `send` | `myprog invite user --email anna@example.com` |
| `subscribe`, `unsubscribe` | let an account be told of the changes to an object; stop it | `monitor` (live values), `send` | `myprog subscribe project apollo --user anna` |
| `connect`, `disconnect` | connect the program to an account at an outside service (sign in there, keep the access); remove the connection | `link` (between the program's own objects), `set` | `myprog connect calendar --service caldav` |
| `synchronize` | bring an object type and an outside service to the same state in both directions; conflicts wait for `resolve` | `import`, `export` (one direction), `copy` | `myprog synchronize contact --service carddav` |
| `ping` | ask an outside service or a device whether it answers, and how fast | `health`, `status` (the program itself) | `myprog ping printer office` |
| `discover` | look for devices or services the program could add (on the network, on a bus) | `find` (the program's own objects), `ping` (one that is known) | `myprog discover printer` |
| `allocate`, `deallocate` | give a share of a limited resource (seats, licenses, rooms, storage) to an account or an object; give it back | `assign` (responsibility), `avail` (shows what is free) | `myprog allocate seat --user anna --count 2` |
| `avail` | show free capacity: free dates, stock, space | `dir` (the objects themselves), `status` (the state of the program) | `myprog avail room --since 2026-12-01 --until 2026-12-07` |
| `renew` | extend the validity of something that expires (a subscription, a certificate, a token) | `defer` (a start or a due date) | `myprog renew certificate shop` |

*Media and devices*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `print` | send an object to a printer or a print queue | `render` (a file), `export` | `myprog print invoice 2026-114 --device office` |
| `plot` | draw values as a chart, at the terminal or into an image file | `render` (one object), `sum` | `myprog plot metric temperature --since 2026-11-01` |
| `play`, `record` | play an audio or video object on an output; record from an input into a new object | `run` (a task), `scan` | `myprog play track 4 --device kitchen` |
| `say` | speak a text aloud through a speech output | `play` (a recording), `send` | `myprog say --text "Dinner is ready" --device kitchen` |
| `scan` | read pages from a scanner into new objects | `import` (files), `record` | `myprog scan document --device office --count 3` |

*Money*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `post` | make a draft entry final in the ledger; afterward only a counter entry changes it | `publish` (makes something visible), `edit` | `myprog post entry 2026-1204` |
| `void` | cancel a posted document by a counter document; both stay in the books | `del`, `undo`, `refund` | `myprog void invoice 2026-114 --reason "issued twice"` |
| `charge`, `refund` | take a payment from a customer's payment method; pay it back, fully or in part | `post`, `void` | `myprog refund payment 908 --amount 12.50` |

*Jobs*

| Verb | Meaning | Not the same as | Example |
| --- | --- | --- | --- |
| `step` | run exactly the next open item of a job, then stop it again | `cont` (all the rest), `skip`, `run` (a new job) | `myprog step job 42` |
| `skip` | pass over the next open item of a job; it counts as skipped, the job goes on | `step`, `retry`, `stop` | `myprog skip job 42` |
| `wait` | wait until a job has ended; the exit code says how it ended (ARC-11) | `type job` (the state now), `chain` | `myprog wait job 42` |
| `chain` | let a queued job start only when another has ended successfully | `run` (now), `wait` | `myprog chain job 43 --after-job 42` |
| `defer` | move the start of a queued job or the due date of an item to a later time | `hold` (a schedule), `nice`, `renew` | `myprog defer job 43 --at 2026-12-01T02:00` |
| `nice` | change the priority of a queued or running job | `stop` (cancels it), `hold` (a schedule), `defer` | `myprog nice job 42 --priority low` |
| `drain` | let a queue or a worker finish what it holds and take nothing new | `stop` (cancels), `hold` (a schedule) | `myprog drain queue imports` |
| `tail` | show the last lines of a job's output or a log; with `--follow` keep showing new ones | `type job` (all of it), `monitor` | `myprog tail job 42 --follow` |
| `monitor` | show live values (load, a queue, a device) at a terminal, refreshed until stopped; with `--json` one line of JSON per refresh | `status` (once), `tail` (lines of output) | `myprog monitor queue` |

**Why.** A verb that means the same everywhere is learned once. Fixed meanings also let agents guess commands
correctly, and the list for functions a program adds gives them the word for a common function before they invent
one.

**Rejected alternatives.** "Let each project choose its verbs": every program would speak a dialect. "Fixed verbs
only for what the template builds": every program would find its own word for a recycle bin or a bulk change.

**Applies when.** Every command.

---

## CLI-05 Global options

**Rule.** These options work with every command, also after the command:

| Option | Meaning |
| --- | --- |
| `-h`, `--help` | help for the program or the command |
| `--version` | program version (global only); in a terminal below the banner |
| `-v`, `-vv` | more output: INFO, DEBUG logs on stderr |
| `-q` | errors only |
| `--json` | machine-readable output (CLI-06) |
| `-y`, `--yes` | confirm without asking (CLI-07) |
| `-n`, `--dry-run` | show exactly what would happen, change nothing |
| `--lang <code>` | language of messages |
| `--no-color` | no colors; the environment variable `NO_COLOR` does the same |

Only these options have short forms. There are no commands `help` or `ver` and no `/?`, in the shell neither. The one
exception to "also after the command" is `manage` (UI-04): every word after it goes to Django unchanged, so the
program's own options stand before it.

`--version` prints the version line `myprog 1.4.2 (Aquarium Reef 1.0.0, Python 3.15.3)`, the Aquarium version from
`[standards]` (REL-12). In a terminal the program's banner `src/app/banner.txt` stands above it, and the line speaks
in the Aquarium tone (`myprog Version 1.4.2 (…)`, CLI-12); never with `--json` or `-q`, in a pipe or in a log. The banner is printable ASCII, LF, no tabs or trailing spaces, at most 60 columns and
10 lines: a picture or the program's name, no other words, and below it the line `><(((o> built with Aquarium`,
which the template brings and the user may remove; kept, it stays the last line, unchanged (SET-10). It is the one `.txt` of the program (FMT-03); a structural test keeps its form.

**Why.** Users and scripts expect `--help` and `--version`. A small, fixed set of global options works the same in
every Aquarium program.

**Rejected alternatives.** "A `help` command next to `--help`": two names for one thing (CLI-08). "Short forms for
project options": they collide across programs and are hard to remember.

**Applies when.** Every command.

---

## CLI-06 Output, `--json` schema, exit codes

**Rule.**

- Data goes to stdout; messages, progress and logs go to stderr, so that output can be piped.
- `--json` prints the result in a fixed, versioned schema (`schema_version`), described in the catalog and tested.
  Descriptions in `--help --json` are always in English plus the UI languages.
- Exit codes follow ARC-11.
- **Lists come in pages:** every `dir` takes `--limit` and `--after <cursor>`, and its result names `next`, the
  cursor of the next page (`null` on the last); the human output names it on stderr. The cursor holds the sort key
  of the last entry, so a page starts behind it even when entries came or went (keyset, never an offset); stores
  read only the page. The CLI shows all without `--limit`; the API and MCP have a default and a maximum (UI-18).
- `NO_COLOR` is respected, and information never depends on color alone (CLI-12).
- Human output uses texts from i18n (UI-15); the CLI output module is the one place that writes user output.

**Why.** Separate channels and a stable JSON schema let scripts and agents rely on the output; a schema version lets
it evolve without breaking them. Pages keep long lists cheap for every way the same: the CLI, the API and MCP.

**Rejected alternatives.** "Parse the human output": it changes with every wording fix. "JSON without a schema
version": consumers cannot tell which form they are reading. "Pages by offset": an entry added or removed between
two calls shifts every later page, so entries are skipped or shown twice. "Pages only in the API": every page would
read the whole list.

**Applies when.** Every command.

---

## CLI-07 Confirmation and `--yes`; no silent destruction

**Rule.** Commands that delete or overwrite data ask for confirmation; a change the user can undo with the same command
(for example `set`) does not, nor does the clean-up after `backup`, which removes old backups as the user set it in
`backup.keep` (BAK-01). The warning names the scope and the effect ("2,314 files in /media/photos will be
overwritten"). Without a terminal and without `--yes`, the command aborts with exit
code 2. `--dry-run` shows exactly what would happen. There is no `--force`; confirmation always goes through `--yes`.
The chosen data protection (DAT) applies in addition. Over the HTTP API the confirmation is a dry run
followed by a call with `confirm: true`; the Vue app shows the preview in `confirm()` (UI-07, UI-18).

**Why.** Destruction must be deliberate. Aborting without a terminal makes a forgotten `--yes` in a script fail safely
instead of hanging or proceeding.

**Rejected alternatives.** "Proceed without asking when there is no terminal": a script typo could wipe data.
"`--force` next to `--yes`": two flags for one decision.

**Applies when.** Every command that deletes or overwrites data.

---

## CLI-08 One name per thing: no aliases, lowercase only

**Rule.** Every command, object type and option has exactly one name. No aliases, no synonyms, no uppercase, no
underscores or camelCase, no unlisted abbreviations, no hidden commands. Uppercase input in the shell produces a hint
with the correct lowercase name, not an alias.

**Why.** Aliases double what users, documentation, tests and agents have to know, and they make the parity and drift
tests ambiguous.

**Rejected alternatives.** "Aliases for convenience (`ls` for `dir`)": convenience for one user is confusion for the
next, and agents use whichever they saw first.

**Applies when.** Every command.

---

## CLI-09 Interactive shell

**Rule.** `myprog shell` starts an interactive shell with the same commands as single calls, without the program name.
The only shell-specific commands are `cls` (clear the screen) and `exit`. There are no other commands with the same
effect (no `clear`, `quit`, `bye`). In a terminal the shell greets with the banner (CLI-05), never in a pipe; `cls`
clears the screen and shows the banner again. The prompt is `myprog>`. At a terminal the shell edits its line with
`prompt_toolkit`: suggestions from the history as you type, the words that name a command highlighted, and a menu on
Tab with verbs, objects and options from the command catalog (CLI-02); a pipe reads plain lines. The shell is part of
the core.

**Why.** Users who work with the program for a while want a session instead of retyping the program name; with
identical commands, nothing new has to be learned.

**Rejected alternatives.** "A shell with its own command set": two vocabularies for one program. "No shell": the
container would have to be started for every single command. "`readline` from the standard library": no menu, no
suggestions, and no highlighting from the catalog.

---

## CLI-10 Creating project-specific commands

**Rule.** Every new command is created in these steps and recorded in the plan (function ID, acceptance criteria). The
steps always end with a command: a function is never left out, cut down or put off because no word seems to fit, and
it always ends up in the form of every other command.

1. **Action and object:** what does the user do, and to what? One command does exactly one action on exactly one
   object type.
2. **Verb, in this order; the first that fits exactly is taken, and only one:**
   1. a verb of CLI-04 whose fixed meaning fits exactly: the fixed verbs of its first table, then the verbs for
      functions a program adds. Where two seem to fit, "Not the same as" decides; a verb is never chosen for its
      sound;
   2. an object instead of a verb: an action that creates, changes or ends something with a life of its own (a
      booking, a loan, a comment, an invoice) makes that thing an object type with `new`, `edit`, `del` or `close`,
      never a verb of its own;
   3. a task instead of a verb: a process of several steps that the program runs by name is a task, started with
      `run <task>` as a job (DAT-10), never a verb of its own;
   4. a verb of the program's own whose meaning fits exactly (`OWN` in `app/catalog/verbs.py`);
   5. only then a new verb, made by step 3.
3. **A new verb**, made only when step 2 found none:
   - **Source, in this order:** the name of a POSIX utility that is a whole English word and whose purpose is this
     action; otherwise a plain English verb. Never an abbreviation: the only short verbs are those of CLI-04 (`cont`,
     `dir`, `del`, `ren`, `renum`, `avail`). Never a forbidden word of the table below, never a word for something a
     verb of CLI-04 already does.
   - **Form:** one word of the letters a to z, at least three, imperative, written out, American spelling; no hyphen,
     no digit, no program name in it. Its reversal, where the action has one, is made in the same step: `un` and the
     verb where English writes it so (`unlink`), otherwise the common opposite (`reopen`).
   - **The check for doubles,** complete, every time: the word is none of the verbs of CLI-04, of the program's own
     verbs and of the forbidden words. It means nothing one of them means: for each verb of near meaning one sentence
     names the difference, and where no difference can be named, that verb is taken instead and the new word is dropped.
     It is no object type, no argument or option name, no global option (CLI-05), no shell command (`cls`, `exit`) and
     no name of a part of Aquarium (Steward, Watcher, Regulator, Halo, Sanctum, gateway, Deputy and the names of the
     variant's own processes). It has no second common meaning in the program's own field that would read differently
     there (`post` is the ledger, never a message on a board).
   - **Record:** the verb goes into `OWN` in `app/catalog/verbs.py` with the sentences of the check, and its meaning
     into i18n as `verb.<name>` in every UI language (UI-15). From then on it means the same for every object type,
     and its meaning is never changed or widened. The catalog refuses a verb that is neither in CLI-04 nor in `OWN`,
     and every forbidden word; `docs/cli.md` lists the verbs with their meaning.
4. **Object type:** singular, lowercase, hyphenated. An existing type is reused with its meaning; a new type is
   registered with a description in the catalog. One name per thing across all modules: never a second type for the
   same thing, never one name for two things. Commands without an object (for example `backup`) only when there is
   exactly one target.
5. **Arguments:** identifiers and paths as positional arguments, at most two. Everything else as `--option`.
6. **Options:** reuse existing option names with the same meaning (`--status`, `--since`, `--until`, `--limit`,
   `--after`, `--sort`, `--reverse`, `--input`, `--output`, `--all`, `--name`, and those of the examples in CLI-04,
   such as `--user`, `--reason`, `--text`, `--device`, `--count`). New options long and hyphenated, without a short
   form, checked like a verb: never a second name for an existing option, never an existing name with a new meaning.
   No `--force`. No yes/no values as positional arguments. An option qualifies the action (which objects, where to,
   in which form); it never changes the action itself: no `--delete` on `edit`, no `--mode copy|move`, no verb in an
   option name.
7. **Putting it together:** the verb never carries an object or a second verb (`import-photos`, `dir-and-del`), and
   the object never carries a verb (`photo-export`). The same action on another object type takes the same verb
   (`archive photo`, `archive album`). A command that changes many objects selects them with the filters of `dir`,
   names their count in its confirmation and supports `--dry-run`. A command that only reads changes nothing. A module
   the agent builds follows the same steps: it brings object types, never a grammar of its own.
8. **Classify:** permission level (`read`, `operate`, `admin`), changes data yes/no, deletes yes/no, confirmation
   yes/no, data protection; whether it changes a record several people may change, which then carries a version
   (UI-18); whether it is expensive enough for a limit of API calls.
9. **Register in the catalog** (CLI-02); parser, shell command, MCP tool, help and documentation follow.
10. **Test:** parser test, parity test, JSON schema test, confirmation and `--yes` tests for changing commands, doc
    drift test; the catalog test checks every verb of the program against these rules.

**Forbidden words.** None of these is ever a verb; the verbs in the second column do their work. `restore` is the
backup only: an object comes back from the recycle bin with `undelete`.

| Never | Use |
| --- | --- |
| `ls`, `list`, `vdir`, `filter` | `dir` |
| `show`, `get`, `cat`, `view`, `display`, `info`, `inspect`, `open`, `preview` | `type` |
| `create`, `add`, `make`, `generate`, `register`, `bill`, `invoice`, `schedule` | `new` |
| `note`, `comment`, `annotate` | `new`, `edit` |
| `update`, `modify`, `change`, `alter`, `patch` | `edit` |
| `rm`, `remove`, `delete`, `unregister`, `trash`, `erase`, `destroy` | `del` |
| `duplicate`, `clone` | `copy` |
| `transfer`, `relocate` | `move`, `send` |
| `rename` | `ren` |
| `search`, `query`, `locate`, `grep` | `find` |
| `config`, `configure`, `setup` | `set` |
| `reset` | `set`, `revert` |
| `start`, `execute`, `exec`, `invoke`, `launch`, `trigger`, `queue`, `enqueue`, `batch` | `run` |
| `cancel`, `abort`, `kill`, `halt`, `terminate` | `stop` |
| `resume`, `continue`, `restart`, `rerun` | `cont`, `retry`, `unhold` |
| `pause`, `unpause`, `release` | `hold`, `unhold` |
| `enable`, `disable`, `activate`, `deactivate` | `unhold`, `hold`, `reinstate`, `suspend` |
| `recover`, `unerase` | `undelete` |
| `wipe`, `shred`, `empty`, `clear` | `expunge`, `del` |
| `combine`, `join`, `consolidate` | `merge` |
| `match` | `collate` |
| `rebuild`, `index` | `reindex` |
| `refresh`, `regenerate`, `reload` | `reindex`, `render`, `compute` |
| `calculate`, `recalculate`, `recompute`, `aggregate` | `compute` |
| `total`, `tally`, `measure` | `sum`, `count`, `average` |
| `bulk-edit` | `replace` |
| `protect`, `unprotect`, `lock`, `unlock`, `freeze`, `thaw`, `seal`, `unseal` | `guard`, `unguard` |
| `hide`, `unhide`, `retire`, `unarchive`, `recall`, `shelve` | `archive`, `retrieve` |
| `rollback` | `revert` |
| `checkpoint`, `snapshot` | `backup` |
| `share`, `unshare`, `allow`, `permit`, `authorize` | `grant`, `revoke` |
| `block`, `unblock`, `ban`, `unban` | `suspend`, `reinstate` |
| `confirm`, `accept`, `deny`, `decline`, `refuse` | `approve`, `reject` |
| `request` | `submit` |
| `complete`, `finish` | `close` |
| `deploy`, `unlist` | `publish`, `unpublish` |
| `follow`, `unfollow`, `watch`, `unwatch`, `mute`, `unmute` | `subscribe`, `unsubscribe`, `monitor` |
| `notify`, `message`, `mail`, `email`, `forward`, `broadcast`, `announce` | `send`, `wall` |
| `sync`, `mirror` | `synchronize` |
| `upload`, `download`, `load`, `save`, `fetch`, `pull`, `push`, `receive` | `import`, `export` |
| `attach`, `detach`, `bind`, `unbind` | `link`, `unlink`, `connect`, `disconnect` |
| `diff` | `compare` |
| `zip`, `unzip`, `pack`, `unpack`, `gzip`, `decompress`, `deflate`, `inflate` | `compress`, `expand` |
| `encode`, `decode`, `transcode`, `transform`, `format`, `build`, `compile`, `report` | `convert`, `render` |
| `resize` | `scale` |
| `turn` | `rotate` |
| `cut` | `crop`, `trim`, `split` |
| `validate`, `lint`, `test`, `analyze`, `fix`, `heal` | `check`, `repair` |
| `optimize`, `vacuum`, `defrag`, `squeeze`, `shrink`, `tidy`, `clean`, `cleanup` | `compact`, `purge`, `expunge` |
| `sort`, `order`, `reorder`, `arrange`, `randomize`, `exchange` | `renum`, `swap`, `shuffle`, `move` |
| `group`, `label`, `categorize` | `tag`, `classify`, `move` |
| `mark`, `unmark` | `flag`, `unflag` |
| `chart`, `graph`, `draw` | `plot` |
| `speak` | `say` |
| `capture` | `record`, `scan` |
| `detect`, `probe` | `discover`, `ping` |
| `book`, `reserve`, `allot`, `free` | `allocate`, `deallocate` |
| `settle` | `reconcile`, `close` |
| `claim`, `delegate` | `assign` |
| `mask`, `censor`, `scrub`, `pseudonymize` | `redact`, `anonymize` |
| `extend` | `renew` |
| `postpone`, `delay`, `snooze`, `reschedule` | `defer` |
| `prioritize`, `renice` | `nice` |
| `top` | `monitor` |

**Why.** A fixed procedure makes commands created by different agents in different sessions look as if one person
designed them. A large fixed vocabulary leaves a new word for the rare case, and the check for doubles keeps that word
from becoming a second name for an existing thing (CLI-08).

**Rejected alternatives.** "Name commands case by case": that is how `list`, `ls` and `show` end up side by side.
"The commands of a shell as the vocabulary": a shell has several words for one action (`ls`, `dir`, `vdir`),
abbreviations, and meanings that only the shell knows. "Leave a function out when no verb fits": the program would be
incomplete for the sake of a word.

**Applies when.** Every new or changed command.

---

## CLI-11 Discovery chain for AI agents

**Rule.** An AI agent must find the commands easily, and the way there is described exactly:

1. the README section "For AI agents and scripts", which names the next steps,
2. `docs/cli.md`, generated from the catalog,
3. `myprog --help --json`, with a fixed schema version,
4. OCI image labels pointing to the documentation and the command reference,
5. `/llms.txt` for programs with a web interface,
6. the MCP server's `tools/list` (MCP).

`AGENTS.md` names the same chain.

**Why.** Agents increasingly operate programs, not just build them. A known, documented chain lets any agent find the
full command set without reading code.

**Rejected alternatives.** "Agents can read the source": slow, error-prone and impossible from outside the container.

---

## CLI-12 The look: a modern Linux CLI in the Aquarium tone

**Rule.** The CLI looks and behaves like a modern Linux tool (`gh`, `uv`, `cargo`); the Aquarium tone lives in its
messages, never in how it is operated (exit codes, streams, `--json` and `NO_COLOR` stay the Linux standard, CLI-05,
CLI-06). The commands and messages are the Aquarium CLI's own: no text of the program says where a word or a phrase
comes from, and a structural test keeps it so.

- **Colors:** meaning colors only (green success, red errors, yellow warnings, dim for side notes), plus **one accent
  color** for the banner, command names, options, IDs and the prompt. The accent never carries a meaning. It is the
  dark value of `color-accent` in `config/frontend/ui.json`, repeated once in the CLI output module; a structural test
  keeps both equal (PRI-13). Terminals with fewer colors get the nearest ones.
- **One place:** only the CLI output module uses `rich`, and it builds a colored line from text parts, never from a
  markup string; file names and values from outside are escaped as in the log (SEC-01) and cannot steer the terminal
  or forge markup. Help lines carry roles (heading, accent, dim) that the output module paints; documents and tests
  read the same lines as plain text.
- **Flair only for people:** banner, the marks ✔ and ✖, color and the Aquarium tone appear only at a terminal, never
  with `--json` or `-q`, in a pipe or in a log; `NO_COLOR` and `--no-color` switch the colors off. The words carry the
  meaning, so nothing is lost without the flair. `serve` writes no flair to the container log, only its banner.
- **Help:** the program's own lines from the catalog and i18n; headings bold, commands, verbs and options in the
  accent color, objects plain, separators and placeholders dim. The help of the program is compact by verb: one line
  per verb in catalog order, a command without an object with its summary, a verb with objects listing them with `·`;
  a long list continues indented and is never cut. Details come with `myprog <verb> --help`. Without any argument at a
  terminal the program shows the banner, name and version, the usage and three hints (`--help`, `status`, `shell`),
  no list of commands; without a terminal the same text without banner and color. The exit code stays 2.
- **Errors and hints:** `Error:` and the message in one line, then `Hint:` lines with what to do next. Sizes are
  written for people (`1.2 GB`), never as raw bytes.
- **The Aquarium tone is a fixed list.** A pattern is added here first:

| Occasion | Message |
| --- | --- |
| unknown command | `Error: Bad command or file name: 'dri'`, then `Hint: Did you mean 'myprog dir'?` |
| unknown option | `Error: Invalid switch: --frobnicate` |
| confirmation (CLI-07) | `Are you sure (Y/N)?` (German: `Sind Sie sicher (J/N)?`), Y and J in capitals like N |
| what the answer would do | above the question, if the preview counts: `Warning: 17 files will be changed!` |
| `--version` at a terminal | `myprog Version 1.4.2 (…)` below the banner |
| `status` | one row per part that can be up or down: `✔ volume data  READY  /data · 12.4 GB free`, `✖ …  NOT READY`, `✔ web  ONLINE`; a part that is off by design (the web interface without `serve`) has no mark and says `OFFLINE` |
| after a `dir` list | on stderr: `214 files · 1.2 GB` (a count, and the size where there is one) |
| a long job at a terminal | a bar on stderr: `64 percent completed  1,532/2,391`, gone when the job ends |
| job ended | `✔ Job 61 is finished.` / `✖ Job 61 failed; type job 61 shows why.` |
| a job that did not go through | `Hint:` lines for `cont job`, `retry job` and, once something changed, `undo job` |
| `cls` in the shell | an empty screen, then the banner |

The marks ✔ and ✖, the footer and the bar are flair: a pipe, `-q` and a log get the state words (`READY`, `ONLINE`) and
the counts in the report, never the marks.

**Why.** A tool that looks like the ones people use every day needs no learning, and a few fixed phrases give every
Aquarium program the same face without costing anyone a script: everything a script reads stays as it was. One accent
color from the web theme makes the program recognizable in both interfaces. Keeping every use of `rich` in one module
is how foreign text is kept from turning into markup or control codes.

**Rejected alternatives.** "Typer or `rich-argparse`": a second place that defines commands, or a help the catalog does
not produce (CLI-02). "Sizes as raw byte counts": unreadable for people. "A prompt after a failed step that asks
whether to abort, retry or go on": it blocks scripts and the web interface. "Colors from the terminal theme only": the
program would have no recognizable color. "Flair in pipes and logs": it breaks parsers and fills logs with control
codes.

**Applies when.** Every command and message of the CLI and the shell.

> **File:** `.agents/skills/aquarium-backend/references/rules-jobs.md`

# Jobs and schedules (DAT)

Background work and schedules: the one queue with its child processes, resumable jobs, and schedules. Load this file whenever a job or a schedule is planned, added or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## DAT-10 Jobs: one queue, child processes, resumable

**Rule.**

- **One queue** in `core.sqlite` for every way a job starts: the CLI, the Vue app, the API, MCP and schedules. The
  worker process takes the next job atomically (under the job's lock file, one conditional `UPDATE` in a transaction
  that runs again after a conflict, DAT-11); `QueueStore` is a port
  with SQLite as its only adapter. Every long-running command (`queued` in the catalog) is a job in the same table,
  with its command, arguments, account, way, result or error; batch work (`run <task>`) adds its items.
- The CLI queues and waits: it shows the result as if the command ran at once, with the same exit code; Ctrl+C stops
  the job. Without `serve` the CLI starts the job process itself. The API and MCP answer at once with the job (UI-18,
  MCP-01); `type job` shows its state and, once it ended, the command's result as `--json` writes it. A command that works on data of any version
  (`backup`, `verify`, `restore`) runs at once while the core database is not at the program's version (DAT-04).
- A restore replaces the queue with the backup's: its job is entered again, and every job the backup has as waiting
  or running is stopped, so that nothing of the backup's time runs by itself.
- Every job runs as a **child process** of the worker process in its own process group. A time limit or a stop sends
  SIGTERM to the job process alone, so that an item job's parallel workers and tools finish their current items; after
  a grace period, or once the job process ended, the whole group gets SIGKILL (`killpg`), grandchildren included. A
  worker process that starts after a crash ends the job processes its predecessor left behind the same way.
- **Output:** what a job process writes to stdout and stderr goes through a pipe to the executor, which passes every
  byte on to the container's log unchanged (LOG-08) and keeps the lines in `job_output`, so that the interface shows a
  job's output (`type job --output`, `GET /api/v1/jobs/<id>/output`, the log view of the base). A job keeps its newest 10 000
  lines; a store that fails never blocks the job. A process that left the job's group and still holds the pipe (a
  daemon started with `setsid`) keeps the output open about five seconds after the job ended: then the executor
  closes its end, and a line in the output says it was cut there. Only the job's account and administrators read its
  output, which is closer to the log than to the job list.
- **Slots without a setting:** a job starts when what earlier runs of its command needed (CPU time and peak memory
  of the job process, as `os.wait4` reports them) fits what the container offers now (its cores, memory, and CPU and
  I/O pressure from its own cgroup, CTR-16); with nothing running the next job always starts. A command marked
  `exclusive` runs alone. Job processes run with a lower priority (`nice`), so that the web stays quick, and the jobs
  get the cores the web does not use now (CTR-16). At most eight jobs run at a time; the optional variable
  `JOBS_MAX_PARALLEL` (`jobs.max_parallel`, empty by default) lowers that number, never below one, and changes nothing
  else. Thresholds are constants backed by the load test (QUA-14).
- **Fairness without a setting:** interactive jobs before scheduled ones (a schedule that waited 15 minutes counts as
  interactive), then the priority, then the share with the fewest running jobs, then the share that waited longest
  since its last start, then the oldest job; a share is an account, the terminal or the schedules, and one share alone
  gets every slot. The jobs start strictly in this order; running jobs are never displaced. An identical job (same
  command and arguments) of the same share that still waits takes a new call instead of a second job. Accounts stop,
  continue and undo only their own jobs, and only of commands they may run themselves; administrators and the terminal
  every job. The audit log names who continued a job.
- **Retries** through the catalog field `retries`, only on exit code 4 (an outside tool or target) and only when a
  later attempt may pass; a refusal that would come back the same way (`RefusedError`, ARC-09) fails at once. The
  pauses grow (1, 5, 15 minutes); the job keeps its number, and every failed attempt is in its history with its
  error ID (`type job`). A **time limit** per job stops it like `stop job` and reports it.
- **Background work of a program function** is a `queued` catalog command or a task with items (`run <task>`), so
  that every way shows it, checks the role and writes the audit log. **Django Tasks** runs on the same queue: the
  program's backend makes every `enqueue()` of code that speaks Django's task API (a Django app, a library) a job of
  this queue, deferred with `run_after`, moved forward with `priority`, read with `get_result()`; its arguments and
  return value are JSON. A program function is never a `@task` of its own.
- A job table with a status per item: pending, done, failed with error text. Every operation per item is atomic and
  idempotent; progress is committed per batch in one transaction. A task may bring a `JobEnding` (port of `jobs`,
  in `parts.endings` of `wiring.py` by the task's name), which records the run once all items are through, failed ones
  too, for example in the program's external database; `cont job` calls it at the end of a continued job. If it
  fails, the job stays finished and the log says `job_end_not_recorded`.
- **Shutdown:** on SIGTERM (`docker stop`) the worker process takes no new jobs; running jobs get
  `jobs.shutdown_grace` (CTR-15), then they are stopped and marked interrupted. Jobs that tolerate it are queued again
  at the next start; `myprog cont job <id>` continues the others, and the status page asks.
- Failed items do not stop the run; `myprog retry job <id>` repeats them.
- A command whose run time can exceed the limit of a synchronous call, or whose outgoing HTTP transfer exceeds 10 MiB
  in either direction (UI-20), is a job (UI-18): web and MCP workers refuse streaming outgoing transfers with
  `outgoing_stream_in_request`.
- In the memory emergency mode new jobs start one at a time (from stage 1) or not at all (stage 3, CTR-16).
- **One job that waits for approval:** a queued command marked `approval` in the catalog asks a person before it does
  its work, and Aquarium Core keeps the question. Never a job that sleeps until somebody answers:
  - The use case takes the argument `approval`. Without one it checks and prepares, changes nothing, and raises
    `ApprovalNeededError` with the question (a text below `approval.`), whether the person must enter something
    (`needs_input`), and how long it waits (`valid_for`, 24 hours by default). The job is then `waiting`: its process
    has ended, it holds no slot, and it survives restarts and updates.
  - `approve job <id> --request <question>` puts it back into the queue in one conditional `UPDATE`, so that of two
    approvals exactly one counts; `--input` hands over what was asked for, stored sealed and never shown or logged.
    `reject job <id>` stops the job. An approval for an earlier question, or after its time, is refused; a question
    nobody answered in time stops the job. The ID of a question is long and random, and every question has a new one.
  - Approved, the use case runs again **from its start** and checks everything again. The approval counts for one run:
    after a crash, a retry or `cont job`, or when the input was wrong, the job asks again. What the first run started
    outside is found again by its record or a key, never kept in the process.
  - The job's own account decides, administrators and the terminal every job, and only who may run the command itself;
    never a call through an access from outside or an AI agent, which may have asked for the work.
  - The status page and the job's page show the question. The event `job_waiting` notifies by default (UI-16). In the
    API a waiting job keeps the state `queued` and has `approval` filled.
  - A task with items cannot ask, since its items run side by side: ask in a command of its own before it.
  - Reference in the example module: `archive_file.py` (`archive file`).
- **A request that waits as data of the program:** when the waiting thing is itself something the program works with
  (several people decide, it is listed, searched or changed while it waits, it waits for weeks, or it exists without a
  job), it is modeled as data of the program in two commands, using the verbs of CLI-04 (for example
  `submit <object>` and `approve <object> <id>` / `reject <object> <id>`):
  - `submit` writes a row in the module's own database (`program.sqlite` or the program's external database, DAT-03,
    DAT-13) with a long random unique ID (never a counter), an expiry time and an internal state (`waiting`) that no
    command argument can set; it answers with the ID.
  - `approve` moves the row from `waiting` to `sending` in one conditional `UPDATE` inside a write transaction
    (DAT-11), refusing expired or already decided requests; only the caller whose update won sends or queues the work
    as a job, so the outside action never goes out twice.
  - A request in `sending` never expires and is never removed automatically: after a crash the other side may have
    received the call, so it stays visible until a person resolves it.
  - A scheduled clean-up command (DAT-16, DAT-17) marks expired waiting requests as `expired` and removes ended
    requests (`sent`, `failed`, `rejected`, `expired`) after their retention period.
  - Reference in the example module: the state machine `pending_approval.py` (`PendingApproval`), the decision
    `DecideApproval` and its store `django_approvals.py` (table `pending_approval`), whose `change` is that one
    conditional `UPDATE`; its contract test shows that of two `approve` calls at once exactly one wins.
  - **The one exception, a session that lives only in memory:** when the other service asks the person itself (a
    confirmation on a device of its own) and its session cannot be resumed through a public interface of its
    library, the job keeps that session open and asks the service in short steps until it answers or `time_limit`
    ends. Nothing of the session is stored, pickled or handed to another process; a stop, the time limit or a
    restart ends it, the command is never `repeatable`, and the person starts again. A decision made in the program
    itself is one of the two ways above.

**Why.** Containers are stopped and restarted by updates, NAS reboots and users. One queue makes every way of starting
work behave the same; child processes keep a crashed or runaway job from taking the web interface with it.

**Rejected alternatives.** "Run jobs to the end or not at all": long jobs on a NAS will be interrupted. "A task queue
such as Celery or Huey": a second system next to the jobs and the database (STK-07). "Jobs as threads of the web
server": one stuck job slows every request. "A fixed number of jobs, and a limit per account": a fixed number is
wrong for every host but one, and a limit per account leaves slots empty or makes others wait until one account is
done. "The database backend of `django-tasks-db`": a second queue in the ORM and a worker without process groups.
"A job process that pauses until a person answers": it would sit idle or block a slot for hours and lose its state on
a restart; a waiting job has no process and runs again from its start. "Every waiting decision as a table of the
module": each program built the random ID, the expiry, the one conditional `UPDATE` and the page again, for one
question of one job. "Take the answer as an argument of the first call": the question is often known only once the
work was prepared, and the answer would be stored in clear with the job's arguments.

---

## DAT-16 Schedules

**Rule.** Schedules are data in `core.sqlite` (`ScheduleStore`, a port with SQLite as its only adapter), managed by
catalog commands: `dir schedule`, `new schedule`, `edit schedule`, `hold schedule`, `unhold schedule`, `del schedule`,
`run schedule`. Only commands marked `schedulable` in the catalog can be scheduled (never `serve`, `shell`, `manage`,
commands with secret arguments or commands that act for the one who asks).

- A schedule's command is a command line as the CLI takes it, without the program's options:
  `new schedule <name> <when> --command "<line>"`. It is read against the catalog when it is made or changed and again
  before each run, and stored as command and arguments; the line stays for display. The API and the Vue app use the
  same line; the app writes it in the one-line code editor, which completes the commands marked `schedulable`, then
  their options and the choices of an option, from the catalog's `x-aquarium` (the server still checks the line).
- The stored form of the time is always a cron string. The CLI and the API also accept `@hourly`, `@daily`, `@weekly`,
  `@monthly` and `every <n>m` / `every <n>h` for an n that divides 60 or 24; other intervals are refused with the cron
  string that fits. The translation exists once, in the backend. The Vue app offers selection fields and shows the
  schedule in words.
- `platform/cron.py` is the only place that uses `croniter`: `is_valid(…, strict=True)` on input (exit code 2), the
  next time computed in local time with `zoneinfo` (`TZ`, else `/etc/localtime`). On the night the clocks go
  forward, a time that does not exist runs at the first minute after the gap; on the night they go back, a schedule
  with a fixed hour runs once, while one with every hour or minute keeps its real intervals.
- An account schedules only commands it may run itself and changes and deletes its own schedules; administrators and
  the terminal every schedule. A schedule keeps its owner; before each run the clock checks that the owner still
  exists and may still run the command, otherwise it runs nothing and logs `schedule_refused`. A schedule whose
  owner no longer exists is held at the same time, since a deleted user name never comes back (DAT-03).
- The clock loop in the worker process reads the schedules every 30 seconds and queues what is due (DAT-10), in the
  share of the schedules. A schedule never overlaps itself (a due run is skipped and logged while the previous one
  waits or runs); missed times after a downtime run exactly once, and the next time counts from now. A run that
  cannot be queued (its folder is gone, a tool is missing) or fails with any other error is logged with its schedule
  and moves on to its next time, so one schedule never keeps the others from running. A run queued just before the
  process ended, before its schedule recorded it, is recorded on the next round and never queued twice.
- Every run is a job that names its schedule: start, duration, exit code, error ID and attempts come from the job
  table. `dir schedule` shows the next time and the last run, and in `upcoming` the runs of the next seven days (at
  most 50 per schedule, for the week view of the app), `dir job --schedule <name>` the history. A run that
  ended failed, interrupted or stopped by its time limit is reported once (`schedule_failed`), which notifies when
  the event is among `notifications.events` (UI-16).
- A schedule of a command that deletes data asks first: `new schedule` and `edit schedule` with a new command line show
  that command's dry run once (the CLI asks or takes `--yes`, the API needs `confirm`); afterward it runs without
  asking. Changing a schedule through the API needs its version as `If-Match` (UI-18).
- A held schedule (`hold schedule`) keeps its time and command line, and the clock does not run it; `dir schedule`
  shows it as `held`, and `run schedule` still runs it once. `unhold schedule` lets it run from its next time after
  now; times missed while it was held are not made up.
- The backup schedule is a preset entry (`backup`, `0 3 * * *`, held until the user unholds it), not a separate
  mechanism (BAK-06). A preset entry may start active only when the plan names it as part of the program's function,
  its command needs no personal credentials, and a second run does nothing that is already done.
- Through MCP, schedules are listed always and changed only when `mcp.schedule_changes` allows it (MCP-02).
- Tests: fixed cases for both daylight saving changes and property-based tests over expressions and times.

**Why.** One scheduler for every command, stored like every other program data, survives restarts and restores and is
visible in every interface. Cron strings are the standard that lets advanced users express anything; the short forms
and the selection fields keep simple cases simple. A command line takes exactly what the CLI takes, so that nothing
needs a second way to describe a command.

**Rejected alternatives.** "APScheduler, Huey or schedule": a second store or a scheduler in memory that the CLI in
another process cannot reach (STK-07). "A scheduler on the host": a second place to configure the program. "A history
table of its own": the jobs already hold every run. "Only administrators manage schedules": accounts could not plan
their own work.

> **File:** `.agents/skills/aquarium-backend/references/rules-server.md`

# Server side of the interfaces (UI)

The web server and its processes, the Django pages outside the Vue app, notifications, `/llms.txt`, the HTTP API generated from the catalog, uploads and downloads, and calls to other services. The tools and their rules of use are in `aquarium-stack` (STK-02); the CLI has its own file (`rules-cli.md`). Load this file whenever the server side of the web interface or the API is planned, built or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## UI-02 Web server and processes

**Rule.**

- `myprog serve` is the container's main process (PID 1) and supervises its children (CTR-15): one **Granian** (WSGI)
  with Django per web worker, each with one worker on a Unix socket of its own, the **worker process** with the clock
  loop for schedules and the job runner, and the **Steward**, the one listener on the
  published port, which sends every request to a web worker and again until an answer comes. The processes talk only
  through the databases and the files of the run folder; no Python objects are shared.
- **Web workers from 2 to the logical cores**, each with up to **32 threads**, which grow under load and shrink when
  idle. The program starts with two; the capacity regulator in the Watcher adds one at a time by the load, up to one
  per usable core (the CPU affinity and the cgroup quota, the smaller value), and drains them again (CTR-16). These
  limits are constants in the code, never settings; the one exception is the optional cap `WEB_MAX_WORKERS`, empty by
  default, which only lowers the most, never below two (CTR-16).
- No state that must hold for all users lives in a worker's memory (ARC-01); sessions, sign-in protection, events and
  the queue are in the databases, so any worker can answer any request.
- Live updates use **polling**: endpoints with `after=<id>` and ETag, `304 Not Modified` when nothing changed; the
  Vue app polls through Pinia Colada and pauses in a hidden tab. No Server-Sent Events, no WebSockets.
- Inside the container the Steward binds to `0.0.0.0`, so **authentication is always on**. The Compose templates
  publish the port on `127.0.0.1` unless `network_access` says otherwise; reverse proxy and HTTPS follow SEC-07.
- With the block `external-access`, `serve` also supervises a Granian with `--interface asgi` on its own socket for MCP
  over the network (MCP-05), and MCP's Steward on port 8081; Django stays WSGI.
- `/health` answers without login and reports every child process; the container health check uses the `health`
  command (CTR-10).
- Process supervision, the Steward and the Watcher (CTR-15), the Regulator and the memory emergency mode (CTR-16) and
  the limits of the request body (SEC-08) have their own rules.

**Why.** Granian runs Django with dynamic threads in one small binary; one Granian per worker lets the regulator add,
drain and renew a single worker without touching the others, and the Steward in front keeps every request alive while
that happens. The worker process keeps long work away from the requests. Measuring all the time fits the program to
the machine without a setting to get wrong.
Polling with ETag costs almost nothing when idle and needs no long-lived connections, which would tie up a thread each.

**Rejected alternatives.** "Waitress": one process only, so one slow request or a crash affects everyone. "Gunicorn
or Uvicorn": a second server type for no gain. "One Granian with several workers": Granian cannot change their number
while it runs, and a restart for it closes every connection. "A number of workers measured once at start": wrong for
the same host under another load. "WebSockets or Server-Sent Events": with several processes they need a
shared channel layer (Redis, STK-07), and progress every few seconds does not need them. "A SharedWorker that polls once
for all tabs": hidden tabs pause anyway, so mostly one tab asks; it needs a fallback where browsers lack it (Chrome on
Android until 2026), a second data path next to Pinia Colada and exceptions in the CSP.

---

## UI-03 Outside the Vue app: the islands, the error pages and the maintenance page

**Rule.** Everything runs in the Vue app below `/app/` (UI-05). Outside it Django renders only these pages:

| Page | Kind |
| --- | --- |
| Setup `/setup`: the first account, with the one-time code from the container log, or the restore of a backup (BAK-04) | Vue island |
| Sign-in `/login`, with the two-factor step when `two-factor` is kept | Vue island |
| Signed out `/logged-out` | Vue island |
| Consent `/o/authorize`, only with the block `external-access`: the signed-in user approves a client that asks for access (MCP over the network, MCP-05) and gives it a role | Vue island |
| Errors 400, 403, 404, 405, 500 | Django template with htmx |
| Maintenance 503 | Django template with htmx |

**Islands.** Django renders a frame: Tabler's centered page with the program's name, a mount point that names the
island, and the island's start values as JSON in the page (its texts, the name of the CSRF cookie, where the sign-in
leads), never an inline script. The islands' own bundle (`frontend/src/islands/`) mounts them with the app's
components (password rules and strength as on the account page, the steps, the QR code) and no other code of the app:
no router, store or generated client. Their forms call the sign-in endpoints of the API (`/api/v1/sign-in`,
`/api/v1/setup`, with their schemas, UI-18) with the CSRF token; Django keeps everything that decides: the session,
CSRF, the sign-in throttle, the second factor and the password rules (SEC-09). An island shows each answer in place:
a refusal at its field, the throttle's wait counting down. Without JavaScript the page shows only a `<noscript>`
hint; there is no fallback form. The content security policy is as strict as the app's. No island loads htmx: htmx
and Vue never change the same page.

**Consent.** The consent island shows which client asks, for which user, the host it sends the user back to, large,
and where the client came from (the address of its metadata document an administrator allowed, or that it registered
itself); then the roles the user may give it (UI-18, never `admin`) and the expiry, 90 days preselected. Allowing
creates an access, so the island asks for the signed-in user's password first unless the user confirmed it a few minutes
before (`/api/v1/confirmation`, SEC-09). It then sends a real form with the CSRF token to the authorization endpoint of
`django-oauth-toolkit`, which keeps the code, PKCE and the redirect to the client's registered address; the page's
policy lets the form's answer lead only to that address (`form-action`). "Deny" sends the client `access_denied`. No
client skips the page. Without a session it leads to the sign-in first and back with `next`. It is a sign-in page like
the others: the same frame, the same components, otherwise the same CSP.

**Signed out.** Signing out (`POST /logout`, from the app) ends the session, answers `Clear-Site-Data: "cache"` and
leads to `/logged-out`. Every `401` of the API says why in `X-Aquarium-Signed-Out`: `signed-out` (no session),
`expired`, `password` (changed elsewhere) or `removed` (the account); a session ended by the program keeps its reason
until it expires. The app then goes to `/logged-out?reason=…&next=…`. The page names the reason from this fixed list
(any other value counts as signed out), counts five seconds down visibly and then opens the sign-in, which leads back
to `next`; "Sign in now" opens it at once. Any key, click or focus stops the countdown (WCAG 2.2.1); screen readers
hear the reason and the wait once; nothing on the page moves.

**Error and maintenance pages.** Django templates with **htmx, always**, even where plain HTML would do; htmx is never
removed from them. They are rendered from memory alone: no database, no session, no account, so that they show in full
when the core database fails and during a restore (BAK-04). They look as close to the app as they can: the islands'
frame and the theme the app showed last in this browser. The maintenance page polls `/health` with htmx, whose answer
reloads the page once the restore is over; a 500 names its error ID with a copy button; every error page leads back to
the app. htmx 4 is vendored (version, license and checksum in `targets.toml`); `base.html` lets it ask only the program
itself (`mode: same-origin`), without indicator styles, and swap every answer but 204 and 304. An attribute reaches the
elements inside only with `:inherited`, as the CSRF header on `body` does (`hx-headers:inherited`); the CSP refuses
eval, so no `hx-on` or `js:` value runs. One base template carries the stylesheet, `icons.svg` (Lucide icons through
`{% icon "name" %}`), htmx and the pages' small script from the build (`frontend/src/pages/`), which only copies the
error ID and shows the last theme. Below these pages there is no native fallback: if one cannot render, Granian answers
a bare 500 and the log holds the traceback.

**Why.** The islands look and behave like the app without carrying it: no code of the app loads before the sign-in,
and passwords go only to Django's endpoints. The error and maintenance pages must show when the app, the API or the
database cannot; one fixed server technique keeps them alike in every program.

**Rejected alternatives.** "Sign-in inside the Vue app": the whole app would load before the sign-in and need a
signed-out mode of its own. "The consent page of `django-oauth-toolkit` as it comes": a Django template of another
look, with no texts of the program. "Django pages with htmx for the sign-in": a second look and a second set of
components next to the app's. "A native fallback below the error pages": one more page technique for a case whose
cause the log already names.

---

## UI-04 Django specifics

**Rule.**

| Topic | Django |
| --- | --- |
| Accounts | Django's accounts, each with exactly one role, a group of Django: the fixed roles `read` (the commands of level `read`), `operate` (also those of level `operate`; a new account's role) and `admin` (every command; `is_staff` and `is_superuser` follow it), and custom roles, which grant the commands an administrator chose, of any level, as permissions of Django, one per catalog command, written from the catalog at the start and removed with a pruned command; every role grants what an account does for itself (its own password, preferences and second factor), and only `admin` manages accounts and roles, restores a backup and imports settings, which bring back or change both; the role is checked once for every way in (UI-18); the first account is an administrator, set first as `password_setup` decides (PLN-05); managed through catalog commands (`dir`, `new`, `edit` and `del user`, `edit password`, `dir`, `type`, `new`, `edit`, `ren` and `del role`), in the CLI, the Vue app and the API (SEC-09); with the block `external-access` every user also manages their own accesses from outside, administrators those of all users (UI-18, SEC-09); a custom role the program needs from its first start comes with a data migration of its module; every text people read calls them users (German "Benutzer", the user's own page "My profile"/"Mein Profil"), never accounts, which many programs mean otherwise, such as a customer account; code and API fields keep `account` |
| ORM | every table of the program, with Django migrations per app (DAT-04): accounts, sessions and sign-in protection, the tables of the frame, of the blocks and of the platform in `/config/core.sqlite`, those of the program's own modules in `/config/program.sqlite` (DAT-03); the adapters use it below the ports, raw SQL only where the ORM cannot (DAT-14) |
| Admin | none: every administrative function is a catalog command with the administrator level, shown in the Vue app's administration area; the tables of `django-oauth-toolkit` too are managed only through catalog commands |
| Security | Django middleware and Django's content security policy, configured and tested (SEC-08) |
| Static files | WhiteNoise (UI-10) |
| Entry | `settings.py` only translates the `Settings` object; `myprog manage …` hands only the maintenance commands `migrate`, `showmigrations`, `check` and `clearsessions` to Django and refuses every other one (such as `createsuperuser` or `changepassword`) with exit code 2 and the catalog command to use; no `manage.py` |
| Pages | the islands' frames, the error and the maintenance page of UI-03; `index.html` of the Vue app for every address below `/app/`; the API below `/api/`, the islands' sign-in endpoints included; with the block `external-access` the addresses of `django-oauth-toolkit` below `/o/` (token, consent, revocation, introspection) and the metadata below `/.well-known/` |

**Why.** Django's own mechanisms are mature and well known; using them for what they do best (accounts, sessions,
security middleware) and nothing else keeps the program's logic in its use cases.

**Rejected alternatives.** "Django's admin": it writes past the use cases (no checks, events or undo) and is a second
interface the CLI, API and MCP know nothing about. "Several roles per account, their rights added up": nobody sees at
a glance what an account may do, and an access from outside could not be held to "at most what its account may". "Custom
roles that manage accounts or roles": a role could grant itself everything. "A separate `manage.py`": a second entry point next to the CLI. "`manage` passes everything on": `createsuperuser`
and `changepassword` would manage accounts past the use cases and the audit (LOG-14).
"Custom values in `settings.py`": they would bypass the value precedence (FMT-11).

---

## UI-16 Notifications: Apprise in the base, service provided by the user

**Rule.** The base sends notifications through Apprise (e-mail, ntfy, Gotify, Telegram and many others); whether and
about what the program notifies, the user decides (`notifications`, PLN-05). Which events notify (for example job
finished, job failed, backup failed, a stage of the memory emergency mode) is set in YAML (`notifications.events`).
The service and its access are provided by the user; the Apprise URLs contain credentials and are therefore read from
a Docker secret (SEC-05), and without it nothing is sent. A service that does not answer is tried again with growing
pauses (`stamina`), each service on its own. The agent asks for the service as an open question and helps set it up.
In-app feedback is separate: `notify()` (UI-07); so are the signals and the block `feedback` in the browser (STK-02).

**Why.** Programs that run unattended need a way to report problems. Apprise covers almost every service through one
interface, so the program does not need a client per service.

**Rejected alternatives.** "One fixed channel (e-mail)": users already have their preferred channel. "Notification
URLs in YAML": they contain tokens and passwords.

**Applies when.** Always; the question whenever the program has long-running jobs, schedules or backups.

---

## UI-17 `/llms.txt` for every program

**Rule.** Every program serves `/llms.txt`: a short plain-text description for AI agents with the program's purpose,
the documentation links and the discovery chain (CLI-11), including the OpenAPI document. It is generated from
`pyproject.toml` and the catalog, served without login, and contains nothing the README does not publish.

**Why.** Agents that meet the program through its web address find their way to the commands, the API and the MCP
server without guessing.

**Rejected alternatives.** "Rely on the README": an agent that only knows the URL does not see the repository.

---

## UI-18 HTTP API generated from the catalog

**Rule.** Every catalog command except `serve`, `shell` and `manage` is an HTTP endpoint below `/api/v1/`, named by
its verb and object (`GET /api/v1/dir/file`, `POST /api/v1/set`), behind the login of the web interface, and with
the block `external-access` also open to an access from outside (below):

| Catalog | API |
| --- | --- |
| reading command | `GET`, arguments in the query |
| verb `del` | `DELETE`, arguments in the query |
| every other command that changes data, also one that deletes or overwrites on the way (`backup`, `restore`), and every long-running command, also a reading one (`verify`): it creates a job | `POST`, arguments as one JSON object |
| `reads_without` (`set` without `value`) | additionally `GET` for the reading form |
| `Level` and role | the account's one role decides (UI-04): `read` the commands of level `read`, `operate` also those of level `operate`, `admin` every command, a custom role the commands it grants; an access from outside its own role, within its user's (below); checked for every call in one place, also for a job continued or a schedule's run, else 403 |
| exit code | HTTP status: 2 → 400, 3 → 500 (400 when the call's input is at fault), 4 → 502, 5 → 422, 6, 7 and 130 → 409, 1 → 500; a missing object → 404, not allowed → 403, an old version → 412 |
| confirmation (CLI-07) | `dry_run` returns the preview, `confirm: true` carries it out; without either, 400 |
| `reauthenticate` | a fresh confirmation of the signed-in user's password (`POST /api/v1/confirmation`), else 403 (SEC-09); never through an access from outside |
| secret argument | only in the body of a `POST`, `writeOnly` and `format: password` in OpenAPI, never in a response, masked in the log |

Arguments carry the use case's parameter names (`dry_run`); an argument not given is left out: `null` in the body
answers 400, and in the query an empty value counts as not given, except for a choice. Every error is an `ErrorReport`
as `--json` writes it (CLI-06), with the error ID of the log and the `argument` it is about, so that a form marks its
field; below `/api/` also a missing login (401), a changing call without the CSRF token (403), an unknown address
(404) and an unexpected error (500) answer that way, never with a page or a redirect.

Lists are paged with a cursor (`after`, `limit` with a default of 100 and a maximum of 1000, `next` in the result;
CLI-06). A record that several people may change carries a **version** stored with it, for the smallest unit people
change together (the stored settings: one per subject, so that one account's change never refuses another's); the
result names it, the answer's `ETag` is the version and a mark of the content, a change needs the `ETag` or the
version as `If-Match` (428 without, 412 when the record moved on), and the adapter compares and writes in one step.
Reading answers carry an `ETag` and answer `304` to `If-None-Match`.
Expensive commands have a per-account limit (`calls_per_minute` in the catalog, counted in the container's shared
cache and written to the core database every few seconds, DAT-18; `429` with `Retry-After`). Long-running commands are jobs (DAT-10): the API answers `202` with the job and its address
(`Location: /api/v1/jobs/<id>`), which tells the job's state and, once it ended, the command's result or error; a dry
run answers at once. Endpoints that are no command (the confirmation,
polling for events, the texts, the session the Vue app reads first, the page "About", the web vitals and the errors the
browser reports, the OpenAPI document, and in development mode the workbench's data, UI-12) get an additional schema in
the same generator; a structural test checks that no JSON
endpoint is without a schema.

The program's own generator writes from the catalog: the OpenAPI document (`/api/openapi.json` behind the login, and
`docs/openapi.json` with a drift test), with `x-aquarium` for what the catalog knows beyond OpenAPI (level,
confirmation, version, pages), the TypeScript types, the client, the Zod schemas, the query keys of Pinia Colada,
and per command what the interface must know before calling it (confirmation, password, version, job), which
`confirm()` (UI-07) reads.
`docs/api.md` describes the API in both languages.

**Tested against its document.** Schemathesis generates calls of every operation of `docs/openapi.json`, valid and
invalid, and sends them to the program in-process, signed in as the app is (an integration test, QUA-09): no answer is
a server error, each matches the status codes, headers and schemas the document names, and invalid input, a call
without the sign-in and one with a wrong sign-in are refused. What the document cannot say (a dry run before
`confirm`, `If-Match`, the rules of names and paths) the catalog checks, and the test does not ask that every call the
schema allows succeeds. A finding is fixed in the program or in the document, never by leaving the operation out; only
an operation that needs a service the test has not, such as the external database, is left out, with the reason.

**Access from outside (block `external-access`).** Other programs reach the same API through a second door, run by
`django-oauth-toolkit` (STK-02) and nothing else: it signs them in; the catalog, the roles, the audit and the limits
stay the program's.

- **The door.** `Authorization: Bearer <token>` counts only below `/api/v1/` and for the OpenAPI document, never for
  a page, an island's sign-in endpoint, `/api/v1/confirmation`, an upload, the browser's reports or a command marked
  `reauthenticate`. A call with a bearer token is judged by the token alone: no session, no CSRF token; a call without
  one keeps the session and CSRF as before. Downloads open to an access as to its role (UI-19). MCP over the network
  has a door of its own with the same check (MCP-05); a token issued for one of the two (RFC 8707) works only there.
- **Kinds of access.** A **personal access token** for scripts, `curl` or a home automation, which a user creates for
  themselves; an **OAuth client** with client credentials for another service (for example n8n), its client ID and
  secret; and an **MCP connection**: an MCP client over the network signs its user in by the authorization code with
  PKCE, and allowing it on the consent island (UI-03, MCP-05) creates the connection of that user and client, with the
  role and expiry chosen there; allowing it again replaces it. Every kind is listed and revoked the same way; revoking
  a connection ends its tokens and refresh tokens at once, and `new access` makes none. A token or a secret is shown
  once, at creation, and stored only as its hash (SEC-09).
- **Role.** Every access has exactly one role, chosen at creation: `read`, `operate` or a custom role, **never
  `admin`**. It is the access's OAuth scope. At every call the access may run what its role grants and its user's
  role grants at that moment, never more; a user whose role shrinks takes their accesses with them. A custom role with
  commands of the level `admin` may be given; on creating and assigning, the program says plainly what stays closed
  from outside all the same. Never through an access, whatever its role: a command marked `reauthenticate`, and
  managing users, roles and accesses.
- **Expiry.** The user chooses it at creation, 90 days preselected; "never" is allowed and shown in every list of
  accesses.
- **Refusals.** A missing, wrong, expired or revoked token answers `401` with `WWW-Authenticate: Bearer` and an
  `ErrorReport`; a command outside the access's role `403`. Wrong tokens count in the sign-in throttle (SEC-09);
  `calls_per_minute` holds per user and in addition per access.
- **OpenAPI.** The document names the security schemes, OAuth 2 with client credentials and bearer, and the security
  of each operation; the authorization code of MCP stands as a scheme of its own (`mcp`) that no operation names, since
  its tokens count for `/mcp` only, and the API reference leaves it out of "Authorize"; `x-aquarium` of every operation says whether an access from outside
  may call it, and a test holds the door to it; Schemathesis calls every open operation with an access's token too.
  With the block the program promises no breaking change inside `v1`: the fast gate compares `docs/openapi.json` with
  the one of the last stable version (the newest tag `vX.Y.Z` from `v1.0.0` on; 0.x promises nothing yet) with oasdiff, a change it rates breaking fails, and a breaking
  change waits for `/api/v2/`. A set of values in an answer that a later version may add to is marked from its first
  release on, `Annotated[Literal[...], GROWS]` or `Annotated[SomeEnum, GROWS]` (`app.kernel.json_value`): the schema
  states it with `x-extensible-enum` as well, so a new value is no breaking change; marked later, it no longer helps,
  because oasdiff reads the mark in the released version.
- **HTTPS.** An access from outside presumes HTTPS; without it the program warns plainly (SEC-07).

**API reference (block `external-access`).** The administration area of the Vue app has a page "API" that embeds
Swagger UI in one wrapper component, reading `/api/openapi.json`; there is no other Swagger route. In operation it is
read-only ("Try it out" off), in development mode "Try it out" is on. This is the only place where three exceptions
apply, and only here: Swagger UI brings React and manages its own DOM (STK-04); its own labels stay English, with a
short note in the UI languages from i18n at the top ("the API is code, its reference is in English"); its look is
brought as close to Bootstrap as possible by a custom stylesheet that maps Swagger UI's classes to the tokens of
`ui.json`, in light and dark. Everything else applies in full: administrators only, CSP without loosening, a workbench
section, keyboard operation, and the contrast measurement, whose findings are fixed in that stylesheet.

**Why.** One catalog entry gives the CLI, the API, MCP, the documentation and the browser's types and checks. Nothing
is described twice, so nothing can drift. A second door to the same API lets scripts and agents do what a user may,
with no second description; each access is one thing with one role that its user can revoke, and a maintained tool
keeps the OAuth details right.

**Rejected alternatives.** "Django REST Framework or Django Ninja": a second description of every command next to the
catalog (STK-07). "API keys of our own or `djangorestframework-api-key`": a custom store of secrets with its hashing,
expiry and revocation, or a package that needs DRF; and MCP over the network needs OAuth anyway. "JSON Web Tokens":
they cannot be revoked before they expire. "A bearer token on every address": a stolen token would open the pages and
the password confirmation. "`admin` for an access": one leaked token would be the whole program. "CORS for scripts in
other origins' browsers": the one origin stays closed (STK-07); a service calls from its server. "`DELETE` for every
command that deletes data": `DELETE /api/v1/backup` would surprise every client and proxy, which read `DELETE` as
"remove this address". "A checksum of the record as its version": there is a moment between comparing and writing.
"openapi-typescript or another generator for the browser types": a heavy tree of dependencies for what the catalog
generator already knows. "Hand-written endpoints": they drift from the CLI. "Swagger UI on a route of its own": a
second interface outside the Vue app.

**Applies when.** Always; the access from outside and the API reference with the block `external-access`.

---

## UI-19 Uploads and downloads only through `transfer`

**Rule.** Every file the browser sends or receives goes through the module `transfer`, also a small one: uploads in
pieces after the tus protocol (they continue after a broken line and a reload), downloads as streams that continue
with `Range`. Nothing else in the program takes a file from a request (`request.FILES`) or answers with one
(`FileResponse`, `StreamingHttpResponse`); structural tests refuse it outside `entrypoints/web/transfer.py`, and
`tus-js-client` outside `frontend/src/transfer/upload.ts`.

A module that takes or gives files registers a **purpose** in `parts.uploads` or `parts.downloads` of
`src/app/wiring.py` and leaves `transfer` as it is:

| Purpose | Fields |
| --- | --- |
| `UploadPurpose` | `name` (in the API), `access` (`Access.ADMIN` or `Access.ACCOUNT`), `take` (gets the complete, checked file and answers what the browser learns), `max_bytes` (below `transfer.max_upload_gb`), `suffixes`, `setup` (also before the first account) |
| `DownloadPurpose` | `name`, `access`, `open` (finds the file by its key for the caller, as a stream with its size; its `sent` runs once the last byte went out, for a file fetched only once), `command` (for `Access.ADMIN`: the catalog command whose right opens it to another role too, `dir_backup` for the backups) |

`take` is the use case's port: it writes the file through the file gateway (ARC-14) and answers its SHA-256 from that
write, never by reading the file again; the purpose `files` of the example module is the reference (ARC-08), the
backups the first purpose of the template. Pieces lie in `/config/inbox/` until the upload is complete; the free space
is checked before an upload starts and for every piece, an upload that got no piece for `transfer.unfinished_hours` is
removed (DAT-17), and only the account that started an upload continues or sees it. With the last piece, `take` gets
the complete file under a second name (`<id>.taken`, a hard link), while the pieces' file stays until the upload is
finished: when the worker ends in the middle of `take`, the last piece comes again, and an upload that is complete but
has no result yet is taken again, so that no complete upload is lost. On its pages the program uses the
components of `frontend/src/transfer/`: `UploadZone` (drop zone and file choice, progress, pause, cancel, continue) and
`DownloadButton`, and `ExportButton` for the CSV export of a list (DAT-06, purpose `export`); the workbench shows them
(UI-12). The CLI takes a file by its path in `/data` or an external path, or from the standard input, and gives an
export on the standard output, never through `transfer`.

**Why.** Large files over a NAS's network break off; a form upload starts again from the first byte and holds the whole
body in a request. One module with one protocol gets the pieces, the limits, the rights and the free space right once,
and every purpose a program adds inherits it.

**Rejected alternatives.** "A form field and `request.FILES` for small files": two ways for the same thing, and the
small file becomes large later. "A tus or Range package for Django": none is maintained well enough; the parts of
the protocols the program needs are small. "Downloads as links to a static folder": no rights per purpose, and the
file would have to be copied there first.

**Applies when.** Every upload and download of the program.

---

## UI-20 Calls to other services: one way, set up in the app

**Rule.** Every program can call other services, sending them commands and reading their state over their APIs: the
calls out are part of the core (BLK-01). Every call goes the one way of `app.platform.outgoing`, the only module that
imports `httpx2`, or through its library bridges `app.platform.outgoing_requests` (`RequestsAdapter`) and
`app.platform.outgoing_httpx` (`HttpxTransport`, `AsyncHttpxTransport`, imported only by module adapters whose library
ships classic `httpx` and by the WebDAV adapter of the file gateway; see STK-06); an adapter of a business module builds
the request of the other API (a path below the connection's base address, its parameters and body) and reads the answer,
and the one way does the rest (ARC-08):

- **Need and values.** What the program calls is fixed when it is built: each service is a need in
  `connections.needs` of `app_config.yaml`, with its purpose, the ways it may sign in (`none`, `bearer`, `header`,
  `basic`), the path that tells whether it answers, an optional `multiple: true` when an installation connects to
  several endpoints of the same kind (for example several weather stations or printers), and a text
  `status.connection_name.<need>` in every UI language. Where a service is and its secret belong to the installation:
  an administrator sets a single need on the "Connections" page or with `edit connection` and
  `edit connection-secret`, and adds named instances of a `multiple` need with `new connection <name> --need <need>`
  (globally unique `<name>`, never ending in `_ca`, the end of a connection's CA secret `connection_<name>_ca`); a
  named connection whose need an update no longer has as `multiple` is never called, `dir connection` lists it, and
  `del connection` removes it; the Docker secret `connection_<name>` wins over a secret set in the app, which is kept
  encrypted through `Sealer` (`app.platform.sealed`, purpose `"connections"`, SEC-05). The composition root hands the
  adapter a function that gives the caller of its need at each use, `caller_of(connections.reach(name, need=...))`
  (`app.modules.connections.adapters.http_outside`), and `Connections.for_need` lists the instances of a `multiple`
  need, so a module chooses only among its own; a connection without its values is "not set up", and the adapter's
  command says so.
- **File servers.** A need has a `kind`: `http` (the default, a service with an API), or `webdav` or `sftp` for a file
  server that the file gateway reaches as a remote area, named by an entry of `external_paths` with `connection` and
  `folder` (DAT-01); a file server's need is never `multiple`. WebDAV signs in like a service and goes the one way
  through `routed_client` of `outgoing_httpx`, its probe a `PROPFIND` of depth 0. SFTP has an address
  `sftp://user@host[:port]/folder` (from the server's root; without a path the user's home), tells a server's free space
  only where the server does, and signs in with `password` or `key`, a private key only as the Docker secret
  `connection_<name>`, never in the app; it trusts only the host key an administrator pins (`edit connection
  --host-key`, one line as `ssh-keyscan` shows it), without which the connection is not ready, and a host key stays
  only with the same server. SFTP cannot go the one way: its adapter in the file gateway (`sftp.py`, asyncssh and
  sshfs, STK-06 item 3) keeps the same boundaries: it resolves the host and refuses the same addresses before it
  connects to the checked address, uses no agent, no `~/.ssh` and no proxy, keeps the connection's limits and refuses
  transfers above 10 MiB in web and MCP workers (DAT-10).
- **Only the connection's host.** A request goes to the scheme, host and port of the base address, its path below the
  base path; an absolute URL, `//`, `..` or a query in the path is refused. Redirects are followed only for `GET` and
  `HEAD`, at most three, to the same origin and never from HTTPS to HTTP. Loopback (the container itself), link-local
  (a cloud's metadata), multicast, unspecified and reserved addresses are refused after the name is resolved; private
  networks are allowed, since home services live there.
- **Limits always, buffered up to 10 MiB and streamed above.** Connecting 5 seconds, reading 30 (per connection up to
  600). `call` reads buffered answers up to `MAX_BYTES` (10 MiB by default). `stream` (context manager returning
  `StreamedAnswer` with `status`, `headers` and `chunks()`) and `relay` (for the library bridges) buffer transfers up to
  `BUFFER_BYTES` (10 MiB) in memory with the whole-answer deadline as before; transfers above 10 MiB in either direction
  stream piece by piece without growing in memory (for chunked answers that cross 10 MiB, the buffered prefix is
  delivered first), protected by the idle read timeout (`outgoing_unreachable`) and a minimum average rate of 64 KiB/s
  over 60 seconds (`STREAM_MIN_RATE`, `outgoing_too_slow`, overridable per call or adapter). Streaming transfers have no
  default size ceiling so large files work (an adapter may set `max_bytes`, raising `outgoing_too_large`), and packed
  responses remain refused (`Accept-Encoding: identity`, `outgoing_packed`). Streaming above 10 MiB is allowed only in
  jobs and the CLI: web and MCP workers refuse it with `outgoing_stream_in_request` (DAT-10). A large download in a job
  passes `answer.chunks()` straight to the file gateway (`FileArea.write`), which writes atomically via a `.part` file,
  checks the disk reserve and renames on completion. The certificate is always checked, against the system's
  certificates or the service's own authority (`connection_<name>_ca`), never switched off; no proxy or `.netrc` from
  the environment. `RequestsAdapter` refuses `verify=False`, `cert` and `proxies` with `outgoing_option_refused` and
  ignores a library's CA path.
- **Tries again only what does no harm twice.** `GET`, `HEAD`, `OPTIONS`, `PUT`, `DELETE`, and a `POST` or `PATCH`
  with an `Idempotency-Key`, after a failed connection, a timeout or 429, 502, 503, 504, through stamina, waiting for
  `Retry-After` up to a minute; a command to another program is never sent twice by accident. Streaming transfers retry
  only before the first byte is delivered, and streaming uploads only when rewindable (such as a seekable file); in
  `relay`, after retries are exhausted a remaining 429/502/503/504 is returned to the calling library, redirects are
  left to the library so each hop is checked again, and the library may set its own auth headers only when the
  connection uses `auth: none` (otherwise `outgoing_header_not_allowed`).
- **The secret never shows.** It is masked in the log (LOG-11), sent only in its header, and no answer, export, audit
  entry or MCP result holds it; the log names connection, method, path without query, status, time, tries and (for
  streamed transfers, at the end) bytes (`outgoing_call`, `outgoing_failed`).
- **Plain HTTP with a warning.** An `http://` address works, since many services in a home network have no TLS; the
  page, `dir connection` and the status say that calls and their secret travel readable.
- **Long calls and large transfers are jobs.** A command whose calls can take longer than a request or transfer more
  than 10 MiB is `queued` (DAT-10).
- **Reachable or not.** Every single need and every named instance of a `multiple` need is a connection of the status
  page, `status` and `/metrics` (UI-13), asked at most every half minute (a `multiple` need with no instances shows as
  none set up); `type connection` asks now. The probes run eight at a time and a status waits five seconds for them:
  one not done by then shows its last state, or that it is being checked (no `connection_up` in that scrape), so many
  instances that do not answer never keep the status past its time. A named instance shows as `<name> (<need>)`;
  who is no administrator sees neither where a connection goes nor the names an administrator chose, only
  `<need>_1`, `<need>_2`, … The program's health never depends on another service.
- **Webhooks** send chosen events to other services: an administrator names an address and its events, from
  `connections.webhook_events` only; every delivery is signed after Standard Webhooks (`webhook-id`,
  `webhook-timestamp`, `webhook-signature`), its secret shown once. Every process stores the
  events with those of the event table (`webhook_event`, LOG-09), the worker posts them every five seconds and tries a
  failed one again after 5 seconds, 5 and 30 minutes, 2, 5 and 10 hours, then logs `webhook_failed`; ended deliveries stay `connections.deliveries_keep_days` (DAT-17).
- **Only administrators, never from outside.** The commands of connections and webhooks are for administrators and
  are never reachable through an access from outside or MCP (UI-18): whoever sets an address decides where the
  program's calls go. A webhook opens no door; a service that controls the program uses the external API.
- **Tests never reach the network:** `httpx2.MockTransport` and a resolver of their own (plus a local loopback server
  with a test resolver for streaming RSS checks); structural tests keep `httpx2`, `requests` and `httpx` in their
  three bridge files (`outgoing.py`, `outgoing_requests.py`, `outgoing_httpx.py`), `outgoing_httpx` in module adapters
  and the WebDAV adapter only, `asyncssh`, `sshfs` and `webdav4` in their adapters of the file gateway, and
  `verify=False` out of the code.

**Why.** Calling another service is the most common way a self-hosted program becomes a bridge into the home network:
an address that leads to the router, a redirect to a cloud's metadata, a token in a log line, a command sent twice by
a retry. One way that knows all of this protects every adapter a program adds; values in the app fit the user of a
NAS, whose services have their own addresses.

**Rejected alternatives.** "Every adapter with its own client": each would forget another protection. "Connections
only in the configuration": every address of a home network differs, and a change would need a terminal. "Any address
an administrator types, without a need": code that calls nothing is no use, and the attack surface grows. "Incoming
webhooks here": they are a door from outside and belong to `external-access`. "Refuse plain HTTP": home services
without TLS could not be used at all.

**Applies when.** The program calls a service outside it, or sends webhooks.

> **File:** `.agents/skills/aquarium-backend/references/guide-commands.md`

# Guide: the commands of a module

How a business module's functions are written, from the domain to the catalog, the wiring, the output, the texts and
the tests. Not binding by itself; the rules are in `rules-cli.md` and `rules-server.md`. The examples use a made-up
module `invoices` with the commands `dir invoice`, `type invoice`, `new invoice`, `edit invoice` (versioned),
`del invoice` (confirm) and `send invoice` (queued, `guide-jobs.md`), the same module the guide of `aquarium-frontend`
builds its view on. The template's reference for every piece is the module `example` (ARC-08); where this guide and
the template's code differ, the code wins.

## 1. The files of a module

```text
src/app/modules/invoices/
  __init__.py                      the public interface: what the catalog and wiring.py import (ARC-04)
  domain/invoice.py                Invoice, InvoiceList, InvoiceReport, the errors, check_customer()
  application/ports/invoice_store.py   InvoiceStore (Protocol)
  application/use_cases/manage_invoices.py   ListInvoices, ShowInvoice, CreateInvoice, EditInvoice, DeleteInvoice
  application/settings.py          InvoiceSettings, when the user changes something of the module (§8)
  adapters/apps.py, models.py, migrations/, django_invoices.py   the table and its store (aquarium-data)
tests/fakes/invoices.py            InMemoryInvoiceStore
tests/unit/modules/invoices/       the domain and the use cases, against the fake
tests/contract/test_invoice_store_contract.py   the same cases against the fake and the Django store
tests/integration/test_invoices_program.py      the commands through the CLI, as a user calls them
```

One file per concept; a file that grows past about 300 lines is split by what it does. The module's name is a
business area, plural (`invoices`); its object type is singular (`invoice`).

## 2. The domain

```python
@dataclass(frozen=True, slots=True)
class Invoice:
    """One invoice.

    Attributes:
        number: Its number, unique, which every command takes.
        customer: Who it is for.
        amount: The sum in cents; money is never a float.
        owner: The account that made it; `None` for the terminal. Only the name (DAT-03).
        created: When it was made, UTC.
        version: Raised by every change; the API's `ETag` (UI-18).
    """

    number: str
    customer: str
    amount: int
    owner: str | None
    created: datetime
    version: int = 1


@dataclass(frozen=True, slots=True)
class InvoiceList:
    """The invoices `dir invoice` shows, newest first.

    Attributes:
        invoices: The invoices of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    invoices: tuple[Invoice, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class InvoiceReport:
    """The result of `new`, `edit` and `del invoice`."""

    invoice: Invoice
    changed: bool = False
    removed: bool = False
    before: Invoice | None = None

    def audit_changes(self) -> tuple[Change, ...]:
        """What changed, field by field (LOG-14); a dry run changes nothing."""
        ...


class InvoiceNotFoundError(NotFoundError):
    """There is no invoice with this number."""


class InvoiceSentError(DomainError):
    """A sent invoice is never changed; a correction is a new one."""
```

- **The result is the JSON.** Its fields are what `--json`, the API and MCP give out, with `schema_version` from the
  catalog; an incompatible change of a field raises the version. Name fields for what they hold (`amount`, `created`),
  never for how they are shown. Times are aware and UTC; sizes in bytes, money in the smallest unit.
- **A list** has the plural field and `next`; a report of a change has the object, `changed`, and where it helps
  `removed` and `before`. A result that decides the exit code itself (as `health`) implements `exit_status()`.
- **Rules without a port** live here as plain functions or methods: `check_customer()`, a state machine with its
  allowed moves (`PendingApproval` in the example). They raise `InvocationError` for a malformed value (exit code 2)
  and `DomainError` subclasses for a refusal of the business (exit code 5).
- **No Django, no path, no clock.** `created` comes from the caller; a rule that needs "now" takes it as an argument.

## 3. The use cases

```python
class ListInvoices:
    """`dir invoice`: newest first, in pages."""

    def __init__(self, store: InvoiceStore) -> None:
        self._store = store

    def __call__(self, *, customer: str | None = None, limit: int | None = None, after: str | None = None) -> InvoiceList:
        start = position(after, str, str)                       # the cursor: the sort key of the last entry
        found = self._store.page(customer, None if limit is None else limit + 1, start)
        return InvoiceList(*cut(found, limit, lambda i: (i.created.isoformat(), i.number)))


class EditInvoice:
    """`edit invoice <number> [--customer …] [--amount …]`, with the version read."""

    def __init__(self, store: InvoiceStore) -> None:
        self._store = store

    def __call__(self, number: str, *, customer: str | None = None, amount: int | None = None,
                 requester: Requester, version: int | None = None, dry_run: bool = False) -> InvoiceReport:
        current = self._store.get(number)
        if current is None:
            raise InvoiceNotFoundError("invoice_not_found", number=number)
        if current.owner != requester.account and not requester.admin:
            raise NotAllowedError("invoice_not_yours", number=number)
        changed = replace(current, customer=customer or current.customer,
                          amount=current.amount if amount is None else amount)
        if dry_run:
            return InvoiceReport(changed, before=current)
        stored = self._store.replace(changed, version=version)  # compares and writes in one step, or raises 412
        return InvoiceReport(stored, changed=True, before=current)
```

- **Parameters are the catalog's arguments** by name, positional ones first, the rest keyword-only; `dry_run`,
  `requester` and `version` come when the catalog's flags say so. A parameter not given is `None`, never `""`.
- **The order inside:** check the input, read, check the rules (existence, ownership, state), then the dry run
  returns what would happen, then the one write. The dry run walks the same checks as the real call, so a dry run
  that passes means the call passes unless the data changes in between.
- **Ownership:** records that belong to an account are changed by that account and by administrators; the terminal
  counts as an administrator (`Requester`). The role's right to the command itself is checked before the use case
  runs; the use case checks only what depends on the record.
- **One write per call.** A use case that changes several records does it in one store method, which is one
  transaction (DAT-11). A change of many objects selected by filters (`replace`) counts them in its dry run, and the
  confirmation names the count (CLI-07, CLI-10).
- **The version:** `version=None` is the CLI's call without a version; the API always passes `If-Match` (428 without).
  The store compares inside its write; reading the version first and writing later leaves a gap (UI-18).
- **Data of a deleted account:** a module that keeps account names gives a cleanup class with
  `forget_account(name) -> int` and appends it to `parts.account_cleanups` in `src/app/wiring.py`
  (`ForgetAccountExclusions`).
- **No logging for the user.** The renderer tells the user; the log gets events of the enum where an operator needs
  them (LOG-06), never a sentence for a person.

## 4. The catalog entries

```python
_NUMBER = Argument("number", Kind.TEXT, positional=True, required=True)
_INVOICE_CODES = (*_COMMON, ExitCode.INPUT)

DIR_INVOICE = Command(
    verb="dir",
    object="invoice",
    arguments=(Argument("customer", Kind.TEXT), _LIMIT, _AFTER),
    examples=("dir invoice", "dir invoice --customer acme --json"),
    result=InvoiceList,
    exit_codes=_COMMON,
    level=Level.READ,
)

EXPORT_INVOICE = export_of(DIR_INVOICE)

EDIT_INVOICE = Command(
    verb="edit",
    object="invoice",
    arguments=(_NUMBER, Argument("customer", Kind.TEXT), Argument("amount", Kind.INTEGER)),
    examples=("edit invoice 2026-114 --amount 12500", "edit invoice 2026-114 --customer acme --dry-run"),
    result=InvoiceReport,
    exit_codes=_INVOICE_CODES,
    level=Level.OPERATE,
    changes_data=True,
    idempotent=True,
    requester=True,
    versioned=True,
)

DEL_INVOICE = Command(
    verb="del",
    object="invoice",
    arguments=(_NUMBER,),
    examples=("del invoice 2026-114 --dry-run", "del invoice 2026-114 --yes"),
    result=InvoiceReport,
    exit_codes=_INVOICE_CODES,
    level=Level.OPERATE,
    changes_data=True,
    deletes_data=True,
    confirm=True,
    idempotent=True,
    requester=True,
    versioned=True,
)
```

- The entries of a module stand together in `commands.py`, in the order `dir`, `export`, `type`, `new`, `edit`, `del`,
  then the rest; shared arguments and exit codes as private constants above them. `COMMANDS` lists them in that
  order, which is the order of the help.
- **Choosing the level:** `read` for what only shows, `operate` for the daily work on the program's data, `admin` for
  what manages the program, its users or its connections. A custom role can grant any command later; the level is the
  default of the fixed roles.
- **A `CHOICE`** holds its values from an `Enum` of the domain (`choices=tuple(s.value for s in SortKey)`), so the
  domain and the catalog cannot drift.
- **Examples** are calls a user would type, with `--dry-run`, `--yes` and `--json` where they matter; the catalog
  test parses each one.
- The catalog tests then check: names and verbs, no forbidden word, at most two positional arguments first, no
  argument with the name of a global option, consistent safety flags, the result's JSON schema, the exit codes, a
  renderer and a use case for every command, an export right after every `dir`.

## 5. Errors and their messages

**Which class.** A malformed value of an argument: `InvocationError` (2). The object named does not exist:
`NotFoundError` (5, HTTP 404). The requester may not: `NotAllowedError` (403). The record moved on: the store raises
`ChangedMeanwhileError` (412). The business refuses: a `DomainError` subclass of the module (422). It cannot run now
(a restore runs, the program is in maintenance): `BlockedError` (7, 409). A tool, the file system, a database
outside or a service failed: the adapter's `AdapterError` (4, 502); `RefusedError` when a second try would fail the
same way, so that a job does not retry it (DAT-10).

**One key per cause.** `error.invoice_not_found`, `error.invoice_sent`, `error.invoice_customer_invalid`: the key
names the module and the cause, never the place in the code. A key is never reused for another cause, and a cause has
one key everywhere. The values the message needs go as keyword arguments; they are logged as context fields as well,
so a value that is a secret never goes there.

**The message** is written for the person who typed the command or pressed the button:

1. What is wrong, with the value that caused it: "There is no invoice {number}."
2. What to do, where it is known, as its own sentence: "Correct the number or list the invoices with dir invoice."
   The first sentence diagnoses, the second remedies; neither repeats the other.
3. Never the inside of the program: no class name, no table, no traceback, no "an error occurred".
4. Every UI language has its text; the names of Aquarium's parts and the commands stay as they are (UI-15).

A message for a refused value names the allowed form: "{name} is no exclusion name: lower-case letters, digits, -
and _, at most 64." An unexpected error has no message of its own: the entry point shows the error ID and where the
log is (ARC-10).

**In an adapter**, translate at the edge and keep the cause for the log:

```python
try:
    row = _rows().get(number=number)
except DatabaseError as error:
    raise InvoiceStoreError("invoice_store_failed", number=number) from error
```

The platform does this for the ORM already (`translated(PROGRAM)` in `platform/orm.py`); a store uses it rather than
catching by hand. Errors raised in the use case do not name the argument they concern: the API's `argument` comes from
the check of the call's form, so a refusal of the business shows at the top of a form, not at a field.

## 6. The wiring

In `src/app/wiring.py`, a file of the project (QUA-14): a function `wire_<module>` that takes the `ProjectParts`
Aquarium Core hands over (`src/app/project_parts.py`), and its name in `WIRINGS`:

```python
def wire_invoices(parts: ProjectParts) -> None:
    """The invoices: list, show, create, change and delete them."""
    invoices = DjangoInvoiceStore()
    parts.account_cleanups.append(ForgetAccountInvoices(invoices))
    parts.actions |= {
        "dir_invoice": ListInvoices(invoices),
        "type_invoice": ShowInvoice(invoices),
        "new_invoice": CreateInvoice(invoices, parts.now),
        "edit_invoice": EditInvoice(invoices),
        "del_invoice": DeleteInvoice(invoices),
    }


WIRINGS: tuple[Callable[[ProjectParts], None], ...] = (wire_invoices,)
```

`ProjectParts` holds the registers a module adds to (`actions`, `tasks`, `runs`, `starts`, `endings`, `uploads`,
`downloads`, `wrappers`, `account_cleanups`, `restore_checks`, `cleanups`) and the parts of Aquarium Core it uses (`paths`, `areas`,
`live`, `secrets`, `sealer`, `jobs`, `runner`, `tools`, `protect`, `now`, …). `bootstrap.py` belongs to Aquarium Core
and is never changed for a module; a module that needs something `ProjectParts` does not offer is a change of Core.

The key is the command's `key` (`verb_object`, a hyphen stays: `dir_checksum-run`). A structural test checks that
every command has its use case and every use case its command. Only the wiring builds adapters and hands them in;
no use case builds its own store, and no module imports another module's adapter.

## 7. Output and texts

```python
def render_invoice(report: InvoiceReport, t: Translator) -> list[str]:
    """`new`, `edit` and `del invoice`: what was done, or would be."""
    action = "deleted" if report.removed else "changed" if report.before else "created"
    key = action if report.changed else f"would_{action}"
    return [t.text(f"invoices.{key}", number=report.invoice.number)]
```

- The renderer stands in `src/app/entrypoints/cli/render_project.py`, a file of the project:
  `PROJECT_RENDERERS["new_invoice"] = render_invoice` (and the others); the lines go to stdout, a list's footer to
  stderr through `PROJECT_FOOTERS["dir_invoice"] = counted("footer.invoices", "invoices")`. `render.py` is Core's.
- An empty list says so in a line of its own (`invoices.none`). Times through `units.time_text`, sizes through the
  units of the output module, never by hand.
- A dry run renders the same report with the "would" text; the CLI shows it above the question (CLI-12).
- Texts per command: `command.new_invoice.summary` (a short line, lowercase start, no period),
  `command.new_invoice.description` (what it does, what it refuses, an example of a value), and
  `command.new_invoice.arguments.<name>` for each argument. The renderer's and the app's texts of the module stand below
  `invoices.`; a text the CLI and the app share keeps the CLI's key (`aquarium-frontend`).
- `--help --json`, `docs/cli.md`, the OpenAPI document and the MCP tool all read these texts: a good description is
  how an agent learns the command (CLI-11).

## 8. A setting of the module

```python
@dataclass(frozen=True, slots=True)
class InvoiceSettings:
    """What `new invoice` fills in.

    Attributes:
        due_days: Days until an invoice is due.
    """

    due_days: int
```

Its group in `config/settings/settings.xml`, between the module's markers where it belongs to a block:

```xml
<group name="invoices" label="settings.group.invoices">
  <setting key="invoices.due_days" type="int" default="30" scopes="system"
           label="settings.label.invoices.due_days" help="settings.help.invoices.due_days"/>
</group>
```

Then `"invoices": InvoiceSettings` in `SETTINGS` of `src/app/wiring.py` and `SettingsOf(parts.live, InvoiceSettings)` into the use
case, which calls it once per run. Users change it with `set invoices.due_days 14` or on the settings page; nothing
else writes it (FMT-10). The definition's types, scopes and limits are in `aquarium-data` (FMT-07).

## 9. Tests of a command

Test first, each test with the criterion ID of the plan (QUA-09, `aquarium-testing`):

| Level | What | Where |
| --- | --- | --- |
| unit | every rule of the domain; every use case against the fake: the result, each error, the dry run that changes nothing, ownership, the version | `tests/unit/modules/invoices/` |
| contract | the store: the same cases against the fake and the Django adapter, also two writes at once with versions | `tests/contract/test_invoice_store_contract.py` |
| unit | the renderer's lines, the empty list, the dry run | `tests/unit/modules/invoices/test_invoices_render.py` |
| integration | the commands through `cli(...)`: exit codes, `--json`, the question and `--yes` without a terminal | `tests/integration/test_invoices_program.py` |
| automatic | parser, parity, JSON schema, examples, docs drift, OpenAPI against the program (Schemathesis) | the catalog and structure tests, nothing to write |

A property-based test (Hypothesis) fits every rule over a range of input: names, patterns, amounts, the cursor.

## 10. Checklist before the step is done

- The command's name passed CLI-10, with the check for doubles for a new verb or object type.
- Result, errors and texts in every UI language; `scripts/dev scripts/generate_docs.py` ran.
- The dry run checks what the real call checks and changes nothing; deleting asks; a versioned change compares in the
  store's write.
- No Django, path, clock or `print` in domain and use case; adapters translate their errors.
- The module's tests and `scripts/gates fast` are green; the view in the app follows (`aquarium-frontend`).

> **File:** `.agents/skills/aquarium-backend/references/guide-jobs.md`

# Guide: long work, tasks, approvals and schedules

How work that outlasts a request is built: a queued command, a task with items, what must hold before a job starts
and what it records at its end, work that waits for a person, and commands a schedule may run. Not binding by itself;
the rules are DAT-10 and DAT-16 in `rules-jobs.md`. The queue, the job processes, the slots, the fair order, the
output and the stop are built; a module only says what its work is. References in the template: `check file`
(a queued command), `archive file` (a job that waits for an approval), `run checksum` (a task), `PendingApproval` and
`DecideApproval` (a request that waits as data), all in the module `example`.

## 1. Which kind of work

| Question | Then |
| --- | --- |
| Can it take longer than a request (ten seconds), or move more than 10 MiB to or from a service? | `queued=True`, otherwise a plain command; `long=True` gives only a command line call up to ten minutes; in the web and the API every request has ten seconds, so a heavy read there is made cheap or a job |
| Is it the same step over many things (files, rows, records of a service)? | a **task** with items: `run <task>` |
| Is it one piece of work on one object (send this invoice, check this file)? | a **queued command** on that object: `send invoice 2026-114` |
| Must a person confirm this one piece of work, or enter a code for it? | a queued command marked `approval`; the job waits (§5) |
| Is the waiting request itself something the program works with (several approvers, a list, weeks)? | **program data** with `submit` and `approve`/`reject`; the approval queues the job (§5) |
| Should it run at times? | mark it `schedulable`; the user makes the schedule (§6) |

The CLI waits for a job and shows its result as if it ran at once, with the same exit code; Ctrl+C stops it. The API
and MCP answer `202` with the job at once, and the app shows it in the job list (`aquarium-frontend`). A dry run never
queues: it answers at once.

## 2. A queued command

```python
SEND_INVOICE = Command(
    verb="send",
    object="invoice",
    arguments=(_NUMBER, Argument("to", Kind.TEXT, required=True)),
    examples=("send invoice 2026-114 --to customer@example.com",),
    result=InvoiceSent,
    exit_codes=(*_COMMON, ExitCode.TOOL, ExitCode.INPUT),
    level=Level.OPERATE,
    changes_data=True,
    open_world=True,
    queued=True,
    time_limit=10,        # minutes; the job is stopped like `stop job` after them
    retries=2,            # after exit code 4 only: the mail server was away
    requester=True,
)
```

The use case is written as for any command (`guide-commands.md`); the job process calls it through `perform` with the
same arguments, so it does not know it runs as a job. What changes is what the flags promise:

- **`time_limit`** in minutes, from the largest input the plan names, with room; `None` only where nothing can bound it.
- **`repeatable=True`** when running it again after an interruption does no harm: the job is queued again at the next
  start. Otherwise `cont job` continues it and the status page asks.
- **`retries`** only for a failure that may pass (exit code 4: a tool, a share, a service away); the pauses are 1, 5
  and 15 minutes. An `AdapterError` that will fail the same way again is a `RefusedError`, which fails at once.
- **`exclusive=True`** when nothing else may run beside it (a restore, a migration of the external database).
- A queued command takes no secret argument (a catalog test refuses it): the job's arguments are stored.
- Its output (what the use case's tools write on stdout and stderr) is kept with the job (`type job --output`); a use
  case never writes there for the user.

## 3. A task with items

A task is a class with a `name`, `items(arguments)` and `process(item, context)` (the protocol `Task` of the module
`jobs`, matched by shape: the business module does not import `jobs`).

```python
class RemindInvoices:
    """Task `reminder`: a reminder for every invoice overdue on the day of the run."""

    name = "reminder"

    def __init__(self, store: InvoiceStore, mail: Mailer, settings: Callable[[], InvoiceSettings],
                 now: Callable[[], datetime]) -> None:
        self._store, self._mail, self._settings, self._now = store, mail, settings, now

    def items(self, arguments: Mapping[str, object]) -> Iterator[str]:
        """The numbers of the overdue invoices, one at a time (DAT-08)."""
        days = self._settings().due_days
        yield from self._store.overdue_numbers(self._now(), days)

    def process(self, item: str, context: ItemContext) -> Literal["done", "skipped"]:
        """Sends one reminder, unless it went out already."""
        invoice = self._store.get(item)
        if invoice is None or invoice.reminded:
            return "skipped"
        if context.dry_run:
            return "done"
        self._mail.send_reminder(invoice, key=f"reminder-{item}")   # the same key never sends twice
        self._store.mark_reminded(item, job=context.job)
        return "done"
```

- **`items`** streams: it yields one item at a time and never builds the whole list in memory. It raises an `AppError`
  when the arguments do not fit (the folder is missing); then no job is created.
- **`process`** is **atomic and idempotent**: after a stop, a crash or `retry job` the same item may come again, and
  the second run must find the work done (`skipped`) or do it once. An outside action that must not happen twice
  carries a key the other side recognizes, or the program records it before it acts and checks the record first.
- An item that fails raises an `AppError`; the job goes on, the item is `failed` with its error, and `retry job`
  repeats only the failed ones. Never catch everything to make the job look green.
- **Data protection:** a task that changes or deletes the user's files keeps the original before the change through
  its `ChangeGuard` port, so that `undo job` restores it (DAT-12, `ChecksumFiles`).
- **Picklable:** items may run in worker processes of their own (DAT-11), so the task object and what it holds are
  picklable: ports, `SettingsOf` (which takes the settings of the job's start along), never an open connection, a
  lock or a lambda over local state.
- **Progress** is the count of items done; the CLI shows the bar, the app the job's progress. A task prints nothing.

The command and the wiring (in `wire_invoices` of `src/app/wiring.py`):

```python
RUN_REMINDER = Command(
    verb="run", object="reminder", arguments=(), examples=("run reminder --dry-run", "run reminder"),
    result=JobReport, exit_codes=_JOB_RUN_CODES, level=Level.OPERATE,
    changes_data=True, open_world=True, queued=True, time_limit=60, repeatable=True, schedulable=True,
)
```

```python
reminder = RemindInvoices(invoices, mailer, SettingsOf(parts.live, InvoiceSettings), parts.now)
parts.tasks[reminder.name] = parts.runs["run_reminder"] = reminder
parts.actions["run_reminder"] = RunJob(reminder, parts.jobs, parts.runner)
```

`run <task>` with `--dry-run` lists what each item would do without a job. The object of `run` is the task's name, a
noun (`checksum`, `reminder`, `import`), checked like any object type (CLI-10).

## 4. Before the start, at the end

- **`JobStart`**: what must hold before a job of the task starts, such as its external program being there
  (`RequireTools(parts.directory, [sha256sum.name])`). It runs when the job is queued, so no job waits for a start that
  cannot work, and again in the job process before the first item, also for `cont job`, `retry job` and a schedule's
  run. Registered by the task's name: `parts.starts[reminder.name] = …`. The task itself never knows what stands behind its
  ports (SEC-02).
- **`JobEnding`**: what the task records once every item is through, failed ones too, such as a row of the run in the
  external database (`RecordChecksumRun`). It runs in the job process, not for a stopped or interrupted job (`cont job`
  calls it at its end), and never goes to the worker processes. When it fails the job stays finished and the log says
  `job_end_not_recorded`. Registered as `parts.endings[reminder.name] = …`.

## 5. Work that waits for a person

**One job asks one question** (DAT-10). The catalog entry is a queued command with `approval=True` and
`ExitCode.BLOCKED` among its exit codes; the use case gets the approval as an argument:

```python
class PayInvoice:
    """`pay invoice`: sends the payment once a person entered the code of the bank."""

    def __call__(
        self, number: str, *, approval: Approval | None = None, dry_run: bool = False
    ) -> InvoicePaid:
        invoice = self._store.get(number)               # checked in every run, also the approved one
        report = InvoicePaid(invoice.number, invoice.total)
        if dry_run:
            return report                               # a dry run asks nobody
        order = self._bank.prepare(invoice, key=f"invoice-{number}")   # the same key: the same order
        if approval is None or not self._bank.confirm(order, approval.input):
            raise ApprovalNeededError(
                "pay_invoice", needs_input=True, valid_for=timedelta(minutes=10), number=number
            )
        return replace(report, paid=True)
```

- The question is the text `approval.pay_invoice` in every language, with the values as placeholders. It says what
  happens on approval and, with `needs_input`, what to enter. Whoever may see the jobs sees it, as
  the job's arguments; never put a secret in it.
- The approved run starts from the beginning, in a new process. Whatever the first run did outside is found again by a
  key or a record, as with every repeated job; nothing in memory survives.
- A wrong input raises `ApprovalNeededError` again: the job asks once more, with a new ID.
- `approve job`, `reject job`, the expiry, the page and the notification are built; the module adds nothing.
- Only `ApprovalNeededError` of a command marked `approval` lets a job wait; from another command or an item of a task it
  is a failure.

**The request is data of its own**: several people decide, it is listed, searched or changed while it waits, it waits
for weeks, or no job belongs to it yet. Then the module has two commands of the verbs of CLI-04:

1. **`submit <object>`** writes a request in the module's own database with a long random ID (never a counter), an
   expiry and the state `waiting`, which no argument can set; it answers with the ID.
2. **`approve <object> <id>`** moves the request from `waiting` to `sending` in one conditional `UPDATE` inside a write
   transaction; it refuses an expired or decided one. Only the call whose update won queues the work as a job, so the
   outside action never goes out twice. **`reject <object> <id> --reason …`** ends it.
3. A request in `sending` never expires and is never removed by itself: after a crash the other side may have got the
   call, so a person resolves it.
4. A scheduled clean-up marks expired waiting requests `expired` and removes ended ones after their retention (DAT-17).

The state machine is a frozen dataclass of the domain whose methods return the next state and refuse a move that is
not allowed (`PendingApproval.approve(now)`); the store's `change` is the one conditional `UPDATE`, and its contract
test shows that of two `approve` calls at once exactly one wins.

**When the other service asks the person** (a confirmation in its own app, on its own device) and its library cannot
resume the session through a public interface, the session lives in one job process only (DAT-10):

- the command is `queued` with a `time_limit` a little above the service's own window for the confirmation, and
  never `repeatable`: after a restart the session is gone, and the person starts again;
- the adapter opens the session, asks the service in short steps (each one an ordinary call of its connection,
  [guide-outside.md](guide-outside.md) §3) and closes it at the end, also after an error; the job's result says
  what happened, a refusal of the service included;
- nothing of the session goes into a database, a file, the cache or another process: no pickle, no copy of the
  library's objects;
- a stop or the time limit ends the process; the service ends its side by its own timeout, and the status page shows
  the job as stopped.

## 6. Commands a schedule may run

A schedule is the user's: a command line and a time, made with `new schedule` in the CLI, the API or the app (DAT-16).
The program never makes a schedule in code; it offers a command and, where the plan asks for it, a preset entry
held until the user lets it run (as the backup), or active where DAT-16 allows it (below).

- Mark a command `schedulable=True` when running it at times makes sense and it acts on the program's data, not for
  the one who asks: never with a secret argument and never with `requester` (a catalog test refuses both). Work a
  schedule should do for a user's records names them in its arguments.
- A schedulable command that deletes data asks once when the schedule is made (the dry run of its line); afterward
  it runs without asking. Its arguments must therefore say exactly what it deletes.
- Every run is a job of the schedules' share, with the owner's rights checked before each run; a failed run is
  reported once (`schedule_failed`), which notifies when the user chose that event (UI-16).
- **An active preset entry** (DAT-16), for example the daily fetch of public reference data the program needs from
  its first start: a data migration of the module, after `schedules` `0003_schedule_preset`, creates it once as
  `src/app/modules/schedules/adapters/migrations/0002_backup_schedule.py` does, with `owner=None`, `preset=True` and
  `held=False`, so that it depends on no account. Its command looks up what is due and skips what it already has; a
  failed or missed run is made up by the next one. The test runs the migrations again and restarts the clock: one entry,
  one job per due time.

## 7. Django's `@task`

The program's task backend puts every call of Django's `enqueue()` into the same queue, as a job with a time limit
in a process of its own (`entrypoints/web/tasks.py`): code that speaks Django's task API, a Django app or a library,
runs on the program's queue and nowhere else. A program function is never a `@task` of its own (DAT-10): it is a
queued command or a task with items, which the catalog shows in every way, checks for rights and writes into the
audit log. Never Celery, Huey, RQ, a thread, `asyncio.run` in a job, or a loop that sleeps.

## 8. Tests

| Level | What |
| --- | --- |
| unit | `items` for a few inputs (also an empty one and one the arguments refuse); `process` for each outcome, the dry run, the second call on the same item; the state machine of a request with every allowed and refused move; a command that asks: without approval nothing changed, with it the work is done, a wrong input asks again, the dry run asks nobody |
| contract | the store's conditional change: of two decisions at once, exactly one wins |
| integration | `run <task>` through `cli(...)` with a small input: the exit code, the counts, `retry job` after a failed item, `--dry-run` changes nothing |
| automatic | the catalog's flags (a queued command without secret, a schedulable one acting for no one), the job runner's own tests |

A job's time, its slots and the fair order are tested by the template; a module tests its own work.

> **File:** `.agents/skills/aquarium-backend/references/guide-outside.md`

# Guide: files in and out, other services, notifications

How a module takes files from the browser and gives files back, calls another service, sends events to a webhook and
tells the user through their notification service. Not binding by itself; the rules are UI-16, UI-19 and UI-20 in
`rules-server.md`. The protocols, limits, checks and retries are built; a module registers what it needs and writes
only its own part.

## 1. Uploads

A module that takes files appends an `UploadPurpose` to `parts.uploads` in `src/app/wiring.py`; the module `transfer` does the rest: pieces
after the tus protocol, continuing after a broken line or a reload, the free space, the size, the rights, the clean-up
of an upload that stopped.

```python
uploads.append(UploadPurpose("statement", Access.ACCOUNT, _imported(ImportStatement(statements, area, _now)),
                             max_bytes=50 * 2**20, suffixes=("csv", "xml")))
```

| Field | Meaning |
| --- | --- |
| `name` | the purpose in the API and in `<UploadZone purpose="statement">` of the app |
| `access` | `Access.ADMIN` or `Access.ACCOUNT` (every signed-in account, each for its own uploads) |
| `take` | gets the complete file (`TakenFile`: `name`, `size`, `path`, `owner`) and answers what the browser learns |
| `max_bytes` | the largest file of this purpose, below `transfer.max_upload_gb` |
| `suffixes` | the endings it takes, lowercase; empty takes any |
| `setup` | also on the page of the first setup, before any account exists (only the restore) |

`take` is the bridge to the module's use case, as `_saved()` is for the example's purpose `files`: it opens the file,
hands the stream to the use case, and returns a small mapping (the stored name, its checksum). The use case writes
through its port to the file gateway (`FileArea.write`, atomic, with the disk reserve) and takes the SHA-256 from that
write, never by reading the file again; `taken.sha256()` is only for a purpose that keeps the file without copying it.
The file's name comes from the browser: the use case checks it like any input (SEC-03), and an `AppError` it raises
fails the upload with its message.

`take` may run again: when the worker ends in the middle of it, the last piece comes again. Write the result so that a
second `take` of the same upload finds it done or does it once. A file that is large or whose processing takes long
is taken first and processed by a job (a queued command or a task, `guide-jobs.md`) that `take` queues.

## 2. Downloads

```python
downloads.append(DownloadPurpose("statement", Access.ACCOUNT, _statement_file(OpenStatement(statements, area))))
```

`open(key, caller)` finds the file by its key for the caller and returns a `Download`: `name`, `size`, `modified`,
`read(start, end)` (a stream opened at `start`, for `Range`), and `sent` for a file fetched once (removed after its
last byte). It raises a `NotFoundError` when there is none or none for this caller; it never tells another account's
files apart from missing ones. A purpose of `Access.ADMIN` names `command` when a role that may run that command may
download too (`dir_backup` for the backups). In the app: `DownloadButton`; a list's CSV is the built-in purpose
`export` with `ExportButton` (DAT-06).

**Never** `request.FILES`, `FileResponse`, `StreamingHttpResponse`, a static folder or `tus-js-client` outside
`frontend/src/transfer/upload.ts`; structural tests refuse them (UI-19). The CLI takes a path in `/data` or standard
input and writes an export to standard output; it never goes through `transfer`.

## 3. Calls to another service

What the program calls is fixed when it is built; where the service is and its secret belong to the installation.

**The need** in `config/backend/app_config.yaml`:

```yaml
connections:
  needs:
    shop: {purpose: "fetches the orders", auth: [bearer], probe: "api/health"}
    printer: {purpose: "prints the labels", auth: [none], probe: "", multiple: true}
```

`auth` lists the ways it may sign in (`none`, `bearer`, `header`, `basic`), `probe` the path that tells whether it
answers, `multiple: true` that an installation connects several of its kind. Each need has its text
`status.connection_name.<need>` in every UI language; the start refuses a need without it. The administrator sets it
up on the "Connections" page or with `edit connection` and `edit connection-secret` (`new connection <name> --need
printer` for each instance of a `multiple` need); the status page, `status` and `/metrics` ask it every half minute.

**The adapter** of the business module builds the other API's request and reads its answer; `app.platform.outgoing`
sends it. The adapter gets a function that gives the caller of its need at each use, wired in the module's
`wire_<module>` of `src/app/wiring.py` with the `Connections` of `parts.connections`:

```python
ShopOrders(lambda: caller_of(parts.connections.reach("shop", need="shop")))
PrinterQueue(lambda name: caller_of(parts.connections.reach(name, need="printer")))   # a `multiple` need, by instance
```

`caller_of` (`app.modules.connections.adapters.http_outside`) builds the `Outgoing` of the connection as it is set up
now, with its address, its way of signing in, its own certificate authority and its time limit; the status page's
probe uses it too. So a changed address or secret applies at the next call, and a connection not set up raises
`connection_not_ready`, which the command shows. `Connections.for_need("printer")` lists the instances of a
`multiple` need; `need=` keeps a module to its own. Inside a web or MCP request a call gets 3 s to connect and 8 s
in all, tries included, then `outgoing_request_too_long`: a call that may take longer belongs in a job (DAT-10).

```python
class ShopOrders:
    """Adapter: the orders of the shop's API (need `shop`)."""

    def __init__(self, caller: Callable[[], Outgoing]) -> None:
        self._caller = caller

    def since(self, day: date) -> tuple[Order, ...]:
        answer = self._caller().call("GET", "orders", params={"since": day.isoformat()})
        return tuple(_order(row) for row in _rows(answer))          # read only the fields the module needs
```

| Use | When |
| --- | --- |
| `call(method, path, params=, json_body=, content=, headers=, idempotency_key=, accept=)` | an ordinary call; the answer is buffered up to 10 MiB |
| `Multipart(fields, [FilePart(field, filename, bytes or file, type)])`: `content=form.to_bytes()` for `call`, `content=form` for `stream`, both with `headers=form.headers` | a form of fields and files (`multipart/form-data`), the way many services take documents; `to_bytes()` refuses a form above 10 MiB, `stream` reads the files as it sends them and tries again only when every file can seek |
| `stream(...)` as a context manager, `answer.chunks()` into `FileArea.write` | a transfer above 10 MiB; only in a job or the CLI (web and MCP workers refuse it) |
| `relay`, `httpx2_transport`, `RequestsAdapter`, `HttpxTransport` | a library or SDK that brings its own HTTP client: mount the bridge so its requests take the same way (STK-06) |

- **The path** is below the base address, without a query (that goes in `params`); an absolute URL, `//` or `..` is
  refused.
- **Sending twice:** `GET`, `HEAD`, `PUT`, `DELETE` are tried again after a failed connection, a timeout, 429, 502,
  503 or 504. A `POST` or `PATCH` is tried again only with `idempotency_key`; give one to every call that creates or
  pays something, made from the record's own ID, so a retry or a second run of the job is the same request.
- **Answers:** read only the fields the module needs and check them; an answer is input from outside (SEC-01). A
  status of 400 or above raises: 400–499 an `OutgoingRefusedError` (never tried again), 500 and above an
  `OutgoingError`, both with the status. An error status that is an answer for the module (a 404 for "no such order")
  goes into `accept`. The adapter turns a refusal into the module's error where the module has something to say
  ("The shop refused the order 4711.").
- **The secret** is never a parameter, a header the adapter sets or a log value: the connection signs in. When each user
  signs in as themselves, their secret comes from the block `user-secrets`
  ([guide-secrets.md](../../aquarium-security/references/guide-secrets.md) §9).
- **Long calls** are jobs: a command whose calls may take longer than a request or move more than 10 MiB is
  `queued` (DAT-10).
- **A library with a protocol of its own** (a bank, a device, a mail server) sits behind one adapter of one named
  need; its HTTP takes the one way through a bridge of the table above. Pin its version. Where the adapter has to use
  parts the library does not publish, keep them in that adapter alone, with a contract test on recorded answers, so
  that an update shows at once what changed. A session it keeps open while the person confirms at the service:
  [guide-jobs.md](guide-jobs.md) §5.
- **Files the service exports** (statements, reports) get a parser of their own, in a module that does not import
  the library: a manual import then works without the service, and a change of the library leaves it alone.
- **Tests** never reach the network: the adapter gets `lambda: caller_of(reach, transport=httpx2.MockTransport(…),
  resolve=lambda _h, _p: ("10.0.0.3",))` with a `Reach` of the test, and a contract test runs the port's cases against
  the fake and the adapter with recorded answers.

### A companion service

A container of another vendor beside the program that offers a service through its API (Gotenberg for PDF files, Apache
Tika for the text of documents, Ollama for a language model) is a **companion service**: a connection of a need like
any other, never a building block, a gateway or a part of the program. `docs/architecture.md` "Companion services"
shows the whole example.

- **Compose:** copy `aquarium-main/assets/templates/compose.companion.yaml` to `compose.<service>.yaml` in the project
  root and change only the service: its name, profile, image, health check, `tmpfs` and, for a service that keeps
  something such as Ollama's models, a volume of its own. The rest stays: read-only, `cap_drop: [ALL]` without
  `cap_add`, `devices` or the host's `pid` or `ipc`, `no-new-privileges`, no published port, only the network `companions` without a way out, and the program waiting for
  it healthy with `required: false`. Add the two commented lines to `.env.example` and the service to
  `docs/installation.md` "Companion services". `tests/structure/test_companions.py` checks every such file.
- **The image:** the version the user chose, pinned by its index digest (`docker buildx imagetools inspect
  <image>:<version>`), and the same `image`, `version` and `index_digest` as a section of its own in
  `config/build/targets.toml`, where the package round finds it (a structural test keeps both equal). It is not
  mirrored: Docker takes it from its vendor, and the project hands no copy on, so it stays out of
  `THIRD_PARTY_NOTICES.md` like the database servers. Tell the user its license before it is chosen, and a language
  model's license for every model the program loads, and name both in `docs/licensing.md`.
- **The connection:** a need with its `probe` (Gotenberg `health`, Tika `tika`, Ollama `api/version`), whose base
  address is the service's name, `http://<service>:<port>/`; `localhost` is the program's own container, and plain
  `http` is right inside the network of the companions. `status` and the status page show whether it answers.
- **Calls:** in jobs whenever one may take longer than a request (rendering, reading a large document, a model's
  answer); the connection's time limit goes up to 600 seconds. Documents go as a `Multipart` form.
- **Its data is not the program's:** nothing of the service goes into the program's backup; a model or a cache it
  keeps comes back on its own after a restore.

## 4. Webhooks

Webhooks send chosen events to other services; the administrator names an address and its events, the program signs
every delivery and tries it again on its own plan (UI-20). A module offers an event to webhooks by adding it to the
event enum (LOG-06), logging it where it happens, and adding it to `connections.webhook_events` in `app_config.yaml`;
nothing else ever leaves through a webhook. An event carries only what a receiver may learn: names and numbers, never
a secret or the content of a user's file. A service that should control the program uses the API with an access
(`aquarium-external-access`), not a webhook.

## 5. Notifications

The user's notification service (e-mail, ntfy, Gotify, Telegram and others through Apprise) gets the log events listed
in `notifications.events` of `app_config.yaml`, which the plan decides with the user (UI-16, PLN-05). A module that
has something worth telling (an import failed, a limit was reached) adds an event to the enum, logs it with its
context fields, and the plan adds it to the list. The service's address is a Docker secret; without it nothing is
sent. A message inside the app after an action is the app's feedback (`notify()`), not a notification.

---

# Skill: aquarium-data
> **When to use:** Where every piece of data of an Aquarium program lives and how it is kept: the border between program data inside and working data outside, every piece of information the code needs in the internal databases (tables in SQLite through Django's ORM, documents through their one writer, shipped reference data), the data map, tables, migrations, transactions under many writers, the files on /data through the file gateway, the external database through SQLAlchemy, caches, retention, exports, file formats, backup and restore. Use when: storing, reading or migrating data, adding a table, a document group, reference data, a folder or an external path, deciding where something lives or whether a value belongs in the code, choosing a format, touching exports, retention, backup or restore. Not for: the command, use case and job around the data (aquarium-backend), module boundaries and ports (aquarium-architecture), test levels and gates (aquarium-testing).
> **Files:** `SKILL.md`, `references/rules-backup.md`, `references/rules-data-formats.md`, `references/rules-persistence.md`, `references/guide-documents.md`, `references/guide-outside.md`, `references/guide-placement.md`, `references/guide-tables.md`

> **File:** `.agents/skills/aquarium-data/SKILL.md`

# aquarium-data

Two things decide almost everything an agent does with data in an Aquarium program:

1. **The border.** Program data lives inside, on `/config`, in the internal databases; working data lives outside,
   on `/data`, in external paths or in an external database. Every piece of data is on exactly one side, and the side
   is decided before the first line of code (DAT-01).
2. **The database first.** Everything the program keeps for itself or needs to know at runtime lives in the internal
   databases: in a table of SQLite or a document, never as a list, a mapping or a file of its own in the code
   (DAT-15). The code asks the database. The agent does this on its own: no question to the user, no announcement.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The command, the use case and the job that use the data are in `aquarium-backend`;
ports, layers and the gateways as architecture in `aquarium-architecture`.

## 1. Inside or outside: the border

| Inside: program data (`/config`, the internal databases) | Outside: working data (`/data`, external paths, the external database) |
| --- | --- |
| what the program needs to run, and everything that says how it works | what the program works on for the user, and everything it produces for the user |
| accounts, roles, sessions, sign-in protection | records, texts and notes the user writes as content |
| settings of the program, of roles and of accounts; an account's preferences and dashboards | files the user uploads, imports or keeps in a folder of another program |
| lists and rules users keep to steer the program (patterns a job leaves out, connections, webhooks) | reports, result files of jobs, generated documents |
| the queue, jobs with status, duration and exit code, schedules, approvals waiting | the results of the jobs |
| events, audit, metrics, migration state | thumbnails, previews, caches and search indexes of working data |
| shipped lookup data, the catalog, the texts, the tool directory | |
| the program's records about working data: a file's path, size and SHA-256 when it came in | |
| what is derived from program data: caches, a search index over the audit | |

Decide each new piece of data with these questions, in this order, and write the answer into the plan:

1. **Is it the user's content, or made for the user?** Would the user want to keep it, open it with another tool, or
   take it along without this program? Then it is **working data**, outside.
2. **Does the program need it to run, or does it say how the program behaves?** Then it is **program data**, inside.
3. **Is it derived?** It follows its source: thumbnails of photos lie under `/data`, a cache of settings in Halo.
4. **Is it both?** Split it: the content goes outside, the program's bookkeeping about it stays inside. A file the
   user uploads lies on `/data`; its path, size and SHA-256 are a row of the program database (BAK-08).

Program data stays small, moves with the program and is in every backup. Working data may be large, belongs to the
user, and is backed up as the user decided (BAK-08). Where working data lives was asked in planning (`working_data`,
DAT-02): files under `/data` by default, an external database (PostgreSQL, MariaDB, MySQL or a SQLite file, block
`external-db`) when the program needs one for them, never Django's databases. Cases and borderline examples:
[guide-placement.md](references/guide-placement.md).

## 2. Everything the code needs is in a database

Information the code needs at runtime is data, and data lives in the internal databases (DAT-15, DAT-01). Where each
kind goes:

| The information | Place | Way |
| --- | --- | --- |
| relational, or written by several processes: accounts, rights, settings, the queue, schedules, events, audit, the program's own lookup tables and lists users keep | a table: `core.sqlite` for the base and its blocks, `program.sqlite` for the program's modules (DAT-03) | Django's ORM in an adapter `django_*.py` (DAT-11, DAT-14) |
| document-like, read often and written seldom, one document per subject: the tool directory, an account's dashboard layouts, a description without a fixed structure | a document of a group in `/config/documents/` | `platform/documents.py` to read, the document writer to write (DAT-07) |
| shipped with the code and never changed while the program runs: units, rates, mappings, categories, codes, media types | the reference database `reference.sqlite` from CSV seeds, shipped documents beside them (DAT-09) | Django's ORM, read only |
| shipped and reviewed in Git, but needed in queries: the catalog, the texts | Git stays the source; the start mirrors it into the core database when its checksum changed (`platform/shipped.py`) | read from the database |
| a value users change | `config/settings/settings.xml` defines it, the table `setting` holds it (FMT-07) | `SettingsOf` |
| a value only developers set | `config/backend/app_config.yaml` | `Settings`, built at the start |

**What stays code:** what is part of the code's logic and changes only with it. A limit the domain checks and the
table's `CheckConstraint` repeats (`NAME_MOST`), the states of a state machine the code branches on, a protocol value,
a technical constant of the platform. Which transitions between those states are allowed is data: rows of a table of
transitions, checked by one general check in the domain (DAT-15). The test: if a person who knows the subject but not the code could change the
value without changing any line of logic, it is data. A table of facts (`{"jpg": "image/jpeg", …}`, a list of
countries, units, tax rates, default categories, message texts, descriptions of tools) is never a `dict`, `tuple` or
`Enum` in a `.py` file, never a JSON or CSV file a module reads itself, and never a constant "for now".

**Always in the databases,** whatever anyone says: Aquarium Core and its blocks; accounts, rights, sessions, settings,
schedules, jobs, events, audit; what a module records about its own work; whatever more than one process writes or
another module reads.

**Two exceptions, and no third** (DAT-15). *Technical:* it cannot work (needed before a database is open, while one is
replaced or in a process that opens none; other software demands its own file; a security value that must never change
at runtime), or it is measured to be out of proportion, with all four proofs. *The user's own instruction:* unprompted
and clear, for one named thing in a module of their own; never offer it, say once what is lost, then follow. "Save this
as a file" mostly means an export or working data, which is no exception. Either one needs its ADR, its row under
"Deviations from the standard" and its entry in the register. "Only a few entries" is no reason, and Aquarium Core's own
exceptions are not a pattern and are not changed in the program.

**The register** `config/build/facts_in_code.toml` names every collection at module level in `src/app` and every
function that reads a JSON, YAML, CSV or TOML file, with its kind and its reason; `tests/structure/test_facts_in_code.py`
is red for a find without an entry. When it is red, move the facts into the database first; an entry `logic` is right
only when its reason names the code that depends on it. Cases: [guide-placement.md](references/guide-placement.md) §5.

## 3. Where things are

| Place | Holds | An agent adds there |
| --- | --- | --- |
| `modules/<module>/adapters/models.py`, `apps.py`, `migrations/` | the module's Django models in `program.sqlite`; the app derives from `ProgramApp` | every table of the module (§4) |
| `modules/<module>/adapters/django_<thing>.py` | the store: the ORM behind the module's port | its store |
| `modules/<module>/adapters/document_<thing>.py` | a document store; the group `<module>` | a document group (§5) |
| `modules/<module>/adapters/sql_models.py`, `sql_<thing>.py` | tables and stores in the external database | with block `external-db` only (§6) |
| `platform/reference/models.py`, `migrations/`; `reference/seed/<table>.csv` | the reference database and its seeds | shipped lookup data (§5) |
| `platform/orm.py` | `retrying`, `retried`, `translated`, `older`, `beyond` | nothing; every adapter uses them |
| `platform/gateways/file_gateway/` | the only way to `/data` and the external paths | nothing; a module gets a `FileArea` through its port |
| `platform/gateways/relational_gateway/` | the only engine, sessions, Alembic revisions in `migrations/versions/` | the revisions (`scripts/external_migration.py`) |
| `config/build/data_map.toml` | every place the program keeps something | the entry of every new place, first |
| `config/build/facts_in_code.toml` | why each collection and each reading place in the code is there (DAT-15) | an entry only for logic or a recorded exception; facts go into a table |
| `config/backend/app_config.yaml` | `data.folders`, `external_paths`, `external_db.*` | a folder of `/data`, an external path |
| `wiring.py` | `DJANGO_APPS`, `EXTERNAL_MODELS`, the stores wired to the use cases, `parts.account_cleanups`, `parts.restore_checks` | the app, the store, the cleanup, the check after a restore |
| `tests/support/project_stores.py` | `PROJECT_STORES` (bounded and cleaned) and `PROJECT_FIXED` (bounded by design), which `tests/structure/test_internal_stores.py` adds to Aquarium Core's | every new table |

## 4. A table, step by step

1. **Decide the side** (§1) and the place (§2): a table of the program's own data goes to `program.sqlite`.
2. **Model** in `adapters/models.py`: explicit `db_table`, a primary key that is a natural key or an `AutoField`
   (the program's SQLite backend never writes `AUTOINCREMENT`, DAT-11), an index for every query path, a `CheckConstraint` for every status, number and
   yes/no column (DAT-14), an account only by its name with an index, never a `ForeignKey` into the core (DAT-03).
3. **App:** `apps.py` with a `ProgramApp` subclass, its line in `DJANGO_APPS` of `wiring.py`, its owner in
   `config/build/blocks.toml`.
4. **Migration:** `scripts/dev scripts/migrations.py new <app> "<what it changes>"` writes the app's next one from
   the models, with the message as its docstring; read it before keeping it. A data migration (`--empty`, then
   `RunPython`) uses the historical models, never the program's code; a migration that ran is never changed (DAT-04).
   The integration test `test_the_migrations_hold_every_change_of_the_models` fails when models and migrations differ.
5. **Store:** the port in `application/ports/`, the adapter `django_<thing>.py`: every write in
   `for attempt in retrying(PROGRAM): with translated(PROGRAM), attempt:`, every read in `translated(PROGRAM)`,
   domain objects out, never a model (DAT-11, ARC-09).
6. **Fake and contract test:** `tests/fakes/<thing>.py` and `tests/contract/test_<thing>_store_contract.py`, the same
   tests against both (QUA-09).
7. **Bound:** the table in `PROJECT_STORES` with its setting or constant, its clean-up and the test, or in
   `PROJECT_FIXED` with why its size is bounded (`tests/support/project_stores.py`) (DAT-17); a clean-up that removes old rows uses `older()` and `beyond()`.
8. **Account cleanup** when it holds account names: an idempotent `AccountCleanup` in `account_cleanups` (DAT-03).
   **Check after a restore** when it records files on `/data`: a quick `RestoreCheck` in `restore_checks` (BAK-08).
9. **List and export:** a `dir <object>` pages by key (`after`, `next`) and gets its `export <object>` (DAT-06).
10. **Docs:** `scripts/dev scripts/generate_docs.py` brings the table into `docs/data.md`.

The full walk with code, the queries SQLite likes and the traps of the ORM:
[guide-tables.md](references/guide-tables.md).

## 5. Documents, reference data and mirrors

- **Documents** (DAT-07): one group per module, one file in `/config/documents/`, its entry in the data map. Read
  through `Documents.of(group_file(folder, GROUP))` in every process; write only through `transaction(...)` and the
  writer's `write`: set a whole document under its ID or delete it. The ID comes from the subject (a hash of the
  account's name), never from a counter; a document that several may change carries `version`, and the change names the
  version it read (`ChangedMeanwhileError`, 412). References: `document_layouts.py` (module `dashboard`),
  `document_tool_directory.py` (module `system`).
- **Reference data** (DAT-09): a model in `platform/reference/models.py` with its migration, the rows as
  `reference/seed/<table>.csv` (commas, UTF-8 with BOM, header row, FMT-08). Changed in the dev container directly in
  the database, written back with `scripts/dev scripts/reference.py dump`. The template's own
  tables there (`docs/data.md`) stay; the program adds its own beside them.
- **Mirrors:** what is reviewed as a file but must be queried (the catalog, the texts) is loaded by the start into a
  table when its checksum changed, in one transaction under the migration lock (`platform/shipped.py`).

Guide: [guide-documents.md](references/guide-documents.md).

## 6. Working data

- **Files** on `/data` and in external paths only through the file gateway: a module gets a `FileArea` through its
  port and reads, writes, copies and lists with it, never with `open()`, `Path` or `os` on a data path (DAT-01). A
  folder of the program is listed under `data.folders` in `app_config.yaml` and in the data map, with `kept` as the
  user decided in planning (`data_retention`, DAT-17). A folder of another program is an external path with
  `read_only`, a volume in `compose.yaml`, and an entry of the data map; it is never cleaned up.
- **An external database** (block `external-db`, DAT-13): SQLAlchemy 2 models on `Base` in `sql_models.py`, named in
  `EXTERNAL_MODELS`; stores `sql_<thing>.py` with one `transaction()` per unit of work; Alembic revisions from
  `scripts/dev scripts/external_migration.py new "<what>"`, "expand first, remove later"; every table in the data map
  (kind `external-db`). A foreign database is read with SQLAlchemy Core behind a port and never migrated.
- **Large inputs** are streamed; what must be collected or queried goes into a temporary SQLite database, never into
  a list (DAT-08).
- **Data the program changes** gets the safeguard the user chose: dry run, copies of the originals, undo log, start
  warning (DAT-12).

Guide: [guide-outside.md](references/guide-outside.md).

## 7. Many writers, caches, bounds

- **Every process writes** the databases, through the database engine: every write transaction runs in `retrying()`
  or `retried()` and may run again whole; nothing besides the database inside it (a file, a mail goes after the loop
  or into `transaction.on_commit()`); no `return`, `break` or `yield` inside a try; no open cursor
  (`QuerySet.iterator()`); no transaction across `core.sqlite` and `program.sqlite` (DAT-03, DAT-11).
- **Caches** are copies, never the truth (DAT-18). Each kind of data has exactly one cache, fixed in
  `DIRECTORY` of `tests/structure/test_cache.py`, a kind of the project's modules in `PROJECT_CACHES` or
  `PROJECT_RACK` of `tests/support/project_stores.py`; a module's own tables need none (SQLite's page cache), and a
  new kind gets its row there first. No `lru_cache` over data, no dictionary at module level that keeps records.
- **Everything internal is bounded** (DAT-17): a time, a number, "with its parent" or bounded by content, and a
  clean-up in the worker's upkeep. Working data is bounded only as the user decided, by a `schedulable` command of
  the module with a dry run.

## 8. Formats, exports, backup

- **The format tells who owns a file** (FMT-01): TOML the build, YAML how the backend works (`app_config.yaml`), JSON
  how the frontend looks and speaks, XML the settings definition, CSV the exports and seeds. A format appears only
  with its data (FMT-02); another one only where a tool demands it, listed in `docs/configuration.md` (FMT-03). YAML
  only with `safe_load`, XML only with defusedxml, never `pickle` (FMT-12).
- **Exports** (DAT-06): every `dir` gets `export_of(...)`; the CSV is made and handed over by the base.
- **Backup** (BAK): built for `/config` and the program's own external database. An agent adds nothing to make data
  part of it: what lies in the databases, in `documents/` or in `program/<module>/` is in every backup. It sets
  `backup` in the data map right, leaves keys out as the base does, offers a backup of the working data (BAK-08), and
  follows the immutable-originals pattern when files on `/data` and rows belong together.

## 9. Commands and checks

All in the dev container through `scripts/dev`:

| Command | Does |
| --- | --- |
| `scripts/dev pytest tests/structure/test_databases.py tests/structure/test_internal_stores.py tests/structure/test_data_map.py` | the border of the two databases, the bound of every table, the data map |
| `scripts/dev pytest tests/structure/test_data_worlds.py tests/structure/test_working_data_paths.py` | each data world only through its tool; working data only through the file gateway |
| `scripts/dev pytest tests/structure/test_transactions.py tests/structure/test_documents_writer.py tests/structure/test_cache.py` | retries, the one writer of the documents, the cache directory |
| `scripts/dev pytest tests/contract/test_<thing>_store_contract.py` | a store against its fake |
| `scripts/dev scripts/migrations.py new <app> "<what it changes>"` | the app's next Django migration from its models (`--empty` for a data migration) |
| `scripts/dev pytest tests/integration/test_django_program.py -k migrations` | models and migrations agree |
| `scripts/dev pytest tests/integration/test_internal_data_program.py` | `/config` holds only what the data map names |
| `scripts/dev scripts/reference.py dump` | the changed reference database back to its seeds |
| `scripts/dev scripts/external_migration.py new "<what>"` | an Alembic revision for the external database |
| `scripts/dev scripts/generate_docs.py` | `docs/data.md` with the data map and the tables |

## 10. Rules of this area

| Rule | In one sentence |
| --- | --- |
| DAT-01 | Program data inside on `/config`, working data outside; every place in the data map; data only through the Sanctum and the gateways |
| DAT-02 | In planning, ask which working data there is and recommend where it lives |
| DAT-03 | Reference data apart from user data; `core.sqlite` and `program.sqlite` with no relation and no transaction across |
| DAT-04 | Django's migrations, automatic at start after a backup; an update that fails is rolled back |
| DAT-05 | All program data on the local `/config`; every other file through `ConfigFiles` |
| DAT-06 | Every list exports as CSV, made as a job, kept five minutes for its account |
| DAT-07 | Documents for document-like program information, written only by their writer |
| DAT-08 | Data that grows with the input is streamed, or collected in temporary SQLite |
| DAT-09 | Reference data as CSV seeds in Git; the reference database is built |
| DAT-11 | Many writers through the one database engine; every write transaction can run again; parallel work measured |
| DAT-12 | Every operation that changes user data gets the safeguard the user chose |
| DAT-13 | Working data in a database lives in an external one, through SQLAlchemy and Alembic |
| DAT-14 | SQLite used to the full: settings, constraints, warm connections, short transactions |
| DAT-15 | Everything the program keeps for itself or needs to know lives in the internal databases; two exceptions, a test and a register; no question to the user |
| DAT-17 | Nothing internal grows without bound; working data only as the user decided |
| DAT-18 | Aquarium Halo: one cache per kind of data, never the only copy |
| FMT-01–FMT-14 | Formats by owner, settings in XML with values in the database, CSV, loading checked, banned parsers, packages |
| BAK-01–BAK-09 | Backup in the core: content, archive, signature, safe restore, place, schedule, encryption, working data, tests |

All in [rules-persistence.md](references/rules-persistence.md), [rules-data-formats.md](references/rules-data-formats.md)
and [rules-backup.md](references/rules-backup.md). Close by: DAT-10, DAT-16 (in `aquarium-backend`); ARC-01, ARC-06,
ARC-09, ARC-14 (in `aquarium-architecture`); QUA-09, QUA-13 (in `aquarium-testing`); SEC-04, SEC-05 (in
`aquarium-security`); CTR-13 (in `aquarium-container`).

## 11. Traps

| Habit from elsewhere | Here |
| --- | --- |
| a `dict` or list of facts at module level, a `choices` list as the only source, a JSON file next to the module | a reference table from a seed, or a program table users keep (DAT-15) |
| "Should I keep this in a table or in the code?" | no question and no announcement: the database (DAT-15) |
| an entry in `facts_in_code.toml` to turn the test green | move the facts; an entry only for logic, with the code that depends on it (DAT-15) |
| everything in one database, or the user's records in `program.sqlite` | program data inside, working data outside (DAT-01); working data in a database → the external one (DAT-13) |
| `ForeignKey(User)`, `settings.AUTH_USER_MODEL` in a module | the account's name with an index, and an `AccountCleanup` (DAT-03) |
| `transaction.atomic()`, `@transaction.atomic`, `select_for_update()` | `retrying(PROGRAM)` / `retried()`; the whole block runs again (DAT-11) |
| a counter row everyone updates, `AUTOINCREMENT` in raw SQL | a natural key or an `AutoField`; counts in memory, written in batches (DAT-11); only a number that must have no gap (an invoice series) is one row per series, counted in the same short transaction |
| `QuerySet.iterator()`, a cursor kept open while working on rows | page by key, each page one query |
| `offset`/`[100:120]` for paging | keyset: `filter(name__gt=after).order_by("name")[:limit]` |
| a loop that queries per row (N+1) | `select_related` inside one database, `values_list` / `in_bulk` for a batch |
| `Model.save()` holding logic, signals for follow-up work | the use case does it; the adapter only stores |
| `manage.py makemigrations`, a migration committed unread, a changed old migration | `scripts/migrations.py new`, read it; an old one never changes, a correction is a new one |
| `open("/data/…")`, `Path(settings.DATA)`, `os.listdir` on working data | a `FileArea` from the port (DAT-01) |
| `json.dump` to a file in `/config`, a file of `documents/` opened in a module | `ConfigFiles`; documents through `platform/documents.py` and their writer (DAT-05, DAT-07) |
| a document inserted with a counted ID, or updated by a function | set the whole document under its ID, or delete it (DAT-07) |
| Redis, Memcached, `LocMemCache`, `functools.lru_cache` over records | the cache of its kind in the directory, or none (DAT-18) |
| a second Django database for working data, Django's ORM on PostgreSQL or MariaDB | the relational database gateway with SQLAlchemy (DAT-13) |
| a URL with the password, `DATABASE_URL` | `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and the secret `db_password` (DAT-13, SEC-05) |
| a table without a clean-up "because it stays small" | `PROJECT_STORES` or `PROJECT_FIXED` with the reason (DAT-17) |
| `yaml.load`, `pickle`, `xml.etree` | `safe_load`, JSON, defusedxml (FMT-12) |

## 12. Never

- A piece of data on both sides of the border, or on a side nobody decided.
- Information the code needs at runtime as a constant, list, mapping or file of a module.
- A place on `/config`, a folder on `/data`, a table of the external database without its entry in the data map.
- A relation or a transaction across `core.sqlite` and `program.sqlite`; a table of the program in the core.
- A write transaction outside `retrying()`; a side effect inside it.
- A document written past the document writer, or changed by anything but set and delete.
- Working data read or written past the file gateway or the relational database gateway; an external path cleaned up.
- A table or store without a bound; working data removed by a rule the user did not state.
- A cache as the only copy, or a second cache for the same data.
- A secret in a table, a document, a setting, an export or a seed.

## 13. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-placement.md](references/guide-placement.md) | deciding inside or outside, database or code, table or document, for any new piece of data; reviewing a plan or a module for misplaced data |
| [references/guide-tables.md](references/guide-tables.md) | a model, a migration, a store, queries, indexes, retention and cleanup of a table |
| [references/guide-documents.md](references/guide-documents.md) | a document group, reference data and seeds, a mirror of shipped files |
| [references/guide-outside.md](references/guide-outside.md) | files on `/data` and external paths, the external database and its migrations, a foreign database |
| [references/rules-persistence.md](references/rules-persistence.md) | the binding rules of storage, databases, transactions, caches and bounds (DAT) |
| [references/rules-data-formats.md](references/rules-data-formats.md) | a file format, the settings definition, stored settings, CSV, loaders (FMT) |
| [references/rules-backup.md](references/rules-backup.md) | backup, verify, restore, signature, encryption, working data in the backup (BAK) |

> **File:** `.agents/skills/aquarium-data/references/rules-backup.md`

# Backup and restore (BAK)

Every program that owns data can back it up, verify the backup and restore it safely. Load this file whenever backup or
restore is touched, and for the mandatory item `backup`.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## BAK-01 Backup is part of the core

**Rule.** Every program has backup (BLK-01). It provides the commands `backup` (create), `verify`, `dir backup` (list),
`restore` and the clean-up according to `backup.keep` in YAML, the number of the newest backups that stay (at least two,
by default five), which runs after each backup without asking (CLI-07) and never removes the archive a restore brings
back. The backup before an update and before migrations (DAT-04) uses the
same function.
SQLite databases are copied with SQLite's online backup API and checked with `integrity_check` (DAT-14). In the Vue
app the backups page (administrators only) offers the same functions and uploads and downloads backups through the
module `transfer` (STK-02), and the status page shows the last backup and where it went (UI-13).

**Why.** Users of self-hosted programs rarely plan backups until they need one. A built-in, tested backup with a safe
restore is the cheapest insurance a program can offer.

**Rejected alternatives.** "Leave backups to the NAS": a snapshot of a running SQLite file can be inconsistent, and
NAS backups do not know about schema versions. "Backup as an optional block": almost every program needs it, and
removing it also removes the backup before migrations.
---

## BAK-02 What is backed up

**Rule.** The backup contains everything the program owns on `/config`, except logs, caches and temporary files:

- SQLite databases, as a consistent snapshot through the SQLite backup API, from a connection of its own that writes
  nothing, in one step (`pages=-1`, a structural test refuses every other): a step-wise copy begins anew at every
  commit of another connection and never ends while the program writes; the copy is checked with `integrity_check`,
- the documents (`documents/`, DAT-07),
- settings, job status and login data (they live in the databases),
- generated keys stored on `/config`, except the key that signs the backups (BAK-03), and the web interface's secret
  key only when `web.backup_key` is on (SEC-08): without it a restore keeps the key of the installation it runs on, and in
  another installation the secrets sealed with the old key cannot be opened (SEC-05),
- with an external database of the program's own (DAT-13), that database as the **second part**: every table of the
  program's models, the last number each gave and its Alembic revisions, read in one transaction of one snapshot, so
  that all tables come from the same moment, as JSON lines in `external/` of the archive and listed in the manifest
  with the number of their form. The form is the same for every supported database: each column has one of ten kinds
  (`portable.py` of the gateway), read and written through the column types of the gateway, so a backup of one
  database restores into any other. A column without a kind, a sequence of its own or a value another database cannot
  hold fails the backup by name; nothing is left out. The database belongs to the program alone: a restore replaces
  everything in its schema.

Not included: secrets mounted under `/run/secrets` (they belong to the deployment, SEC-05), the kept results (the group
`results` of the documents) and the rack cache on its tmpfs (DAT-18), whatever `backup.exclude` says (a restore leaves
it alone too), the lock files in `/config/locks`, the read-only reference database (it ships with the program), the
record of which data volume the config volume belongs to (it belongs to the installation, CTR-13), the folders of a
running or failed update (DAT-04; restored, they would put their old copies over the restored databases at the next
start, so a restore leaves them alone too), the working data on `/data`, external paths and foreign databases (BAK-08).
A backup and an export of a list (DAT-06) stay separate.

**Why.** A restore must bring back a working program, not just its data files. Copying a live SQLite file can capture
a half-written transaction; the backup API cannot.

**Rejected alternatives.** "Copy the `/config` folder": inconsistent databases. "Back up only the databases": generated
keys and the documents would be lost. "A step-wise copy that lets writers through": with writers at work it never
ends.

---

## BAK-03 Archive, `manifest.json`, `SHA256SUMS`

**Rule.** A backup is one archive named `<program_name>-<version>-backup-<UTC timestamp>.tar.gz` (for example
`myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz`; an encrypted one ends in `.tar.gz.enc`). The version is the one
the data belongs to: the backup before an update carries the previous version, or the running one if no version was
recorded. An existing archive is never replaced: a backup in the same second, for example the safety copy of a
restore, takes the next free second. It contains:

- `manifest.json`: program name, the version the data belongs to, creation time (UTC), the reason (`manual`,
  `scheduled`, `update`, `migration`, `restore`), the schema version of every database, and every file with size and
  SHA-256,
- `SHA256SUMS`, so that the archive can be checked without the program (`sha256sum -c`); it covers `manifest.json` too,
- `SHA256SUMS.sig`, the Ed25519 signature of `SHA256SUMS`, and `backup_signing.pub`, the public key that checks it,
- the backed-up files.

**Signature.** The private key is made at the first start in `/config/keys/backup_signing.key` (`0640`, like the web's
secret key) and is never backed up and never on the data volume: in an unencrypted archive on the NAS, anyone who can
read the share could sign a changed one. As the Docker secret `backup_signing_key` it survives the loss of `/config`.
Every read of an archive checks the signature and the checksums; a missing or wrong signature is a damaged archive
(exit code 5). The key's **fingerprint** (SHA-256 of the public key, in groups) is shown by `status`, the status page and
the setup page, and `docs/backup.md` names the `openssl` commands that check an archive without the program. An archive
another key signed (a new installation after the loss of `/config`, or a stranger) is handled by
`backup.signature`: `soft` (the default) restores it after the safety copy and warns (`backup_other_key`, a
notification); `strict` asks for its fingerprint first (the preview in the terminal, `--signed-by <fingerprint>` for
scripts, a check box on the setup page) and, with the key as a Docker secret, refuses it unless `--signed-by` names it.
No setting locks a user out: a refusal names the way to restore.

`manifest.json` and `SHA256SUMS` are generated from the same data; a test checks they agree. `manifest.json` is a
listed format exception (FMT-03). `verify` reads every file against its checksum and keeps the result in the file
cache (DAT-18) for the archive as it is (name, size, modification time, inode): `dir backup`, the backups page and the
status page show the last check without reading the archive again, and a changed archive counts as unchecked. A
restore never trusts that result; it checks every file itself (BAK-04).

**Why.** The manifest lets the program decide whether and how to restore; `SHA256SUMS` lets anyone verify a backup
with standard tools, even when the program is gone. Named after the version of its data, the backup before an update shows which version to go back to.

**Rejected alternatives.** "A database dump as the backup": loses non-database files and schema information. "A
proprietary archive format": unreadable without the program. "Checksums without a signature": anyone who can write to
the share can change an archive and its checksums together. "The signing key in the backup": it would travel with the
archives it is meant to protect.

---

## BAK-04 Safe restore

**Rule.** `restore`:

1. shows a preview (what is in the backup, which version, what will be replaced),
2. warns and requires confirmation (`--yes` for automation, CLI-07),
3. refuses while jobs are running (exit code 7) and puts the web interface into maintenance mode,
4. makes a safety copy of the current state with the backup function,
5. restores atomically through a temporary directory, then switches over while no process has the databases open,
6. migrates backups from older versions afterward (DAT-04) and refuses backups from newer versions (exit code 6),
7. raises every counter of the table `version` by a random amount, so that no process keeps a cached value of the data
   before (DAT-18).

The processes of a database share files beside it, named after its path (DAT-11): a file switched under an open
connection would leave that process on the old file and spoil the new one. So a restore runs in two
halves (`platform/restore_handover.py`):

- **The job** checks and extracts the backup into a staging folder and makes the safety copy while everything runs;
  then it writes the handover into the run folder in memory and leaves the switch to one that can make sure no process
  has the databases open. A pending handover is maintenance: no job starts, the web shows the maintenance page, the
  event table waits.
- **The switch**, with `serve` running, is `serve`'s: it holds the Steward's requests, ends every process with a
  database (the web workers, the worker process, `mcp`), empties the rack cache, and runs the switch in a child of its
  own, which then prepares as at every start; afterward it starts the processes again, and the held requests go on.
  The Watcher ends every other registered process after five seconds (reason `restoring`, no fault of a request); a
  command line's parent starts its child again once the switch is over, with the same request ID. Without `serve`, the
  process that started the job and waits for it switches, the command line's. When the processes with a database have
  not ended after two minutes, `serve` gives the switch up, starts them again, and the data stays as it was. The log
  says `restore_switch` at each step.
- **The switch itself** takes the lock of every database exclusively, so that it runs only while no process, no other
  thread of its own either, has one open. A connection opens the file before it takes that lock, so every opening holds
  a lock of Aquarium's own around both (`database_engine.opening()`), which the switch takes as well: one that opens
  meanwhile waits, then starts on the new file and on fresh shared files, the first process alone, because it switches
  the restored file to WAL. The switch takes the locks of all databases at once and holds none while it waits, since a
  process with one database open may need another one to end. After 30 seconds it gives up (`database_in_use`). It holds
  `locks/documents.lock` exclusively while it moves `documents/`, so that no write of a document lands between the two
  moves (DAT-07). A connection that still finds a replaced file opens the new one at its next use (DAT-14), a net beside
  the rule.

The handover lives in memory: a restart of the container forgets it, and the staging folders it names on `/config` are
removed as left over. A restore without a job, such as the way back of a failed update (DAT-04), switches at once in
its own process.

The archive is taken into `/config/inbox/` first, through the file gateway from `/data/backups`, from anywhere in
`/data` or an external path (`restore --from <file>`), from the standard input (`restore -`, with `--yes` or
`--dry-run`) or as an upload through `transfer` (the backups page, the setup page); its signature and every checksum are
checked there before anything changes (BAK-03). With an external database both parts are restored together, since the
database's revisions must fit the program's; `--internal-only` (also in the API and on the backups page) restores
`/config` alone, for when the database cannot be reached. The old state of the database goes only once `/config` is
switched: PostgreSQL and SQLite hold the restore in one transaction, MariaDB and MySQL keep the old tables under other
names beside the new ones and take them back after a failure. While they do, the table `aquarium_restore` names the
safety copy, and removing it is the one step from which the new state counts; if it stays behind because the process or
the server ended, every use of the database is refused with `external_db_interrupted` until a backup is restored, and
that restore makes no copy of the half. When the backup holds an external database and none is set up on this
installation, the preview says so instead of refusing, and a yes to it restores `/config` alone: in the terminal, on the
backups page and on the setup page. A restore nobody was asked about (`--yes`, the API without `internal_only`) refuses
and names the option, so that no part of a backup is ever left out unnoticed.

A new installation restores the same way. As long as no account exists and `/data/backups` holds backups (a new
computer, a lost `/config`), the page that creates the first account (PLN-05) offers, after the one-time code, to restore
one of them instead, listed by name (version, time, encrypted or not, BAK-03); the restore runs as a job, and the
page then leads to the sign-in. With `password_setup: terminal` the page names the `restore` command.

**Why.** A restore replaces everything; a failed or mistaken restore must never leave the program worse off than
before. The safety copy makes even a wrong restore reversible. Because the backups lie on `/data` (BAK-05), a new
installation finds them, and its first page is where users look.

**Rejected alternatives.** "Overwrite files in place": an interruption leaves a mix of old and new state. "Switch the
files while the processes run and let each open the new one": a process with an open connection stays on the shared
files of the old database and spoils the new one. "Restore
newer backups and hope": the old program cannot know the newer schema. "Restore a new installation only from the
terminal": the users who need it most are the ones without a terminal at hand.

---

## BAK-05 Backup location and the same-disk warning

**Rule.** Every backup goes to the fixed folder `backups/` of the data volume `/data`, which may be a NAS share
(CTR-13). It is made whole on `/config` first, in the outbox `/config/outbox/backups/` (snapshot, archive, signature,
with a check of the free space); then the file gateway copies it to `/data/backups` as a part file, renames it when
complete and reads its checksum back. The newest delivered backup stays in the outbox as the one local copy, for a
restore while `/data` is away. If `/data` cannot be reached, the backup waits in the outbox: `backup`, `dir backup`,
`status` and the status page say so, the worker delivers it once `/data` is back, and the clean-up waits too. The
waiting backups are bounded as well: only the newest `backup.keep` of them stay, the oldest go first, each with a
warning in the log (`backup_dropped`), so that `/config` never fills up with backups that cannot leave. Only the
backup function writes to `backups/`; no other command may (SEC-03). The assistant recommends placing `/data` on another
disk or a NAS share, and warns if it is on the same disk as `/config`. Where the program can detect that both volumes
are on the same device, it shows the warning on the backups page, in `status` and in `dir backup`.

**Why.** A backup on the same disk as the data dies with that disk. Writing a single archive is safe on a network
share, unlike the locks of a running database. The data volume is mounted anyway, so the backups need no volume of their
own, and a new installation on the same data volume finds them (BAK-04).

**Rejected alternatives.** "A folder inside `/config`": the backup would be backed up into itself and lost with it. "A
volume of its own for backups": one more mount point on every deployment target, which users forget or leave on the
local disk.
---

## BAK-06 Schedule: recommended, user decides

**Rule.** The assistant recommends a schedule; the user decides. The backup schedule is a preset entry of the
program's schedules (DAT-16), changed like every other schedule in the Vue app, the CLI or the API. Clean-up follows
`backup.keep`.

**Why.** Backups that depend on remembering them do not happen. One scheduler for every command means the backup
schedule survives restarts and restores like any other.

**Rejected alternatives.** "A separate backup scheduler with its own settings": a second mechanism next to the
schedules. "Host snippets for cron or the NAS's task scheduler": every program container runs permanently (CTR-10),
so the schedule belongs inside it.
---

## BAK-07 Encryption: recommended for sensitive data, user decides

**Rule.** For personal, financial or health data the assistant recommends encrypting backups; the user decides. The
`backup-encryption` block encrypts the archive with AES-GCM through `cryptography`; the password comes from a Docker
secret (SEC-05). The archive is signed first, then encrypted (BAK-03). `verify` and `restore` of an encrypted backup need the same password. The documentation states that a
lost password means a lost backup.

**Why.** Backups often leave the protected system (NAS share, cloud). Encryption keeps sensitive data safe there.

**Rejected alternatives.** "Always encrypt": a forgotten password destroys every backup, which is worse than an
unencrypted backup of harmless data. "Password in YAML": it would sit next to the data it protects.

---

## BAK-08 Backing up external data is always offered

**Rule.** The program's own external database is part of every backup (BAK-02). For the other data outside the
program, the working data on `/data`, external paths and foreign databases (DAT-01), the assistant always offers a
backup too, and the user decides how: through the program (for example with a tool of the external system, called
through a tool adapter) or through the external system's own backup. The plan records the answer (PLN-05).

When a program keeps working files on `/data` alongside rows in its own database, a backup holds the database as one
consistent state while `/data` is backed up separately, so the two can diverge after a restore. Every such module
follows the pattern shown in the example module (`file_check.py`, `transfer_files.py`, `check file`):

- **Immutable originals:** incoming files on `/data` are never overwritten (`new_only` in the file gateway, ARC-14).
- **SHA-256 in the database:** the SHA-256 computed while writing the file (never a second read) is stored with the
  file's path and size in the program's database.
- **Idempotent imports:** importing the same bytes under the same name again changes nothing (completing a missing
  database record if an earlier import ended before writing it); different bytes under an existing name are refused.
- **A `check` command (CLI-04):** reads the file and compares its SHA-256 with the recorded one, reporting `intact`,
  `changed` or `unknown` (exit code 5 unless `intact`).
- **A check after a restore:** the module registers a `RestoreCheck` in `parts.restore_checks` (`src/app/wiring.py`,
  like `CheckAfterRestore` of the example module): a `name` and a call that returns what it compared (`checked`,
  `missing`, `changed`, `unrecorded`, a few `examples`, the `command` of the full comparison). It runs once the
  restored data is in place and the job is open again, in the process that ends the restore, and must be quick:
  whether each recorded file is there and has its size, and which files have no record; never reading the files,
  which `check` does one at a time, and asking the database for the records in groups, never one query per file. All
  checks together have one minute: the call gets the moment it ends (`until`, of `time.monotonic()`) and raises
  `TimeoutError` past it; a check that runs out of time or fails is named as an error of its own. It changes nothing; the restore stands and ends with exit code 0 whatever it finds; the report, the backups page and
  the event `restore_checked` (a warning when anything does not match) name the difference.

**Why.** The program's own backup is worthless if the data it processes is gone. Users assume "backup" covers
everything unless they are told otherwise. Recording immutable originals with their SHA-256 makes any mismatch between
the restored database and `/data` visible instead of silent, and the check after a restore names it at once, before
anyone works on data that no longer fits.

**Rejected alternatives.** "External data is the user's business": then the user must at least be asked. "Pack `/data`
into the program's own backup": working data can be large and lives on `/data` so that backups of `/config` stay small
and fast; immutable originals with recorded checksums make divergence after a restore visible instead.

**Applies when.** The program uses external data.

---

## BAK-09 Backup tests

**Rule.** Tests cover: the round trip (backup, restore, identical state), error cases (damaged archive, wrong
checksum, missing or wrong signature, another key in both modes, wrong password, newer version, running jobs, full
disk, `/data` away), property-based tests for the manifest (QUA-12), and end-to-end tests in the container with real
volumes; with an external database, the round trip of both parts from each supported database into each
(`tests/contract/test_external_backup_contract.py`, with real servers in `tests/e2e/database`), and a restore that fails
or ends at each of its steps.

**Why.** An untested backup is a hope, not a backup. The error cases are where restores fail in practice.

**Rejected alternatives.** "Test the happy path": the happy path is not the one users depend on.

> **File:** `.agents/skills/aquarium-data/references/rules-data-formats.md`

# Data formats (FMT)

Which file format is used for what, and why the format itself tells who owns a file. Load this file whenever a
configuration file, the settings definition, a stored setting or an export is created or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## FMT-01 The format states ownership

**Rule.** The file format tells who owns a file, who writes it and whether an update replaces it:

| Format | Role | Created by | Later changed by | At runtime | On update | Library |
| --- | --- | --- | --- | --- | --- | --- |
| TOML | what the project is: the build | agent | agent, when developing | read only | replaced | `tomllib` (stdlib) |
| YAML | how the backend works | agent (factory state) | agent, when developing | read only | replaced | PyYAML, `safe_load` only |
| JSON | how the frontend looks and speaks | agent | agent, translators | read only | replaced | `json` (stdlib) |
| XML | what users may set: the settings definition and its schema (FMT-07) | agent | agent, when developing | read only | replaced | defusedxml (read), `xmlschema` (schema check) |
| JSON | exported settings and preferences (FMT-07) | `export setting`, `export preference` | – | written, and read by `import setting` and `import preference` | never touched | `json` (stdlib) |
| CSV | the lists for people, the seeds of the reference database | `export <object>`, `scripts/reference.py dump` | – | export only | – | `csv` (stdlib) |

The values users set are not in a file: they are program data in `core.sqlite` (FMT-07, DAT-01).

**Why.** An update can never destroy user settings: the files it replaces hold only defaults and definitions, and the
values live in the database, which an update migrates after a backup (DAT-04). Anyone looking at a file knows from its
extension whether they may edit it and whether an update will overwrite it.

**Rejected alternatives.** "One format for everything": it erases the ownership boundary; TOML has no writer in the
standard library. "JSON for the settings definition": JSON is reserved for the frontend (FMT-06); XML has a schema
language (XSD) for types, limits and choices, and safe parsing with defusedxml. "TOML for the backend": nested lists of
mappings are hard to read in TOML.

---

## FMT-02 A format appears only if its data category exists

**Rule.** The formats are an assignment, not a quota. A format appears in a project only when its data category
exists; the five formats never justify creating a file.

**Why.** Files without content are noise that agents and users must read and maintain.

**Rejected alternatives.** "Create all files for completeness": empty files invite content that does not belong there.

---

## FMT-03 Format exceptions only when technically required

**Rule.** Another format is allowed only if a tool, a system or a standard technically requires it. Convenience or
habit is no necessity. Every exception is listed with its reason in `docs/configuration.md`. The template's list:

- `frontend/.npmrc` (npm),
- Django `settings.py` and gettext translations,
- TinyDB files (native JSON), <!-- aquarium:variant reef -->
- SPDX SBOM,
- `compose*.yaml`, GitHub workflows and issue forms, Dependabot's settings (`.github/dependabot.yml`, and its
  template in `aquarium-main`), `.pre-commit-config.yaml`,
- `biome.json`,
- the Unraid template (XML), `devcontainer.json`,
- `package.json`, `package-lock.json`, `tsconfig.json`, Vite and ESLint configuration,
- the backup `manifest.json` and `SHA256SUMS` (BAK-03),
- `llms.txt` (UI-17),
- `src/app/banner.txt`, the ASCII banner of `--version`, the shell and the page "About" (CLI-05),
- JSON output of the CLI and the catalog (CLI-06),
- `.aider.conf.yml` and other tool-required pointer files (SET-05),
- `.agents/skills/aquarium-*/SHA256SUMS`, the checksums of the skill files in `sha256sum` format (PRI-06).

Logs are not an exception: they are written as logfmt plain text (LOG-03).

**Why.** Exceptions are unavoidable where tools dictate formats. Listing them keeps them from becoming precedents for
convenience.

**Rejected alternatives.** "Allow any format a library prefers": the ownership system (FMT-01) would dissolve.

**Applies when.** Whenever a file in another format is needed.

---

## FMT-04 TOML

**Rule.** TOML holds what the project is: `pyproject.toml` (metadata, version, repository description, configuration of
ruff, mypy, pytest, import-linter and uv), `uv.lock` (written only by uv) and `config/build/targets.toml` and
`blocks.toml`. TOML is never written at runtime.

**Why.** `pyproject.toml` is mandatory anyway, so TOML costs nothing extra, and `tomllib` is in the standard library.

**Rejected alternatives.** "Build metadata in YAML": a second format for the same kind of fact.

**Applies when.** Project and build metadata.

---

## FMT-05 YAML

**Rule.** YAML holds how the program works: runtime behavior, pipelines, thresholds, tool timeouts, and
`logging.yaml` (which maps 1:1 to `dictConfig`). Every YAML file has a `schema_version` and comments directly at the
values. A setting users change is not in YAML but in the settings definition (FMT-07); each key is in exactly one of
the two. YAML is read only with `yaml.safe_load`.

**Why.** Nested lists of mappings, which pipelines and logging need, are readable in YAML. Comments at the values
document them where they are changed.

**Rejected alternatives.** "TOML": see FMT-01. "Python files as configuration": configuration would become code.

**Applies when.** Runtime configuration.

---

## FMT-06 JSON

**Rule.** JSON holds how the program looks and speaks: `ui.json` (layout, columns, colors, design tokens) and
`i18n/*.json` (all user-visible texts).

**Why.** Every interface technology reads JSON natively. No comments means pure data without logic.

**Rejected alternatives.** "YAML for texts": the browser cannot read YAML; JSON serves backend and frontend alike.

**Applies when.** Interface and texts.

---

## FMT-07 User settings: XML definition, values in the database

**Rule.** The settings users change are defined in `config/settings/settings.xml` and its schema
`config/settings/settings.xsd` (namespace `urn:aquarium:settings:1`, the same in every Aquarium program). Each
`<setting>` stands in a `<group>`, in the order of the settings page, and names its key, type (`bool`, `int` with
`min`/`max`, `float` with `min`/`max`/`step`, `enum` with `<choice>`, `string` with `pattern`), default, the scopes a
value may be stored in (`system`, `role`, `user`; none for a key set only by its environment variable), who changes a
value (`admin`; `owner` when an account also changes its own value; `person` when only an administrator does, never an
AI agent through MCP, MCP-02), label and help text (i18n keys), widget, whether it needs a
restart, and its environment variable. Optional: `multiple` makes an `enum` hold several choices and a `string` a list
(comma-separated in text form, `pattern` for each entry); `unit` names the unit beside the field (an i18n key);
`enabled-when="<key>=<value>"` lets the setting apply only while another one has that value, and the load checks that
key, value and scopes exist. A `pattern` uses only what Python and JavaScript read the same (literals, simple escapes,
`.`, classes, groups, alternatives, anchors, quantifiers), so that the browser checks a value exactly as the server
does; the load refuses anything else. The widget `code` shows a `string` in the code editor, with its `language` (`json`, `yaml`, `toml`,
`markdown`); the program stores JSON, YAML and TOML only when its own parsers can read them (FMT-12), and the
parser's message marks the text. `<renamed from to/>` and `<removed key/>` carry keys across versions. `set`, the API, the
settings page and the table in `docs/configuration.md` all come from the definition. The browser reads it as JSON from
`GET /api/v1/settings/definition`, made from the loaded XML on every call and never stored: the XML stays the only
source.

The values are program data in `core.sqlite`: the table `setting` holds scope, subject (empty, a role or an
account), key and value, only where a value differs from the one below it, and the counter `settings` of the table
`version` rises with every change in the same transaction; every process reads the values again when it moved
(DAT-18). When the
definition is loaded, every key must be a field of its section with the same type, limits and choices, its default
must fit, and its label must exist in the texts.

**Settings per module.** A key is `<section>.<name>`. The kernel's sections are the fields of `Settings`
(`kernel/settings.py`), which stays as it is: a module or building block with settings brings its own section instead.

- The module defines a frozen dataclass in `application/settings.py` (`ExampleSettings`) and `wiring.py` registers
  it in `SETTINGS` under the module's name; pruning the module removes both.
- Values users change stand in `<group name="<module>">` of `settings.xml`, values only developers set in the section
  `<module>:` of `config/backend/app_config.yaml`; a key stands in exactly one of the two files.
- A use case gets its values as `SettingsOf(live, ExampleSettings)` (`platform/live_settings.py`), a callable that
  returns them as they apply now, so that a change applies without a restart and a job handed to a worker process
  takes the values of its start along.
- An optional `check(self)` on the dataclass states rules across fields (a minimum below its maximum) and raises
  `SettingsError` with an i18n key; `set`, the API and the settings page refuse such a change, the start such defaults.
- The start refuses a module name that equals a kernel section, a key without a field and a field without a value.
- The settings page, `set`, the API, the OpenAPI document and `docs/configuration.md` show a module's settings without
  code of their own.
- A structural test holds the registration and the groups (`tests/structure/test_module_settings.py`).

Deliberately **no** setting: a secret (a Docker secret, SEC-05); a structured list or set of rules users keep on the
web (a table in `program.sqlite` with its own use cases, DAT-03); a path outside the volumes (`external_paths`, DAT-01). The gate and the image build check the definition against the schema, so
no image ships one the schema refuses; in the image it is read-only (`/app`, CTR-13). The start then checks it with its
own form check, which a test holds to the schema, because importing the schema library would slow every command. An
environment variable applies only where the definition names it, and its value is checked like a stored one: an
invalid one stops the start (FMT-09).

`export setting` writes the values in effect, per scope and subject, as a JSON document to `/data/exports` (DAT-01):
`format` `aquarium-settings`, `version`, then `system` (key → value), `roles` and `users` (subject → key → value), each
value a JSON value of its setting's type. `import setting` checks every value against the definition and every
module's `check` against the values in effect afterward, and stores the rest in one transaction (`--dry-run` names
every value that would change, before and after, and every value left out). Both take a file name in that folder,
never a path; an upload through `transfer` goes there first. Every account exports and imports its own preferences
(`change="owner"`) with `export preference` and `import preference`: the same form with one account in `users`, and in
`documents` what the account keeps beside its settings, such as its dashboards' layouts (DAT-07), only to download and
never kept (DAT-17); an import leaves out a kind of document this program does not keep, and names it. The format is documented in `docs/configuration.md`. Secrets are never part of
settings (SEC-05). The definition is read only with defusedxml.

**Why.** The definition is a contract between the program, its interfaces and other installations. XML Schema is a
W3C standard in which types, limits, choices, patterns, required attributes and the version (the namespace) are part
of the format, not of program code: any XML tool checks a document without the program, and every Aquarium program
reads the same contract, whatever it is built with. So one definition gives every interface the same keys, types,
limits and texts. Stored in the database, values are migrated, backed up and changed in transactions like all other
program data, and can differ per role and account. Exported documents are JSON, the usual exchange format of web
programs: its types are unambiguous (unlike YAML), it nests by scope and subject (unlike TOML), and a person edits it
by hand; the same form moves settings between installations and between Aquarium programs. defusedxml without DTDs
protects the definition's reading against XXE and entity expansion, and ruff bans every other parser (FMT-12).

**Rejected alternatives.** "Module settings as fields of the kernel's `Settings`": every module would change the
kernel, and pruning a module would have to edit it. "A free mapping of untyped values per module": the dataclass gives
each module typed values that the start checks against the definition. "JSON with JSON Schema for the definition": it would work, but JSON is the frontend's format (FMT-06) and
the format tells what a file is (FMT-01); the frontend gets its JSON form generated from the XML, so there is one
source. "Exported documents as XML of the definition's schema": hard to edit by hand and unusual for web programs.
"A JSON Schema of the exported document for editors": it depends on each program's definition and has no address a
downloaded file could name; the import checks every value and names what it leaves out. "TOML or YAML": both have a role already (FMT-04, FMT-05) and no schema language of their own; they borrow JSON
Schema. "Pydantic models as the definition": Python code, which no build step, other tool or program in another
language reads. "A settings file in `/config` that the program writes": a
second store beside the database, with its own locking and migration, and no values per account. "Let users edit
YAML directly": an update would overwrite it. "The whole configuration in one XML file, with environment variables
mapped onto element paths by a naming rule": developer settings and user settings would mix, an update could not
replace the one without the other, and a typo in a variable name would fail silently; here every variable is named in
the definition, and secrets never come from it (SEC-05). "Check the schema at every start": the schema library alone
adds half a second to every command and web worker, and the shipped definition cannot change after the build.

**Applies when.** Programs with user settings (always: the core includes `set`).

---

## FMT-08 CSV for exports and seeds

**Rule.** CSV is used only for the exports of the lists (DAT-06) and the seeds of the reference database (DAT-09):
encoding `utf-8-sig` so that Excel shows umlauts correctly, a header row, LF line endings, quoting according to
RFC 4180. A seed always separates with commas; an export follows the language of the one who asks, commas with a
decimal point (English), semicolons with a decimal comma (`export.decimal_mark`, German and others), as the spreadsheet
of that language expects (DAT-06).

**Why.** CSV opens in Excel and Power BI and gives clean, line-based diffs in Git. A German spreadsheet reads commas as
decimal marks and puts a whole English file into one column.

**Rejected alternatives.** "SQL `INSERT` files": not readable in spreadsheet tools and noisy in diffs. "Commas
everywhere": German Excel opens the file as one column.

**Applies when.** Exports and seeds.

---

## FMT-09 Validation on load

**Rule.** Every file is translated into frozen dataclasses and checked when loaded. Unknown or missing keys in YAML
are a `ConfigError`, because YAML comes from the agent and a typo would otherwise be ignored silently; so is a settings
definition that fails its checks (FMT-07). A stored setting value the definition does not know or no longer allows is
ignored with a warning at the start and the default applies; it stays stored, so that an older version still finds it.
A renamed key is moved to its new name, a removed key deleted. A stored value must never make the program unusable.
All files are read and written explicitly as UTF-8.

**Why.** Errors in configuration must surface at start, not as strange behavior hours later.

**Rejected alternatives.** "Dictionaries with defaults": typos disappear, and defaults end up in code (PRI-13).

**Applies when.** Every loader.

---

## FMT-10 Settings are changed through the program only

**Rule.** Setting values are changed only through the program, checked against the definition (FMT-07):
administrators with `set` (CLI-04; `--role <role>` or `--user <name>` for the value of one role or account), every
account its own preferences with `set … --user <its name>` where the definition allows it (`change="owner"`;
`--reset` goes back to the role's or the program's value), on the settings page, the "My profile" page or through the
API, and a whole document with `import setting`. A change through the API names the version it read; a change after
another one is refused (UI-18). An environment variable overrides the stored value (FMT-11), and `set` shows where the
value in effect comes from.

**Why.** Changes through the program are validated, recorded in the audit log (LOG-14) and seen by every process at
once.

**Rejected alternatives.** "A file users edit by hand": every hand edit is a potential broken value at the next start,
and no process would know that it changed.

---

## FMT-11 Value precedence

**Rule.** Values are resolved in this order, later overriding earlier:

1. defaults: from YAML, or from the settings definition for the settings users change (FMT-07),
2. stored values of scope `system`,
3. for one account: the stored value of its role (`role`), then its own (`user`),
4. environment variables (named per key in the definition),
5. CLI arguments (for the running call only).

The result for the process is one frozen `Settings` object, built in `bootstrap.py`; the values for one account (theme,
language) are computed the same way with its role and its own values. Every value knows its source (`default`,
`system`, `role`, `user`, `environment`, `argument`), which `set` shows. The core never reads a file. Secrets are not
part of this chain; they are read from Docker secrets (SEC-05).

**Why.** One documented order answers "where does this value come from?" for every key.

**Rejected alternatives.** "Each module reads what it needs": values would be read in many places, with different
precedence.

---

## FMT-12 Banned APIs enforced by ruff

**Rule.** ruff `banned-api` (TID251) bans globally: `yaml.load`, `yaml.unsafe_load`, `xml.etree.ElementTree.parse`,
`xml.etree.ElementTree.fromstring`, `xml.dom.minidom`, `pickle`, `os.system`, `os.popen`. Each parser is allowed only
in its loader module (per-file ignores with a reason).

**Why.** Unsafe parsing is a one-line mistake. A banned API turns it into a red gate.

**Rejected alternatives.** "Code review": one missed line is enough.

---

## FMT-13 Formats with Django

**Rule.** `settings.py` is Python because Django requires it, but it contains no values of its own: it translates the
`Settings` object. The program's own texts stay JSON; Django's built-in translations (admin, validation) stay gettext.
The operator's settings and the personal preferences of accounts (theme, language) are the same kind of setting in
different scopes (FMT-07); Django's models hold no settings.

**Why.** Django's requirements are covered by the exception rule (FMT-03) without giving up the ownership system.

**Rejected alternatives.** "Configure Django the usual way in `settings.py`": the precedence (FMT-11) would be
bypassed.

---

## FMT-14 Python packages in `pyproject.toml`, locked in `uv.lock`

**Rule.** The direct dependencies are pinned exactly (`==`) in `pyproject.toml`: the runtime packages in `[project]
dependencies`, the development tools in the dependency group `dev`. `uv.lock` holds every package with its version and
the SHA-256 of every file, for the architectures in `targets.toml` (`[tool.uv] environments`; a consistency test keeps
them equal, PRI-13). Only uv writes it (REL-02); the build installs from it unchanged (`--frozen`, CTR-05), and
pip-audit checks what `uv export` lists.

**Why.** One file for the direct dependencies and one generated lock file with hashes give clean diffs, reviewable
updates and protection against manipulated packages. uv resolves for both architectures at once, enforces the waiting
time (`exclude-newer`), never builds a package from source (`no-build`), and Dependabot updates `uv.lock` directly.

**Rejected alternatives.** "`requirements.txt` with hashes, installed with pip": two files kept up to date by a script
of our own, no waiting time and no resolution for both architectures at once. "`pylock.toml`": not yet as widely
supported; can be revisited by ADR.

> **File:** `.agents/skills/aquarium-data/references/rules-persistence.md`

# Persistence (DAT)

Where data lives, how databases are built and migrated, how batch jobs survive interruptions, how parallelism is
decided, and how user data is protected when the program changes it. Load this file when the program stores or
processes data.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## DAT-01 Program data inside, working data outside

**Rule.** The line between the two is fixed:

| Inside (`/config`, local, only the program itself) | Always outside |
| --- | --- |
| accounts, sessions, sign-in protection, settings of the program and of its users, the queue, schedules, job history (status, duration, exit code), events, audit, migration state, shipped reference data, every piece of information the code needs at runtime (DAT-15), and what is derived from this internal data (the caches of DAT-18, a search index over it) | everything the user enters (records, texts, notes), uploads or loads from elsewhere, everything the program produces (reports, exports, result files of jobs), and everything derived from working data (thumbnails, previews, caches and search indexes of them) |

Job status is inside, the job's result outside. What is derived follows its source: thumbnails and caches of working
data lie under `/data` in a folder of their own, a search index of working data in the external database (for example
PostgreSQL's full-text search). A search index as a SQLite file is allowed only on a `/data` that is a local volume,
never on a network share (`platform/volumes.py` tells which it is), since SQLite's locks are not reliable there
(DAT-05). "Outside" means outside the container and outside `/config`, not
necessarily a NAS or a database server: the default is `/data` (CTR-13), a local named volume or a NAS share the
user chooses; a program that needs a database for its working data uses an external one (DAT-13). A program without a
database for its working data keeps it as files under `/data`, written atomically. On `/data` it has
folders of its own, listed with their purpose under `data.folders` in `app_config.yaml`: the template brings
`files/` (the working data), `exports/` (exported settings and data) and `originals/` (DAT-12); a program adds the
folders it needs or renames `files/`. Only `backups/` is fixed and not listed (BAK-05). Folders another program owns
(a photo library, a share of scans) are external paths: the agent adds each one under `external_paths` in
`app_config.yaml` with its purpose and `read_only`, as a volume in `compose.yaml` whose host folder the user chooses in
`.env` (`config/build/environment.toml`, CTR-12), and as an entry of the data map. The program never cleans up an
external path, writes there only where it is not `read_only`, and holds no lock across programs.

The program reaches its data only through the Sanctum and the gateways (ARC-14), working data also for reading, and
writes nowhere else but `/tmp`. Every place where it keeps something is an entry of the data map,
`config/build/data_map.toml` (kind, owner, purpose, retention, backup); a new place is added there first, a module's
own files on `/config` only in `program/<module>/`. An integration test refuses a file on `/config` that the map does
not name, structural tests compare the map with `data.folders`, `external_paths` and what a backup leaves out
(QUA-13), and the review checks what a test cannot see. A table of the program's own external database has its entry
too (kind `external-db`), and a structural test compares these entries with the models (DAT-13). For every folder of
the program under `/data` and every such table, the entry's `kept` is the user's answer to `data_retention` (PLN-05,
DAT-17). External services are not part of the template.

The template supports as storage `/data` and the external paths on a local disk or on a mounted SMB or NFS share, which
the file gateway reaches with its own local adapter, and an external path on a WebDAV or SFTP server: its entry names a
`connection` whose need has the kind `webdav` or `sftp`, and the `folder` below the connection's address; the program
sees it at `path`, and nothing lies there in the container (UI-20). Every other target comes as an adapter behind the
gateway (ARC-14, `further_targets` in PLN-05). Every area meets the contract in
`tests/contract/test_file_area_contract.py` and states its `StorageCapabilities` (local, share or remote, folders,
atomic rename, server-side copy, range reads, free space, set times), which `status` and the status page show; an error
names the key and the path as the caller gave them. A remote area writes through a part file that the server renames
into place in one step, never follows a link, keeps the reserve free only where the server tells its free space, keeps
the server's time where it cannot set one, and is never removed as a tree; a server that is away makes the area
unhealthy, never the program, and the area works again as soon as the server answers. An external program gets the files
of any area, and gives its results back, only through `ToolFiles` (SEC-02), which copies a remote one to a private place
first. The verify and full gates run the contract against a real WebDAV and a real SFTP server (`tests/e2e/storage`).
The port has no `exists` and no `glob`: whether an entry is there `info` tells with its `FileMissingError`, and a module
that looks for names filters `children` or `files_below`, so that no check can race the act that follows it.


**Why.** The program's own data is small and must move with the program (backup, restore, update). Working data is
often large, valuable on its own and needed without the program; tying it to one container makes it hostage to that
container.

**Rejected alternatives.** "Everything in the container's volume": large data inflates backups and is lost to every
other tool. "Bundle a database server in the template": an extra service every project would have to run, secure and
update, whether it needs it or not.

---

## DAT-02 Recommending where working data lives

**Rule.** For the mandatory item `working_data` (PLN-05) the assistant asks which working data the program processes
and recommends where it lives: files under `/data` (a local volume or a NAS share), or, when the program needs a
database for it, an external database, recommended PostgreSQL. The user decides. The template brings the relational
database gateway for PostgreSQL, MariaDB, MySQL and a SQLite file as the block `external-db` (DAT-13); without an
external database it is pruned. If the user chooses an external service, the assistant helps install and configure it;
installations on the user's systems follow AUT-09. Whether the program also backs up the working data is offered and
decided by the user (BAK-08).

**Why.** Users rarely think about where working data should live until it is too late. An active recommendation at
planning time is cheap; moving data later is not.

**Rejected alternatives.** "Wait until the user asks": by then the program stores everything in `/config`. "Ship a driver for every database": code most programs never use; another database comes as an adapter behind the
gateway when a program needs it (ARC-14).

**Applies when.** Planning.

---

## DAT-03 Reference data and user data are separate

**Rule.** What the program ships is read-only; what the user creates lives elsewhere. Relational is the default.

| | Reference data (shipped) | User data (runtime) |
| --- | --- | --- |
| Content | translation tables, mappings, master data | everything the program creates for the user |
| Source in the repository | CSV seeds in `reference/seed/` plus Django migrations for the schema; shipped documents beside them, as text | created on first start |
| File | `reference.sqlite`, built; the shipped documents, the seed itself | `core.sqlite`, `program.sqlite` and the documents in `documents/`, one file per group, on `/config` |
| Access | read-only | read and write |
| On update | replaced completely | untouched, only pending migrations |

The reference database is Django's read-only alias `reference`; a query that joins both attaches it (`ATTACH`,
raw SQL, DAT-14). Both kinds exist only when the data needs them.

The user data in SQLite lies in two files with a border between them:

- `core.sqlite` (alias `default`) holds the frame every program has: accounts, sessions, jobs, schedules, settings,
  the audit and the event table, and with the block `external-access` the tables of `django-oauth-toolkit` (its
  applications, tokens and grants), through Django's ORM like every other. Its apps are a fixed list (`CORE_LABELS`,
  also known to `serve` without Django; the block adds `oauth2_provider`); an agent never adds one.
- `program.sqlite` (alias `program`) holds the data of the program's own modules. The `AppConfig` of every such app
  derives from `ProgramApp` (`platform/apps.py`), and the router sends its tables and migrations there. The file
  exists even while no module keeps data in it, so that backup, restore and update never ask whether it is there.
- No relation crosses the border: no `ForeignKey`, `OneToOneField` or `ManyToManyField` between the two. A program
  table or an external database table names an account by its name only, with an index; because deleting an account
  cannot cascade across databases, each module that stores account names registers an `AccountCleanup` use case in
  `wiring.py` (`parts.account_cleanups`). It must be idempotent: it clears or removes its references, and a second run
  changes nothing. `del user` deletes the account, retires its name (SEC-09) and keeps one row per cleanup still due
  (`web_account_cleanup`) in one transaction of `core.sqlite`; the cleanups run through `once.after_commit` after that
  commits, and a row goes once its cleanup ran. A cleanup that fails, or one a process that ended never ran, stays due:
  the worker's upkeep runs it again until it ran (`FinishAccountCleanups`); the remaining cleanups still run, and a
  failure is logged once per process (`account_cleanup_failed`), which notifies by default. The answer of `del user` is
  kept before the cleanups run, so its report names those that run afterward (`cleanups_due`); one still due shows
  in `status` and on the status page until it ran, by user name for administrators only.
- No transaction spans both files. A module writes inside `retrying(PROGRAM)` or `retried(…, PROGRAM)`
  (`platform/orm.py`), never inside `transaction.atomic()` without `using`, which would open its transaction on the
  core and leave the module's writes without one. A use case that marks something done in one database and writes its data in the other commits the data
  first, so that a job marked done has its data. Deleting an account is the named exception: the core commits first,
  because the name must be retired before anything is cleared, and the cleanups due are kept with it, so none is
  lost. A module's adapters name their database in errors with `translated(PROGRAM)`.

Structural tests hold the border (`tests/structure/test_databases.py`): every module app is in the list or a program
app, no relation crosses, no plain `atomic()` in a program module, and every module with an account-name column in
`program.sqlite` or the external database registers an `AccountCleanup` in `wiring.py`; each check is shown to find
its case.

**Why.** Shipped data can be replaced by every update without touching anything the user created. The frame and the
program's own data change at different speeds and for different reasons: kept apart, an agent who builds a module
never touches the tables accounts, jobs and the audit depend on, and the frame's migrations never touch the program's.

**Rejected alternatives.** "One database for both": every update would have to merge shipped rows into user data.
"One file for the frame and the program's data": a module's migration or a careless relation could reach into accounts
and jobs. "A transaction across both files": SQLite does not make one atomic across two files in WAL mode.

**Applies when.** Programs with reference data or user data.

---

## DAT-04 Migrations: Django's, backup first, automatic at start

**Rule.** Schema changes are Django migrations, one series per app: each module with tables, each building block with
tables and the platform are apps of their own, and pruning a block removes its app with its migrations (BLK-03). The
frame's tables lie in `/config/core.sqlite`, the program modules' in `/config/program.sqlite` (DAT-03), the reference
database has its own series (DAT-09); Django records what ran in `django_migrations` of each file, and the core is
migrated first, then the program. Pending migrations run automatically at start, one process at a time under a lock file, after a
backup made with the backup function (BAK) when the database holds data. A database with migrations this version does
not know comes from a newer version and is refused with a clear message.

The container never learns that an update comes, so the program records in `/config` the version that last started on
the data and compares it at every start. When it differs and data is there, the program makes a backup with the reason
`update` (named after the previous version, BAK-03), copies its databases to `/config/update.partial/` with the list of
the databases that were there, renames that folder to `/config/update/` once every copy is complete, migrates all of
them, and only then records the new version and removes the copies. When a migration fails, the copies go back and a
database the list does not name is removed, so that the previous version finds its data unchanged; a start that finds
`/config/update/` left by a crash puts them back first, and an `update.partial/` it only removes (the databases were not
touched yet). One process at a time: the update lock in `/config/locks` is held from the comparison to the end of the
update, by `serve` across its preparing child, and every other process waits for it. A version older than its data
backs nothing up (the migration refuses it), and trying a failed update again (`/config/update.failed`) reuses its
backup, so that a restart loop does not push the backup that holds the data out of the rotation.
`serve` then does not end (Docker would restart it into the same failure) but answers every request with 503 and a page
that names both versions, the backup and the advice to put the previous version back; `health` reports the failure,
the notification `update_rolled_back` goes out, and every CLI command stops with the same message (exit code 6).
Pending migrations without a new version get a backup with the reason `migration`.

A database from a newer program
version is refused with exit code 6 (ARC-11). A migration that changes a table's constraints lets Django's schema
editor build the table anew; a data migration (`RunPython`) uses the historical models, never the program's code. A new
migration is made in the dev container with `scripts/dev scripts/migrations.py new <app> "<what it changes>"` (`--empty`
for a data migration), read before it is committed, and a migration that ran is never changed; the program itself never
makes one (`manage` refuses `makemigrations`).

**Why.** Users of containers update by pulling a new image; migrations must just work. The backup makes every
migration reversible.

**Rejected alternatives.** "Manual migration commands": users forget them, and the program then runs against an old
schema. "Migrations without backup": a failed migration could lose data. "SQL migrations of our own with `PRAGMA
user_version`": a second migration system beside Django's for the same file; Django's carry the models' constraints.
"Restore the backup archive automatically after a failure": slow, and it replaces all of `/config` where the database
copies suffice.

**Applies when.** Programs with a database.

---

## DAT-05 Program data lives on the local `/config` volume

**Rule.** All internal data lives on the volume mounted at `/config`: the databases (`core.sqlite`, `program.sqlite`),
the documents (`documents/`, one file per group, DAT-07), generated keys, the program version that last started on it
(DAT-04), the record of the data volume (CTR-13), optional log files (`/config/logs`, LOG-08), exports waiting for their
download (DAT-06), the bytes of running uploads (`/config/inbox/uploads`, DAT-05) and the instance lock. Django writes
the databases and the document writer the documents (DAT-07); every other file goes through one writer, `ConfigFiles`
(`platform/config_files.py`, ARC-14): paths relative to the volume, atomic with `fsync` of file and folder, no symbolic
link followed, and before a large write a check that `config.reserve_mb` stays free, so that a full volume stops one
write with a message instead of breaking the databases. The reference database is built into the image and read-only at
`/app/reference` (DAT-09). `/config` must be a local volume; the program refuses to start on a network file system
(CTR-13). The program directory `/app` is read-only. Backups go to `/data/backups` (BAK-05), working data to the other
folders of `/data` (DAT-01).

**Why.** One local volume for the program's state makes backup, restore, moving and updating a container simple and
keeps SQLite's locks reliable.

**Rejected alternatives.** "Several volumes for the internal data": more to configure on every deployment target, with
no gain for the program's own small data. "`/config` on the NAS": SQLite's locks and shared memory are not reliable there.

---

## DAT-06 Every list exports as CSV

**Rule.** Every list of the catalog (`dir <object>`) has its export `export <object>` right after it, made with
`export_of()` in `catalog/commands.py`; a structural test refuses a list without one. It writes every row of the list,
with the same filters, as one CSV file (FMT-08) whose columns are the fields of `--json`, a nested object's as
`<field>.<inner>`, and it runs as a job (DAT-10). The file waits in `/config/outbox/downloads/` for the account that
exported it and no one else: the web interface hands it to the browser's own download through `transfer` (purpose
`export`; `ExportButton` in the actions of every page with a table, with the filters the page shows), the CLI writes it
to standard output (`export job > jobs.csv`). Once it was sent to its end it is removed, otherwise five minutes after it
was written or a download of it last began; no export is kept, none goes to `/data`. A language with a decimal point
writes commas, one with a decimal comma (`export.decimal_mark`, German) semicolons, always UTF-8 with a byte order mark;
the language is the account's, in the terminal and in MCP the program's (`ui.language`). A cell that a spreadsheet would
read as a formula (`=`, `+`, `-`, `@`, a tab or a carriage return at its start) gets a leading `'` (CSV injection). An
export holds only what its list shows, so never a secret (SEC-05). Exports and backups are separate: an export is for
people and other tools, a backup is the complete state for restoring (BAK).

**Why.** Users want every list in a form they can open anywhere, in the format their spreadsheet expects, with all rows,
not only the page they see. A file kept on the server would pile up with every click and hold data longer than anyone
asked for.

**Rejected alternatives.** "Backups are enough": a backup is for the program, not for Excel. "CSV in the browser
(papaparse) or Excel files (write-excel-file)": only the rows loaded, a second library for one format. "A dump of every
table": the tables are the program's inside, the lists are what people see. "Keep the files in `/data/exports`": they
pile up.

**Applies when.** Every list, the template's and every one an agent adds.

---

## DAT-07 Documents for document-like program information, with one writer

**Rule.** Document-like program information that is mostly read lives in the program's documents in
`/config/documents/`, one file per group, so that a write touches one group and the readers of the others keep their
caches; shipped ones are read-only and lie beside the reference database (DAT-03). Everything relational, every value
of a setting and everything written often goes into SQLite. The library that keeps the documents is imported only in
`platform/documents.py` (`test_data_worlds.py`).

- **Reading** happens in every process, through `platform/documents.py`. A reader never writes, and it sees a change at
  its next access. The caches and indexes of the documents are one participant of the memory regulator (kind
  `documents`, DAT-18).
- **Writing** goes through the document writer (`platform/document_writer.py`), the one way to change a document from
  any process: the changes of a file are applied one after the other, in the order they came, each changeset whole or
  not at all, and safe on the disk before the sender gets its answer.
- **Every change can be sent again:** it sets a document under its ID, whole, or deletes it; nothing is inserted with
  a counted ID, updated by a function or counted up. Each changeset carries an ID, the same in every try, and one sent
  again that was written already is only confirmed, so that changes sent again in another order never undo the order
  they were written in. Tables whose names begin with `_` are the platform's; no change may name one.
- **Conditional writes:** a change may name the version of the document it was made for; the writer applies it only
  while the document still has that version, and only its sender hears `changed_meanwhile` (`ChangedMeanwhileError`,
  `If-Match`, UI-18), while the others are written. A changeset whose changes are already in the file
  passes, so that sending it again stays harmless.
- **Restore:** every write holds `locks/documents.lock` shared, and the switch of a restore holds it exclusively while
  it moves `documents/` (BAK-04), so that no write lands between the two moves or carries documents of before into the
  restored folder.

A structural test (`test_documents_writer.py`) holds that only the document writer's code writes a file and only by
setting or deleting. A module that keeps documents adds its group and reads and writes it through
`platform/documents.py`; it never writes a file of its own.

<!-- aquarium:begin variant reef -->
How this variant keeps them: in TinyDB, readable JSON, one file `<group>.tinydb` per group and `reference.tinydb` for
the shipped ones, written by the **Aquarium Scribe**.

- **Reading** is in memory: one open instance per file, which compares the file's inode, modification time and size
  before each access and reads it anew when one changed, with a query cache (tinydb-smartcache) and indexes
  (sortedcontainers). An instance of a reader refuses a write.
- **The Scribe** is a process of its own, which `serve` runs as a child and the deputy of the command line starts while
  `serve` does not run. Every process sends its changes over the Scribe's Unix socket, one changeset of one file at a
  time; the Scribe keeps one fair queue in the order the changes came, bundles what waits and writes each file once for
  all of them, under the file's lock, read as it is now, atomically with `fsync` (`ConfigFiles`, DAT-05). Only then does
  each sender get its answer. A process without a Scribe (the preparing child of `serve`, a command line that runs
  without announcement, the tests) writes itself, through the same code under the same lock.
- **When the Scribe ends in the middle,** its senders get no answer and send the same change again to the Scribe `serve`
  starts anew, waiting at most 60 seconds for one that answers; whether the first one was written or not, the result is
  the same. The file notes the IDs written within five minutes in its table `_scribe`, in the same write.
- **Watched:** the Scribe is registered with the Watcher (CTR-15) and opens no database. A write that runs longer than
  10 seconds has the Watcher log its stacks and end it like a hanging request; a Scribe that froze ran nothing
  meanwhile (`halted`), which is no fault of the change. Its counts (the queue, the size of the bundles, the time of
  the writes) go to `/metrics`.

<!-- aquarium:end variant reef -->
The base keeps one document itself, which is also the reference pattern (`adapters/document_tool_directory.py` of the
module `system`): `tool_directory`, the tool directory with the system profile (SEC-02). The start writes it, the
process that also migrates, and only when something differs from the last record.

- **System profile:** the architecture, the cores and the limits of CPU and memory of the container, the versions of
  Python, Django and Granian, and the base image by its digest. An image cannot hold its own digest; the program's
  version stands beside it.
- **Per external program:** its path, version and checksum, what this build can do, and its state: `ok`, `missing` (no
  executable file at its path), `failed` (it did not answer as its wrapper expects) or `unfit` (the wrapper cannot
  work with this version).

The building block `dashboard` keeps the second pattern: what an account keeps beside its settings, one document per
account (the group `dashboard`, `adapters/document_layouts.py` of the module `dashboard`) with the layouts of its
dashboards. The web changes it from any process, so every change names the version it was read at: the writer writes
it only while the document still has that version, and refuses it otherwise (`ChangedMeanwhileError`, `If-Match`,
UI-18); a change sent again after its write changes nothing more. Such a document travels with the account's
preferences (FMT-07) and goes with the account.

What is expensive to measure behind it (asking a tool for its version, hashing its file) is a kept result, a document
of its own in the group `results` (DAT-18): the directory is a record that a backup holds, the kept results are
only copies that a backup leaves out and the program can compute again. Which tool a program
takes for a task, where it has several, is the program's own logic; the directory only says what is there.

**Why.** One writer means that nothing can interleave, whatever process a change comes from. A change that sets a whole
document can be sent again after any crash, and the version keeps a change made on an old reading from overwriting a
newer one.

<!-- aquarium:begin variant reef -->
TinyDB has no locks across processes, and every write rewrites the whole file: one writer that bundles the changes of
every process writes each file once for many. Readers in every process answer at the speed of memory, and the files stay
readable JSON.

<!-- aquarium:end variant reef -->
**Rejected alternatives.** "Documents for simplicity": the simplicity ends with the first query across documents.
"Documents as the cache of requests": only the few kept results, bounded by the clean-up, are documents (DAT-18).
"Settings as documents": their values are relational (scopes, roles, accounts) and written often; only what an account
keeps beside them as a whole, such as its dashboards' layouts, is a document.

<!-- aquarium:begin variant reef -->
"Every process writes itself under the file lock": each change rewrites the whole file, and the writers queue on the
lock one by one. "TinyDB's `CachingMiddleware`": changes stay in memory until the file is closed, and `kill -9` loses
them. "A binary format (MessagePack, BetterJSONStorage)": no longer readable, against FMT-03.

<!-- aquarium:end variant reef -->
**Applies when.** Always for the tool directory; for the layouts with the block `dashboard`; for a program's own
documents when it keeps document-like, mostly read information.

---

## DAT-08 Stream data that grows with the input

**Rule.** Data that grows with the input is streamed. If it must be collected or queried, it goes into a temporary
SQLite database instead of a list, through `ScratchDatabases` (`app.kernel.scratch`): the platform puts it in the
first place with room for the estimate (`/tmp`, which keeps three quarters of its 128 MiB free; `/config/work/` and
`/data/.work/`, which keep 1 GiB or 10% of their volume free), and no file of a place grows past that line, give or
take a MiB for each file that grows at the same time. It sets the database for speed (no journal, `synchronous=OFF`,
an exclusive lock), keeps its sort files and temporary tables beside it (Aquarium's SQLite extension scratchvfs, a VFS
per place), builds it once more in the next place with room when it runs full while it is filled, and ends the work
with `scratch_full` when no place has room, or with `scratch_ran_full` when it ran full in the last place with room
for it (at most two are tried) or while it is read. A backup holds none of them; the upkeep removes what an ended
process left. Small, bounded data may stay in memory completely.

**Why.** A program that holds 80,000 file paths in a list works in the test and fails on the user's NAS with little
memory.

**Rejected alternatives.** "Load everything; memory is cheap": not in a container on a small NAS.

---

## DAT-09 Seeds as CSV; the reference database is a build artifact

**Rule.** The content of shipped databases is kept as CSV seeds in `reference/seed/` and the schema as the Django
migrations of the app `reference`, so that every row is traceable in Git. The build creates `reference.sqlite` from
them; it is never committed. Reference data is maintained only in development mode (directly in the database), then
written back with `scripts/dev scripts/reference.py dump` and committed. The shipped documents are one file of documents
beside the CSV seeds (DAT-07).

**Why.** A binary database in Git cannot be reviewed; CSV lines can.

**Rejected alternatives.** "Commit the SQLite file": binary diffs, merge conflicts and no review.

**Applies when.** The program ships reference data.

---

## DAT-11 Many writers at once; parallel work measured

**Rule.** Every process of the container writes the internal databases: the web workers and their threads, the worker
process and its jobs, the command line and `mcp`. Each database the program writes (`core.sqlite`, `program.sqlite`) is
opened in one way only, through the database engine (`platform/database_engine.py`). When another writer was in the
way, the whole transaction runs again:

- **Every write transaction runs in `retrying()`** (`platform/orm.py`), or `retried()` for one write Django runs in a
  transaction of its own; a statement outside a transaction runs again in the backend. After a conflict it waits a
  short random time that grows with each try and runs the block again, for at most five seconds, then
  `DatabaseBusyError`, and the Steward sends the request again (CTR-15). Inside a try never `return`, `break` or
  `yield`: a commit that lost would go unnoticed.
- **Side effects after the commit:** what a transaction does besides the database (a file, a mail, a message) goes
  after the loop or into `transaction.on_commit()`, or it would happen once per try.
- **No hot rows:** no `AUTOINCREMENT`, since every insert would write the same row of `sqlite_sequence`; counters are
  kept in memory and written in batches (DAT-18). An ID that is an order or a cursor grows in
  the order of the commits, and the clean-up never removes the newest row (`older`, `beyond` in `platform/orm.py`), so
  that no ID comes back.
- **Short readers:** a reader that never ends holds back the clean-up of old page versions, without a warning. No
  query keeps its cursor open while the program works on its rows; a long list is read page by page, each page a
  query of its own.
- **Schema changes** run only under the update lock, before the other processes start (DAT-04): a schema change waits
  for the open transactions and makes them fail.
- **One container:** two containers on the same `/config` would spoil each other's files, so every process that works
  with the databases holds a shared lock on `locks/databases.users`, and a process of another container is refused
  (`database_other_container`) until every process of the first one ended (`platform/database_owner.py`).
- **A process that ends in the middle** leaves nothing half done: SQLite finishes or drops the commits of a dead
  process, the Watcher ends a process that hangs, and the Steward sends its request again with the same request
  ID, whose change is recorded with its result in the same transaction, so that it is made exactly once (CTR-15). An
  end by the kernel's OOM killer is no fault of the request: it never counts toward a poison request, and after three
  such ends the Steward answers 503 with `Retry-After` and the command line does not start the call again, so that a
  request that needs more memory than there is does not end one worker after another. The Watcher keeps the marks of a
  process that ended for 30 seconds, long enough for the Steward to read which requests it ran.

Structural tests hold these rules (`test_transactions.py`): Django's `atomic()` only in `platform/orm.py`, no `return`
or `yield` inside a try, no open cursor (`QuerySet.iterator()`), no step-wise copy through SQLite's backup API (BAK-02),
and every connection opened in `database_engine.opening()`, the lock that keeps a restore's switch away and lets the
first process open a new or restored database alone (BAK-04); a test of the backend shows that no table gets
`AUTOINCREMENT`.

<!-- aquarium:begin variant reef -->
How this variant opens the databases: through the SQLite extension **sqlite-multiwriter**, so that every process writes
at the same time. Every transaction works on a snapshot of its own, and there is no lock for one writer: no
`BEGIN IMMEDIATE` (`test_transactions.py`). A commit that lost against another one on the same page fails with
`SQLITE_BUSY_SNAPSHOT`, and the whole transaction runs again.

- **No fallback:** the image builds the extension from its source for the SQLite version of the program's Python, and
  every start checks the pair against `config/build/targets.toml`; a missing, failing or different extension stops the
  start. There is neither a fallback to plain SQLite nor a setting for one. The reference database, which is only
  read, is plain SQLite (DAT-14).
- **Shared memory:** the processes of a database share multiwriter's files in memory, in `/dev/shm/aquarium` with the
  rights of `/config`. Every process checks at its start that `/dev/shm` holds those of three databases whole (a full
  `/dev/shm` ends a process with SIGBUS); `compose.yaml` gives it `shm_size: 1g`, a ceiling that reserves nothing.
  Each container has its own, so a second one on the same volume never sees the commits of the first.

<!-- aquarium:end variant reef -->
How a job runs its items in parallel is chosen in this order:

1. Does the external tool offer a batch mode (for example ExifTool `-stay_open`)? It often beats parallelism.
2. I/O-bound work or external tools: `ThreadPoolExecutor`.
3. CPU-bound Python code: `ProcessPoolExecutor`.
4. Free-threaded Python only as an option to check, when every package is compatible.

asyncio is a measured exception: only if the program must hold very many concurrent network connections and a
measurement shows threads are not enough; recorded as an ADR.

Mandatory: a benchmark script in `scripts/` with realistic amounts of data (`data_amount`), the result as an ADR that
chooses threads or processes (`jobs.executor`). How many items run at a time is no setting: the `Controller` of
`adaptive-concurrency` tunes it from the measured time of each item and keeps a worker only while it raises the
throughput, between 1 and the container's cores for processes (four times as many, at most 32, for threads). One
wrapper in `platform/parallel.py` is the only code that knows the package. The results are stored in batches that
close after about two seconds: workers return their results and the job's thread stores them per batch; a write a
worker must make before a change, such as an undo log entry (DAT-12), is one short transaction of its own. Each
process of the pool sets Django up in its initializer, so that such a write goes through the ORM like every other.
The memory need of parallel processes is part of the measurement.

**Why.** A request that finds another writer in its way costs one more try of a short transaction, never an error for
the user, and a program that has one way to open its databases has one place where that is right. Parallel items have
costs (memory, complexity, more conflicts) that are only worth paying when a measurement shows the gain.

<!-- aquarium:begin variant reef -->
A lock for one writer makes every writer of the container wait behind the slowest one, and a process that froze while it
held the lock stopped them all. With multiwriter they write side by side, and the checks of the start keep its shared
files consistent.

<!-- aquarium:end variant reef -->
**Rejected alternatives.** "Run a single statement again": a transaction read a snapshot, and only running it whole
keeps what it read and what it wrote together. "A second container on the same volume": neither sees what the other
does with the files. "Parallelize by default": it often slows down I/O-bound tools and multiplies
memory use. "asyncio everywhere": a second programming model for gains that threads already deliver. "Workers and
batch size as settings": values that fit one host and one data set; the tuner measures the actual ones.

<!-- aquarium:begin variant reef -->
"One writer at a time (`BEGIN IMMEDIATE`)": the whole container writes at the speed of one process. "Plain SQLite when
the extension is missing": the program would run with other guarantees than it was built and tested for, unnoticed.

<!-- aquarium:end variant reef -->
**Applies when.** Always for the writers of the internal databases; the choice of parallelism when a job processes many
items, or parallelism is considered (`data_amount`).

---

## DAT-12 Protecting user data in mutating operations

**Rule.** The plan lists every operation that changes, overwrites or deletes data. For each one the user decides the
safeguard (`data_protection`); combinations are allowed:

| Safeguard | Effect |
| --- | --- |
| Dry run | shows exactly what would happen, without changing anything |
| Back up originals | copy before the change, location configurable |
| Undo log | every change recorded in SQLite and reversible with `undo job` |
| Start warning | confirmation before the start |
| None | explicitly chosen, for example for throwaway data |

Recommendation: irreplaceable data (original photos) → dry run plus backup of originals. Reproducible data
(thumbnails) → a start warning is enough.

Always: a warning names scope and effect and requires confirmation; `--yes` for automation (CLI-07). The chosen
safeguard is recorded as an ADR. A tool that changes data after a warning is explicitly allowed when that is its
purpose.

**Why.** The worst bug a data tool can have is destroying the data it was meant to improve. The right safeguard
depends on how replaceable the data is, which only the user knows.

**Rejected alternatives.** "Always back up everything": doubles storage for data that can be regenerated. "Trust the
user's own backups": many users have none.

**Applies when.** The program changes, overwrites or deletes data.

---

## DAT-13 External databases: the relational database gateway with SQLAlchemy

**Rule.** Working data in a database lives in an external one, never in Django's: Django keeps `core.sqlite` and
`program.sqlite` (UI-04). The template brings the relational database gateway as the block `external-db` (ARC-14):
SQLAlchemy 2 with the drivers `psycopg` 3 (LGPL, LIC-05) on Debian's `libpq5` and `PyMySQL` (MIT, pure Python), and
Alembic for migrations. The supported databases are PostgreSQL (recommended), MariaDB from 10.11, MySQL from 8.4 and a
SQLite file on a local disk (`docs/data.md` lists them); `DB_DIALECT` chooses one, and what they do differently is in
`dialects.py` of the gateway, nowhere else, except how its tables are replaced by a restore (`replacing.py`). Every
supported database meets the contracts in `tests/contract/test_relational_gateway_contract.py` and
`test_external_backup_contract.py` and states its `DatabaseCapabilities` (transactional DDL, a lock while one process
migrates, the backup, changing a column in place); the program follows the capabilities, never the name of the dialect,
and the connection line of `status` shows them. Another database comes as an adapter behind the gateway (ARC-14,
`further_targets` in PLN-05).


- **Connection:** from parts, never a URL with the password in it: `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`,
  `DB_USER` in `.env` (SEC-05), the password as the Docker secret `db_password` or the variable `DB_PASSWORD`, as the
  user chose (SEC-05). Without `DB_HOST` (or a SQLite file) the gateway is silent: nothing connects, SQLAlchemy is not
  imported, the status says no external database is set up. The program's account is never a superuser. Each process
  keeps a small pool (`external_db.pool_size`, `max_overflow`), checks a connection before use and replaces it after 30
  minutes; `docs/installation.md` sets processes × (`pool_size` + `max_overflow`) against the server's
  `max_connections`. Every connection to MariaDB and MySQL gets the same session, whatever the server's own settings:
  strict mode, UTC, InnoDB, `READ COMMITTED`. The first connection of a process refuses a server that is too old or
  another one than set. The connection is encrypted when the server offers it; its certificate is not checked, as
  `docs/installation.md` says.
- **A SQLite file** is plain SQLite through its own VFS, never the engine of the internal databases (DAT-11), so that
  another program on the same machine may use it too: `DB_NAME` is its absolute path, on a local disk of its own mount;
  a network or FUSE file system is refused (DAT-05). One process writes at a time. It is for working data of one program
  on one machine; the program's own information stays in the internal databases (DAT-03).
- **Away is not broken:** connecting is retried with `stamina`; a database that stays away fails only the commands that
  need it (exit code 4) with an error that names host and database, never user or password. `health` stays healthy,
  status and `/metrics` name the database's state. A refused statement names only its kind; its SQLSTATE, or the number
  of MariaDB, MySQL and SQLite, decides whether a later attempt may pass (a lost connection, a serialization failure or
  deadlock, a lock, a statement timeout, the server short of resources or shutting down). Any other refusal, such as an
  unknown table or a missing permission, is a `RefusedError`, and a job is not tried again.
- **The program's own database: models, revisions, migrations.** Tables are SQLAlchemy models on the gateway's
  declarative base. Models and revisions use only the column types of the gateway's `types.py` and the few of SQLAlchemy
  it names, never one of `sqlalchemy.dialects`: they behave the same on all four databases, refuse a value that does not
  fit (too long, not finite, nested too deep) instead of changing it, and keep an index within 768 characters; a test
  checks both. So one chain of revisions serves every database. A sum of `Exact` is `exact_sum`, never `func.sum`,
  which adds with 15 digits on SQLite; a `Uuid` is never a key to sort, page or compare by, as each database orders it
  its own way. Each module's models are listed in `EXTERNAL_MODELS` of
  `wiring.py`, so that a prune removes them cleanly. Every table has its entry in the data map with what it holds and
  how long (`kept`, the user's answer to `data_retention`; DAT-01, DAT-17); a structural test refuses a table without an
  entry and an entry without a table. Alembic keeps one chain of revisions; a revision is written as "expand first,
  remove later" (add a column, move the data, drop the old one in a later version) and has no way back. PostgreSQL and
  SQLite run all of them in one transaction and take a failed run back; on MariaDB and MySQL a changed table ends the
  transaction, so each revision is recorded on its own, a failed run keeps those before it, and a revision there changes
  one table and makes only what is not there yet, so that it runs again after an interruption (`guide-outside.md`).
  Each revision has a number of its own and the chain one head; branches that made revisions in parallel are
  joined before the merge (`guide-outside.md`), and a structural test refuses two files with one number. One process
  migrates at a time, under a lock of the database. At the start, after the SQLite files and
  inside the same update guard (DAT-04), the program migrates with `external_db.migrate: start` where a failed run is
  taken back (PostgreSQL, SQLite); with `command`, and always on MariaDB and MySQL, `migrate external` does it, and
  until then the commands that need the database fail with `external_db_outdated` (exit code 6). A stamp in `/config`
  lets a start without changes skip the connection.
- **Foreign database:** a database another system owns is read with SQLAlchemy Core and reflection behind a port
  (reference: `sql_foreign_catalog.py` of the example module). The agent adds its connection as a second
  `ExternalDatabase` with settings of its own (`foreign_db.*`) and its own Docker secret, without the check of
  revisions; the adapter reads on a server in a read-only transaction. A foreign database is never migrated and never
  backed up.
- **Where the code lives:** SQLAlchemy and Alembic only in `platform/gateways/relational_gateway/` and the modules'
  adapters named `adapters/sql_*.py`; a use case that writes to the external database and to the SQLite files writes its
  business data first, then the core: there is no transaction across both. Contract tests run against a SQLite file in
  the fast gate, the e2e test `tests/e2e/database` against real servers of all three kinds in the verify and full gates.
- **Backup:** the program's own database is the second part of every backup (BAK-02), in a form that restores into each
  supported database, so the user may start with one and move to another (`docs/data.md`). A revision that adds what
  only one database has would end that and fails the next backup. A foreign database is never in a backup.

**Why.** External databases start in their own time, especially after a NAS reboot; a program that fails on the first
attempt fails every morning. One gateway with one tool keeps connections, migrations and backups the same in every
program, and a silent gateway costs a program without a database nothing.

**Rejected alternatives.** "`pg8000` instead of `psycopg`": it stays the fallback for a program to which the LGPL of an
imported library matters (LIC-02); `psycopg` uses Debian's `libpq5`, whose security updates and SBOM come with the
other system packages (CTR-05). "`mysqlclient` or MariaDB's connector instead of `PyMySQL`": a C library of another
license and another build per architecture, for a speed these programs do not need. "`psycopg-binary`": its own copies
of libpq, OpenSSL and Kerberos, outside Debian's updates. "Django's ORM for the external database too": Django's
database is the program's own, and a second one in Django ties the working data to the web framework. "Migrate every
database at every start": a foreign database belongs to another system; on databases without transactional DDL a failed
migration leaves half a schema. "The collation `utf8mb4_bin` on MariaDB and MySQL": it takes a text with trailing
spaces for the same as one without. "`TIMESTAMP` there": it ends in 2038 and follows the session's time zone.

**Applies when.** The program keeps working data in an external database.

---

## DAT-14 SQLite at its best

**Rule.** SQLite is the internal database, used to the full, through Django's ORM and the database engine (DAT-11):

- WAL mode, `synchronous=FULL` (every commit on disk when it returns, safety before speed), foreign keys, temporary
  tables in memory, a wait of 30 seconds for a lock such as a schema change; indexes for every query path,
- the page cache of each connection is sized by the memory regulator (kind `sqlite`, DAT-18): a connection takes a new
  size at its next use, outside a transaction, and frees what it held above a smaller one. There is no `soft_heap_limit`
  (above it SQLite frees memory of every connection, also in the middle of a transaction), no `auto_vacuum`, no
  `page_size` and no memory map for the databases it writes; the reference database, read through plain SQLite with
  `mode=ro` and `immutable=1`, has a memory map of 256 MiB whose pages every process shares,
- Django's tables are no `STRICT` tables: every status, number and yes/no column states its limits as a
  `CheckConstraint`, which a structural test requires,
- short transactions; every `atomic()` runs inside `retrying()` (DAT-11),
- warm connections: one per thread, never shared, kept open (`CONN_MAX_AGE=None`) so that SQLite's cache stays warm.
  Every thread is a `ProgramThread`, which closes its connections when it ends and calls `unit()` before each round of
  work; a structural test finds every other thread. A thread of a web worker has a second connection to each
  database for the requests that may change data (`platform/change_connections.py`): with one connection the requests
  that only read would wait behind those that change data,
- a restore switches the files only while no process has them open (BAK-04). As a net beside it, a connection
  remembers the device and inode of its file and opens the new file when one replaced it, and a database this process
  opened once is never created anew,
- when the last connection closes, an ordinary SQLite file remains; `PRAGMA optimize` with the upkeep, `integrity_check`
  with every backup,
- Raw SQL on Django's connection only where the ORM cannot express it: the fair order of the queue, upserts that
  add or return, PRAGMAs, the online backup, JSON, FTS5 and the seeds (DAT-09),
- JSON functions and FTS5 may be used, FTS5 for search indexes derived from the internal data (data search runs on
  the server, STK-02); a search index of working data lies outside (DAT-01).

<!-- aquarium:begin variant reef -->
What sqlite-multiwriter adds: every transaction starts with a plain, deferred `BEGIN`. It folds its log into the file
itself, so nothing calls a checkpoint. It supports neither `auto_vacuum` nor another `page_size`, and refuses a commit
when SQLite freed pages in the middle of its transaction. A connection that lost several commits in a row waits for a
shared turn for its next transactions, reading ones too, which is why the changing requests have a connection of their
own.

<!-- aquarium:end variant reef -->
**Why.** With several processes (UI-02), SQLite's settings decide whether the program stays correct under load;
these make concurrent access safe and fast for the write volumes of self-hosted programs. A connection opened for every
request throws SQLite's cache away each time; a warm one keeps it. A page cache the regulator sizes gives memory back
when the container needs it, without touching a transaction that runs.

**Rejected alternatives.** "PostgreSQL or MySQL inside the container": a server process with its own memory, backup and
upgrades for data that SQLite handles. "Redis or RocksDB for speed": a second store, not relational, and Django's
accounts need SQL (STK-07); the caches of DAT-18 need no server. "`STRICT` tables": Django creates its own tables;
the constraints say what `STRICT` would, and more. "A connection per access": it lost the cache with every close and
cost several connections per request. "One connection per thread for every request": a thread's reading requests
would stall behind the turn of its changing ones. "`soft_heap_limit` to bound the memory": it takes memory from a
transaction in the middle and makes its commit fail.

---

## DAT-15 Database first for the program's own information

**Rule.** Everything the program keeps for itself or needs to know at runtime lives in its internal databases:
relational information in SQL, everything that does not fit a table well in the program's documents. This is the core
principle of Aquarium and holds for every program and every module. The agent applies it on its own: it never asks the
user where internal information is kept and never announces it; when the user asks, it answers openly.

**What stays code** is logic only: a limit the domain checks and the table's `CheckConstraint` repeats, the states the
code branches on (a `StrEnum`, mirrored by a `CheckConstraint`), a protocol value, a technical constant of the
platform. A list, mapping, set or table of facts is never a `dict`, `list`, `tuple`, `set` or `Enum` in a `.py` file,
never a JSON, YAML or CSV file a module reads itself, and never a constant "for now"; the same holds for small ones.

**Exceptions.** There are two ways, and no third.

*1. A technical exception*, for one of these reasons only:

- it cannot work: the information is needed before a database is open, while one is replaced, or in a process that opens
  none by design; other software demands a file of its own format (the values stay in the database and the file is made
  from them); or a security value must never change at runtime;
- it is out of proportion, shown by all four: the solution with the database is built, with the right store, index and
  cache; measured, it misses a requirement of the plan or the rules; the other solution meets it and is at least twice
  as fast or needs at most half the memory; and no other internal store solves it.

Few entries, facts that never change, less work, one more migration or test, a single user of the facts, "for now" or
the example of Aquarium Core are never reasons.

*2. The user's own instruction*, given unprompted and clearly for one named thing in a module of their own. The agent
never offers it, hints at it or asks for it. It says once, in plain words, what is lost, then follows. The instruction
covers that one thing, nothing after it. "Save this as a file" is mostly none: it means working data or an export.

**Always in the databases,** whatever the instruction: Aquarium Core and its blocks; accounts, rights, sessions,
settings, schedules, jobs, events and the audit; what a module records about its own work while it runs; and whatever
more than one process writes or another module reads. Secrets are not touched by any of this: they stay Docker secrets
or encrypted (SEC-05).

Both ways are kept as small as possible and recorded: an ADR with the reason (and the measurements), a row under
"Deviations from the standard" (PRI-06) and an entry in `config/build/facts_in_code.toml`. The independent review
confirms a technical exception; every update and every milestone's end checks whether its reason still holds. Aquarium
Core's own exceptions (ADR 0004: the command catalog, the verbs of the CLI, the log events and exit codes, security
values, the mechanics of the jobs) are no pattern for a module, and they are not changed in the program.

**The register.** A structural test finds every collection with content at module level in `src/app` and every function
there that reads a file as JSON, YAML, CSV or TOML, and compares them with `config/build/facts_in_code.toml`: a find
without an entry and an entry without a find are both red. An entry names the file, the finds, the kind and the reason:

| Kind | Means |
| --- | --- |
| `logic` | no fact but logic as "What stays code" says, or a reading place the table below intends; the reason says which code depends on it, and the review checks that sentence |
| `exception` | a technical exception, with its ADR |
| `user` | the user's own instruction, with its ADR |
| `pending` | found by an update in a project older than the test, still to be moved |

What the test finds in the project's own modules when an update brings it is entered as `pending`
(`scripts/facts_in_code.py pending`), and the agent proposes a milestone that moves it; anything new is red at once, and
`pending` is never the answer to it. A deviation recorded before stays valid and is checked against this definition at
the next milestone. What the test cannot see, facts in a class, an `Enum` or a function, the review looks for.

**State machines.** Which transitions are allowed is data: a table of transitions (`from_state`, `to_state`, the
command or event that moves it) in the reference database when the program ships it, in `program.sqlite` when users
keep it. The domain checks every change against these rows through the module's store, with one general check
("is this transition allowed?"); never an `if` chain, a `match` over pairs of states or a mapping of transitions in the
code. What a state does stays logic in the use case; whether a move is allowed is a row.

Where each kind of data goes:

| Data | Place | Tool |
| --- | --- | --- |
| relational information several processes write: accounts, sessions, rights, settings, the queue and the jobs, schedules, events, audit, metrics, the program's own lookup tables | `core.sqlite` for the base and its blocks, `program.sqlite` for the program's modules (DAT-03) | Django's ORM (DAT-11, DAT-14) |
| document-like information of the program, read often and written seldom, one document per subject, such as the record of a start with its tool directory, or the layouts of an account's dashboards (block `dashboard`) | the program's documents, a group in `/config/documents/` | `platform/documents.py` and the document writer (DAT-07) |
| shipped lookup data that never changes while the program runs | the reference database, built from the seeds (DAT-09) | Django's ORM, read only |
| what a process reads often and can make again | Halo 1, the blade cache, in each process; Halo 2, the rack cache, for what all processes share, such as the sessions and the counts of calls | Aquarium Halo (DAT-18) |
| keys, configuration files and the program's other files | `/config`, at the place the data map names (DAT-01) | `ConfigFiles` |
| what is reviewed in Git: the catalog, the texts, the seeds | a file in Git is the source; the start or a migration loads it into the database, and the code reads it there | `platform/shipped.py`, DAT-09 |
| values only developers set, needed before a database is open: `app_config.yaml`, `logging.yaml`, `ui.json`, the build files | definition files in their formats (FMT-01) | read once at the start |
| messages between running processes, such as the state the Watcher and the Stewards write | the run folder `/run/aquarium` in memory, gone with the container | the code of those processes (CTR-15) |
| working data: what the user enters, uploads or loads, and what the program produces | `/data`, an external path, or the external database | the gateways (DAT-01, DAT-13) |


**Why.** The database is the shared state of all processes (ARC-01); information there can be queried, joined and
changed without a release, and every process sees the same.

**Rejected alternatives.** "Constants in the code": every change is a release, and lookups cannot be joined with data.
"Small tables are fine in code": they grow, they are copied, and then they are hard to move. "Transitions in the code,
next to the states": the rules of a process change more often than its states, and a table can be shown, exported and
checked by people who do not read code. "The database as the only source": changes would bypass review and Git
history; shipped data keeps its seeds in Git (DAT-09). "No exceptions at all": some information must exist
before any database does, and some must never change at runtime; a rule without a recorded way out is broken quietly
instead of openly. "An exception with any good reason": an agent finds a good reason for every list; two ways with
fixed conditions leave nothing to argue about. "Ask the user where to keep it": it is no matter of the user's taste,
and the question hands them a decision they cannot judge.

**Applies when.** Designing, building and reviewing any module, and at every update and milestone end.

---

## DAT-17 Internal data has a bound

**Rule.** Nothing the program keeps for itself grows without bound. Every table of the core database and every entry the
program creates in `/config` has a stated retention, in the tables of `docs/data.md`: a time (a setting such as
`jobs.keep_days` or `log.events_keep_days`), a number (`backup.keep`, `log.file_count`), "with its parent" (a job's
items, attempts, lock file and copies of the originals for `undo job`), "with the process", or bounded by its content
(one row per command, text or schedule). A table that a flood could fill within its days has a second bound, its number:
events, audit entries and ended jobs (`log.events_keep_max`, `log.audit_keep_max`, `jobs.keep_max`); beyond it the
oldest go, and the warning `data_capped` says so, which for the audit log, the security trail, never goes unnoticed. A
job's output goes after `jobs.output_keep_days` and no later than its job, and at most its newest 10 000 lines
stay; the answers of requests by their ID (CTR-15) go once their time to be sent again is over; with the block
`external-access`, expired tokens and codes of `django-oauth-toolkit` go, and a rotated refresh token seven days after
its rotation (until then, a client that sends it again loses every token of its sign-in; the toolkit's own `cleartokens`
would keep them for ever); the measured minutes of the status page keep one day (UI-13); the kept results stay below
`cache.files_max_mb` (DAT-18). What a process or the browser keeps in memory beside the caches of DAT-18 (the effective
settings, the counters of a request, a value a function computes once, the browser's last answers) is bounded by its
design. A structural test refuses a table or a value kept by a function without one; an integration test refuses an
entry of `/config` that the data map (DAT-01) does not name, and `docs/data.md` shows the map's tables, generated.

The clean-up runs in the worker process with its upkeep, every ten minutes, and never touches working data
(`/data`, the external folders, an external database; DAT-01), with one exception: at its start and then once a day
it removes the file gateway's own part files (`.<name>.<8 hexadecimal digits>.part`) that a killed write left on `/data`
or in a writable external folder at least a day ago. A file of any other name stays, however old, also one that only
looks similar. It removes ended jobs after their time, and
interrupted jobs nobody continued as long after their last change (waiting and running jobs stay, and the newest job
of all, so that no number is handed out twice), the lock files
of removed jobs, ended sessions, temporary files of killed processes once they are an hour old, and the kept results
written longest ago beyond their limit; every minute it removes the exported files nobody fetched (DAT-06). It logs
what it removed (`data_pruned`). `status` and `/metrics` show what each entry of `/config` takes.

The same holds outside the volume: what a process keeps in its memory, on the tmpfs `/run/aquarium` or in
`/dev/shm/aquarium` (tables of open requests, readings, queues, spools, marks, the label sets of the metrics) has a
bound by number or by bytes and goes when its owner ends or its time is over, so that a program that ran for a year
holds as much as on its first day. Every internal store has its bound and a clean-up that runs: a new table or store
of the program's own data is added to `STORES` in `tests/structure/test_internal_stores.py` with its bound, its
clean-up and the test that covers it, or to `FIXED` when its size is fixed by design, or the structural test fails;
one of the project's modules goes into `PROJECT_STORES` or `PROJECT_FIXED` of `tests/support/project_stores.py`,
which the test adds to these lists.

Working data is the user's, so its bound is the user's decision, never the clean-up's: for every folder of the
program under `/data` and every table of its own external database the plan holds whether the data may grow without
end or is removed after a time or beyond a number (`data_retention`, PLN-05), and the entry of the data map says so
in `kept`. The agent recommends by the kind of data: what cannot be replaced stays, what can be made again may go; a
rule that removes data counts only when the user stated or confirmed it. Where data is removed, the module that owns
it brings a command of the catalog for it, marked `schedulable`, with a dry run and the limit as a setting, and a
schedule runs it (DAT-16, DAT-12); the base brings no such command. An external path and a foreign database are never
cleaned up (DAT-01, DAT-13).

**Why.** A program that runs for months on a NAS must not fill its volume with its own leftovers, unnoticed. A rule
per table and per file decided when it is added is cheaper than a clean-up added after the disk is full. For working
data only the user knows what is worth keeping; asked in planning, the answer is a visible job with a dry run instead
of a surprise.

**Rejected alternatives.** "Delete the internal data at each start": it holds accounts, schedules, the audit log and
the job history, which are not throwaway. "A scheduler for the clean-up (APScheduler, Celery)": a tool for what the
existing upkeep does (STK-07). "A warning when `/config` passes a
size": a threshold that is hard to choose; the sizes are shown instead. "Let the clean-up bound the external data too":
it would remove external data by a rule nobody chose. "A general command of the base that removes old external data":
what is old, and what belongs together, only the module that owns the data knows.

---

## DAT-18 Aquarium Halo: one cache per kind of data, never the only copy

**Rule.** The program's caches are Aquarium Halo. Its levels are named here, in this one place, and everywhere by
these names: "Halo" written out, with its number and its name, never a short form. A variant without the part
`rack-cache` (BLK-02) has Halo 1 alone: what the table below gives to Halo 2 each process then keeps in its Halo 1.

| Level | Name | Shared by | Built on | Kept |
| --- | --- | --- | --- | --- |
| Halo 1 | the blade cache | the threads of one process; each process has its own | cachetools' `TLRUCache` (`platform/cache_blade.py`), Django's cache `blade` | in the process's memory, as bytes: JSON written by `files.encode_json`, or bytes as they are |
| Halo 2 | the rack cache | every process of the container | diskcache with 16 shards and 4 more for counts (`platform/cache_backend.py`, `cache_shards.py`), Django's cache `default` | SQLite files on the tmpfs `/run/aquarium/cache`, plain JSON and raw numbers (`SafeJSONDisk`, SEC-04) |

Beside Halo stand the kept results, documents of the group `results` (`platform/results.py`) for what is
expensive to compute and cheap to keep across starts, the documents' own query caches and indexes (DAT-07), and SQLite's page cache
of each connection (DAT-14).

**Every kind of data has exactly one cache, fixed in the code**, and no access goes around it; there is no decision per
call. The directory:

| Data | Cache | Key | Kept current by |
| --- | --- | --- | --- |
| the stored settings | Halo 1 | `stored` of the kind `settings` | the version `settings` |
| the accounts, their roles and rights | Halo 1 | `account:<id>`, `active:<name>`, `role:<name>`, `rights:<role>` of the kind `accounts` | the version `accounts` |
| the OpenAPI document | Halo 1 | `openapi:<language>:<base>` | built once per process from the catalog, which a release changes |
| what the rack cache holds, for the status | Halo 1 | `cache_entries:<folder>` | a time of two seconds |
| the sessions | Halo 2 | `session:<version>:<key>` (`cached_db`, SEC-08) | the version `sessions` |
| the counts of the API calls (UI-18) | Halo 2, the shards of the counts | `count:…` | written to the core database every five seconds; only their time ends them |
| the registrations of MCP clients per address and hour (MCP-05) | Halo 2, the shards of the counts | `count:mcp_registrations:<address>` | only their hour ends them |
| the last check of each backup archive (BAK-03), the measured facts of each external program (SEC-02) | the kept results | the source as it is: path, size, modification time and inode | the key itself |
| the documents | their query caches and indexes | the file's inode, modification time and size | the file itself (DAT-07) |
| every other table | SQLite's page cache | – | SQLite |

A structural test holds this directory (`DIRECTORY` and `RACK` in `tests/structure/test_cache.py`, the rows of the
project's modules in `PROJECT_CACHES` and `PROJECT_RACK` of `tests/support/project_stores.py`): every key the code gives
Halo 1 starts with a key of its row, only the modules of its rows reach Halo 2, and no row is without its code. A new
kind of data gets its row there and here first.

Halo 1 and Halo 2 form no chain: a miss in Halo 1 reads the database, not Halo 2. A miss in Halo 1 is rare (once per
key, version and process); a chain would save about a quarter of a millisecond at such a miss, and cost a write to
Halo 2 at every build and more parts that can fail. The sessions cannot live in Halo 1: every process writes them, and
signing out counts at once in every process.

- **Versions keep the copies current:** the table `version` holds a counter per kind (`settings`, `accounts`,
  `sessions`), and every change raises the counter of its kind in the same transaction; an entry is kept under the
  version that was current when it was read, so the next look in any process misses and reads anew. A web request
  reads the counters once, in one query. The table also holds the version of each subject's settings for `If-Match`
  (UI-18); no cache depends on those. Inside a transaction nothing is taken from Halo 1 or put into it: what it read
  may be rolled back. A restore raises every counter by a random amount, so that no value cached for the data before
  matches the restored data.
- **Never the only copy:** records go to the database at once (ARC-01). Measurements and counts live in memory or in
  the shards of the counts, and a thread writes them every few seconds and when the process ends: the counts of
  `/metrics` (LOG-13) and of the API calls; the start of the container loads the API calls of the current minute
  back. One helper, `kernel/background.py`, collects and writes for every such writer (the metrics, the API calls, the
  event table, a job's output and item results, the activity of each minute): at intervals, at once when a batch is
  full, the rest at the end, never during a restore (BAK-04). A missing or emptied entry is never an error: it is read
  or computed anew. `serve` empties Halo 2 at its start and before it switches the files of a restore; Halo 2 and the
  kept results are never backed up and never restored (BAK-02).
- **Halo 2 works or the program does not:** every process checks it at its start (a tmpfs, the rights of `/config`,
  every shard opens and takes its write lock) and refuses to start otherwise. A locked shard is waited for, reading and
  writing alike (`retry=True` on every write, which a structural test requires), so a busy cache is slow, never empty,
  and no write is dropped; any other failure fails the request or the command (`CacheError`, `cache_failed`), never a
  silent miss. A row the program never wrote is refused, removed and counted (`cache_refused`), and the value is built
  anew.
- **What a cache takes:** Halo 1 takes what `files.encode_json` writes, datetimes included, and gives back a copy the
  caller may change; Halo 2 takes plain JSON and raw numbers, so a datetime is turned into text first. A tuple comes back as a
  list, and a value JSON cannot hold, such as a `set`, is refused when it is stored. Nothing is pickled, not even
  inside a process (SEC-04).
- **A value is built once:** `get_or_compute` builds a missing value once while the others that want the same key
  wait for it (single flight), in Halo 1 per process, in Halo 2 for the whole container under a lock per key that the
  kernel frees when its holder dies; a caller that waited five seconds builds it itself, so a hanging build never stops
  the others. A value with a time in Halo 2 is built anew shortly before it ends, by the first process whose draw says
  so, while the others still take the old one (probabilistic early recomputation). Django's `get_or_set`, which builds in every thread at once, is never used (structural
  test).
- **Bounds by the memory regulator** (`platform/memory_regulator.py`, CTR-16): every cache that holds memory is a
  participant of one kind, which reports what it holds and how often it was hit, and takes the budget the regulator in
  the Watcher writes, shrinking at once when it is smaller:

  | Kind | Per | Least | Start | Most |
  | --- | --- | --- | --- | --- |
  | `blade`, Halo 1 | process | 2 MiB | 16 MiB | 256 MiB |
  | `documents`, the documents' caches | process | 1 MiB | 8 MiB | 64 MiB |
  | `sqlite`, the page cache | connection | 512 KiB | 2 MiB | 64 MiB |
  | `rack`, Halo 2 | container | 4 MiB | 32 MiB | half its tmpfs |

  The need is what the container cannot give back: `anon` and `shmem` of its cgroup, so the tmpfs of Halo 2 and the
  files in `/dev/shm` count in full, the page cache of files does not. The aim lies between 75% and 80%
  of the limit, the container's or, without one, what it needs and what the host has free. Above it the regulator
  frees at once, Halo 1 first and Halo 2 last, each down to its least; below it, it grows slowly the caches that are
  full, by their hits per byte. Only when every cache holds its least do the stages of the emergency mode follow
  (CTR-16). `compose.yaml` gives the tmpfs `/run/aquarium` a third of the host's memory (`size=33%`), a ceiling that
  reserves nothing; the program refuses to start below 64 MiB. The kept results count against the disk
  instead: they stay below `cache.files_max_mb` (256); the clean-up removes those written longest ago first (DAT-17).

**Why.** Without caches, every signed-in request reads its session, its account, its role and the settings of its
account before its own work. One fixed cache per kind of data keeps the way of every value clear: each cache serves
one part of the program, and nothing decides at run time where to look. The versions keep every copy exactly as
current as the database at the cost of one query; the rack cache makes signing out count at once in every process; the
kept results spare reading gigabytes of archives to show a list. The regulator gives the memory to the cache whose hits
earn it, and takes it back before the container runs short.

**Rejected alternatives.** "Redis, Valkey or Memcached": a server process in the container for what files on a tmpfs
do (STK-07). "Django's `LocMemCache` or `FileBasedCache`, or diskcache's own `Disk`": they pickle, and a replaced
file would run code (SEC-04). "A chain of Halo 1 and Halo 2": it saves little at a rare miss and writes at every
build. "Halo 2 that answers as empty when it fails": a lost count or session would go unnoticed. "Caches with a time to
live instead of versions": until it runs out, a process shows old settings or keeps a session that was signed out.
"Tell the other processes of every change": a channel of its own; the version in the database reaches every process.
"Fixed cache sizes": a size that fits one host is too large for a small NAS and too small for a server.

> **File:** `.agents/skills/aquarium-data/references/guide-documents.md`

# Guide: documents, reference data and mirrors

The three ways program information that is no ordinary table reaches the internal databases: documents,
shipped reference data, and mirrors of files that stay in Git. Not binding by itself; the rules are DAT-03, DAT-07,
DAT-09 and DAT-15 in `rules-persistence.md`. References in the template: `modules/dashboard/adapters/document_layouts.py`
(documents per account), `modules/system/adapters/document_tool_directory.py` (a record of the start),
`platform/reference/` with `reference/seed/media_type.csv` (reference data), `platform/system.py` (shipped documents),
`platform/shipped.py` (mirrors of the catalog and the texts).

## 1. When a document

A document fits when all of these hold; otherwise it is a table (`guide-tables.md`):

- one document per subject (an account, a tool, a start, a template), found by its ID;
- nested or without a fixed structure, read whole;
- read often, written seldom, and replaced whole when it changes;
- no query across documents beyond "all of this table" or one indexed field; no join, no sum, no counter.

Never in a document: a value of a setting, a counter, a list that grows with every action, anything another table
refers to, working data (DAT-01, DAT-07).

## 2. A document group of a module

1. **The place:** the group `<module>` in `/config/documents/`, its entry in `config/build/data_map.toml` (kind
   `config-file`, `kept` says what bounds it, `backup = true`), between the markers of the block if a block owns it.
2. **The adapter** `adapters/document_<thing>.py`:

```python
GROUP = "invoices"
TABLE = "designs"


def document_id(account: str) -> int:
    """56 bits of the SHA-256 of the account's name, from 1: no counter, the same ID in every try."""
    return int.from_bytes(hashlib.sha256(account.encode()).digest()[:7], "big") + 1


class DocumentDesigns:
    def __init__(self, folder: Path, write: Write) -> None:
        self._documents = Documents.of(group_file(folder, GROUP))   # the one reader of this file in this process
        self._write = write                                         # the one writer of the documents

    def design(self, account: str) -> Design:
        found = self._documents.get(TABLE, document_id(account))
        if not isinstance(found, Mapping) or found.get("account") != account:
            return Design.empty(account)                            # none, or another account's under the same ID
        return design_of(found)                                     # checked; a document it cannot read counts as none

    def keep(self, design: Design, version: int) -> Design:
        with transaction(lambda changes: self._write(GROUP, changes)) as change:
            change.put(TABLE, document_id(design.account), as_json(design, version + 1), version=version)
        return design.at(version + 1)
```

3. **The wiring** in `wiring.py`: `DocumentDesigns(parts.paths.documents, parts.write_documents)`. A document per
   account is also registered in `parts.account_documents` (an `AccountDocuments`), so that `export preference` and `import
   preference` carry it and deleting the account removes it.
4. **Tests:** a fake, the contract test against both, the conditional write that loses (`ChangedMeanwhileError`), a
   change sent twice that changes nothing more.

**What every change obeys** (DAT-07, `test_documents_writer.py`):

- It sets a whole document under its ID (`put`) or deletes it (`delete`); never `insert` (it counts an ID up), never
  `update` with a function, never `increment`. So a change sent again after the writer ended changes nothing more.
- The ID comes from what the document is about, never from a counter.
- A document several may change carries `version`; the change names the version it read, and the writer writes it
  only while the document still has it. The loser alone gets `ChangedMeanwhileError` (412 through the API).
- Table names that begin with `_` are the platform's.
- Only the platform opens a file of `documents/`; a module never reads or writes one itself
  (`platform/documents.py`, `platform/document_writer.py`).

**Reading:** `get(table, id)`, `all(table)`, `equal(table, field, value)`, `between(...)`, `ordered(table, field)`;
the last three keep an index per field. A reader sees a change at its next access (it compares inode, time and size).
What it returns is a copy the caller may change.

## 3. Reference data

Shipped facts the program never changes while it runs (DAT-03, DAT-09): units, currencies, rates, codes, mappings,
default lists. They replace every constant table in the code (DAT-15).

1. **Model** in `platform/reference/models.py`, with `db_table` equal to the seed's name, beside the template's
   own (`MediaType` and others), which stay.
2. **Migration** in `platform/reference/migrations/` (the schema).
3. **Seed** `reference/seed/<table>.csv`: header row with the column names, commas, UTF-8 with BOM, LF, quoted as RFC
   4180, sorted by the primary key (FMT-08). The image build creates `reference.sqlite` from it; the file is never
   committed.
4. **Read** through a port of the module and an adapter that queries the model; the router sends it to the read-only
   alias `reference`. A query that joins reference and program rows needs raw SQL with `ATTACH` (DAT-14); usually two
   queries are clearer.
5. **Change** the CSV file, or change the database directly in the dev container and write it back with
   `scripts/dev scripts/reference.py dump`; commit the CSV files. The dev container rebuilds the database when a seed
   is newer, and warns (`reference_kept`) instead when the database was changed since its last build.

Shipped **documents** (nested, read only) go into the one file of documents in `reference/seed/` and are read with
`Documents.of(paths.reference_documents, shipped=True)`; the license inventory of the build is the reference.

On update, the reference data is replaced whole; nothing the user created lives there. A list that starts shipped but
users then keep is no reference data: it is a table of the module, filled by a data migration (`guide-tables.md` §2).

## 4. Mirrors of shipped files

What is reviewed as a file in Git, but needed by the code as rows (to join, to refer to, to look up), stays a file and
is mirrored into a table at the start (DAT-15). The template mirrors the catalog (`command`, `command_argument`) and the
texts (`text`) this way. The pattern, in `platform/shipped.py`:

- a checksum of the file's content decides whether to load; nothing happens while it is unchanged;
- the load holds the migration lock and runs in one transaction, so that processes starting together never load twice
  and never see half of it;
- a row whose source left the file is kept with `current` off when other rows refer to it, otherwise removed;
- the code reads the rows from the database; the file stays the only place they are changed.

A module mirrors only what it really queries. A file the code only reads whole at the start (a definition, a
configuration) stays a file read by its loader (FMT-09).

> **File:** `.agents/skills/aquarium-data/references/guide-outside.md`

# Guide: working data outside the program

How a module reaches external data: files on `/data` and in external paths through the file gateway, records in
the program's own external database through the relational database gateway, a foreign database, large inputs, and
the safeguards when the program changes external data. Not binding by itself; the rules are DAT-01, DAT-08, DAT-12,
DAT-13, DAT-17 and BAK-08 in `rules-persistence.md` and `rules-backup.md`. References in the template: the module
`example` (`area_files.py`, `sql_models.py`, `sql_run_history.py`, `sql_foreign_catalog.py`, `check file`).

## 1. Files on `/data` and in external paths

**The places.** `/data` holds the program's folders, each listed with its purpose under `data.folders` in
`config/backend/app_config.yaml` and with an entry in the data map (`kind = "data-folder"`, `kept` as the user decided
in planning). The template brings `files/` (rename it to what it holds), `exports/` and `originals/`; `backups/` is
fixed and written only by the backup. A folder of another program is an external path:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

with its volume in `compose.yaml`, the host folder in `.env` (`config/build/environment.toml`), and its entry in the
data map (`kind = "external-path"`, `where = "external_paths.photos"`). The program never cleans up an external path,
writes there only where it is not `read_only`, and holds no lock there.

**The way.** A module never names a path below `/data` and never calls `open()`, `Path.read_bytes()`, `os.listdir` or
`shutil` on working data (`test_working_data_paths.py`). Its adapter gets a `FileArea` from the wiring
(`parts.areas[parts.paths.data].below("<folder>")` for its own folder) and speaks to it in paths relative to the area:

| Need | `FileArea` |
| --- | --- |
| does it exist, what is it | `info(path)`; `FileMissingError` when not; never an `exists()` before the act |
| the entries of a folder | `children(folder)`; every file below it, sorted and one at a time: `files_below(folder)` |
| read, also a range | `with area.read(path, start=..., end=...) as stream:` |
| write atomically | `write(path, content_or_pieces, new_only=True, size=expected)` returns `Written(size, sha256)` |
| copy, move, delete | `copy(..., new_only=...)`, `move(...)`, `delete(path)`; `delete_tree` only in the program's own area |
| space, reachable | `free_bytes()`, `healthy()`, `capabilities` |

An external program gets no path of an area: its adapter in the module asks `parts.tool_files` for the file
(`source(area, path)`, a local copy when the area is remote) or for a place for the result
(`result(area, path, size=...)`, written into the area once the tool succeeded), each for a `with` (SEC-02). The
example's `AreaFileStore.for_tool` is the pattern.

A write goes to a part file and is renamed when complete; a killed write leaves a part file the upkeep removes after a
day. A full volume stops the one write with `data_volume_full`, before the reserve is touched. A `/data` that is away
fails only the commands that need it, with exit code 4.

**Files and rows that belong together** (BAK-08): incoming files are never replaced (`new_only=True`); the SHA-256 that
`write` returns is stored with path and size in a table of the module, in the same use case; importing the same bytes
under the same name again changes nothing, different bytes under an existing name are refused; a `check` command reads
the file and reports `intact`, `changed` or `unknown`. The example's `RecordedFile` and `check file` are the pattern.

## 2. Data the program changes

The plan lists every operation that changes, overwrites or deletes external data, and the user chose its safeguard
(`data_protection`, DAT-12): a dry run (`--dry-run` checks everything and changes nothing), copies of the originals
(under `/data/originals/` through the file gateway, kept "with its job"), an undo log (a table of the module, so that
`undo job` restores), a start warning (`confirm`, `--yes`). An operation that moves or renames files writes the undo
entry before the change, in a short transaction of its own (DAT-11).

## 3. Large inputs

Data that grows with the input is streamed: `files_below` yields one file at a time, a CSV is read row by row, an
answer of a service in pieces (DAT-08). What must be collected, sorted or joined goes into a temporary SQLite database,
never into a list of everything: the use case gets `ScratchDatabases` (`app.kernel.scratch`, wired with
`ScratchPlaces(places(parts.paths))` of `app.platform.scratch`) and calls `filled(estimate, fill)` with the size it
expects, then reads the database inside the `with`. The platform picks `/tmp` (three quarters of its 128 MiB stay
free), `/config/work/` or `/data/.work/` (1 GiB or 10% of the volume stays free) before the work starts, and no file
of the place grows past that line, give or take a MiB for each file that grows at the same time; the database's sort
files and temporary tables lie beside it. A database that runs full while it is filled is built once more in the next
place with room. The work ends with `scratch_full` when no place has room for the estimate, and with
`scratch_ran_full` when the database ran full in the last place with room for it (at most two are tried) or while the
`with` reads it: it is never moved once it is read. So name an estimate with room to sort: a sort or a new index needs
up to as much again as the data it sorts, in the same place. Fill it in large batches and create its indexes after the
rows. A job that processes many items lists them one at a time as items of a task (DAT-10, `aquarium-backend`), and
runs them in parallel only after a measurement (DAT-11).

## 4. The program's own external database

With the block `external-db`, working data that needs a database lives in PostgreSQL (recommended), MariaDB, MySQL or a
SQLite file, reached only through the relational database gateway (DAT-13). The user installed the server (DAT-02,
AUT-09); the connection comes from `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and the secret
`db_password`; for SQLite `DB_NAME` is the path of the file and the rest stays empty. Without `DB_HOST` or a file the
gateway is silent and nothing loads SQLAlchemy.

**A table:**

1. The model in `adapters/sql_models.py` on the gateway's `Base`, typed with `Mapped[...]`; the file named in
   `EXTERNAL_MODELS` of `wiring.py` (between the block's markers when a block owns the module).
2. Its entry in the data map: `name` = the table, `kind = "external-db"`, `where = "external-db"`, `kept` as the user
   decided for this data, `backup = true` (a structural test compares the entries with the models).
3. The revision: `scripts/dev scripts/external_migration.py new "<what it changes>"` writes it into
   `platform/gateways/relational_gateway/migrations/versions/` from the difference between the models and the
   revisions; read it before keeping it. Its file belongs to `[project]` in `config/build/blocks.toml`, as the
   module does (BLK-03).
4. The store `adapters/sql_<thing>.py`: SQLAlchemy and the models imported inside the methods; every method one unit
   of work in `with self._database.transaction() as session:`, which commits at its end and rolls back on an error;
   domain objects out, never a row object.
5. A fake and the contract test (against SQLite in memory in the fast gate); the e2e test against real servers in the
   verify and full gates.
6. A clean-up command of the module (`schedulable`, a dry run, its limit as a setting) when the user decided the data
   goes after a time or beyond a number (DAT-17).

**Schema, the same for every database:**

- Primary keys as a growing integer (`Mapped[int] = mapped_column(primary_key=True)`); a public identifier that must
  not be guessed is a second unique column (a UUIDv7), never a random UUID as the key.
- Constraints and indexes get their names from the naming convention of `Base`; a `CheckConstraint` gets a short
  `name=`, so that a later revision finds it.
- The column types of the gateway's `types.py`, whose docstring lists them: `ShortText(n)` for text with a limit,
  `LongText()` for any other, `UtcMoment()` for every time, `Exact(precision, scale)` for money, never a float,
  `Bytes()`, `BigNumber()` for every whole number (`Mapped[int]` is one), `FloatNumber()` for a measurement,
  `JsonValue()` for a nested value of at most 30 levels, never filtered by; from SQLAlchemy `Boolean`, `Date`, `Uuid`
  and `Enum(..., native_enum=False, length=...)`. Nothing from `sqlalchemy.dialects`, and no `Integer`, `Double` or
  `JSON`, which each database keeps in its own way:
  `tests/unit/platform/test_relational_gateway_tables.py` refuses them.
- These types are also what the backup knows (BAK-02): a column of another type, a sequence of its own or an extension's
  type in a revision fails every backup. A generated column is computed again and needs no care.
- An index holds at most 768 characters, all its columns together, and never `LongText`, `Bytes` or `JsonValue`; these
  have no default in the database either.
- `NOT NULL` wherever a value is required (`Mapped[str]`, not `Mapped[str | None]`); a fixed set of values as a
  `CheckConstraint`, not a native enum type (an enum type is hard to change in a revision).
- Every foreign key column inside the database has its index (PostgreSQL and SQLite create none), with `ON DELETE`
  stated. An account is a name with an index, never a relation: the accounts live in the program's core.

**Revisions:** "expand first, remove later". A version adds a column (nullable or with a default), fills it, and moves
the code over; a later version drops the old column. A revision has no way back: PostgreSQL and SQLite take a failed
run back, and the copies of the program's own SQLite files are put back (DAT-04); MariaDB and MySQL keep what was done
before the failure, so a revision changes one table there, and moving data is a revision of its own. Even one table
can end halfway there: the table is kept before its indexes are made. So a revision looks at what is there
(`sa.inspect(op.get_bind())`, `has_table`, `get_indexes`) and makes only what is missing, and a second run after an
interruption passes; to try it, stop a run between two statements and run it again on each kind of database. A
change of a column goes through `op.batch_alter_table`, which SQLite needs and the others take as a plain change. A
revision that ran on a user's database is never changed. Never `DROP`, a type change that rewrites a large table, or a
new `NOT NULL` without a default in the same version that still reads the old shape.

- **Old columns into the gateway's types.** A column of an older version that one database keeps in its own way, such
  as PostgreSQL's `NUMERIC` without precision for money, moves to `Exact(precision, scale)` in a revision of its own.
  The backup before that migration reads such a `NUMERIC` digit by digit and refuses `NaN` or an infinite number with
  the column's name (`external_backup_value`); it moves to another database only after the revision. The revision reads
  every value in its own transaction first and refuses the run, naming the row, when one does not fit the new type
  exactly; PostgreSQL would round it in silence:

  ```python
  def upgrade() -> None:
      booking = sa.table("booking", sa.column("id"), sa.column("amount", sa.Numeric()))
      for row_id, amount in op.get_bind().execute(sa.select(booking.c.id, booking.c.amount)):
          with decimal.localcontext(prec=100):  # Python's own 28 digits would round a long one
              unfit = amount is not None and (
                  not amount.is_finite() or amount != round(amount, 2) or abs(amount) >= 10**16
              )
          if unfit:
              raise ValueError(f"booking {row_id}: the amount does not fit Exact(18, 2)")
      with op.batch_alter_table("booking") as batch:
          batch.alter_column("amount", type_=types.Exact(18, 2), existing_type=sa.Numeric())
  ```

  Test it with values at the edge: the most digits, a cent behind a large amount, one digit too many.
- **Code of the project's own around Alembic.** A check or a read before the revisions (an old state, a count) ends
  its transaction itself, `commit()` or `rollback()`, before Alembic starts: on MariaDB and MySQL a transaction left
  open swallows the stamps Alembic writes, and the next start runs the revisions again. Such code runs on every kind
  of database in `tests/e2e/database`.
- **Parallel branches.** Each branch that makes a revision takes the next number on its own, so two branches can make
  the same number with different changes; `tests/unit/platform/test_relational_gateway_tables.py` refuses two files
  with one number, a lost `down_revision` and more than one head. Before the merge, the branch merged later gives its
  revisions that ran on no real database the next free numbers and points the first at the other branch's last one;
  the chain stays one line. When both already ran on real databases, each keeps its number of its own and a merge
  revision joins them (`down_revision = ("<one>", "<other>")`, an empty `upgrade()`). Then upgrade a copy of each
  starting state to the new head and restore a backup of each into a fresh database, on every kind the program
  supports.

**Queries:** the same as in `guide-tables.md` §4 (keyset paging, an index per query path, bare columns in filters, no
query per row: `selectinload` for the many side, `joinedload` for one-to-one, or one query with `in_()`), plus:

- Keep each transaction short; nothing waits for a person, a file or a service inside it. A connection idle inside a
  transaction holds back PostgreSQL's clean-up for the whole database, and on SQLite every other writer waits.
- The isolation is `READ COMMITTED` on every server: a new snapshot per statement; a unit of work that reads, decides
  and writes either writes conditionally (`UPDATE ... WHERE state = 'waiting'`, the row count tells who won), or takes
  the row with `with_for_update()` (SQLite has none and needs none: one transaction writes at a time).
- What only one database has stays out: `ON CONFLICT`, `RETURNING` in hand-written SQL, arrays, full-text search.
  SQLAlchemy's own statements work on all four.
- A sum of money or of any other `Exact` column is `exact_sum(column)` from `types.py`, never `func.sum`: SQLite adds
  with floats of 15 digits and loses the cents behind a large amount. It works in `group_by` like any aggregate.
- A `Uuid` is never a key to sort, page or compare by: each database orders it its own way (MariaDB's native UUIDs by
  other bytes than Python). Pages go by the growing integer key or a column of the order the user sees.
- A refusal that may pass later (a lost connection, a serialization failure, a deadlock, a lock or statement timeout)
  becomes `ExternalDatabaseUnavailableError`, exit code 4: a job with `retries` runs again. Any other refusal is a
  `RefusedError` and is not tried again. The store does not retry by itself.
- Many rows in batches of a few hundred to a few thousand per statement; a large import as a task with items.
- Each process keeps a small pool (`external_db.pool_size`, `max_overflow`); processes × (pool + overflow) stays below
  the server's `max_connections`, as `docs/installation.md` shows. Never raise the pool to solve a slow query.

**When it is away:** the commands that need it fail with exit code 4 and name host and database; `health` stays
healthy; nothing else of the program stops. A use case that writes the external database and the SQLite files writes
the business data first, then the core (no transaction across both).

## 5. A foreign database

A database another system owns is read, never migrated and never backed up (DAT-13). The agent adds it as a second
`ExternalDatabase`, built in `src/app/wiring.py`, with settings of its own (`foreign_db.*`) and its own Docker secret, and reads it with SQLAlchemy
Core and reflection behind a port (`sql_foreign_catalog.py` is the reference), on a server inside a read-only
transaction. Its tables have no models in `EXTERNAL_MODELS` and no entries of kind `external-db`; the place is named in
the data map as what it is.

## 6. Backup of working data

The program's own external database is the second part of every backup (BAK-02). For the files on `/data`, the
external paths and a foreign database, the agent always offers a backup and the user decides how: through the program
(a tool of the external system called through a tool adapter) or through the system's own backup; the plan records it
(BAK-08). Backups lie in `/data/backups/`, so the agent recommends a `/data` on another disk than `/config` (BAK-05).

> **File:** `.agents/skills/aquarium-data/references/guide-placement.md`

# Guide: where each piece of data lives

How to decide, for every piece of data, which side of the border it is on, whether it is data at all or code, and
which store holds it. Not binding by itself; the rules are DAT-01, DAT-02, DAT-03, DAT-07, DAT-09, DAT-13, DAT-15 and
FMT-01 in `rules-persistence.md` and `rules-data-formats.md`. Decide before the code: the answer goes into the plan
(`working_data`, `data_retention`, `backup` in PLN-05) and into the data map.

## 1. Two sides, and why the border is fixed

| | Program data, inside | Working data, outside |
| --- | --- | --- |
| Where | `/config`: `core.sqlite`, `program.sqlite`, `documents/`, `program/<module>/`, keys | `/data/<folder>/`, external paths, the program's own external database |
| Size | small, bounded by rules (DAT-17) | as large as the user's work; bounded only as the user decided |
| Belongs to | the program, this installation | the user |
| Backup | always, in every archive (BAK-02) | the program's own external database always; files as the user decided (BAK-08) |
| On update | migrated after a backup (DAT-04) | never touched by an update |
| Who reaches it | the Sanctum: Django's ORM, the document writer, `ConfigFiles` | the gateways: the file gateway, the relational database gateway |
| Without the program | worthless; it describes this program's state | still valuable; other tools open it |

The border keeps a backup of the program small and fast, lets an update replace and migrate the program's state
without risk for the user's work, and keeps the user's work readable without the program. Mixing the two breaks all
three: a backup of `/config` that carries gigabytes of photos, an update that migrates the user's records, a NAS folder
the user cannot read because its meaning is in a table inside the container.

## 2. The four questions

Ask them in this order for every new piece of data; the first answer that fits decides.

1. **Is it the user's content, or made for the user?** The user would want to keep it, open it with another tool,
   search it, or take it along to another program. → **working data, outside.**
2. **Does the program need it to run, or does it say how the program behaves?** Without it the program would not
   start, would refuse work, or would work differently. → **program data, inside.**
3. **Is it derived from other data?** It follows its source, and lies in a folder or table of its own, marked as
   derived (it can be made again, so it may go when space is short).
4. **Is it both?** Split it. The content goes outside; what the program records to handle that content safely (which
   file came in, its SHA-256, which job made it, what an undo needs) stays inside.

A user typing something in is not the test: a user also types settings, rules and schedules, which are program data.
The test is what the data **is for**: content the program works on, or instructions and records of the program.

## 3. Cases

| Data | Side | Store | Why |
| --- | --- | --- | --- |
| an account, its role, its password hash, its two factors | inside | `core.sqlite` | the program's frame |
| a session, a sign-in attempt | inside | `core.sqlite`, Halo 2 for the sessions | the program's frame |
| a setting of the program, of a role or of an account | inside | table `setting`, defined in `settings.xml` | says how the program behaves (FMT-07) |
| an account's dashboard layout | inside | document of the group `dashboard` | an account's preference, a whole document |
| patterns a checksum job leaves out | inside | `program.sqlite`, table of the module | a rule users keep to steer a job |
| a connection to another service, a webhook | inside | `core.sqlite` (UI-20) | how the program reaches out |
| a schedule, a job, its status, duration and exit code | inside | `core.sqlite` | the program's own work |
| a job's result file, a generated report | outside | `/data/<folder>/` | made for the user |
| a request that waits for an approval and is data of its own (one job's question is kept with the job) | inside | `program.sqlite` | the program's own work in progress (DAT-10) |
| the audit log, events, metrics | inside | `core.sqlite` | the program's records about itself |
| a search index over the module's own records (its rules, its bookkeeping) | inside | FTS5 table in `program.sqlite` | derived from program data |
| a note, an invoice, a customer, a booking the user writes | outside | external database (block `external-db`), or files under `/data` | the user's content |
| the categories or tags of those records | outside, with the records | the same external database | part of the content; the user would want them along |
| an uploaded photo, a scanned PDF, an imported CSV | outside | `/data/<folder>/` through the file gateway | the user's content |
| the path, size and SHA-256 of an uploaded file, written when it came in | inside | `program.sqlite` (`file_fingerprint` in the example) | the program's bookkeeping, to see a changed file (BAK-08) |
| a catalog of photos with their metadata that the user browses and searches | outside | external database | content derived from content, used as content |
| thumbnails and previews | outside | `/data/<folder>/` of their own | derived from working data |
| a search index of documents the user keeps | outside | PostgreSQL's full-text search, or SQLite on a local `/data` only | derived from working data (DAT-01) |
| copies of originals before a job changes them, the undo log of a job | copies outside (`/data/originals/`), the log inside | file gateway; table of the module | safeguard of DAT-12: the copy is content, the log is the program's record |
| an export of a list | neither kept | `/config/outbox/downloads/`, five minutes | handed over, then gone (DAT-06) |
| a backup | outside, fixed | `/data/backups/` | only the backup function writes there (BAK-05) |
| the tool directory and the system profile | inside | document of the group `system` | the program's record of its environment |
| the measured version and checksum of a tool | inside, a copy | a kept result, a document of the group `results` | expensive to measure, cheap to make again (DAT-18) |
| units, currencies, tax rates, country codes, media types the program ships | inside, read only | the reference database from seeds | shipped lookup data (DAT-09) |
| the texts of the interface | inside | Git is the source, the start mirrors them into `core.sqlite` | the code reads them from the database |
| a password of another service, a key | neither | a Docker secret (SEC-05); generated keys under `/config/keys/` | never in a table, a document or a setting |
| a folder of another program (a photo library, a share of scans) | outside, not the program's | an external path, `read_only` when only read | never cleaned up, never locked (DAT-01) |
| a table of another system's database | outside, not the program's | a foreign database behind a port | never migrated, never backed up (DAT-13) |

When a case is not in the table, write the four answers into the plan, and ask the user where the answer depends on
how they will use the data (would they open it with another tool?). Never decide "inside, it is simpler".

## 4. Typical programs

- **A tool that sorts and checks files** (photos, scans, documents): the files lie under `/data` or in an external
  path; what the user keeps about them as content (albums, tags, ratings) is working data in the external database;
  the program's bookkeeping (what was imported, its SHA-256, which job changed what, the undo log) is in
  `program.sqlite`; the rules the user sets for the jobs (folders, patterns, naming schemes) are settings or a
  program table; thumbnails go to a folder of their own under `/data`.
- **A program that keeps records** (bookkeeping, inventory, a collection): every record, every category of them, every
  attachment is working data in the external database and under `/data`; the program keeps its accounts, settings,
  jobs and its rules for imports and reports inside; shipped lookups (currencies, units, tax rates) are reference data.
- **A program that watches or fetches** (a service, a feed, a device): the connection and its schedule are inside; what
  it fetches for the user is working data; its own state of the last fetch (a cursor, an ETag, the time) is program
  data in a table of the module, bounded to one row per source.

## 5. Data or code

DAT-15 makes everything the program keeps for itself or needs to know at runtime data, kept in the internal databases.
The code holds the logic; the database holds the facts the logic works with. This is decided by the rule, so it is
never a question to the user and never announced; when the user asks, the answer is open and short.

| In the code | In a database |
| --- | --- |
| a limit a domain rule checks, repeated by the table's `CheckConstraint` (`NAME_MOST`) | a list of values a person could extend: units, categories, codes, rates |
| the states of a state machine the code branches on, mirrored in a `CheckConstraint` | a mapping from one value to another: extension → media type, code → name, country → currency |
| one general check "is this transition allowed?" | the allowed transitions of a state machine: `from_state`, `to_state`, the command that moves it |
| the adapter that translates the program's standard language for a tool (ARC-06) | the translation table: standard field → the tool's name and conversion |
| a protocol value, a format's field name, a technical constant of the platform | every text a person reads (i18n, mirrored to `text`) |
| the order of steps in a use case | defaults that users may change (a table the program fills once, users edit) |
| a default of a setting (it lives in `settings.xml`, not in the code either) | the description of a tool, a template a user may adapt |

**The test:** could a person who knows the subject, but not the code, change the value without changing any line of
logic? Then it is data. Would the change force a code change anyway (a new state needs a new branch)? Then it is code.

**Where the data goes**, once it is data:

| The data | Store |
| --- | --- |
| shipped, never changed while the program runs | a table of the reference database and its seed `reference/seed/<table>.csv` (DAT-09) |
| shipped, document-like (a nested description, a directory of components) | the shipped documents in `reference/seed/`, read only |
| shipped and reviewed as a file in Git, but needed in queries or joins | Git stays the source; a mirror loads it at the start when its checksum changed (`platform/shipped.py` is the pattern) |
| shipped as a start, then kept by users | a table of the module in `program.sqlite`, filled by a data migration (`RunPython` with the historical models), changed with the module's commands |
| a single value users change | a setting (FMT-07) |
| a value only developers set | `app_config.yaml`, section of the module |
| relational, or changed by several processes | a table, `program.sqlite` |
| one document per subject, read often, written seldom | a document group of the module (DAT-07) |

**Never:** a `dict`, `list`, `tuple` or `Enum` of facts at module level; a JSON, YAML or CSV file a module reads
itself at runtime; a value "for now" in the code with a plan to move it later; a constant that holds the same facts as a
table; a copy of a table's rows in a variable that lives longer than one request or job (that is a cache, DAT-18).

**The register.** `tests/structure/test_facts_in_code.py` finds every collection with content at module level and every
function that reads a JSON, YAML, CSV or TOML file, and compares them with `config/build/facts_in_code.toml`. Most new
finds are facts and move into the database. A few are logic, and their entry says which code depends on them:

| The find | Verdict |
| --- | --- |
| `_ENDED = (State.PAID, State.CANCELED)`, the states a use case branches on | `logic`: "the states of an invoice `remind invoice` branches on" |
| `_READERS = {"csv": read_csv_rows, "ods": read_ods_rows}` | `logic`: a dispatch to code; a new format needs a new function |
| `_COLUMNS = ("number", "date", "total")` of an export this module writes | `logic`: the format of a file the code writes |
| `VAT = {"DE": 19, "AT": 20}` | a fact: a reference table and its seed, or a table users keep |
| `CATEGORIES = ("travel", "office")`, "only two" | a fact: someone will want a third |
| `yaml.safe_load(...)` of a `rules.yaml` beside the module | a fact in a file: a table, or a document when it is nested |
| a function that reads the CSV file the user put into `/data/inbox` | `logic`: working data the user brings (DAT-01) |

**The two ways out** (DAT-15), with examples. Every other reason is none.

| Case | Way |
| --- | --- |
| a driver reads its settings only from an INI file of its own | technical, other software's format: the values stay in a table, and the adapter writes the file from them |
| a look-up a million times per job is too slow | first the right index, one query per batch and Halo (DAT-18); measure; technical only when all four proofs of DAT-15 stand in the ADR |
| the hosts a call may ever reach, fixed for security | technical, a security value that must never change at runtime |
| "Keep the list of my rooms in a YAML file, I want to edit it in my editor" | the user's own instruction for one thing: say once what is lost (no history, no check while editing, no change over the web), then ADR, row, entry `user` |
| "Save the report as a JSON file" | no exception: an export or working data in `/data` |
| "Write the log of the imports into a text file instead of the database" | never: what a module records about its own work stays in the databases; offer the export beside it |

**An older project** gets the test with an update: what it finds in the project's own modules is entered as `pending`
(`scripts/dev python scripts/facts_in_code.py pending`), and the agent proposes a milestone that moves it. `pending` is
never used for new code.

**Moving a constant into the database:** model in `platform/reference/models.py` (shipped) or in the module (kept by
users), migration, seed or data migration, a store behind the module's port, the use case asks the store, the constant
is deleted, tests through the fake. A domain rule that needs the facts gets them as an argument from the use case, never
by importing a constant.

## 6. Table, document, setting or file

| Question | Then |
| --- | --- |
| Is it one value with a type, a default and a label, changed by users? | a setting |
| Is it many rows of the same form, filtered, sorted, joined or counted? | a table |
| Is it written by several processes or often? | a table |
| Is it one nested document per subject (an account, a tool, a start), read often, replaced whole, written seldom? | a document |
| Does it need a query across documents, a join, a sum? | a table; documents are no database for that |
| Is it bytes the program keeps for itself (a key, a generated file)? | a file under `/config/program/<module>/` through `ConfigFiles` (`parts.files.below("program/<module>")` in `wiring.py`) |
| Is it a definition developers keep in Git (catalog, texts, settings definition, `app_config.yaml`)? | a file in its format (FMT-01), mirrored into a table where the code queries it |

A document is never the place for a value of a setting, a counter, a list that grows, or anything relational
(DAT-07).

## 7. The entry in the data map

Every place is added to `config/build/data_map.toml` before it is used:

```toml
[[place]]
name = "program/invoices/"             # or a group's file in "documents/", "scans/", a table name for external-db
kind = "config-folder"                 # database | config-file | config-folder | data-folder | external-path | external-db
where = "/config"                      # /config, /data, external_paths.<key> or external-db
module = "invoices"
purpose = "the letterhead each account designed for its invoices, one file per account"
kept = "one file per account; deleted with the account"
backup = true
```

`kept` is the bound for program data (DAT-17) and the user's answer to `data_retention` for working data. A place of a
building block stands between its markers. The tables of `program.sqlite` need no entry of their own: their bound
is in `PROJECT_STORES` or `PROJECT_FIXED` (`tests/support/project_stores.py`), and `docs/data.md` lists them.

## 8. Reviewing a module for misplaced data

Run these in the module's folder and look at every hit; each must be logic, not facts:

```bash
grep -n -A6 'path = "src/app/modules/<module>/' config/build/facts_in_code.toml   # what the test found, with its reasons
grep -nE '^ +[A-Za-z_]+(: [^=]+)? = [\[{(]|\(StrEnum\)' src/app/modules/<module> -r   # in classes and functions, which it does not see
grep -nE 'json\.load|yaml\.|csv\.reader|read_text\(|open\(' src/app/modules/<module> -r
grep -nE 'lru_cache|@cache\b|_cache = \{\}' src/app/modules/<module> -r
grep -nE '(state|status) (==|!=|in) |case \(' src/app/modules/<module> -r       # transitions decided in code
grep -rn '/data\|/config' src/app/modules/<module>
```

Then ask of the plan: is every piece of data on one side, named in the data map, bounded, and reached through its one
way? Does every entry of the module in `config/build/facts_in_code.toml` give a reason that is true, and does each
`exception` still meet DAT-15? A finding is fixed by moving the data, never by a new exception.

> **File:** `.agents/skills/aquarium-data/references/guide-tables.md`

# Guide: a table of the program

How a module keeps its own data in `program.sqlite`: the model, the migration, the store, the queries, the bound and
the tests. Not binding by itself; the rules are DAT-03, DAT-04, DAT-11, DAT-14, DAT-15 and DAT-17 in
`rules-persistence.md`. References in the template: the module `example` (`ExcludePattern` with
`django_exclusions.py`, `RecordedFile` with `django_fingerprints.py`, `ApprovalRow` with `django_approvals.py`).

## 1. The model

```python
# modules/invoices/adapters/models.py
class NumberingRule(models.Model):
    """How invoice numbers are made for one series; kept by administrators (program data, DAT-15).

    `owner` is the name of an account, no `ForeignKey`: the accounts live in the core database.
    """

    series: models.CharField[str, str] = models.CharField(primary_key=True, max_length=SERIES_MOST)
    pattern: models.TextField[str, str] = models.TextField()
    next_number: models.IntegerField[int, int] = models.IntegerField()
    owner: models.TextField[str | None, str | None] = models.TextField(null=True)
    changed: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        db_table = "numbering_rule"
        indexes = (models.Index(fields=("owner",), name="numbering_rule_owner"),)
        constraints = (
            models.CheckConstraint(
                condition=models.lookups.GreaterThanOrEqual(Length("series"), 1)
                & models.lookups.LessThanOrEqual(Length("series"), SERIES_MOST),
                name="numbering_rule_series",
            ),
            models.CheckConstraint(condition=models.Q(next_number__gte=1), name="numbering_rule_next"),
        )
```

- **Name the table** with `db_table`, singular, snake case; name every index and constraint `<table>_<column>`.
- **Primary key:** a natural key when the object has one users type (a name, a series, a path); otherwise an
  `AutoField`. The program's SQLite backend never writes `AUTOINCREMENT` (DAT-11); a table whose ID is an order or a
  cursor never loses its newest row in a clean-up (`older`, `beyond`), so no ID comes back.
- **Constraints:** every status, number, length and yes/no column states its limits as a `CheckConstraint` (DAT-14,
  structural test); the limit is a constant of the domain the check function uses too, so both agree. States are a
  `StrEnum` in the domain; the constraint lists its values.
- **Indexes** for every query path the store has (§4). An account name column (`owner`, `account`, `user`) always has
  one: the account cleanup filters by it.
- **No relation into the core** (`ForeignKey`, `OneToOneField`, `ManyToManyField` to accounts, jobs, settings): the
  name or the ID as a plain column with an index (DAT-03). Relations inside the module's own tables are allowed.
- **Time** as `DateTimeField`, stored in UTC; the use case gets `now` from the wiring (`parts.now`).
- **No logic in the model**: no `save()` override, no signals, no properties the use case depends on. The model is
  the table; the domain object is a frozen dataclass.
- **JSON** in a column only for a value the program never filters by; what it filters by is a column of its own.

## 2. The app and the migration

`adapters/apps.py`:

```python
class InvoicesConfig(ProgramApp):
    """The invoices' tables, in the program database."""

    name = "app.modules.invoices.adapters"
    label = "invoices"
```

Its line in `DJANGO_APPS` of `src/app/wiring.py`, the folder in `config/build/blocks.toml` under its owner.

The migration comes from the models:

```bash
scripts/dev scripts/migrations.py new invoices "The numbering rules of the invoice series"
```

writes `adapters/migrations/0002_the_numbering_rules_of_the_invoice_series.py` (the next number), with the message as
its docstring, formatted by ruff. Django sets up on empty databases in a temporary folder; the dev container's data
stays untouched. Read the file: Django does not see a rename (it drops and adds), and every `db_table`, index and
constraint must be there. `scripts/dev pytest tests/integration/test_django_program.py -k migrations` compares the
models with the migrations and fails on any difference; run it after every change of a model.

- **A migration that ran is never changed.** It may have run on a user's machine; a correction is a new migration.
- **A data migration:** `scripts/dev scripts/migrations.py new invoices "Default series" --empty`, then a
  `RunPython` that uses `apps.get_model("invoices", "NumberingRule")`, the historical model, never
  the module's code, and can run twice without harm. Initial rows that users then keep (a default series) come this
  way.
- **Changing a constraint** lets Django build the table anew; it holds the update lock, so it is safe (DAT-04).
- **Nothing to run by hand:** the start migrates after a backup, the core first, then the program; `manage
  showmigrations` shows the state.

## 3. The store

The port in `application/ports/`, the adapter `adapters/django_<thing>.py`. Django is imported inside the functions,
since `serve` imports the platform without Django.

```python
class DjangoNumberingRules:
    """The numbering rules in the table `numbering_rule`."""

    def get(self, series: str) -> NumberingRule | None:
        with translated(PROGRAM):
            row = _rows().filter(series=series).first()
        return None if row is None else _rule(row)

    def take_number(self, series: str, now: datetime) -> int:
        """The next number of the series, counted up in the same transaction."""
        number = 0
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                row = _rows().filter(series=series).first()
                if row is None:
                    raise SeriesNotFoundError("series_not_found", series=series)
                number = row.next_number
                _rows().filter(series=series).update(next_number=number + 1, changed=now)
        return number
```

A number that must have no gap, such as an invoice series, is the one case for a counted row: one row per series,
counted in the same short transaction as the record that takes the number. A count that only informs is kept in
memory and written in batches (DAT-11).

- **Every write** runs in `for attempt in retrying(PROGRAM): with translated(PROGRAM), attempt:`; the block is the
  whole transaction and runs again after a conflict, so it reads what it needs inside. A value leaves after the loop,
  or through `retried(work, PROGRAM)`. Never `return`, `break` or `yield` inside the block (DAT-11).
- **Every read** runs in `translated(PROGRAM)`, so that Django's errors become `DatabaseError` with the file's name.
- **Side effects** (a file, a notification, a call out) come after the loop or in `transaction.on_commit()`, never
  inside: they would happen once per try.
- **Domain objects out:** the store returns frozen dataclasses (`_rule(row)`), never a model or a `QuerySet`.
- **A state change that only one may win** is one conditional `UPDATE`:
  `_rows().filter(id=id, state="waiting").update(state="sending")` returns how many rows changed; 0 means another
  call won (`django_approvals.py`). Never read, check in Python, then write without the condition.
- **Upserts** with `bulk_create(..., update_conflicts=True, unique_fields=..., update_fields=...)`.
- **Many rows** in batches of a few hundred to a few thousand with `bulk_create`, each batch its own short
  transaction; never one row per transaction in a loop of thousands, never one transaction over minutes.
- **Versioned records** (several people change them, UI-18): a `version` column, and the update filters by the version
  read and raises it: `filter(pk=pk, version=read).update(..., version=read + 1)`; 0 rows → `ChangedMeanwhileError`.
- **No transaction across databases:** a use case that writes `program.sqlite` and the core commits the module's data
  first, then marks the core (DAT-03).

## 4. Queries SQLite likes

The same knowledge as for any relational database, applied to SQLite through Django's ORM:

- **Keyset paging, never offset.** `rows.filter(name__gt=after).order_by("name")[:limit]`; for a sort that is not
  unique, sort by it and the key, and compare both (`Q(at__lt=at) | Q(at=at, id__lt=id)`). An offset reads and throws
  away every row before the page. Lists answer `next` (CLI-06, `kernel/paging.py`).
- **An index per query path.** A composite index puts the columns compared with `=` first and the range or the sort
  last: `filter(owner=o, changed__gte=t).order_by("changed")` wants `(owner, changed)`. An index on `(a, b)` serves `a`
  alone, never `b` alone. Every index costs each write; no index nobody's query uses.
- **Keep the column bare in a filter.** `changed__date=day` wraps the column in a function and reads the whole table;
  `changed__gte=start, changed__lt=end` uses the index. The same for `Lower(...)`, `__icontains` and a leading `%`:
  a search over text is an FTS5 table, not `LIKE '%x%'`.
- **No query per row (N+1).** A loop that touches `row.other` or calls the store per item runs one query each. Inside
  one database: `select_related` (one-to-one, foreign key), `prefetch_related` (the many side). Across the two
  databases (a name in `program.sqlite`, the account in the core): collect the names, one query with `__in`, join in
  Python. An `__in` list stays below a few thousand values; more go in batches.
- **Only the columns needed:** `values_list(..., flat=True)` for one column, `only()` for a few; a count is
  `count()`, a check is `exists()`, never `len(list(...))`.
- **Short readers.** Never `QuerySet.iterator()` and never a cursor kept open while working on its rows: a reader that
  never ends keeps every old page of the database (DAT-11). Read a page, close it, work, read the next.
- **`NOT IN` with a NULL** matches nothing; use `~Q(...)` on a column without NULLs or `exists()`.
- **Raw SQL** only where the ORM cannot say it (an upsert that adds, a fair order, JSON functions, FTS5, PRAGMAs,
  DAT-14), through Django's connection with parameters, never with values formatted into the text.
- **Measure, don't guess:** `str(queryset.query)` shows the SQL, `EXPLAIN QUERY PLAN` on it in the dev container
  shows whether SQLite searches an index (`SEARCH ... USING INDEX`) or reads the table (`SCAN`).

## 5. The bound and the clean-up

Every table is bounded (DAT-17). Choose and record it when the table is added:

| The table holds | Bound | Entry in `tests/support/project_stores.py` |
| --- | --- | --- |
| one row per thing users keep (a rule, a series, a connection) | by its content | `PROJECT_FIXED["numbering_rule"] = "one row per invoice series an administrator made"` |
| one row per account | by the accounts, gone with the account | `PROJECT_FIXED`, and an `AccountCleanup` |
| rows that keep coming (runs, history, states of fetches) | a time and a number, settings or constants | `PROJECT_STORES` with the setting or constant, the clean-up method and where it is called (`wiring.py`) |

A clean-up is a method of the store (`forget_older(before)`, `cap(most)`), uses `older()` and `beyond()` from
`platform/orm.py` for tables with a running ID (they need a field `at` and never remove the newest row), runs in the
worker's upkeep (a count in `parts.cleanups` of `wiring.py`, like `_ended_approvals`) and is covered by a test. A limit users may change
is a setting of the module (`invoices.history_keep_days`, FMT-07).

## 6. Accounts and other modules

- **Account names:** a module that stores them registers an `AccountCleanup` in `parts.account_cleanups`
  (`ForgetAccountExclusions` is the reference): idempotent, clears or removes its references, a second run changes
  nothing. `del user` runs it after its own commit and keeps it due until it ran (DAT-03).
- **Another module's data:** never its tables. Through its public interface and a port, or a reference by key without
  a relation (ARC-04, `aquarium-architecture`).
- **Lists:** `dir <object>` reads one page by key; `export <object>` (`export_of(...)` right after it in the catalog)
  writes every row with the same filters (DAT-06).

## 7. Tests

| Test | Shows |
| --- | --- |
| `tests/fakes/<thing>.py` | an in-memory store with the same behavior, for the use cases' unit tests |
| `tests/contract/test_<thing>_store_contract.py` | the fake and the Django store pass the same tests (`params=["fake", "real"]`; `core_database(...)` from `tests/support/databases.py` sets up both files) |
| `tests/integration/test_django_program.py -k migrations` | models and migrations agree |
| `tests/structure/test_databases.py` | the app lies in `program.sqlite`, no relation crosses, no plain `atomic()`, account names have their cleanup |
| `tests/structure/test_internal_stores.py` | the table is bounded and its clean-up runs (its entry in `tests/support/project_stores.py`) |
| `tests/structure/test_transactions.py` | every write in `retrying()`, no open cursor, no `return` in a try |

The contract test covers what the use cases rely on: the page order, the errors (`…ExistsError`, `…NotFoundError`),
a conditional change that loses, the clean-up's limit, the account cleanup run twice.

---

# Skill: aquarium-frontend
> **When to use:** The Vue app of an Aquarium program and how its code is written: where a view goes, server state with Pinia Colada and the generated client, polling, changes with confirmation and versions, forms with useForm, interface state, the typed router, components and composables, TanStack tables and long lists, TypeScript, text keys, the islands' code, build and checks. Use when: working in `frontend/`, adding or changing a view, a form's logic, a table, a list, a dialog's logic, a composable, a route or a text key, wiring a new catalog command into the interface, or a frontend check fails. Not for: how it looks and is used: layout, styles, icons, colors, wording on screen, the design phase (aquarium-ui), the API and its commands (aquarium-backend), test levels and gates (aquarium-testing).
> **Files:** `SKILL.md`, `references/rules-web-app.md`, `references/guide-languages.md`, `references/guide-tables.md`, `references/guide-web-app.md`

> **File:** `.agents/skills/aquarium-frontend/SKILL.md`

# aquarium-frontend

How the one Vue app under `/app/` is written, and the code of the islands and of the Django pages' script. The app is
a client of the program's own HTTP API: everything it shows comes through the generated client, everything it changes
goes back through a catalog command, and the server decides (UI-05, UI-18).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. How a screen looks, the components' rules of use, the workbench and accessibility are
in `aquarium-ui`; the commands, the API and the jobs in `aquarium-backend`; the tools and their purposes in
`aquarium-stack` (STK-02, STK-04).

## 1. Where things are

| Place in `frontend/` | Holds | You add there |
| --- | --- | --- |
| `src/api/` | `generated.ts` (types, calls, Zod schemas, query `keys`, `commands`), `http.ts` (the one `fetch`), `base.ts` (`address()`) | nothing by hand; `scripts/dev scripts/generate_docs.py` writes `generated.ts` |
| `src/app/` | `main.ts`, `App.vue`, `router.ts`, the frame (`frame/`), the base views (`views/`), their composables (`jobs.ts`, `schedules.ts` …), `form.ts`, `feedback.ts`, `polling.ts`, `rights.ts`, `session.ts` | nothing: Aquarium Core's; a module's routes go to `src/project/routes.ts` |
| `src/project/routes.ts` | the project's views: `PROJECT_ROUTES`, their typed names `ProjectRouteMap`, the sidebar's `PROJECT_NAV` (a file of the project, QUA-14) | **every route of a business module** (§2) |
| `src/<module>/` | the part of a module of the program: its views, components and one composable file, like `src/connections/` | **every view of a business module** (§2) |
| `src/components/` | the template's own components on Tabler's parts (STK-02) | a component two modules need |
| `src/islands/`, `src/pages/` | the islands' own bundle (sign-in, setup, signed out); the script of the Django error and maintenance pages | rarely; never code of the app (dependency-cruiser) |
| one folder per building block | `two-factor/`, `dashboard/`, `panes/` … with a `Workbench*.vue` each | only inside the block, between its markers (BLK) |
| `src/styles/`, `src/workbench/` | Sass partials; the style guide | `aquarium-ui` |
| `tests/` | Vitest, mirroring `src/`; `server.ts` (MSW), `app/mount.ts` | a test file per view and composable |
| `build/`, `vite.config.ts` | Vite plugins of the build | rarely, with the build tests |

File names: components `PascalCase.vue`, everything else `kebab-case.ts`, a component's test `Name.test.ts` (a
structural test checks it). Imports are written out.

## 2. A function in the interface, step by step

A catalog command exists first (`aquarium-backend`); the generated client then already has its call, its input schema,
its result type, its query key and its catalog facts. What stays (`docs/architecture.md`, "A new function"):

1. **Place:** the view in `src/<module>/<Name>View.vue`; its logic that is no UI (formatting, derived states,
   permission checks on a record) as plain functions in `src/<module>/<module>.ts`, its reading in one composable
   there (`use<Module>List`, like `useJobList`). A button for an existing view goes into that view. A new folder
   gets its owner in `config/build/blocks.toml`, `[project]`: `frontend/src/<module>/**` and `frontend/tests/<module>/**`
   (BLK-03; a structural test fails without it).
2. **Route** in `src/project/routes.ts`, the project's file (never `router.ts`, which belongs to Aquarium Core): name
   and path in `ProjectRouteMap`, the route in `PROJECT_ROUTES` with `meta.title` (a text key), `meta.needs` (the
   command the role must grant) or `meta.admin`, `meta.area` below `/admin/` or `/account/`, and `meta.commands` with
   every command the view offers, so that the command palette leads there (UI-05); its entry in the sidebar in
   `PROJECT_NAV`.
3. **Reading** with `useQuery` over the generated call and its key, polled where the data changes (§3).
4. **Changing** through the generated call with confirmation, version and feedback (§3), a form with `useForm` (§4).
5. **States:** loading (`SkeletonLines`), empty (`EmptyState`), failed (`BAlert` with `problem()`), and the view's
   head `PageHeader` with its actions (STK-02). No view without all four.
6. **Texts** in `config/frontend/i18n/en.json` and every UI language, app-only texts under `vue.<view>.<name>` (§9).
7. **Tests** first, with the criterion IDs: Vitest for the view and the composable over MSW handlers, the browser
   test for the page (`aquarium-testing`), its address in `PROJECT_PAGES` of `tests/support/project_pages.py` (the CSP,
   axe and label checks reach only the pages listed there and in `APP_PATHS`); a new component also a workbench section (`aquarium-ui`, UI-12).
8. **Checks:** `scripts/dev scripts/vue.py check`, `scripts/dev scripts/vue.py related <file>`, then the gate of the
   step (§11).

## 3. Server state: read, poll, change

Server data lives only in Pinia Colada; the view never copies it into a `ref` (UI-08, STK-04).

```ts
const list = useQuery({
  key: computed(() => keys.dirInvoice(filter.value)),  // the generated key, with every input
  query: ({ signal }) => dirInvoice(filter.value, { signal }),
});
usePolling(list);                                       // only where the data changes while the view is open
const invoices = computed(() => list.data.value?.invoices ?? []);
```

- **Reading:** the key always holds every input of the call, the `signal` always goes to the call. A query that needs
  something first waits with `enabled: () => …`. A query several places share is a `defineQueryOptions` next to its
  composable (`sessionQuery`, `definitionQuery`).
- **Polling** with `usePolling(query)` (UI-02): it slows down while nothing changes, pauses in a hidden tab and asks at
  once when the tab comes back; the `ETag` makes an unchanged answer a `304` and the same object. Never `setInterval`,
  never a custom loop.
- **Changing:** call the generated function, then `readAgain(cache, ["api", "dir_invoice"], …)` for every reading call
  the change makes old (`useJobActions` names them in `AFFECTED`). The message goes through `useFeedback().notify()`,
  an error through `notify(problem(error, t), "danger")`; a change that can be taken back passes its `undo`.
- **Confirmation:** a command marked `confirm` or `reauthenticate` in the catalog runs through `runConfirmed(commands.x,
  {title, question, action, danger}, (flags) => x({...input, ...flags}), describe)`: dry run, preview, password, then
  the real call. Never a custom dialog, never `window.confirm`.
- **Versions:** a record the catalog marks `versioned` is changed with `{ ifMatch: record.version }`; `412` means it
  changed meanwhile: keep the input, offer to reload (`useForm` does it, `form.changed`). `429` carries `retryAfter`.
- **Jobs:** a `queued` command answers with `{ job }` (`JobQueued`); say that it started, link the job view
  (`{ name: "job", params: { job } }`) and let `useJobList` show its progress. Never wait in the view for its end.
- **Rights:** a button shows only when `may(grants, "newInvoice")` (`rights.ts`); the server checks again. Records
  that belong to someone are checked like `stoppable()` in `jobs.ts`.

Details, the full view as an example and the common mistakes: [guide-web-app.md](references/guide-web-app.md) §1–§3.

## 4. Forms

Every form uses `useForm(schema, initial, submit)` from `src/app/form.ts` with the generated input schema
(`newInvoiceInput`) on BootstrapVueNext fields: `form.values` for `v-model`, `form.state(name)` for `:state`,
`form.errors[name]` for the message, `form.failure` for what belongs to no field, `form.busy`, `form.changed` (412),
`form.send()` and `form.reset()`. The browser checks what the server checks; the server's `ErrorReport` lands on its
field by `argument`. Each field has a label with `for` and an id from `useId()`. Never a second validation, never a
hand-written schema (UI-08). A form that sends a dry run first follows `ScheduleForm.vue`. Guide §4.

## 5. Interface state, address and preferences

| Kind | Place |
| --- | --- |
| what the server holds | Pinia Colada (§3) |
| open panels, a selection, a dialog that many views reach | a Pinia setup store (`defineStore("name", () => …)`, like `useFeedback`) |
| a filter, a sort, a page, the open tab of a list | the address: `route.query`, changed with `router.replace` (like `JobsView`): a reload and a link keep it |
| state of one component | `ref`/`reactive` in that component |
| comfort of this device (a folded sidebar) | `useStorage` |
| a preference that follows the user (theme, language, columns) | a setting of scope `user` through `set … --user` (FMT-07) |

No program data in `localStorage`, `sessionStorage` or IndexedDB (STK-04).

## 6. Router

Routes are typed: every name with its path and parameters in `RouteNamedMap` (the project's in `ProjectRouteMap` of
`src/project/routes.ts`, which `router.ts` takes in), so `vue-tsc` checks every
`{ name, params }`. Navigate by name, never by a written path. The one guard (`beforeEach`) checks `meta.admin` and
`meta.needs` against the session; add none of your own. A view whose route has a parameter watches it
(`watch(() => route.params.invoice, …)` or a computed key): the router reuses the component between two values. Views
that are large and rare load on use (`component: () => import(…)`), like the API reference. Guide §5.

## 7. Components and composables

- `<script setup lang="ts">`, then `<template>`; no `<style>` (styles are Sass partials, UI-06); no Options API (it is
  switched off in the build).
- Props down, events up: `const props = defineProps<{…}>()` with `withDefaults` for defaults, `defineEmits<{ done:
  [report: InvoiceReport] }>()`, `defineModel` for a true two-way value. A prop is never changed.
- Derive with `computed`; watch only for side effects; a watcher that starts a call cancels the previous one.
- A composable is called at the top of `setup`, never after an `await`, in a callback or a condition; it returns the
  state and actions its users need and cleans up what it started (`onScopeDispose`).
- Plain functions for pure logic (formatting, permission checks, derived states): testable without Vue.
- Shared state of a subtree through `provide`/`inject` with a typed `InjectionKey` and a helper that fails when the
  provider is missing (`useTexts()`).
- A library instance (an editor, a chart) in a `shallowRef` or a plain variable, never in `reactive`.
- Heavy parts only some views need come with `defineAsyncComponent` (`CodeEditor`, charts).

The reasons, examples and the full list of Vue's pitfalls: guide §6–§7.

## 8. Tables and long lists

A table only to read stays a plain `<table class="table card-table table-vcenter">` in a `table-responsive` with
`v-scrollable`; an interactive one (sorting, selection, column choice) uses TanStack Table 9 with `useTable` and only
the features it registers (`src/workbench/sections/TableExample.vue`); a list from about 200 rows, and every log, uses
TanStack Virtual. Sorting and filtering happen in the browser only when the whole list is loaded (`next` is `null`);
otherwise the server sorts and filters, and the inputs go into the call and its key (STK-02). How:
[guide-tables.md](references/guide-tables.md).

## 9. Texts

Every word on screen comes from `useTexts()`: `t(key, params)`, `format(value)` for numbers and dates (UI-15). App-only
texts are `vue.<view>.<name>`; a text the CLI shows too keeps the CLI's key (`schedules.created`). A written-out key
is checked by a structural test; a key built at run time (`` t(`jobs.state.${state}`) ``) is not, so keep such
families small, typed from a union, and test that each member has its text. Plural forms in ICU notation, the number
passed as a number. The names of Aquarium's parts are never translated (UI-15).

## 10. TypeScript

Strict, with `noUncheckedIndexedAccess`; type coverage at least 99% (`npm run types`). Types come from
`generated.ts` (`type Invoice = InvoiceList["invoices"][number]`), never written again by hand. Narrow with checks,
`in`, `instanceof` and discriminated unions; `unknown` at the edges. No `any`, no `as unknown as`, no `@ts-ignore`, no
`!` without a comment that names the invariant; an exception names its reason and is the narrowest possible. Guide §8.

## 11. Commands and checks

All in the dev container through `scripts/dev`:

| Command | Does |
| --- | --- |
| `scripts/vue.py dev` | Vite's dev server with hot reload in front of `serve`, one origin (UI-10) |
| `scripts/vue.py build` | the build exactly as in the image; needed for the browser tests |
| `scripts/vue.py check` | ESLint, stylelint, `vue-tsc`, type coverage, knip, dependency-cruiser |
| `scripts/vue.py related <file>` | the Vitest tests that import a file |
| `scripts/vue.py test` | all Vitest tests with coverage |
| `scripts/vue.py mutation <file>` | Stryker on one module |
| `scripts/vue.py treemap` | `frontend/reports/treemap.html`: what each built file holds |
| `scripts/generate_docs.py` | the generated client after a catalog change |

Never Vitest by hand from the project root (it writes `node_modules/` there); never `npx` for a tool that is not in
`frontend/node_modules`. A package is added only with `npm install --save-exact` in the dev container after
`aquarium-stack` allowed it (STK-06).

## 12. Rules of this area

| Rule | In one sentence |
| --- | --- |
| UI-01 | Every program has the web interface, the CLI and the HTTP API; access from outside is the block `external-access` |
| UI-05 | The program interface is one Vue app under `/app/`, talking to the server only through the HTTP API |
| UI-08 | Server state in Pinia Colada, interface state in Pinia, preferences on the server, forms with `useForm` |
| UI-09 | Vue 3 with `<script setup lang="ts">`, typed routes, VueUse `core`, the frontend checks and tests |
| UI-10 | Node only in the build, npm from the lock file, hashed files, compressed copies, the dev server |
| UI-15 | Every visible text from the i18n JSON files; UI languages are a mandatory item |

All in [rules-web-app.md](references/rules-web-app.md). Close by: UI-02 polling, UI-03 islands, UI-18 API (in
`aquarium-backend`); UI-06, UI-07, UI-11–UI-14 (in `aquarium-ui`); STK-02, STK-04 (in `aquarium-stack`); SEC-08 the
CSP (in `aquarium-security`).

## 13. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `fetch`, axios, VueUse `useFetch`, a `ref` filled in `onMounted` | the generated call inside `useQuery` (UI-08) |
| TanStack Query names: `queryKey`, `queryFn`, `useQueryClient` | Pinia Colada: `key`, `query`, `useQueryCache`, `invalidateQueries({ key })`, keys from `keys` |
| a written address `"/api/v1/…"`, `"/app/…"` | the generated call, `router.push({ name })`, `address()`; ESLint refuses written addresses (SEC-07) |
| `setInterval` that reloads, WebSockets, Server-Sent Events | `usePolling` (UI-02) |
| `window.confirm`, a custom modal before deleting | `runConfirmed` with the dry run (UI-07) |
| vee-validate, FormKit, a Zod schema written by hand | `useForm` with the generated schema (UI-08) |
| vue-i18n `$t`, a word in the template | `useTexts().t` and a key in every language (UI-15) |
| Vuex, an option store, `createGlobalState` | a Pinia setup store, only for interface state |
| `<style scoped>`, inline colors, `:style` for the look | Sass partials and tokens; `:style` only for computed geometry (UI-06) |
| `v-html`, Markdown rendered to HTML | interpolation only (SEC-08) |
| Options API, `this`, mixins | `<script setup>`; the build switches the Options API off |
| reactive props destructure (`const { title } = defineProps()`) | `const props = defineProps()` and `withDefaults`, as the template's components do (ARC-08) |
| `next()` in a navigation guard | the one guard of `router.ts`; a guard returns its answer |
| Vue Router 4 `unplugin-vue-router` / `vue-router/auto` | Vue Router 5 built-in typed routes via `declare module "vue-router" { interface TypesConfig { RouteNamedMap: { … } } }` in `src/app/router.ts` (UI-09); a module's names in `ProjectRouteMap` of `src/project/routes.ts`, which `router.ts` adds |
| Zod 3: `error.errors`, `z.ZodIssue`/`issue.type`, `z.ZodObject<any>`, default JIT | Zod 4: `z.config({ jitless: true })` (required by the strict CSP, set in `generated.ts`), `error.issues`, `z.core.$ZodIssue` with `issue.origin`, plain `z.ZodObject` |
| TanStack Table 8: `useVueTable`, `getCoreRowModel()`, `getSortedRowModel()`, `sortingFn`, `table.getState()`, `onStateChange`, pinning `left`/`right`, `<FlexRender :render :props>` | Table 9: `useTable` with `tableFeatures({…})`, `create*RowModel()` slots, `sortFn`, `table.atoms.<slice>.get()`, one callback per slice, `start`/`end`, `<FlexRender :cell>` |
| `.eslintrc`, `rollupOptions.output.manualChunks` | `eslint.config.js` (flat), `rolldownOptions.output.codeSplitting.groups` (Vite 8) |
| an icon set from a CDN, a font service | `@lucide/vue`, self-hosted fonts (STK-02) |
| a spinner while a page loads | `SkeletonLines` (STK-02) |

## 14. Never

- Data from the server copied into a `ref`, a store or the browser's storage.
- A call without the generated client, a written address, a `fetch` outside `src/api/http.ts`.
- A change without reading the affected queries again, without feedback, or a queued command awaited in the view.
- A text, a format or a plural written in code.
- A tool outside the purpose table, a second way for a purpose of the package (STK-05).
- A library that changes DOM Vue renders, outside the two wrappers STK-04 names.
- Code of the app in an island or in the pages' script; a block that imports another block.
- `any`, `@ts-ignore`, an `eslint-disable` to get past a check.

## 15. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-web-app.md](references/rules-web-app.md) | every change in `frontend/`, the UI language question: the binding rules |
| [references/guide-web-app.md](references/guide-web-app.md) | writing a view, a form, a composable, a route, a store; reading or changing server data; TypeScript questions; a Vue pitfall |
| [references/guide-tables.md](references/guide-tables.md) | an interactive table, sorting, filtering, selection, paging, a long list or a log view |
| [references/guide-languages.md](references/guide-languages.md) | a language besides English and German, for the interface or the documents: in the setup step or later |

> **File:** `.agents/skills/aquarium-frontend/references/rules-web-app.md`

# The web app (UI)

The interfaces every program has, the one Vue app, its state, data and forms, how Vue is written, the frontend build and supply chain, and the texts in every UI language. The tools and their rules of use are in `aquarium-stack` (STK-02). Load this file whenever the web interface is planned, built or changed, and for the UI language question.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## UI-01 Every program: web interface, CLI and HTTP API; access from outside as a block

**Rule.** Every Aquarium program has a web interface (Django with a Vue app), the CLI (CLI-01) and the HTTP API
(UI-18), which the Vue app calls with its session. Whether other programs reach it from outside is the user's choice
(`external_access`, PLN-05): the external API with a bearer token (UI-18), the MCP server (MCP-01) and the API
reference come together as the block `external-access` (BLK-02), or none of them. There are no CLI-only programs; an
existing CLI-only program gets a web interface when it is converted (CNV), and the agent says so at the start. Domain
and use cases are the same behind every interface.

**Why.** Users of self-hosted programs expect to open them in the browser; scripts and agents use the API and MCP
when the user lets them in. One fixed set of interfaces means one tested way to build, run and secure every program;
one block for everything that comes from outside means one door the user opens or keeps shut.

**Rejected alternatives.** "A web interface only on request": two kinds of programs with two sets of rules, and most
programs grow a browser interface later anyway. "FastAPI or Flask for small programs": a second framework next to
Django (STK-07). "Access from outside in every program": a sign-in for other programs that most programs never use is
still a door to secure. "The external API, MCP and the reference each on its own": an agent over MCP and a script
over the API are the same access from outside, signed in the same way.

---

## UI-05 The program interface is one Vue app

**Rule.** The whole program interface is one Vue app under `/app/`: status, jobs, schedules, backups, the
administration, the signed-in user's account, "About" and, in development mode, the workbench (UI-12). The sidebar holds
the program's own views first and below them one entry "System", which unfolds to the views of the frame: status,
jobs, schedules, backups, the settings and the administration; it unfolds by itself while one of them is shown. The
administration is one entry there: its view shows a tile per view below `/app/admin/` (users, roles, audit log,
events, metrics, and with the block `external-access` the accesses of all users and the API reference), and each of
them leads back to the tiles. The app offers only what the account's role grants (UI-04): the session names the
granted commands, a view opens when the role grants the command it needs (the backups `dir backup`, the audit log `dir
audit`), the management of accounts, roles and settings only to administrators, and the administration's entry appears
once one of its tiles opens. The profile and "About" are in the account menu; with the block `external-access` the
profile has the page "Accesses" with the user's accesses. "About" has the banner as
its head (CLI-05), for the eyes only. It talks to the server only through the HTTP API (UI-18). Django serves the same
`index.html` for every address below `/app/`; Vue Router with typed routes takes over. The page carries no data: the app
reads the account, the program and the mode first (`GET /api/v1/session`) and the texts (UI-15), and shows placeholders
until both are there. The session is Django's cookie (HttpOnly, SameSite=Lax); every changing call sends the CSRF token
as a header; `401` leads to the page signed out with its reason and `next` (UI-03), `412` shows "changed in the
meantime, reload", `429` shows the waiting time. While a call cannot reach the program, the app says "no connection,
reconnecting", asks `/health` until it answers and then loads its data again, without reloading the page; when the
polled session reports another program version, it offers "new version, reload" and never reloads by itself. The tabs of
one browser keep step over a `BroadcastChannel`: signing out in one signs out the others at once, and a changed
preference makes them read the session and the texts again; without the channel the polling does it. The icon
(`config/frontend/icon.svg`), the same with a red dot (`/icon-alert.svg`, the tab's icon after a failed job of the
account), and with the block `installable-app` the manifest, its icons and the service worker at `/app/sw.js`, are
public like `/health`: they hold nothing but the program's name and look. The base and the building blocks of the
interface are in STK-02.

**Why.** One interface technique for the whole program: every screen is built the same way, with the same state
rules, the same components and the same tests.

**Rejected alternatives.** "Server-rendered pages with Vue islands where needed": two ways to build a screen, and the
line between them moves with every requirement. "A second app for administration": the same components twice.

---

## UI-08 State, data and forms

**Rule.**

- **Server state** comes only from Pinia Colada queries and mutations over the generated client (UI-18): caching,
  merging identical requests, refreshing after a change, and polling (UI-02). No hand-written `fetch`.
- **Interface state** (open panels, selections) lives in Pinia stores; **device comfort** (a folded sidebar) in
  `useStorage`; **user preferences** that should follow the user (theme, language, table columns) are stored on the
  server through the API: settings of scope `user` (FMT-07), changed with `set … --user`; the layout of a dashboard is
  a document of the account (`edit layout`, DAT-07), which travels with its preferences.
  The server answers each signed-in account in its own language: pages, messages and texts.
- **Forms** use the program's own composable `useForm` on BootstrapVueNext fields: values, validation with the Zod
  schemas the generator writes from the catalog, field errors, and server errors mapped from `ErrorReport` to their
  fields. The server stays authoritative.
- Changing calls send `If-Match` with the version of the record; on `412` the form keeps the user's input and offers
  to reload.

**Why.** Every kind of state has one place, so no screen keeps its own copy of server data that drifts. Schemas
generated from the catalog mean the browser checks exactly what the server checks.

**Rejected alternatives.** "Pinia for everything": server data would be cached by hand in every store. "vee-validate
or FormKit": they duplicate `useForm` and lag behind the Zod version (STK-07). "Hand-written validation rules in the
browser": a second source next to the catalog.

---

## UI-09 How Vue is written

**Rule.**

- Vue 3 with Vite and TypeScript, single-file components, Composition API with `<script setup lang="ts">` only.
- Precompiled templates: no `unsafe-eval`, the CSP stays `'self'`.
- Vue Router with typed routes; route names are checked by `vue-tsc`.
- VueUse `core` for browser behavior (keyboard, clipboard, visibility, media queries, title); `integrations` only for
  `useSortable` and what BootstrapVueNext needs. `useFetch`, `useAxios` and `useEventSource` are never used.
- The rules of STK-04 apply: native first, the DOM belongs to Vue, fixed places for state, reduced motion.
- Checks: ESLint with `eslint-plugin-vue`, `typescript-eslint`, `eslint-plugin-vuejs-accessibility` and
  `eslint-plugin-regexp`, `vue-tsc`, and stylelint for the Sass partials; Biome for JS, CSS and JSON and for
  formatting TypeScript; type coverage, knip and dependency-cruiser (QUA-16). On the dev server,
  `vite-plugin-checker` shows what `vue-tsc` and ESLint find while the files change.
- Tests: Vitest for components and composables, with the API mocked only through MSW handlers typed from the
  generated types, with coverage (QUA-10), `fast-check` for the functions that read or format (QUA-12) and Stryker
  for the changed TypeScript modules (QUA-11), the last two by the user's choice for the project's own code; a
  warning or an error on the console fails the test that caused it.
  Playwright for the interface: every page under the real CSP, `axe-core` through the tests' own helper
  (`tests/support/browsing.py`, UI-14), contrast and focus measured in pixels, and screenshots against reference images per
  architecture, compared with Pillow (`tests/browser/screenshots/<architecture>/`; `--update-screenshots` writes them
  anew after a change that is meant, and a missing one is written and fails once, to be looked at).
- Imports are written out; no automatic imports.

**Why.** One way to write components keeps screens written by different sessions alike. Explicit imports keep the code
searchable and reviewable.

**Rejected alternatives.** "Options API or mixed styles": two patterns for the same thing (ARC-08). "Runtime template
compilation": needs `unsafe-eval` in the CSP. "Automatic imports": hidden dependencies and generated declaration files.

---

## UI-10 Frontend build and supply chain

**Rule.** Node.js (build and development only, never in the final image) comes from its vendor with SHA-256, and the
npm packages come from the npm registry exactly as `frontend/package-lock.json` names them, with their integrity
checksums (`npm ci` in the `fetch` stage, CTR-05), after the waiting time of 5 days (`min-release-age`) and without
running package scripts. The build is its own Dockerfile stage without network; only the built static files go into the
final image.

- Built files have a content hash in their names and are listed in Vite's manifest; Django reads the manifest for
  the app's page, the stylesheet and `icons.svg`. WhiteNoise serves hashed files with
  `Cache-Control: max-age=315360000, public, immutable`; the browser's cache never keeps the app's page (`no-store`,
  SEC-08), only the service worker of the block `installable-app` keeps it as the app's shell (UI-05).
- The build writes a Brotli and a gzip copy beside each built file, and beside each file of `static/vendor/`, where
  the copy is at least 5% smaller; WhiteNoise sends Brotli, else gzip, as the browser accepts, and never compresses
  per request.
- No `data:` address in a built stylesheet: the build writes every image of one into a file of its own (SEC-08).
- In development, `scripts/vue.py dev` starts Vite's dev server with hot reload and a proxy to Django, so cookie, CSRF
  and paths work as in production on one origin; ports only on `127.0.0.1`. The CSP is loosened for the dev server
  only in development mode. To see the result exactly as in the image, `scripts/vue.py build`.
- The license audit covers every npm package, including transitive ones, and lists them in
  `THIRD_PARTY_NOTICES.md`; NOTICE files of Apache-2.0 packages go into the image's license collection (LIC-05).

**Why.** The npm ecosystem is the largest supply-chain risk in web development. Offline installs from verified
archives make the build reproducible; hashed names let browsers cache for good and still get every update.

**Rejected alternatives.** "`npm install` in the build": the result depends on the registry on build day. "Fixed file
names": browsers either check again and again or keep old files after an update. "A rebuild on every change instead of
the dev server": slow, and a second way to develop the interface.

---

## UI-15 All user-visible text from i18n JSON; UI languages are mandatory

**Rule.** Every text a user sees (CLI messages, Django pages, the Vue app, notifications, error messages) comes from
the i18n JSON files in `config/frontend/i18n/`. The Vue app loads them once at start through `GET /api/v1/texts` and
uses its own small `t()` with the same placeholder syntax (`{name}`); numbers, dates and plurals are formatted with the
browser's `Intl`. A word counted by a number takes the form of that number in ICU's notation, in the CLI and the Vue
app alike: `{files, plural, one {# file} other {# files}}`, `#` for the number, `=0` and the like for an exact number,
`other` always; several numbers in one text each choose their own form, and the caller passes the number itself, never
a formatted string. Never a word in both forms such as `file(s)`; a structural test checks every plural block and
these forms. The texts under `offline` go into the build instead, in every UI language: the app
says with them that the program cannot be reached, when the API cannot deliver texts either; it takes the language of
the texts it loaded last. A structural test checks that every key used in `frontend/src` exists in every UI language.
The only exception are Swagger UI's own labels on the API page (UI-18). The UI
languages (`ui_languages`) are a mandatory item that only the user answers (PLN-05): English always and first,
German ready as a second language if the user wants it, and any other language Django knows, which the project adds
itself; without German the setup step removes `config/frontend/i18n/de.json` and the tests that switch to German
(SET-11). A language besides English and German is wired by the setup step like German: its texts file as a copy of
the English one, which a step of the plan translates, the type `Language`, the choice of `ui.language` and its entry in
`config/build/blocks.toml`; a structural test checks that every language is in each of these places
([guide-languages.md](guide-languages.md)). Command
descriptions in `--help --json` are always in English plus the UI languages (CLI-06). Django's built-in translations
stay gettext (FMT-13). A new `ui.language` applies at once in every process, wherever it was set: each one reads the
stored settings again when their version changed (FMT-07, ARC-01).

The names of Aquarium's parts are never translated: in every language a text says Steward, Watcher, Regulator (the
capacity regulator, the memory regulator), Halo with the blade cache and the rack cache, the gateways, Sanctum, The
Glass Wall, The Aquarium Principles, Aquarium Core, Aquarium CLI, Deputy and the names of the variant's own processes. A
German sentence writes them by its own rules (capitalized, declined: „des Watchers“), compounds with a hyphen
(„Web-Steward“); everyday words stay German. So the interface, the CLI, the logs and the docs name each part the same,
and a name from the screen is found in the docs.


**Why.** Texts in code cannot be translated or corrected without a code change, and they drift between interfaces. One
source for every interface keeps the wording identical.

**Rejected alternatives.** "vue-i18n": a second translation system next to the JSON files (STK-07). "gettext for
everything": a second format next to JSON. "English by default": the program may be meant for people who do not read
English. "English and German only": a program for people of another language could not speak to them.

> **File:** `.agents/skills/aquarium-frontend/references/guide-languages.md`

# Guide: adding a language

How a program gets a language beyond the two that ship ready, for its interface (`ui_languages`, UI-15) or for its
documents (`doc_languages`, DOC-06). This guide is not a rule set: UI-15 and DOC-06 decide, the guide shows how. English
is always there; German ships ready as the second option; every other language the project adds itself, in the setup
step or later. The template's German is the model for every part named here.

## 1. Which languages

Any language that Django knows, by its code: `fr`, `es`, `pt-br`, `zh-hans` (the list is `django.conf.locale.LANG_INFO`
in the dev container). Django brings the translations of its own texts and the number formats of each, so the program
can speak it. Say before the user decides:

- **The texts are translated once, in a step of the plan.** The interface has more than two thousand texts; the agent
  translates them, and the user reads the result where they can.
- **A right-to-left language** (Arabic, Hebrew, Persian) needs more than texts: the template's interface is built left
  to right, so the direction (`dir="rtl"` and the right-to-left stylesheets of Tabler and Bootstrap) becomes a milestone
  of its own.
- **Another script** (Cyrillic, Greek, Chinese, Japanese, Korean) needs the font subsets for it (`aquarium-ui`,
  guide-design.md, the fonts).

## 2. An interface language in the setup step

`scripts/setup apply` with `--ui-languages en,fr` (or `ui_languages` in the plan) wires the language like German:

| Place | What the setup writes |
| --- | --- |
| `config/frontend/i18n/fr.json` | a copy of `en.json`, to translate |
| every file in `config/frontend/i18n/` | the language's name in itself under `vue.account.languages.fr` (`Français`) |
| `src/app/kernel/settings.py` | `"fr"` in the type `Language`, between the markers `aquarium:begin language <code>` and `aquarium:end language <code>` |
| `config/settings/settings.xml` | `<choice>fr</choice>` of `ui.language`, marked the same way |
| `config/build/blocks.toml` | `[language.fr]` with its file and its text, so that `scripts/prune --without-language fr` can take it out again |
| `pyproject.toml` | the file in `[tool.typos.files] extend-exclude`, marked `# aquarium:language <code>`: the spelling check knows English words only |

The plan has the step that translates it, in M1 right after the setup step, and names the file
(`config/frontend/i18n/fr.json`); `scripts/setup check --plan` refuses a plan without it (PLN-05). After the setup,
`scripts/generate_docs.py` writes the new choice into `docs/openapi.json` and `frontend/src/api/generated.ts`.

## 3. Translating the texts

- **Every key, the same placeholders.** The structural tests compare each file with English: the keys and the
  placeholders (`{name}`). A plural block takes the categories of the language (`one`, `few`, `many`, `other` in
  Polish), `other` always, as the tests check. The interface picks the category by the browser's plural rules; the CLI
  (`src/app/platform/i18n.py`) knows only `=N`, `one` (exactly 1) and `other`, so in a language with more categories
  the CLI shows `other` for every number but 1: write `other` so that it still reads acceptably for those numbers, or
  give the texts the CLI prints an exact form (`=2`) where it matters.
- **`export.decimal_mark`** is the language's decimal mark: `,` for a language that writes `3,5`. The CSV export then
  separates the cells with semicolons, as spreadsheets of that language expect (FMT-08).
- **The names of Aquarium's parts stay** (UI-15): Steward, Watcher, Halo, Aquarium Core; the language's grammar applies
  to them.
- **One form of address** throughout, the one the user chooses.
- **`program.description`** is the one-line description in the language.

## 4. Optional parts

Both fall back to English when the language has none; each is a package to add with the user's consent (STK-08):

- **Demo data of the workbench** (UI-12): Faker's locale in `frontend/src/workbench/demo.ts`, between markers like
  German's (`@faker-js/faker/locale/fr`).
- **Password strength** (SEC-09): a zxcvbn dictionary of the language in `frontend/src/components/password.ts`
  (`@zxcvbn-ts/language-fr`, where one exists), its package in `npm` of `[language.fr]`.

## 5. A documentation language

`--doc-languages en,fr` gives `config/build/doc_headings.toml` a table `[fr]`: the language's name as `part`, the
English headings to translate (the frame of DOC-03, the sections the tests look for, the word for a planned function).
The agent writes them in the language first, then each document's part (`aquarium-documentation`, guide-writing.md §5).
The glossary (DOC-07) gets a column for the language.

## 6. A language added later

The same places by hand, in a step of their own: the six rows of §2 (copy `en.json`, mark each place like German),
`config/build/doc_headings.toml` for a documentation language, then `scripts/generate_docs.py` and the structural
tests (`tests/structure/test_texts.py`: `test_every_language_is_wired_everywhere`). The step changes Aquarium Core's
files; its tests run with it (QUA-14).

> **File:** `.agents/skills/aquarium-frontend/references/guide-tables.md`

# Guide: tables and long lists

How lists and tables of the Vue app are built with TanStack Table 9 and TanStack Virtual. This guide is not a rule set:
STK-02 decides which tool serves which list, the guide shows how. References in the code:
`src/workbench/sections/TableExample.vue` (sorting), `src/workbench/sections/VirtualExample.vue` and
`src/logview/LogView.vue` (virtual rows), the list of components in `src/app/views/AboutView.vue`.

## 1. Which kind of list

| The list | Build it as |
| --- | --- |
| rows only to read, in the server's order | a plain `<table>` (`JobsView`, `BackupsView`) |
| the user sorts by a column, chooses columns, selects rows, groups or expands | TanStack Table with the features it uses |
| from about 200 rows, or a log | TanStack Virtual, alone or under TanStack Table |
| a few records with many facts each | cards in a list (`SchedulesView`) |
| an order the user decides | `SortableList` of the block `sortable` (`aquarium-ui`) |

Every table sits in `<div v-scrollable class="table-responsive">` inside a card, with `class="table card-table
table-vcenter"`, a `<caption class="visually-hidden">` and `scope="col"` on every head cell. An empty list shows
`EmptyState` instead of the table, never an empty table body.

## 2. An interactive table

```ts
const features = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: { alphanumeric: sortFn_alphanumeric, datetime: sortFn_datetime },
});
const column = createColumnHelper<typeof features, Invoice>();
const columns = column.columns([
  column.accessor("number", { header: () => t("vue.invoices.number"), sortFn: "alphanumeric" }),
  column.accessor("due", {
    header: () => t("vue.invoices.due"),
    sortFn: "datetime",
    cell: (info) => format(new Date(info.getValue())),
  }),
]);
const table = useTable({
  features,
  columns,
  data: invoices,                      // the computed over the query, never invoices.value
  getRowId: (row) => row.number,       // the record's ID, never the index
});
```

- **Register only what the table uses.** Each feature brings its API, its state and its code; a missing method means
  a missing feature, never a cast. A feature that needs another comes after it in the same `tableFeatures()` call
  (`columnSizingFeature` before `columnResizingFeature`, `columnFilteringFeature` before `globalFilteringFeature`). The
  row model of a feature is its `create*RowModel()` slot; comparators and filters are slots too (`sortFns`,
  `filterFns`), each imported singly.
- **Stable inputs.** `features` and `columns` are built once in `setup`; `data` is a `computed` or a ref. An array
  made anew on every render (an inline `.filter()`, a `?? []` inside the options) makes the table compute its models
  again and again. Use one constant empty array for the fallback.
- **Heads follow the language:** `header: () => t(…)` as a function, so a change of language shows at once.
- **Cells** format with `format()` and `t()`; a cell that needs a component renders it through `FlexRender`. Call the
  methods on their object (`row.getValue("due")`); a method taken out of its object loses it.
- **`getRowId`** from the record's ID. The polled list is a new array after every change; with index IDs a selection
  or an expanded row would move to another record when one row comes or goes.
- **Render** `table.getHeaderGroups()` and `table.getRowModel().rows` with `<FlexRender :header="header" />` and
  `<FlexRender :cell="cell" />`; `row.getAllCells()` without the column visibility feature,
  `row.getVisibleCells()` with it.

**A sortable head** is a button inside the `<th>`, which carries `aria-sort` (`ascending`, `descending`, `none`), with
an arrow icon `aria-hidden="true"`; the button's text is the head itself (`TableExample.vue`).

**Reading table state** happens where Vue tracks it: in the template, a `computed` or a watcher
(`computed(() => table.atoms.sorting.get())`). A value read once at the top of `setup` never changes.

**State the address should keep** (the sort of a list a link should reproduce) is owned outside the table: the value
from `route.query` in `state`, and the matching `onSortingChange` that resolves the updater and writes the address:

```ts
const sorting = computed<SortingState>(() => sortingFrom(route.query.sort));
const table = useTable({
  features,
  columns,
  data: invoices,
  state: computed(() => ({ sorting: sorting.value })),     // the computed, never .value
  onSortingChange: (next) => {
    const value = typeof next === "function" ? next(sorting.value) : next;
    void router.replace({ query: { ...route.query, sort: sortText(value) } });
  },
});
```

One owner per piece of state: the table itself (default), or `state` with its callback, never both halves missing.

## 3. In the browser or on the server

The table may sort, filter and page in the browser only when it has the **whole** list: the answer's `next` is `null`.
A list that can grow past one page (the default is 100, the most 1000) is sorted, filtered and searched by the server:

- The `dir` command takes the filter and the order as arguments (`--status`, `--sort`, `--reverse`, `--since`,
  `--until`, CLI-06); a missing one is added to the command (`aquarium-backend`), not computed in the browser.
- The view keeps the choice in the address, puts it into the call's input and so into the query's key (guide-web-app
  §2), and passes the answer to the table with `manualSorting: true` (and `manualFiltering`, `manualPagination` for
  what the server does). These flags only tell the table not to do it itself; they ask the server for nothing.
- Pages come by cursor: offer "more" (a higher `limit`) or the next page by `after`. There is no page count, so no
  "page 3 of 12".
- Fuse.js searches only small lists already loaded (STK-02); a search in the program's data is a server argument.

Sorting only the loaded page of a longer list shows a wrong order as if it were right: never.

## 4. Selection and actions on rows

- Selection needs `rowSelectionFeature` and `getRowId`. Each row's checkbox has a label that names the row (visually
  hidden where the row says it); the head's checkbox selects the rows in view and shows "some" as indeterminate.
- The number of selected rows and the actions for them stand above the table; actions offer only what the role grants
  (`may()`).
- An action on several rows needs a command that takes several records; plan it in the catalog (`aquarium-backend`)
  rather than a loop of single calls in the browser, which can stop halfway. It is confirmed once, with every record
  it touches in the dry run's preview.
- After the action, read the list again and drop selected IDs that are gone.

## 5. Long lists with TanStack Virtual

```ts
const scroller = ref<HTMLElement | null>(null);
const virtualizer = useVirtualizer(
  computed(() => ({
    count: rows.value.length,
    getScrollElement: () => scroller.value,
    estimateSize: () => ROW,
    getItemKey: (index) => rows.value[index]?.id ?? index,
    overscan: 10,
  })),
);
```

- The options are a `computed`, so the count follows the data; a plain object would keep the first count.
- Under a table, the rows are the table's final rows (`table.getRowModel().rows`), never the raw data, so sorting and
  filtering show.
- Virtual measures; the layout is ours: a scroll box of fixed height (a class in the module's Sass partial), a spacer
  with `:style="{ height: `${virtualizer.getTotalSize()}px` }"`, each row positioned with
  `:style="{ transform: `translateY(${item.start}px)` }"`. These two geometry bindings are the use `:style` is for.
- The scroll box takes the focus (`tabindex="0"`) and names its content (`role="list"` with `aria-label`, rows
  `role="listitem"`), so it scrolls with the keyboard and a screen reader knows what it is.
- Rows of different heights are measured (`measureElement`), as the page "About" does.
- A log view is `LogView` (ansi_up inside TanStack Virtual); never a second log component.
- Reading more while scrolling asks only when the last rows come into view, `next` is not `null` and no read is on
  its way.

## 6. Testing a table

Vitest mounts the view with MSW answers from the generated types and checks what the user sees: the rows in their
order after a click on a head, `aria-sort` on the head, the empty state, the selection count, the call with the
server's sort when the list has more pages. A virtual list is tested in the browser test, where real heights exist;
jsdom has no layout (`aquarium-testing`).

> **File:** `.agents/skills/aquarium-frontend/references/guide-web-app.md`

# Guide: writing the Vue app well

How the work of `aquarium-frontend` is done well. This guide is not a rule set: the UI rules decide, the guide shows
how. The template's own code is the reference for every pattern here (ARC-08); when this guide and the code seem to
differ, the code is right and the guide is reported in the standards feedback.

The examples use a made-up module `invoices` with the catalog commands `dir invoice`, `type invoice`,
`new invoice`, `edit invoice` (versioned), `del invoice` (confirm) and `send invoice` (queued). Their calls, inputs,
results and keys are what `scripts/generate_docs.py` writes into `src/api/generated.ts`.

## 1. A view from top to bottom

```vue
<script setup lang="ts">
// The invoices of the program (F-INVOICE-01): newest first, polled, with new, change and delete where the role
// grants them. Changes send the version they were read at (UI-08).
import { FileText } from "@lucide/vue";
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed, ref } from "vue";
import { commands, delInvoice, dirInvoice, exportInvoice, keys } from "../api/generated";
import PageHeader from "../app/frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { readAgain, usePolling } from "../app/polling";
import { grantsOf, may } from "../app/rights";
import { sessionQuery, useTexts } from "../app/session";
import EmptyState from "../components/EmptyState.vue";
import SkeletonLines from "../components/SkeletonLines.vue";
import ExportButton from "../transfer/ExportButton.vue";
import InvoiceForm from "./InvoiceForm.vue";
import type { Invoice } from "./invoices";

const { t, format } = useTexts();
const feedback = useFeedback();
const cache = useQueryCache();
const session = useQuery(sessionQuery);
const grants = computed(() => grantsOf(session.data.value?.account));
const list = useQuery({
  key: computed(() => keys.dirInvoice()),
  query: ({ signal }) => dirInvoice({}, { signal }),
});
usePolling(list);
const invoices = computed(() => list.data.value?.invoices ?? []);
const editing = ref<Invoice | "new" | null>(null);
const busy = ref(false);

async function remove(invoice: Invoice): Promise<void> {
  busy.value = true;
  try {
    const done = await runConfirmed(
      commands.delInvoice,
      {
        title: t("vue.invoices.delete_title"),
        question: t("vue.invoices.delete_question", { number: invoice.number }),
        action: t("vue.invoices.delete"),
        danger: true,
      },
      (flags) => delInvoice({ number: invoice.number, ...flags }, { ifMatch: invoice.version }),
    );
    if (done !== null) {
      feedback.notify(t("invoices.deleted", { number: invoice.number }));
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await readAgain(cache, ["api", "dir_invoice"]);
  }
}
</script>

<template>
  <PageHeader :title="t('vue.invoices.title')">
    <template #actions>
      <ExportButton :export="exportInvoice" />
      <BButton v-if="may(grants, 'newInvoice')" variant="primary" @click="editing = 'new'">
        {{ t("vue.invoices.new") }}
      </BButton>
    </template>
  </PageHeader>
  <InvoiceForm v-if="editing !== null" :invoice="editing === 'new' ? undefined : editing" @done="editing = null" />
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.invoices.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[8, 6, 7]" />
  <div v-else class="card">
    <EmptyState v-if="invoices.length === 0" :icon="FileText" :title="t('vue.invoices.none')" />
    <!-- the list: a plain table, or TanStack Table when it sorts or selects (guide-tables.md) -->
  </div>
</template>
```

What the example shows, each a part of the pattern:

- The comment at the top names what the view shows and the function ID it serves.
- One reading query with the generated key, polled; the view derives what it shows with `computed`.
- The four states: failed (the alert keeps the old data visible below it), loading, empty, filled.
- The changing call in `try`/`catch`/`finally`: feedback either way, the affected queries read again in `finally`,
  `busy` disables the buttons while a call runs.
- The button only for a role that grants the command; the server checks again anyway.
- `ExportButton` for the list (every list can be exported as CSV, DAT-06).

The form lives in its own component (§4), because it has its own state, checks and dry run.

## 2. Reading server data

**One query per call and input.** The key comes from `keys` and holds every input of the call; two inputs that give
different answers must give different keys, or one answer is shown for the other. A filter in the address goes into
the input and so into the key:

```ts
const input = computed<DirInvoiceInput>(() => ({
  ...(route.query.status === "open" ? { status: "open" } : {}),
  limit: limit.value,
}));
const list = useQuery({
  key: computed(() => keys.dirInvoice(input.value)),
  query: ({ signal }) => dirInvoice(input.value, { signal }),
});
```

**Pass the `signal`.** A query read again, or a view closed, aborts the call on its way; without the signal the old
answer may still arrive and the call keeps a thread of the server busy.

**Wait for what a query needs** with `enabled: () => session.data.value !== undefined`; never start a call with half
its input.

**Share a query** that several components read as a `defineQueryOptions` next to its composable, as `session.ts` does
for the session and the texts; every user then reads the same entry of the cache.

**Polling.** `usePolling(query)` only where the data changes by itself while the view is open: jobs, a status, a
list others change. A detail that changes only through this view needs no polling, only `readAgain` after its own
change. `usePolling(query, { fastest, slowest })` takes other limits in milliseconds where the default of 2 to 30 s does
not fit. Polling stops with the component; never start it outside `setup`.

**One record** of a list: the view of a single record reads its own call (`type invoice`) with the parameter of its
route. When the user comes from the list, the record is in the list's answer already; show that while the detail
loads only if the list's record has every field the view shows.

**Lists come in pages** of at most 1000 with a cursor (`after`, `next`). A view shows the first page and offers "more"
by raising `limit`, as `JobsView` does, or by reading the next page with `after`; never a loop that reads every page.
A list that may grow large is searched and sorted on the server (guide-tables.md §3).

**Errors of a reading call** stay in `query.error` and show as an alert with `problem(error, t)`; the last good data
stays visible. The connection notice of the frame covers an unreachable program; a view never says it again.

## 3. Changing server data

**The call.** Use the generated function; it sends the CSRF token, `If-Match` from `{ ifMatch }`, and turns an error
answer into `ApiError` with the server's `ErrorReport` (`message`, `error_id`, `argument`).

**Read again what the change made old.** `readAgain(cache, ["api", "dir_invoice"], ["api", "type_invoice"])`
invalidates every query whose key starts with those parts, whatever its input. Name every reading call the command
changes: the list, the detail, the status, a count in the navigation. Collect them in a constant when several actions
change the same data (`AFFECTED` in `job-actions.ts`). Await it in `finally`, so a failed change shows the current
state too.

**Feedback.** `feedback.notify(text)` for success (it goes by itself), `notify(text, "danger")` for an error (it
stays). The success text is the command's own message where the CLI has one (`t("invoices.deleted", …)`), so both
say the same. A change that can be taken back passes `undo`: a function that makes the opposite call with the version
the change left and returns its message, as `SchedulesView` does for hold and unhold.

**Confirmation** comes from the catalog, never from the view's own judgment: `runConfirmed(commands.delInvoice, …)`
asks only when the command is marked `confirm` or `reauthenticate`, shows what the dry run found (`describe` turns the
dry run's result into lines), asks for the password when the command needs it, and returns `null` when the user
canceled. A command whose danger depends on its input (a schedule whose command deletes data) runs its dry run first
and asks only when the preview is not empty (`ScheduleForm.vue`).

**Versions.** A record that several people may change carries `version`. Send it as `ifMatch`; on `412` the record
changed since it was read: never send again blindly, keep the input, say so and offer to read it again
(`FormProblems` does this for forms). Without `ifMatch` the server answers `428`: that is a bug of the view.

**Too many calls.** A command with a limit answers `429` with `retryAfter` seconds; say how long to wait and keep the
button disabled that long.

**Jobs.** A queued command answers at once with `{ job }`. Tell the user it started, with a link to the job
(`RouterLink :to="{ name: 'job', params: { job } }"`), read the job lists again, and let the polled lists show the
progress and the end. The signals of the frame tell the account when its job ended (tab title, badge, red dot); the
view adds nothing of its own for that. A result type that is either the report or a job (`BackupReport | JobQueued`)
is told apart with `"job" in answer` before use.

**Optimistic changes** are not used: the list shows what the server has, read again after the change. A change is
fast enough to wait for, and a server that refuses must not leave a wrong list behind.

## 4. Forms

```ts
const editing = props.invoice;
const form = useForm(
  newInvoiceInput,
  { customer: editing?.customer ?? "", amount: editing?.amount ?? 0, due: editing?.due ?? "" },
  (values) =>
    editing === undefined
      ? newInvoice(values)
      : editInvoice({ number: editing.number, ...values }, { ifMatch: editing.version }),
);

async function submit(): Promise<void> {
  if (await form.send()) {
    emit("done");
  }
}
```

```vue
<form class="card card-body mb-4" novalidate @submit.prevent="submit">
  <FormProblems :failure="form.failure" :changed="form.changed" @reload="emit('cancel')" />
  <BFormGroup
    :label="t('vue.invoices.customer')"
    :label-for="`${id}-customer`"
    :invalid-feedback="form.errors.customer"
    :state="form.state('customer')"
  >
    <BFormInput :id="`${id}-customer`" v-model="form.values.customer" :state="form.state('customer')" required />
  </BFormGroup>
  <!-- … -->
  <BButton type="submit" variant="primary" :disabled="form.busy">{{ t("vue.invoices.save") }}</BButton>
</form>
```

- `novalidate`: the browser's own bubbles stay off; `useForm` checks with the generated schema and writes the messages
  in the interface's language.
- `id = useId()` once per component; every field `${id}-<name>`, so two forms on one page never share an id.
- `:state` is `false` for a wrong field and `null` otherwise: no green "valid" marks.
- A field the schema does not know (a time chosen in selects that makes a cron string) is computed into the value
  before `send()`, as `ScheduleForm` does with `when`.
- Numbers: `v-model.number` gives `""` for an empty field, not `0`; the schema then reports the field, which is what
  the user should see. Never turn `""` into `0` silently.
- A choice from many is `ComboBox`; dates, times, colors and ranges are native `<input>` types (STK-02).
- Password fields take `PasswordStrength` for the hint; the server's rules decide.
- After success: close the form, notify, read the affected queries again. After `412`: keep everything (`form.changed`).
- A form that edits a record reads the record's current version from the list the user clicked; it never reads the
  record again on open, because the version is what the user saw.

## 5. Router and address

**A new route** in `src/project/routes.ts`, the project's file (QUA-14); `router.ts` belongs to Aquarium Core and
takes the project's routes in. Its name and parameters in `ProjectRouteMap`:

```ts
export type ProjectRouteMap = {
  invoices: RouteRecordInfo<"invoices", "/invoices", NoParams, NoParams>;
  invoice: RouteRecordInfo<"invoice", "/invoices/:invoice", { invoice: string }, { invoice: string }>;
};
```

and the route in `PROJECT_ROUTES`, in the order it should be matched:

```ts
{
  path: "/invoices",
  name: "invoices",
  component: InvoicesView,
  meta: {
    title: "vue.invoices.title",
    needs: "dirInvoice",
    commands: ["dirInvoice", "exportInvoice", "newInvoice", "editInvoice", "delInvoice", "sendInvoice"],
  },
},
```

`meta.title` is the key of the heading and of the browser tab; `meta.needs` hides the view from a role without the
command (the guard sends such an account to the status page); `meta.commands` lets the command palette lead to the
view for each of them. The entry in the sidebar is in `PROJECT_NAV` (`{ name: "invoices", title: "vue.invoices.title",
icon: ReceiptText }`): `AppNav.vue` shows it above the entry "System" that holds the frame's views, only to an account
whose role opens the view. A view below `/admin/` gets a tile of the administration in `PROJECT_ADMIN_TILES` instead
(`{ name: "rates", route: "rates", icon: Percent }`, its texts under `vue.admin.tiles.rates`) and
`meta.area: "admin"`, so that its head leads back (`aquarium-ui`). Both take only a view without parameters
(`FixedRoutes`): `vue-tsc` refuses the detail view `invoice` there.

**Parameters.** A route with a parameter reuses its component when only the parameter changes: `onMounted` runs once.
Read the parameter in a `computed` that feeds the query's key, and the query follows by itself:

```ts
const number = computed(() => String(route.params.invoice));
const detail = useQuery({
  key: computed(() => keys.typeInvoice({ number: number.value })),
  query: ({ signal }) => typeInvoice({ number: number.value }, { signal }),
});
```

**The address holds what a link should keep:** filters, sorting, the page, the open tab. Read it from `route.query`,
write it with `router.replace({ query: { ...route.query, status } })` (replace, so the back button does not walk
through every filter), and remove a value by setting it to `undefined`. Check a value from the address before use: it
is user input (`JobsView` accepts a state only from `STATES`).

**Never** a custom guard, a redirect loop through the status page, `next()` in a guard, `router.push` with a written
path, or `window.location` for a view of the app (only the sign-out leaves the app, through `signedOutAddress`).

## 6. Components and composables

**Cut by responsibility.** A view composes; it keeps the state and the events of what it shows itself. Take a part
into its own component when it has its own state, checks or lifecycle (a form, a dialog, a table with its column
logic, an editor), even when it is used once; keep a small part in the view when a component would only pass values
through. File length is a hint to look, not a reason to split.

**Props and events.**

- `const props = defineProps<{ invoice?: Invoice }>()`; defaults with `withDefaults`, a default object or array as a
  factory (`() => []`), never one shared literal.
- An optional boolean prop is `false` when it is not given, never `undefined`; if "not given" means something, make
  it a union of strings.
- `defineEmits<{ done: [report: InvoiceReport]; cancel: [] }>()` with named, typed payloads; an event is declared, or
  Vue passes it on to the root element as a second listener.
- `defineModel<string>()` only for a value the parent and the child both change (`CodeEditor`, `ComboBox`); a form's
  values stay in its `useForm`.
- `defineExpose` only for an imperative action a parent must call (focus, scroll); everything else is props and
  events.
- A component that wraps a BootstrapVueNext component and forwards attributes to an inner element sets
  `defineOptions({ inheritAttrs: false })` and binds `v-bind="$attrs"` where they belong.

**Slots.** `#name` for named slots, `defineSlots` with typed props for a scoped slot, a wrapper element only when the
slot has content (`v-if="$slots.footer"`), fallback content for an optional slot (`PageHeader` has the slot
`actions`).

**provide/inject** for something a whole subtree needs and the middle only passes on: a typed `InjectionKey`, the
provider at the nearest common ancestor, readonly state plus actions, and a helper that throws when the provider is
missing (`useTexts()` with `TEXTS`). Call `provide` and `inject` in `setup`, before any `await`.

**Composables** (`use…`, in the module's `.ts` file or `src/app/`):

- They return what their users need, often readonly state and named actions; internal handles stay inside.
- Inputs that may be a value, a ref or a getter are typed `MaybeRefOrGetter<T>` and read with `toValue()` inside the
  `computed`, the key or the watcher, never once at the top (then they would never update). `useJobList(filter)` is
  the reference. A callback stays a plain function type.
- Optional settings come as one options object with defaults (`usePolling(query, { fastest, slowest })`).
- Everything they start (timers, listeners, polling, channels) ends with `onScopeDispose`.
- Shared state of the whole app is a Pinia setup store, not a module-level `reactive`; a setup store returns all its
  state.
- A pure calculation is a plain exported function, tested without Vue (`progress()`, `timingText()`).

**Directives** only for DOM behavior that fits no component, as `v-scrollable` does; they clean up in `unmounted`.

## 7. Vue's pitfalls

| Pitfall | Do instead |
| --- | --- |
| destructuring a `reactive` object or a store loses reactivity | read `state.x`, use `toRefs`, or `storeToRefs(store)` for a store's state |
| `watch(state.count, …)` watches a number, not the property | `watch(() => state.count, …)` |
| a ref inside an array, a `Map` or a `Set` is not unwrapped | `.value` there |
| `computed` that changes state, calls the server or emits | pure `computed`; the side effect in a watcher |
| `list.sort()` or `.reverse()` in a `computed` changes the source | `toSorted()`, `toReversed()` or a copy |
| `v-for` without a stable key, or the index as key | the record's ID as `:key` |
| `v-if` and `v-for` on one element | a filtered `computed`, or `v-if` on a wrapper |
| a template ref read before mount or after `v-if` removed it | `useTemplateRef`, checked for `null`; read in `onMounted` or after `nextTick()` |
| the DOM read right after a state change | `await nextTick()` |
| a watcher whose call returns after a newer one | cancel the older one in `onCleanup` (or let the query key do it) |
| a watcher, a lifecycle hook, `provide` or a composable after an `await` in a function | register them synchronously in `setup`; do the async work inside |
| `===` between a reactive proxy and its original | compare IDs |
| a library instance (editor, chart) in `reactive` | `shallowRef` or a plain variable |
| `useAttrs()` in a watcher | it is not reactive: make the attribute a prop |
| `.prevent` and `.passive` together, modifiers in the wrong order | `@click.stop.prevent` reads left to right; a shortcut goes through `shortcuts.ts` |
| `v-model` and a `value` attribute on one field | the initial value in the model only |
| `v-model` on text while an input method composes (Chinese, Japanese) | react to `change` or use the composed value; never filter keystrokes |
| `<Transition>` around several elements or without `key` | one element with a `key`; motion follows STK-02 and reduced motion |

## 8. TypeScript

**Types come from one place.** Results, inputs and catalog facts are in `generated.ts`; take parts of them with
indexed types (`InvoiceList["invoices"][number]`, `Invoice["state"]`). A type written again by hand drifts from the
server at the next change of the command.

**Unions instead of loose fields.** A state with a few values is a union of string literals, and a map over it is
checked complete with `satisfies Readonly<Record<State, …>>` (`BADGE` in `jobs.ts`); a switch over it ends with a
`never` check.

**Narrow, do not assert.** `error instanceof ApiError`, `"job" in answer`, `typeof value === "string"`; JSON from
outside the generated client (the islands' start values, a `BroadcastChannel` message) is `unknown` until checked.
`noUncheckedIndexedAccess` makes `list[0]` possibly `undefined`: handle it (`?? fallback`, an early return), never
silence it with `!`.

**When a check fails**, model the type: a precise annotation, a guard, a generic that keeps the relation between input
and output. Not allowed: `any`, `as unknown as T`, an unjustified `as T`, `@ts-ignore`, `@ts-nocheck`, an
`eslint-disable` of a type rule, a weaker `tsconfig.json`. A package that ships no types gets a declaration of only
what the program uses, with a comment that names its source (`src/sortable/sortablejs.d.ts`); a wrong declaration
gets the narrowest local fix with a comment that names why and when it can go. A cast in the
template (`$event as Timing["every"]`) is fine where BootstrapVueNext types an event wider than the options it was
given.

**Events and DOM.** A handler of a native event names its type (`(event: KeyboardEvent) => …`) and checks its target
(`event.target instanceof HTMLElement`).

**Type coverage** counts every `any` that slips in through a library; keep it at 99% and above with explicit types at
the edge of such a library.

## 9. Performance

Correct first, then fast, and measured: the build's treemap (`scripts/vue.py treemap`), the web vitals the app reports
(`dir metric`), the browser's profiler.

- **Load on use** what only some views need: `defineAsyncComponent(() => import("…"))` for a heavy component,
  `component: () => import("…")` for a rare view. ECharts, CodeMirror and Swagger UI are in chunks of their own
  already; `tests/integration/test_vue_bundles.py` keeps every built file below its limit and fails when an entry
  loads such a chunk up front.
- **Long lists** are virtual from about 200 rows (guide-tables.md §5).
- **Stable inputs:** a `computed` that returns a new object every time makes every child render again; return the same
  object when nothing changed, and keep table columns and features constant.
- **Few components per row** in a long list; plain elements where a component adds nothing.
- `v-memo` only where the profiler shows a list that renders too often, with every value the row shows in its
  dependencies; `v-once` for content that never changes.
- Polling is cheap with `ETag`; never shorten its limits to make the interface feel faster.

## 10. Errors in the app

`main.ts` starts `startErrorReports(app)`: errors no view caught go to the server's log with an error ID that the
frame shows. A view still catches what it can explain: a refused call becomes a message (`problem()`), a failed reading
query an alert. Never `catch {}` that swallows an error, never `console.log` or `debugger` left in code (ESLint refuses both; `console.warn` and `console.error` stay allowed); a warning or an error on
the console fails the test that caused it (UI-09).

## 11. The islands and the pages' script

The islands (`src/islands/`) are the sign-in, the setup and the signed-out page, and with `external-access` the
consent page: Vue components of their own bundle, mounted by `islands/main.ts` on the page Django renders. They get
their start values from the page as JSON (`readStart`), their texts through `provide(TEXTS, …)` (so `useTexts()`
works), and call the API only through `islands/calls.ts`. They use the app's components, never code of `src/app/`
(dependency-cruiser refuses it), never htmx. The script of the error and maintenance pages (`src/pages/main.ts`)
only shows the last theme and copies an error ID. A new island is a decision of the template, not of a program: the
islands are a fixed set (a structural test checks them, UI-03).

---

# Skill: aquarium-ui
> **When to use:** How an Aquarium program looks and is used: Tabler's parts through Sass, the template's components and BootstrapVueNext, which part shows what, the frame and the page header, custom styles in Sass partials on tokens, the theme in ui.json with both color schemes, the modern layer, motion, icons, texts on screen, the workbench, the status page, accessibility with measured contrast and focus, and the design phase with its directions. Use when: a screen, a card, a list's look, a dialog's look, a form's layout, an icon, a color, a font, an effect or a text on screen is designed, built or changed, a component is added, the workbench or a screenshot test fails, or the design phase runs. Not for: state, data, routing, form logic and the code of views (aquarium-frontend), the commands behind a button (aquarium-backend).
> **Files:** `SKILL.md`, `references/rules-look.md`, `references/guide-design.md`, `references/guide-screens.md`

> **File:** `.agents/skills/aquarium-ui/SKILL.md`

# aquarium-ui

How the interface looks and how people use it. The look has one source, `config/frontend/ui.json`; Tabler's parts give
the shapes, BootstrapVueNext the behavior, the template's components wrap both, and every visible tool is proven in the
workbench (UI-06, UI-07, UI-11, UI-12). A view is put together from these parts; it does not style itself.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The code of views, state and forms is in `aquarium-frontend`; the tools and their
rules of use in `aquarium-stack` (STK-02, STK-04); the design phase as a step of planning in `aquarium-planning`
(PLN-16), how it is done here (§8).

## 1. Where the look comes from

| Layer | Place | Change it |
| --- | --- | --- |
| tokens: colors in both schemes, fonts, sizes, radius, shadows, motion, effects | `config/frontend/ui.json` | only here, for every change of the look |
| Tabler's Sass settings and custom properties from the tokens | `src/styles/_config.scss`, `_properties.scss`, `build/tokens.ts` | never for a design; they map tokens |
| Tabler's approved parts | `src/styles/_tabler.scss` | one line per new part, by STK-06 (§5) |
| the kept utilities: spacing, alignment, grid | `src/styles/_utilities.scss` | never |
| behavior of interactive parts | BootstrapVueNext | – |
| the template's components | `src/components/`, `src/app/frame/` | a variant by a prop, never a copy (§5) |
| the modern layer: glass, lifting, pressing, shimmer, dot grid, stacked toasts | `src/styles/_modern.scss` | only through its tokens |
| custom styles | one Sass partial per component (§4) | tokens only |
| icons | `@lucide/vue`; `{% icon %}` on Django pages | – |
| the program's icon | `config/frontend/icon.svg` (and `config/frontend/app-icons/` with `installable-app`) | in the design phase |

Paths are below `frontend/` unless they start with `config/`.

## 2. Building a screen

1. **Frame and head.** Every view renders inside the frame (sidebar, bar, footer) and starts with `PageHeader`: one
   `<h1>`, an optional pretitle, the actions in its slot `actions`. Never a `.container`, a navbar or a page title
   of its own.
2. **Body.** Cards in the grid: `row row-cards` (or `row-deck` for equal heights) with `col-*`, `card`, `card-header`
   with `card-title`, `card-body`, `card-footer`. A view reads top to bottom: what matters most first.
3. **Parts.** Take each piece from the table in §3; read its page in `docs/reference/tabler/` before using a part's
   classes. Several buttons in a `btn-list`, badges in a `badge-list`, tags in a `tag-list`.
4. **States.** Loading `SkeletonLines`, empty `EmptyState` with the action that fills it, failed `BAlert`, done
   `notify()` (UI-07); a state is said in words, color only repeats it (UI-14).
5. **Narrow screens.** The grid's breakpoints (`col-12 col-md-6 col-xl-4`); a wide table scrolls in
   `table-responsive` with `v-scrollable`; container queries in a partial where a card itself must adapt. Check at
   390 px wide.
6. **Keyboard and names.** Every action is a `<button>` or a link, reachable by Tab, with a visible focus; an icon-only
   button has `aria-label`, a decorative icon `aria-hidden="true"`; every field a label (UI-14).
7. **Texts.** Short, from the i18n files, in the user's words (§7).
8. **Look at it.** `scripts/dev scripts/vue.py dev`, both schemes, a phone's width, the keyboard alone; then the
   browser tests (§9).

Patterns for the common kinds of view (list, detail, form, overview, settings, a process in steps):
[guide-screens.md](references/guide-screens.md) §1.

## 3. Which part shows what

| To show | Use | Not |
| --- | --- | --- |
| the head of a view | `PageHeader` | a custom `<h1>` or `page-header` markup |
| a figure (count, size, rate) | `StatCard`, a sparkline in its slot `chart` | a card with a big `<span>` |
| a state (job, connection, role, tag) | `StatusBadge`; a changing state beside text `StatusDot` | `badge bg-*`, a colored word |
| nothing there yet | `EmptyState` with icon, title, a line and the action | a blank card, "No data" |
| content still loading | `SkeletonLines` | a spinner |
| facts as name and value | `KeyValueGrid` | a two-column table, a `<dl>` styled by hand |
| what happened, newest first | `TimelineList` | a list with dates |
| a process in order | `StepsBar` | numbered headings |
| a card that needs attention, is new or leads somewhere | `TileCard` | a custom border color, a ribbon by hand |
| accounts | `InitialsAvatar`, `AvatarStack` | pictures |
| a choice from many, or several as chips | `ComboBox` | a long `<select>`, custom chips |
| a value that is code or long text; a diff | `CodeEditor`; `DiffView`, `WordDiff` | `<textarea>`, a custom diff |
| a figure that changes while one watches | `RollingText`, `StatCard` | a jumping number |
| feedback after an action; a question before one | `notify()`; `confirm()` / `runConfirmed` | an alert in the view, a custom modal |
| a modal, dropdown, tooltip, popover, tabs, offcanvas, accordion, progress, pagination | BootstrapVueNext's component | Bootstrap's or Tabler's JavaScript, `data-bs-*` |
| a list or table | `aquarium-frontend` guide-tables | – |
| a chart | `ChartFrame` with ECharts (`src/charts/`) | another chart library |
| a log or a tool's output | `LogView` | `<pre>` with colors |
| uploads and downloads, a list as CSV | `UploadZone`, `DownloadButton`, `ExportButton` | `<input type="file">` alone |
| a date, a time, a color, a range | the native `<input>` | a picker library |
| an order the user decides; tiles the user arranges; two resizable panes | the blocks `sortable`, `dashboard`, `panes` | another drag library |

Every component's rule of use: STK-02. A pattern none of them covers: §5.

## 4. Classes and custom styles

- **Open to every view:** the grid (`row`, `col-*`, `row-cards`, `row-deck`, `g-*`), `card` and its parts, the
  groups `btn-list`, `badge-list`, `avatar-list`, `tag-list`, tables (`table`, `card-table`, `table-vcenter` in
  `table-responsive`), `hr-text`, `kbd`, `markdown` for flowing text, form layout classes, and the utilities for
  spacing (`m*-*`, `p*-*`, `gap-*`), alignment (`d-flex`, `align-items-*`, `justify-content-*`, `text-start`/`-center`
  /`-end`, `ms-auto`) and display.
- **Only inside their component:** Tabler's component classes (`page-*`, `status*`, `empty*`, `steps`, `timeline*`,
  `datagrid*`, `card-status-*`, `card-link`, `ribbon*`, `avatar*`, `bg-*-lt`, `tag*`); `tests/build/classes.test.ts`
  fails otherwise.
- **Not in the stylesheet, so they do nothing:** color, size, weight, border, width and float utilities
  (`text-muted`, `text-secondary`, `fw-bold`, `w-100`, `border-top`, `float-end`, `shadow`), Tabler's named colors
  (`bg-blue`), `ti ti-*`. The class test fails on every class the stylesheet lacks.
- **Custom styles** go into one Sass partial per component, with tokens only (`var(--…)`, never a color, size or
  duration written out), class names that say what the thing is (`invoice-total`, not `big-green`), and plain CSS
  grid and container queries where Tabler has no layout. Never a `<style>` block, a `style` attribute, `:style` for
  the look, or `!important` unless Tabler's own rule has it.
- **Where the partial goes:** a base component's in `src/styles/_<name>.scss` with its `@use` in `site.scss`; a
  module's or block's beside its components (`src/<module>/<module>.scss`), imported by the component that needs it
  and named in the list of stylesheets in `tests/build/classes.test.ts`. Details:
  [guide-screens.md](references/guide-screens.md) §3.

## 5. A pattern the components do not cover

1. **Extend first:** a new look of an existing component is a prop (`tone`, `size`, `simple`, `horizontal`), never
   a second component that copies it.
2. **Tabler first:** find the part in `docs/reference/tabler/`; an approved part is used through the component that
   wraps it. A part not yet loaded comes in by STK-06: its line in `_tabler.scss`, its page in
   `docs/reference/tabler/` (Tabler's `.md` page of the installed version, unchanged, with the head line and the "In
   Aquarium" note the other pages have, and its row in the README), a component of its own that wraps it, its
   classes added to `WRAPPED` in `tests/build/classes.test.ts`.
3. **Then the modern layer or a custom partial** on tokens; only last the smallest maintained tool by STK-06, with an
   ADR. Never a second library for a purpose of the package (STK-05).
4. **Every new component or visible tool** gets a workbench section in the same step (UI-12): its example in both
   schemes, registered in `src/workbench/sections.ts` (a block's in its own folder, between its markers), its texts
   `vue.workbench.section.<id>.title` and `.rule`. And its Vitest test.

Props follow the template's words: `tone: Tone` for a theme color (`src/components/tone.ts`), `label`, `title`,
`subtitle`, `icon: Component` (a Lucide icon), `size`, booleans for variants. Guide §4.

## 6. Theme, tokens and effects

- `ui.json` has `tokens` (every value, light) and `dark` (the colors of the dark scheme). Colors are `#rrggbb`;
  no value may hold `;`, `{`, `}`, `<`, `>` or a backslash. The build (`build/tokens.ts`) and the program's start
  (`entrypoints/web/theme.py`) check names, values and the contrast pairs of UI-11 and refuse an invalid file.
- The frame's tokens are optional; the seven sidebar colors come all or none. `color-icon` colors the icons that
  take their text's color.
- The modern layer changes only through its tokens (`lift`, `press`, `glass-blur`, `glass-opacity`, `dot-gap`,
  `stack-step`, `ease-spring`, `duration-spring`, `duration-shimmer`). Motion follows STK-02: CSS for one element,
  AutoAnimate for lists, motion-v only on the spring, Number-Flow for figures, the View Transitions API between views;
  with reduced motion nothing moves (UI-14).
- Charts take their colors from the tokens (`src/charts/tokens.ts`), never their own palette.
- The dark scheme follows the account's theme and, without one, the device; no part has a scheme of its own.

Token by token, contrast and the checks: [guide-design.md](references/guide-design.md) §4–§5.

## 7. Words on screen

Every text comes from the i18n files (UI-15, `aquarium-frontend` §9). A button says what happens ("Delete schedule",
not "OK"); the message after it uses the same word ("Schedule deleted"); an error says what went wrong and what to
do, without apology; an empty state says what is missing and offers the action; sentence case, no capitals for
labels. The interface calls the people who sign in *users*, never *accounts* (a structural test checks it). The names
of Aquarium's parts are never translated. English texts in American English (DOC-15). Guide-screens §5.

## 8. The design phase

How PLN-16 is carried out:

1. **Take in** the user's wishes, examples and material (`inbox/`); with a conversion, screenshots of the old
   interface. Ask whether a model or a finished design exists, and which fonts.
2. **By case:** no model → two or three directions that differ in substance, each fitting the program's subject,
   users and the feeling it should give, shown as equals without a recommendation (PRI-09); a model → one direction
   close to it; a finished design → one faithful rebuild.
3. **Each direction** is a token file `playground/design/<direction>/ui.json` with a `README.md` (idea, fonts,
   what follows from it). Show it on the running dev server: copy it to `config/frontend/ui.json`, the dev server
   builds the stylesheet again; the user clicks through the frame, the template's views and the workbench in both
   schemes and on a phone; screenshots go to `playground/design/<direction>/`. Put the sample `ui.json` back until a
   direction is chosen.
4. **Rules win** where a model cannot be matched exactly (contrast, CSP, accessibility, Lucide): the nearest allowed
   solution, told and recorded in `records/design/`.
5. **Agree** every color and font with the user, write them into `config/frontend/ui.json` and only there, check the
   workbench and its contrast, confirm the building blocks of the interface, delete the playground topic.

How to derive directions, rebuild a finished design and write tokens: [guide-design.md](references/guide-design.md).

## 9. Checks

| Check | Where | Runs |
| --- | --- | --- |
| every class exists; Tabler's component classes only in their component | `frontend/tests/build/classes.test.ts` | `scripts/dev scripts/vue.py related <file>` |
| Sass on tokens, ordered, no warnings | stylelint, the build | `scripts/dev scripts/vue.py check` |
| tokens valid, contrast of the pairs | `build/tokens.ts`, `theme.py` | the build, the program's start |
| CSP, console, labels, names, colors from `ui.json`, the frame's tokens | `tests/browser/test_interface.py` | browser tests |
| axe on every page, light, dark, phone; focus ring in pixels | `tests/browser/test_accessibility.py` | browser tests |
| contrast of every text as drawn; disabled controls readable; reduced motion | `tests/browser/test_interface.py` | browser tests |
| screenshots of the frame, the islands and every workbench section per architecture | `tests/browser/test_screens.py` | browser tests; `--update-screenshots` after a meant change, looked at before the commit |
| every interface row of STK-02 has a section | `frontend/tests/workbench/workbench.test.ts` | Vitest |

A new view's address goes into `PROJECT_PAGES` in `tests/support/project_pages.py`, so that the CSP, console, label, name and
axe checks reach it. The browser tests need `scripts/dev scripts/vue.py build` first; `scripts/gates check` runs them
when the interface changed (`aquarium-testing`).

## 10. Rules of this area

| Rule | In one sentence |
| --- | --- |
| UI-06 | Tabler's Sass with its Bootstrap 5.3, only the approved parts, their classes only in components, never their JavaScript |
| UI-07 | Interactive parts from BootstrapVueNext; custom components only where it has none; `notify()` and `confirm()` |
| UI-11 | `ui.json` is the only source of the look, in both schemes, checked at build and start; the modern layer on tokens |
| UI-12 | The design phase ends in tokens; the workbench shows every token and every visible tool, in development only |
| UI-13 | Every program has the status page with jobs, events, system, backup and the last day |
| UI-14 | Accessibility baseline always, WCAG 2.2 AA on request; contrast and focus measured, APCA advises |

All in [rules-look.md](references/rules-look.md). Close by: PLN-16 (design phase, in `aquarium-planning`), STK-02,
STK-04, STK-06 (in `aquarium-stack`), SEC-08 (the CSP, in `aquarium-security`), UI-15 (texts, in
`aquarium-frontend`).

## 11. Traps

| Habit from elsewhere | Here |
| --- | --- |
| Tabler from a CDN, `tabler.min.css` and `tabler.min.js` | Tabler's Sass through `_tabler.scss`, built with the tokens |
| `data-bs-toggle`, Bootstrap's or Tabler's JavaScript | BootstrapVueNext's components |
| BootstrapVue v2: `v-model:visible`, `.sync`, `BAlert show` | BootstrapVueNext (Vue 3): `v-model` on modals, collapses and dropdowns; `BAlert :model-value="true"` (UI-07) |
| `data-bs-theme-primary`, `-font`, `-radius`, Tabler's themes stylesheet | tokens in `ui.json` |
| Tabler Icons (`ti ti-*`, `@tabler/icons`) | `@lucide/vue`; `{% icon %}` on Django pages |
| `text-muted`, `fw-bold`, `w-100`, `bg-blue`, `shadow-sm` on an element | a component, a token in a partial, or nothing |
| `badge bg-success` | `StatusBadge` with a `tone` |
| `me-2` between buttons | `btn-list` |
| `.container-xl` and a `page-header` in a view | the frame and `PageHeader` |
| `<style scoped>`, a color written in a partial | a partial with `var(--…)` from the tokens |
| a spinner, "Loading…" | `SkeletonLines` |
| an alert after saving | `notify()` |
| a font from Google Fonts | a self-hosted font with a free license, named in the tokens (STK-02) |
| a new color for one screen | a token used everywhere it means the same |
| dimmed disabled controls (`opacity`) | the neutral disabled look of the tokens, at least 3:1 (UI-14) |
| animation on every card, entrance effects on load | motion only to answer an action or show a change |
| the design phase as one finished design picked by the agent | directions as equals; the user chooses (PRI-09) |

## 12. Never

- A color, size, font or duration outside `ui.json`.
- A class the stylesheet lacks, a Tabler component class outside its component, a second icon set.
- A library for a purpose the package covers, or one that changes DOM Vue renders (STK-04, STK-05).
- Information by color alone; an icon-only button without a name; a control without a visible focus.
- A visible tool or component without its workbench section.
- A design rule bent silently to match a model.

## 13. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-look.md](references/rules-look.md) | anything visible: the binding rules |
| [references/guide-screens.md](references/guide-screens.md) | building a view, choosing a layout, writing a partial, a new component, texts on screen |
| [references/guide-design.md](references/guide-design.md) | the design phase, a change of the look, tokens, fonts, contrast |
| `docs/reference/tabler/` (in the project) | before using a part of Tabler: its markup and classes, with how it applies here |

> **File:** `.agents/skills/aquarium-ui/references/rules-look.md`

# Look and use (UI)

How the interface looks and is used: Tabler's styling through Sass, the components of BootstrapVueNext, the theme from `ui.json`, design tokens and the workbench, the status page and accessibility. Load this file whenever something visible is planned, designed, built or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## UI-06 Styling: Tabler and its Bootstrap 5.3 through Sass

**Rule.**

- The look is Tabler's (`@tabler/core`): only its Sass, with the Bootstrap 5.3 it ships as Sass modules, built by Vite
  into one stylesheet for the Django pages and the Vue app. The package `bootstrap` is not used; Bootstrap's fixes come
  with Tabler's releases.
- **The approved parts** are the lines of `frontend/src/styles/_tabler.scss`: Bootstrap's base, one layout (vertical
  sidebar, header, page header and body, centered page, footer) and the components that the template's components wrap
  (STK-02). Nothing else of Tabler is loaded.
- **Tabler first:** for a new pattern of the interface the agent looks for it in Tabler's parts, the approved ones
  first, before it writes CSS of its own. Another part comes in by its line in `_tabler.scss`, wrapped in a component
  with a workbench section and a test (STK-06); never a second library for the same pattern.
- **Classes stay in components:** in the Vue app, Tabler's component classes (`status-dot`, `empty`, `datagrid`,
  `steps`, `card-status-top`, `bg-*-lt` and the like) appear only inside the component that wraps them (STK-02);
  views use `<StatusBadge>`, `<EmptyState>` and the rest; the islands (UI-03) use the same components. The error and
  maintenance pages have no components and write Tabler's markup themselves. Structure classes are open to every
  view: the grid with `row-cards`
  or `row-deck`, `card` and `card-body`, groups as `btn-list`, `badge-list`, `avatar-list` and `tag-list`, tables
  with `card-table` inside `table-responsive`. Utility classes only for spacing, alignment and the grid; the build
  keeps no others but Tabler's color classes, which belong to the components, so any other utility does nothing.
- **Only existing classes:** every class comes from Tabler, from Bootstrap as Tabler ships it, or from the project's
  own partials. Class names of custom components describe the component, not its look; a component's root class may be
  its name alone (`theme-switch`). Before it uses a part, the agent reads its page in `docs/reference/tabler/`
  (Tabler's documentation for the version in the lock file, with a note on how it applies here) instead of guessing
  classes. A test checks that every class of the Vue components and the Django pages exists in the stylesheet, and
  that Tabler's component classes stand only in their components.
- **Never Bootstrap's or Tabler's JavaScript** (no `data-bs-*` attributes, no classes that only their scripts use);
  behavior comes from Vue and BootstrapVueNext (UI-07). Never Tabler's icons (Lucide is the icon set), its extra
  stylesheets or its theme attributes and settings (`data-bs-theme-primary` and the like): `ui.json` is the only
  source of the look (UI-11). The build removes Tabler's theme switches from the stylesheet.
- **One prefix:** every custom property that is not a token is named `--bs-…`. Tabler's sources write theirs
  without a prefix; the build adds Bootstrap's, which BootstrapVueNext reads too.
- Dart Sass deprecation warnings are silenced for Tabler's sources only; the project's Sass uses `@use` and builds
  without warnings.
- Custom styles live in Sass partials, one per component, using only tokens (UI-11); Vue components have no `<style>`
  block. Plain CSS for layouts that Tabler does not cover: container queries and CSS grid, with tokens.

Typical mistakes from plain Bootstrap, never made: a view with a `.container` of its own instead of the app's frame
and `PageHeader`;
`me-2` between buttons instead of `btn-list`; `bg-*` instead of `bg-*-lt` on badges; custom shadows or borders on cards;
color, size, text or border utilities (`text-muted`, `fw-bold`, `w-100`, `float-end`, `border-top`); a link to a
CDN; Tabler's icon classes (`ti ti-*`).

**Why.** Tabler gives a calm, modern look for program interfaces on top of Bootstrap, whose components and color
modes are mature and widely known; its parts (cards with figures, states, empty states, timelines) cover what a
program shows. Only its Sass, through the template's components: behavior stays with Vue, the look with the tokens,
and every program uses the same parts the same way.

**Rejected alternatives.** "Bootstrap alone": a plain look, and every program would build cards, states and empty
states anew. "Tabler with its JavaScript, icons and theme settings": a second behavior system next to Vue, a second
icon set and a second source of the look. "Bulma, Tailwind or Pico": second styling systems (STK-07). "Tabler's
classes in every view": the look would spread over the markup instead of living in components and tokens.

---

## UI-07 Components: BootstrapVueNext

**Rule.** Every interactive element (modal, dropdown, tooltip, popover, toast, offcanvas, tabs, form fields) comes from
BootstrapVueNext. Custom components exist only where BootstrapVueNext has none, built on its parts and Tabler's classes:
the app's frame (`frontend/src/app/frame/`) and the components of STK-02, each with its rule of use. A choice from many
is `ComboBox`, a thin wrapper of BootstrapVueNext's `BAutocomplete`. Two functions are used for feedback: `notify()`
shows a toast with an `aria-live` region; `confirm()` shows a dialog that, for a changing or deleting command, first
shows the result of the dry run (UI-18) and then asks. The toast of a change that can be taken back as it was offers
"Undo", which sends the old value with the version the change left (a setting, a preference, holding a schedule or
letting it run again); deleting, and every change `confirm()` asked for, has none, and an error that no view caught
shows its error ID (LOG-05). No other toast, dialog or component library is used.

**Why.** BootstrapVueNext implements Bootstrap's components as real Vue components, with focus handling, positioning
and ARIA done once and tested by many projects. The dry run in `confirm()` shows the user what will happen before it
happens.

**Rejected alternatives.** "Custom components for everything": much code for what a maintained library already does
well. "Bootstrap's own JavaScript next to Vue": two owners of the same DOM.

---

## UI-11 Theme from `ui.json`

**Rule.** Colors, fonts, spacing, radius, shadow, durations, blur, easing and the values of motion and effects
(lifting, pressing, glass, spacing of patterns) live only in `config/frontend/ui.json`. The build
turns them into Tabler's Sass variables, for what is compiled in, and into custom properties for both color modes,
which Tabler reads at runtime; Tabler derives its hover, light (`bg-*-lt`) and emphasis shades from them. The text on
a state color (buttons, `--bs-*-fg`) is always the token `color-accent-text`. The dark scheme is part of `ui.json`
and becomes the dark color mode, which follows the account's theme (`data-bs-theme` on `<html>`, set by the pages
and the app) and, without a choice, the device's setting; the build makes the packages' own dark rules follow it too.
The program's icon is `config/frontend/icon.svg`, from the
same design. At start the program still checks `ui.json` (names, values, contrast) and refuses to start on an
invalid file. The contrast pairs: text on the background and the surface; every state color (`color-accent`,
`-muted`, `-ok`, `-info`, `-warning`, `-error`) as text on the background, the surface and its own light shade, and
`color-accent-text` on it, each at least 4.5:1; borders of fields and the focus ring at least 3:1.

**Every visible part takes its colors from tokens; none has a color mode of its own.** The frame has its own
tokens, in both schemes: the sidebar `color-sidebar-background`, `-text`, `-muted` (its icons and group titles),
`-active` (the view shown, the program's name), `-active-background`, `-border` and `-focus` (its focus ring); the
bar `color-header-background`; headings `color-heading` and `font-heading` (the title of a view keeps the text
color, as Tabler draws it); `color-icon` colors the icons that take the color of their text, never those in a
button, a badge, an alert, a status or the sidebar. These tokens are optional: one that `ui.json` leaves out falls
back to Tabler's look (the dark sidebar, the page's surface for the bar, Tabler's heading color, the text's font, icons
in their text's color); the sidebar's seven colors come all or none, since a light background of its own with the
dark sidebar's text would be a pair no check sees. The sidebar's color scheme (its scroll bar) follows its background. Their pairs: the
sidebar's text, muted text and active view on its background, and the active view on the active background, 4.5:1;
its focus ring on both 3:1; headings on the background and the surface 4.5:1; text and muted text on the bar 4.5:1,
controls and the focus ring on it 3:1; icons on the background and the surface 3:1.

The tokens of the template are a sample design, the starting value of every program: the design phase (PLN-16)
replaces them with the program's own, the fonts included (STK-02).

**The modern layer** (`frontend/src/styles/_modern.scss`) is the template's own finish on Tabler's parts, on tokens
only (`ease-spring`, `duration-spring`, `lift`, `press`, `glass-blur`, `glass-opacity`, `dot-gap`, `stack-step`,
`duration-shimmer`): frosted glass for the sticky header and the menu panel of narrow screens, with a solid surface
where the browser has no `backdrop-filter`; a card that leads somewhere lifts with a gradient frame under the pointer;
a pressed button gives way (`scale` of `press`); skeletons shimmer; a dot grid lies behind empty states and the centered
page; toasts stack, newest in front, and fan out under the pointer or the focus. Lifting, pressing and stacking are
CSS on the spring's curve (`ease-spring`). Glass is never so clear that text over it falls below its contrast:
`glass-opacity` is chosen for the worst background, black or white. With reduced motion the layer moves nothing
(UI-14). A program changes the layer only through its tokens. An effect the layer lacks comes in by STK-06: built on
tokens in a partial of the program's own beside it, else the smallest maintained tool; either way with a workbench
section (UI-12).

**Why.** One source for the look (PRI-13). Tabler uses a state color as text too (light shades, alerts, outline
buttons), so each one is checked as text; the start check catches a broken file before a user sees it. The modern
layer gives every program the same current finish without a second styling system, and its tokens let a design
direction change it without touching its rules.

**Rejected alternatives.** "Hand-written theme CSS": the tokens would have a second source. "Tabler's theme settings
or its themes stylesheet": a second source of the look beside `ui.json` (UI-06). "A text color token beside each
state color": more tokens, and Tabler's parts would still write the state color as text. "A light or dark switch
for the sidebar": too coarse for a design that gives the sidebar a color of its own, and a part in a color mode of
its own takes every other color from that mode, not from the design. "Effects from a package
(Animate.css, AOS, a glass kit) for what the layer covers": a second styling system beside Tabler (STK-01). "Grain from a noise image": a
`data:` address the CSP refuses (SEC-08); the dot grid is drawn with CSS. "A spotlight that follows the pointer":
JavaScript for a decoration.

---

## UI-12 Design tokens and the workbench

**Rule.** The design phase (PLN-16) ends with the chosen direction written as design tokens into `ui.json`. The
workbench `/app/styleguide` is the one style guide of the program, a view of the Vue app (UI-05) in development mode
only. It shows every token in light and dark, the contrast pairs with WCAG's ratio and APCA's value (UI-14), the frame
in small (sidebar, bar and headings on their own tokens, light and dark side by side), and one
section for every tool of the package with a visible part (STK-02, STK-03), each with its tool, its building block, its rule of use and a live
example; an example that looks different in the two schemes is drawn twice, light and dark side by side. A table of
contents and a search lead to a section.

- **Development only:** only a build in the dev container has the workbench (the build switch `__WORKBENCH__` in
  `frontend/vite.config.ts`); the image's bundle holds neither the workbench nor its development packages, and outside
  development mode the program answers `/app/styleguide` with 404. Its data, the tokens and the contrast pairs as the
  server checks them, come from `GET /api/v1/workbench`, which answers only in development mode (UI-18).
- **Sections** are registered in `frontend/src/workbench/sections.ts`. The example of a building block lies in the
  block's own folder (`Workbench<Name>.vue`) and its entry between the block's markers, so that pruning the block
  removes both (BLK-03). Each section names the row of the purpose table it shows (`purpose`); a Vitest test checks
  that every row of the interface table has a section, or stands in `WITHOUT_SECTION` as a tool without a visible
  part (a building block not in the program is skipped).
- **Demo data** comes from Faker with a fixed seed per example and a fixed reference date, in the language of the
  interface, so that screenshots stay the same; a language without its Faker locale in
  `frontend/src/workbench/demo.ts` falls back to English, and a program in another language adds its locale there.
  Faker is a development package and never reaches the image.

Playwright checks every section: no CSP violation, keyboard operation, labels and names, contrast; screenshots of the
workbench are part of the interface tests. A new component or tool gets its section in the same step.

**Why.** The workbench makes the design and every shipped tool visible and testable in one place; agents and users
check new components against it. Inside the Vue app it shows the real components with the real stylesheet; built only
into development, it costs the shipped program nothing.

**Rejected alternatives.** "Design documentation as images": it drifts from the real components. "Test the tools only
where the template's pages use them": tools used only by projects would be untested. "A style guide as a Django page
beside the app": a second place that shows the components in another frame than the one they run in. "The workbench
in every build, only locked": Faker and the examples would ship in the image (SEC-13). "Random demo data": every
screenshot would differ.

---

## UI-13 Status page in every program

**Rule.** The Vue app has a status page behind the login, showing:

- running jobs with progress and what each uses now (share of a core and memory of its process tree, which the
  executor measures every 5 seconds with `psutil`), the queue, and the interrupted jobs to continue,
- recent events and errors with their error IDs, from the event table (polling, UI-02),
- system status: measured cores and quota, Granian workers and threads, memory, the stage of the memory emergency
  mode, the free space of the volumes and of each external path (DAT-01; one set `read_only` never counts as
  writable),
- the last backup and where it went (BAK), with a warning when that is the disk of `/config`,
- the last 24 hours as charts: memory with the stages of the emergency mode, and jobs and requests, minute
  by minute as the worker process measured them (`GET /api/v1/activity`, a missing minute stays a gap), and the jobs
  that ended per hour by outcome, each bar leading to those jobs.

`status` in a terminal sums up the same day in two lines. The app's pages for jobs (with a job's output through
`logview`, what its process uses now or used on average and at the peak, as `type job` shows it, and with `charts` the
jobs of the last day as bars on the lanes of the slots in use at a time, the emergency stages behind them), schedules
(selection fields that write the cron string, which `timing` reads back the same way for the CLI and the app; the
command line in the one-line code editor, completed from the catalog; with `charts` the runs of the next seven days
from `upcoming` of `dir schedule`) and backups (administrators) belong to the same operation.

The container logs go to stdout and stderr, so that the log views of Unraid, TrueNAS and Portainer show them (LOG-08).

**Why.** Users of NAS containers rarely open a terminal. The status page answers "is it working, and what went wrong?"
where they already are.

**Rejected alternatives.** "Show the log files in the browser": raw logs are hard to read; the event table shows what
matters, with error IDs that point into the logs.

---

## UI-14 Accessibility: baseline always, WCAG 2.2 AA on request

**Rule.** The baseline always applies: semantic HTML, full keyboard operation, labeled input fields, visible focus,
sufficient contrast, no information conveyed by color alone, motion only without `prefers-reduced-motion`; decorative
icons carry `aria-hidden`, a button with only an icon carries `aria-label`; charts have `aria` and `decal` on and show
their data as a table as well. Contrast
is measured, not assumed: Playwright takes every text of the workbench, in light and dark, against the pixels drawn
behind it (tints, glass and every layer below) and checks the WCAG ratio with its own calculation. WCAG exempts
disabled controls; here they take a neutral look of their own from the tokens instead of a dimmed one (full opacity, a
surface in the border color or none, the muted text) and keep at least 3:1, their texts and the values of disabled
fields measured the same way. The focus is measured by its pixels too: each control of the
workbench drawn with and without its focus, the pixels that change by at least 3:1 cover the area of a 2px line around
it (WCAG 2.2, 2.4.13). `axe-core` checks every page of the app and of the islands, light, dark and on a phone, against
WCAG 2.2 AA and its best practices; contrast is left to the pixel measurement, and a rule is left out only for a page
with its reason in the test. WCAG 2.2 level AA, including a screen reader check, is decided by the user in planning
(`accessibility`). Playwright tests cover keyboard paths, focus and labels: Tab goes through every section of the
workbench, each stop with a visible focus and a name.

- **WCAG decides, APCA advises:** the workbench shows APCA's lightness contrast (Lc, computed with Color.js) beside
  every WCAG ratio, with its level (body text from Lc 75, content text from 60, large text from 45). The ratios of
  UI-11 are the gate; a pair that passes WCAG but stays below the Lc its text needs gets larger or heavier text, never a lower ratio.
- **Reduced motion:** with the device's setting nothing slides, springs, lifts or shimmers; position, size and
  transforms take their end at once and only a fade remains (`MotionConfig` of motion-v follows the setting, the CSS of
  the modern layer and of the components checks the media query, SortableJS gets no animation).
- **What scrolls, the keyboard reaches:** a region that scrolls, such as a wide table on a phone, carries
  `v-scrollable` (`components/scrolling.ts`): while it scrolls it is a stop of the keyboard, a named group; a command
  shown as a block (`pre.command`) wraps instead. A link inside running text is underlined, not set apart by color
  alone.
- **Every pointer action has a keyboard way:** what is dragged can be moved with the keyboard too. A list put in order
  (block `sortable`) has a handle per entry, a toggle button: Space or Enter picks the entry up, the arrow keys, Home
  and End move it, Space or Enter puts it down, Escape puts it back; every step is announced in a live region.

**Why.** The baseline costs little when built in from the start. Measuring the drawn colors checks what the user
really sees, however Bootstrap derives its shades. APCA judges thin and small text more truthfully than WCAG 2, but it
is a draft; as advice beside the WCAG gate it improves weak pairs without moving the bar.

**Rejected alternatives.** "Accessibility later": retrofitting it means reworking every component. "Check only the
token pairs": derived shades and glass surfaces would go unchecked. "AA for everyone": a significant effort that not
every private tool needs. "APCA as the gate": a draft standard would decide what passes, and WCAG 2 ratios that users
and audits expect would no longer be guaranteed. "Drag and drop without a keyboard way": the order could not be
changed without a pointer. "Bootstrap's dimmed disabled controls": the text of a disabled primary button kept 1.3:1
and was barely readable.

> **File:** `.agents/skills/aquarium-ui/references/guide-design.md`

# Guide: the design phase and the tokens

How the design phase of PLN-16 is done well, and how a look becomes tokens in `config/frontend/ui.json`. This guide is
not a rule set: PLN-16, UI-11, UI-12 and UI-14 decide, the guide shows how.

## 1. What the design phase decides

Only the look: colors of both schemes, fonts, radius, shadows, density, the frame's colors, the motion's character,
the program's icon, and which building blocks of the interface stay. It does not decide components, layouts or
behavior: those are the package's, the same in every direction. A direction is therefore mainly a token set, and the
package makes it visible everywhere at once.

## 2. Before the directions: what the program is

Take from the requirements and the conversation, and say it back in three lines:

- **Subject:** what the program is about (household accounts, a photo archive, a club's member list, a tool for a
  workshop).
- **Users:** who opens it, how often, where (a parent on a phone in the evening, one person at a desk daily, a team on
  a wall screen).
- **Feeling:** the one impression in the first seconds (calm, trustworthy, quick, friendly, precise).

The directions grow out of these three, never out of a house style. Two traps pull every generated design to the
same place; avoid both unless the user asks for one of them:

- the generic admin look: indigo or default blue accent, gray everywhere, a uniform radius and the same soft shadow
  under every card;
- its fashionable opposite: warm cream with a terracotta accent, a serif display font on a tool, dark mode as a sign
  of quality.

A direction you would produce for any program has not been derived. Change what makes it generic and say what you
changed.

## 3. Directions, a model, a finished design

**No model: two or three directions**, as equals and without a recommendation (PRI-09). Make them differ in
substance, not in one shade: for example a calm one with cool neutrals and one quiet accent, a warm and friendly one
with rounder shapes and a livelier palette, a precise one with high contrast and a monospaced face for figures. For
each, write `playground/design/<direction>/README.md`:

- the idea in two sentences, tied to subject, users and feeling;
- the palette: background, surface, border, text, muted, the accent and the four state colors, for light and dark;
- the fonts and why they fit; the radius and shadow character; how much motion;
- the sidebar and bar: dark, light or in the accent's family;
- what the user should look at to judge it.

**A model** (another program, a screenshot, a brand): one direction close to it. Take its colors from the image or
the page, its fonts or the nearest free ones, its radius, density and shadows; name every place where you had to
leave it (§6).

**A finished design** (drafts, a style guide, a mockup, a prototype from another tool): one faithful rebuild. Read it
completely: every color value, the type scale and weights, spacing, radius, shadows, the states of buttons and
fields, both schemes if it has them. A screenshot is read as an image; an HTML or CSS prototype by its values. What
the design does not say (often the dark scheme, the state colors, disabled controls) is proposed by you and marked
as proposed. With a conversion that keeps the old look, the old interface's screenshots are the finished design
(CNV-03).

## 4. Writing a direction as tokens

Start from the template's `ui.json`, copy it to `playground/design/<direction>/ui.json`, and change values; never
remove a required token.

| Token group | What to decide |
| --- | --- |
| `color-text`, `color-muted`, `color-heading` | text and secondary text; headings may be darker or in the accent's family |
| `color-background`, `color-surface`, `color-border`, `color-control` | the page, cards and fields, their edges; three surfaces that are told apart without shadows |
| `color-accent`, `color-accent-text`, `color-focus` | the one color of action and choice; the text on it; the focus ring |
| `color-ok`, `color-info`, `color-warning`, `color-error` | the states; each must also work as text |
| `color-sidebar-*` (all seven or none), `color-header-background`, `color-icon` | the frame |
| `color-palette-1` … `-8` | avatars, tags and chart series: eight colors that differ in hue and keep 4.5:1 against the accent's text color |
| `font`, `font-heading`, `font-mono` | body, headings, code and figures |
| `font-size`, `line-height`, `space`, `radius*`, `line`, `outline`, `shadow*` | density and shape |
| `duration*`, `ease-spring`, `lift`, `press`, `glass-*`, `dot-gap`, `stack-step` | the character of motion and the modern layer |

- Colors are `#rrggbb`. Light values in `tokens`, dark ones in `dark`; a color missing in `dark` keeps its light
  value, which is rarely right for surfaces and text.
- Neutrals take the temperature of the accent: a cool accent with cool grays, a warm one with warm grays.
- One accent. The state colors are signals, not decoration; they stay recognizable (green, blue, amber, red) and
  differ from the accent.
- The dark scheme is not the light one inverted: surfaces get lighter as they rise (background, then surface, then
  menus), the accent gets lighter to keep its contrast, shadows matter less than borders.
- Restraint: the accent on the primary action, the selected view, links and focus; everything else neutral.

## 5. Contrast and the checks

The start check and the build refuse a token set whose pairs fall short (UI-11). Check before showing a direction:

| Pair | At least |
| --- | --- |
| `color-text` on background and surface | 4.5:1 |
| each theme color (`color-accent`, `-muted`, `-ok`, `-info`, `-warning`, `-error`) as text on background, surface and its own light shade | 4.5:1 |
| `color-accent-text` on each theme color and on each `color-palette-*` | 4.5:1 |
| `color-control` (the edges of fields) and `color-focus` on background and surface | 3:1 |
| each `color-palette-*` on the surface (chart series) | 3:1 |
| `color-heading` on background and surface | 4.5:1 |
| sidebar text, muted and active on the sidebar; active on its active background | 4.5:1 |
| `color-sidebar-focus` on both sidebar backgrounds | 3:1 |
| `color-text` and `color-muted` on the bar; `color-control` and `color-focus` on it | 4.5:1; 3:1 |
| `color-icon` on background and surface | 3:1 |

Each pair is checked in both schemes (`src/app/entrypoints/web/theme.py`, `CHECKED`); a pair whose optional token is
missing is skipped. `color-border` is decoration and not checked: a field's edge is `color-control`.

How to fix a pair: change the color's lightness, keep its hue. A light accent that fails as text on white is made
darker; a dark one that fails on the dark surface is made lighter in `dark`. Never lower a ratio to keep a color.

Where WCAG passes but APCA (shown beside every pair in the workbench) stays below what the text needs, make that text
larger or heavier, not the ratio lower (UI-14).

Then on the running dev server: the workbench's token and contrast tables, every section in both schemes, the frame
in small; later the browser tests measure every text as drawn, the focus rings and the disabled controls.

## 6. Fonts

- Geist and Geist Mono are only the template's default. Ask which fonts the program uses; the model's fonts or the
  default are the usual answers.
- Another font: free license (OFL, Apache-2.0, MIT; LIC-02), self-hosted from its npm package (Fontsource,
  `@fontsource-variable/<name>` when a variable one exists), added with `npm install --save-exact` (STK-06), only the
  character sets the UI languages need (Latin for English and German), `@font-face` in `src/styles/_fonts.scss` like
  Geist's, named in `font`, `font-heading` or `font-mono` with a system fallback, shown in the workbench's typography
  section. The old font's `@font-face` and package go.
- A commercial font of a model becomes the closest free one of the same kind, told and recorded.
- Figures in tables and counters read best in tabular numbers (`font-variant-numeric: tabular-nums`) or the mono
  font.

## 7. Showing the directions

1. Start the dev server: `scripts/dev scripts/vue.py dev`; set up the first account with the code from its log.
2. For a direction, copy its tokens over the sample: `cp playground/design/<direction>/ui.json
   config/frontend/ui.json`. The dev server builds the stylesheet again; reload the page.
3. Let the user click through what already exists: the frame and the side panel, the status page, jobs, schedules,
   the account, the administration, the sign-in island, and the workbench with every component, in light, dark and at
   a phone's width. These are the parts the program's own screens will be made of.
4. Take screenshots of the same pages in every direction with Playwright into `playground/design/<direction>/`, so
   the directions can be compared side by side.
5. After showing, put the sample tokens back (`git checkout config/frontend/ui.json`) until one direction is chosen;
   the playground topic is committed on its own (PLN-20).

## 8. Where a rule wins

A rule may stand between the model and the rebuild. Take the nearest allowed solution, tell the user in one sentence
with the reason, and write it into `records/design/`:

| Model has | Here |
| --- | --- |
| a color that falls below its contrast | the same hue, lighter or darker until it passes |
| an icon set of its own | the most similar Lucide icon for each |
| a web font from a service, a commercial font | a self-hosted free font of the same kind |
| an effect with a `data:` image or an inline style | the modern layer's way, or CSS on tokens in a partial |
| motion that ignores reduced motion | the same motion, off with reduced motion |
| a layout Tabler does not have | the frame stays; inside it CSS grid on tokens |
| color as the only signal | color plus words or an icon |

## 9. Finishing the phase

1. The user chooses a direction (or accepts the rebuild) and agrees every color and font, the sidebar, the bar,
   the icons, the borders and the headings included.
2. Its tokens become `config/frontend/ui.json`; the program's icon `config/frontend/icon.svg` is drawn from the same
   design (with `installable-app`, `scripts/dev python scripts/app_icons.py` draws the app icons in
   `config/frontend/app-icons/` from it).
3. The workbench is checked with the new tokens: tables, contrast, every section in both schemes; the screenshots of
   the browser tests are written anew, looked at and committed with the step.
4. `records/design/` holds the directions or the model with screenshots, the choice and its reason, and every place
   where a rule won (§8).
5. The building blocks of the interface the design needs are confirmed (`sortable`, `dashboard`, `panes`, BLK-04).
6. The playground topic is deleted in its own commit; then the first screen is built.

## 10. Changing the look later

A later change of the look is a change of tokens, never of components or partials: change `ui.json`, check the
contrast and the workbench, write the screenshots anew and look at every one before the commit. A change that a token
cannot express is a design decision: the user decides, and it goes through STK-06.

> **File:** `.agents/skills/aquarium-ui/references/guide-screens.md`

# Guide: building screens

How the screens of an Aquarium program are put together from the package's parts. This guide is not a rule set: the
UI rules decide, the guide shows how. The template's views are the reference (ARC-08); the workbench shows every part
live in both schemes (`/app/styleguide` in the dev container).

## 1. Patterns for the common views

Program interfaces repeat a few kinds of view. Start from the matching one; the template has an example of each.

| Kind | Built as | Example in the template |
| --- | --- | --- |
| **List** of records | `PageHeader` with export and "new" as actions; filters in a `form` row above; the list in a card (table or cards); `EmptyState`; "more" below | `JobsView`, `SchedulesView` |
| **Detail** of one record | `PageHeader` with the record's name and its actions; facts in `KeyValueGrid`; what happened in `TimelineList`; output in `LogView` | `JobView` |
| **Form** to make or change | a card with the fields in the grid, `FormProblems` on top, the buttons at the end in a `btn-list` (primary first) | `ScheduleForm`, `AccountView` |
| **Overview** with figures | `row row-deck row-cards` of `StatCard`s (with sparklines), then the charts, then what needs attention as `TileCard` or a short list | `StatusView` |
| **Settings** | groups as cards, one `SettingField` per value, where each value comes from, a restart hint | `SettingsView` |
| **A process in steps** | `StepsBar` on top, one step's form at a time, "back" and "next" | the setup island (`SetupIsland.vue`) |
| **Administration** | tiles (`TileCard` as link) to the views below `/admin/`, each leading back | `AdminView` |

**Order on a page:** what the user came for first, actions where the eye ends (the head's right side for the whole
view, a card's footer for that card), dangerous actions apart and in `outline-danger`, never the first button.

**Density.** Program interfaces are tools used again and again: compact tables (`table-vcenter`), the base font size
of the tokens, no hero areas, no marketing sections. White space separates groups, it does not decorate.

**One primary button per area.** The main action of a view or form is `variant="primary"`; the others
`outline-secondary` or `link`. Two primaries side by side make the user think.

**Width.** Long text and forms keep a readable width (the tokens `width-content`, `width-field`); lists and tables
take the whole width.

## 2. Responsive behavior

- The frame does the navigation: on a narrow screen the sidebar becomes the side panel behind the menu button. A view
  adds nothing of its own for that.
- The grid's columns stack below their breakpoint: give every column its full width first (`col-12`) and the
  narrower ones from a breakpoint (`col-md-6`, `col-xl-4`).
- A table wider than the screen scrolls inside `table-responsive` with `v-scrollable`, so the keyboard reaches it; its
  first column says what the row is.
- Buttons in a `btn-list` wrap by themselves; a toolbar with many actions keeps two or three and puts the rest in a
  `BDropdown`.
- A card that must adapt to its own width (a tile on the dashboard, a card in a pane) uses a container query in its
  partial, not a breakpoint of the window.
- Check every view at 390 × 844 (the phone of the browser tests) and at 1280 wide, in both schemes.

## 3. Custom styles

**When.** Only when the parts and the kept utilities cannot say it: a layout of its own (a calendar grid, a board),
the size of a measured area, a detail of a custom component. Not for color, size or shadow on existing parts.

**How a partial looks:**

```scss
// The total of an invoice (F-INVOICE-01): the amount large, its currency small beside it, on the card's surface.
.invoice-total {
  display: flex;
  align-items: baseline;
  gap: calc(var(--space) / 2);
  font-variant-numeric: tabular-nums;
}

.invoice-total-currency {
  color: var(--color-muted);
}

@container (width < 20rem) {
  .invoice-total {
    flex-direction: column;
  }
}
```

- A comment at the top says what the partial styles and for which function.
- Values come from the tokens' custom properties, named as in `ui.json` (`var(--space)`, `var(--color-muted)`,
  `var(--radius)`, `var(--duration)`), or from the token module (`@use "aquarium:tokens" as t;`) where Sass needs a
  value at build, as `_frame.scss` does. Never a hex color, a pixel size, a shadow or a
  duration written out.
- Class names: the component's name, then the part (`invoice-total`, `invoice-total-currency`); a component's root
  class may be its name alone. A name says what the thing is, never how it looks.
- `@use`, never `@import`; no Sass warnings; stylelint orders the properties.
- Motion in a partial checks `@media (prefers-reduced-motion: reduce)` and then moves nothing.

**Where it goes.**

| Component | Partial | Loaded |
| --- | --- | --- |
| a base component in `src/components/` or the frame | `src/styles/_<name>.scss` | `@use "<name>";` in `src/styles/site.scss`, before `modern` |
| a module's or a block's component | `src/<folder>/<folder>.scss` | `import "./<folder>.scss";` in the component that needs it; its path in the list of stylesheets in `tests/build/classes.test.ts` (a block's line between its markers) |

The class test builds every listed stylesheet; a partial missing from the list makes the classes of its components
look unknown, and the test says so.

## 4. A component of its own

Build one only after §3 of the skill found nothing. Then:

- **Name and place:** `PascalCase.vue`; in `src/components/` when several modules use it, in the module's folder
  otherwise. A comment at the top: what it shows, which part of Tabler it wraps, its rule of use.
- **Props in the template's words:** `tone: Tone` for a theme color, `label` for the words that carry the meaning,
  `title`/`subtitle`, `icon: Component` for a Lucide icon, `size` with a union of the sizes the part has, a boolean
  per variant (`simple`, `horizontal`, `dot`, `pulse`). The text always says what the color says.
- **Slots** for content the caller shapes (`actions`, `chart`, `value`), each rendered with its wrapper only when
  filled.
- **Accessibility built in:** the right element (`button`, `a`, `ul`, `dl`, `time`), names for icon-only controls,
  `aria-hidden` on decoration, a live region where it announces something, keyboard ways for every pointer action.
- **Its part's classes** belong to it alone: add their pattern and the component to `WRAPPED` in
  `tests/build/classes.test.ts`.
- **Its workbench section** in the same step: an example with demo data from `demo(language, seed)`, drawn in both
  schemes when it looks different in them, registered in `src/workbench/sections.ts` with `purpose` (its row of
  STK-02), `group`, `tool`, `schemes`; texts `vue.workbench.section.<id>.title` and `.rule` (the rule of use in one
  sentence).
- **Tests:** Vitest for what it renders and emits; the browser tests then measure its contrast, focus and names in the
  workbench, and its screenshot is written once (`--update-screenshots`), looked at, and committed.

## 5. Words on screen

| Place | Write | Not |
| --- | --- | --- |
| button | the action and its object: "Delete schedule", "Run now" | "OK", "Submit", "Yes" |
| message after it | the same verb, done: "Schedule deleted" | "Success!" |
| confirmation | what will happen and what cannot be undone, with the dry run's lines | "Are you sure?" |
| error | what went wrong and what to do: "The file is larger than 10 MB. Choose a smaller one." | "Oops", "Something went wrong", an apology |
| empty state | what is missing and how it comes: "No schedules yet" with "New schedule" | "No data" |
| label | the thing in the user's words: "Runs every" | the field's code name |
| help below a field | what is allowed, with an example | a repeat of the label |

Sentence case everywhere, no capitals for labels, no exclamation marks, no filler. One name for one thing through
the whole program, the same in the CLI's messages (shared text keys). The people who sign in are *users*. Aquarium's
own parts keep their names (Steward, Watcher, Halo …) in every language.

## 6. Icons

- Lucide only, imported one by one (`import { CalendarClock } from "@lucide/vue"`), with the class `icon`.
- Beside text an icon is decoration (`aria-hidden="true"`); alone in a button the button gets `aria-label`.
- One icon for one meaning across the program; the sidebar's icons name the views.
- On Django pages `{% icon "name" %}` takes it from `icons.svg`; the build collects the names the templates use.
- A model's icon that Lucide lacks becomes the most similar Lucide icon, told and recorded (PLN-16).

## 7. Motion

Motion answers an action or shows a change; it never decorates a page load.

| Wanted | Tool |
| --- | --- |
| an element comes, goes, changes color or opacity | Vue `<Transition>` with CSS on the tokens' durations |
| items of a list come, go or move | AutoAnimate |
| something springs, is pulled and snaps back, or leaves moving | motion-v through `src/components/motion.ts` |
| a figure counts to its new value | Number-Flow (`StatCard`, `RollingText`) |
| one view to the next, two states of a view | View Transitions (`src/app/transitions.ts`) |
| a card lifts, a button gives way, toasts stack | the modern layer, already on every such part |

With reduced motion nothing slides, springs, lifts or shimmers; only a fade remains, and the browser tests check it.

## 8. Before calling a screen done

- [ ] Starts with `PageHeader`; parts from the table of the skill; no class the stylesheet lacks.
- [ ] Loading, empty, failed and filled states seen.
- [ ] Light, dark, 390 px and 1280 px looked at.
- [ ] Tab reaches every control in order, each with a visible focus and a name; nothing needs a pointer only.
- [ ] Color never carries meaning alone; texts from i18n in every UI language.
- [ ] A new component has its section, its test and its looked-at screenshot; a new view its address in
      `PROJECT_PAGES`.
- [ ] `scripts/dev scripts/vue.py check` and the related Vitest tests green; the browser tests at the step's gate.
