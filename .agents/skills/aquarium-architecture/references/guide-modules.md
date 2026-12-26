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
