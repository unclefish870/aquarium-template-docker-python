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
- Texts per command: `command.new_invoice.summary` (a short line, lowercase start, no full stop),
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
