# Writing the Python tests

Guidance, not binding: how the tests of a module are written in an Aquarium program, from the domain rule to the
program in its folder. The binding rules are in [rules-testing.md](rules-testing.md). The examples use the module
`invoices` of `aquarium-backend` (`guide-commands.md`); the example module of the template (`modules/example`) has
the same kinds of tests to look at.

## 1. The files of one module

```
tests/unit/modules/invoices/test_invoices_domain.py       rules of the domain
tests/unit/modules/invoices/test_invoices_use_cases.py    every use case against the fake
tests/unit/modules/invoices/test_invoices_render.py       the renderer's lines
tests/unit/modules/invoices/test_invoice_numbers.py       a property-based test of a parser, if there is one
tests/fakes/invoices.py                                   InMemoryInvoiceStore
tests/contract/test_invoice_store_contract.py             the fake and the Django store, the same tests
tests/integration/test_invoices_program.py                the commands through the wired program
```

A unit test of `src/app/modules/invoices/domain/invoice.py` lies in `tests/unit/modules/invoices/`; a folder there
without its source folder fails a structural test. Test files may share a name across folders
(`--import-mode=importlib`); fakes are imported as `fakes.<name>`, helpers of `tests/support/` by their module name
(`from databases import core_database`).

## 2. The domain

The domain has no I/O, so its tests need nothing but values:

```python
MOMENT = datetime(2026, 11, 8, 12, tzinfo=UTC)


@pytest.mark.ac("M2-S1-AC2")
def test_an_amount_below_one_cent_is_refused() -> None:
    with pytest.raises(InvocationError):
        check_amount(0)


def test_a_report_of_a_dry_run_names_no_change() -> None:
    invoice = Invoice("2026-001", "Ada", 1500, "anna", MOMENT)
    assert InvoiceReport(invoice).audit_changes() == ()
```

A state machine gets one test per allowed move and one per refused move; the moves are a table, so
`@pytest.mark.parametrize` over the refused ones is the same check over many inputs.

## 3. A use case against the fake

```python
ANNA = Requester("anna", "operate", frozenset())
BEN = Requester("ben", "operate", frozenset())


@pytest.fixture
def store() -> InMemoryInvoiceStore:
    return InMemoryInvoiceStore([Invoice("2026-001", "Ada", 1500, "anna", MOMENT)])


@pytest.mark.ac("M2-S3-AC1")
def test_a_change_of_an_old_version_is_refused(store: InMemoryInvoiceStore) -> None:
    EditInvoice(store)("2026-001", amount=900, requester=ANNA, version=1)
    with pytest.raises(ChangedMeanwhileError):
        EditInvoice(store)("2026-001", amount=800, requester=ANNA, version=1)
    assert store.get("2026-001").amount == 900


def test_a_dry_run_reports_the_change_and_keeps_the_invoice(store: InMemoryInvoiceStore) -> None:
    report = EditInvoice(store)("2026-001", amount=900, requester=ANNA, dry_run=True)
    assert (report.invoice.amount, report.changed) == (900, False)
    assert store.get("2026-001").amount == 1500


def test_another_account_may_not_change_it(store: InMemoryInvoiceStore) -> None:
    with pytest.raises(NotAllowedError):
        EditInvoice(store)("2026-001", amount=900, requester=BEN)
```

For every use case: the result, each error it raises, the dry run that changes nothing, ownership (the requester's own
account, another account, an administrator, the terminal as `TERMINAL` from `app.kernel.requester`), and the version (a
stale `version=` raises `ChangedMeanwhileError`). Set up the state through the fake's constructor or the port's own
methods, and read the outcome back through the port (`store.get`), never by looking into the fake's dictionary or by a
helper the adapter does not have.

**Time** is a parameter: a use case that needs "now" takes `now: Callable[[], datetime]`; the test passes
`lambda: MOMENT` and moves it by passing another. Monotonic waits use `Clock` from `tests/fakes/jobs.py`, which moves
only when the test calls `sleep`.

