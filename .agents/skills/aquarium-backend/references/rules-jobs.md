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
