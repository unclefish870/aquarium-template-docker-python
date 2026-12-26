---
name: aquarium-architecture
description: "Where code belongs in an Aquarium program: the modular monolith (business modules with domain, application and adapters; kernel; platform), the composition root bootstrap.py, cutting modules, public interfaces, modules working together without imports, ports and their depth, import-linter contracts, one canonical pattern per concept, the error hierarchy, the Glass Wall, the Aquarium Principles as measure of a new idea, building blocks (kept, pruned, restored, markers), reviewing the structure. Use when: planning the module cut, adding or splitting a module, deciding where code goes, letting one module use another, designing a port, wiring in wiring.py, an import-linter contract or layout test fails, keeping, pruning or restoring a building block, editing a file with block markers, reviewing the architecture. Not for: writing a command, use case or job (aquarium-backend), tables, documents and the gateways' use (aquarium-data), the Vue app's folders (aquarium-frontend), tests and gates (aquarium-testing)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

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