## 4. The fake and its contract

The fake keeps the records in a dictionary and behaves like the adapter in everything a caller can see: the same
order, the same errors, the same paging by key, the same version check. It does nothing the adapter does not.

```python
class InMemoryInvoiceStore:
    """The fake of the invoice store (QUA-09); the contract test keeps it honest."""

    def __init__(self, invoices: Iterable[Invoice] = ()) -> None:
        self._invoices = {invoice.number: invoice for invoice in invoices}

    def replace(self, invoice: Invoice, *, version: int | None) -> Invoice:
        current = self._invoices.get(invoice.number)
        if current is None:
            raise InvoiceNotFoundError("invoice_not_found", number=invoice.number)
        if version is not None and version != current.version:
            raise ChangedMeanwhileError("invoice_changed", number=invoice.number)
        stored = replace(invoice, version=current.version + 1)
        self._invoices[invoice.number] = stored
        return stored
```

The contract test runs every test against both, through the port's type:

```python
@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> InvoiceStore:
    if request.param == "fake":
        return InMemoryInvoiceStore()
    core_database(tmp_path / "core.sqlite", tmp_path)   # the schema of core and program database
    return DjangoInvoiceStore()


def test_a_change_with_an_old_version_is_refused(store: InvoiceStore) -> None:
    store.add(_invoice())
    store.replace(_invoice(amount=900), version=1)
    with pytest.raises(ChangedMeanwhileError):
        store.replace(_invoice(amount=800), version=1)
    assert store.get("2026-001").amount == 900
```

What belongs in the contract: every method with its normal case, its errors, the order and the pages, the version,
the cleanup of an account (`forget_owner`), and the limits a constraint of the table enforces. When the contract
test finds a difference, the fake changes; the use case tests then show what the difference meant.

## 5. Property-based tests

Every parser, loader, format and check of names or paths of Aquarium Core has a Hypothesis test, and the project's
own get one when the user chose property-based tests at setup (QUA-12): the generated inputs find the case nobody wrote
down.

```python
NUMBERS = st.from_regex(r"\A[0-9]{4}-[0-9]{3}\Z")
ANY_TEXT = st.text(st.characters(codec="utf-8", exclude_characters="\x00"), max_size=40)


@given(NUMBERS)
def test_every_valid_number_is_read_back_as_written(number: str) -> None:
    assert str(InvoiceNumber.parse(number)) == number


@given(ANY_TEXT)
def test_any_other_text_is_refused_with_its_own_error(text: str) -> None:
    assume(not re.fullmatch(r"[0-9]{4}-[0-9]{3}", text))
    with pytest.raises(InvocationError):
        InvoiceNumber.parse(text)
```

Good properties: read back what was written (round trip), never crash on any input but refuse with the program's
error, stay inside the roots for any path, keep the order for any list. A property that only repeats the code's
formula is no better than a tautological example.

The profiles are in `tests/conftest.py`: `fast` (50 examples) in the fast and check gates; in the verify and full gates
the test package decides: `fast` for `light` and `standard`, `standard` (200) for `heavy`, `full` (1000) for `complete`,
all without a deadline. A test that writes files takes `tmp_path_factory.mktemp(...)` inside the test, since a
function-scoped `tmp_path` is shared by all examples. A strategy for a type of the program used in several files goes
into `PROJECT_STRATEGIES` of `tests/support/project_strategies.py`, a file of the project, which `tests/conftest.py`
registers (`st.register_type_strategy`) as it does `Path` and `JsonValue`. A command's result that nests lists of
records in lists gets one there with short lists: Hypothesis's general form of it can be too large (`data_too_large`)
for the contract that every result conforms to its JSON schema (CLI-06).

## 6. The program through the CLI

The `cli` fixture runs a command line as the program does, wired against empty volumes in `tmp_path`:

