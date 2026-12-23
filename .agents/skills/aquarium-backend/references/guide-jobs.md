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