```python
@pytest.mark.ac("M2-S3-AC4")
def test_edit_invoice_asks_before_it_changes(cli: Callable[..., Run]) -> None:
    assert cli("new", "invoice", "2026-001", "--customer", "Ada", "--amount", "1500").code == ExitCode.SUCCESS
    run = cli("edit", "invoice", "2026-001", "--amount", "900", stdin=Answer("n\n"))
    assert run.code == ExitCode.ABORTED                          # "no" at the question
    shown = json.loads(cli("type", "invoice", "2026-001", "--json").stdout)
    assert shown["invoice"]["amount"] == 1500


def test_edit_invoice_without_a_terminal_needs_yes(cli: Callable[..., Run]) -> None:
    cli("new", "invoice", "2026-001", "--customer", "Ada", "--amount", "1500")
    assert cli("edit", "invoice", "2026-001", "--amount", "900").code == ExitCode.USAGE
    assert cli("edit", "invoice", "2026-001", "--amount", "900", "--yes").code == ExitCode.SUCCESS
```

`ExitCode` comes from `app.kernel.exit_codes`, `Answer` (standard input that counts as a terminal) and `Run` from
`conftest`. A refusal of the business is `ExitCode.INPUT`, a malformed argument `ExitCode.USAGE` (ARC-11). `events`
captures the log records (`logged(events, Event.X)` gives a record's fields); `environ=` passes variables to the
program.

## 7. The web and the API

`web()` gives the Django interface of the wired program with a browser-like client; the first account `anna` is an
administrator:

```python
def test_the_invoices_list_pages_by_number(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in()
    for n in range(3):
        body = {"number": f"2026-00{n}", "customer": "Ada", "amount": 100}
        assert browser.call("/api/v1/new/invoice", body).status_code == 200
    first = browser.client.get("/api/v1/dir/invoice?limit=2").json()
    assert [i["number"] for i in first["invoices"]] == ["2026-002", "2026-001"]
```

What to check here and nowhere else: sign-in and roles (`sign_in("ben")` and the refused call), `If-Match` and 412 on
a change, the CSRF token (the client sends it; a call without it is refused), the status codes of each error. Every
response a test opens is read or closed; a request that never ends fails the test. A list that many accounts read gets
its number of queries in `tests/integration/test_query_counts.py`, so that a query per row shows at once.

## 8. Structural tests

A rule about the repository that would erode silently gets a test in `tests/structure/`: every file of a kind is
registered, no module imports another's inside, every text key exists in every language. Write two tests: the check
over the repository, and a check that the rule finds a breach in a small made-up input
(`test_the_mirror_check_finds_a_folder_without_its_source`), so that a check that finds nothing is not mistaken for a
clean repository.

`test_facts_in_code.py` reads the code the module adds: when it names a new collection or a file the module reads, the
facts move into the database; only for logic does `config/build/facts_in_code.toml` get an entry (DAT-15).

## 9. A regression test

A bug gets its test before its fix: at the lowest level that shows the symptom, named for the behavior that must
hold (`test_an_invoice_number_with_spaces_is_refused`), red with the bug, green with the fix. When the bug came
through a level that should have caught it (a fake that differed from the adapter, a property nobody stated), that
level gets its test too.

## 10. Leaving nothing behind

`tests/conftest.py` cleans up after every test what a started program leaves: claims on database files, cache
shards, documents, audit threads, root log handlers, the flag `serve` sets against new databases. A new kind of
resource that a program keeps open (a thread, a pool, a file) gets its own autouse fixture there, or the next test
in the same worker inherits it. Before any test module loads, `tests/conftest.py` also removes what a commit's hooks
hand the tests: the variables that bind Git to one repository (`git rev-parse --local-env-vars`) and those of
`scripts/hooks/pre-commit`. Inherited, `git add` in a test's throwaway repository writes into the commit's index,
and `scripts/dev` called by a test passes the hook's folder on. A test that needs one of them sets it with
`monkeypatch.setenv`.
