# Code under `serve`: time, threads, processes, memory, streams

What module code meets once `serve` runs it, and how to write it so that the Stewards, the Watcher and the Regulator
never have to step in. The binding rules are CTR-15 and CTR-16 in [rules-processes.md](rules-processes.md); the code
is in `entrypoints/web/serve.py`, `entrypoints/web/steward.py`, `entrypoints/watcher.py`, `platform/regulator.py`
and `platform/memory_regulator.py`.

## 1. Where a piece of code runs

| The code | Runs in | Its limit |
| --- | --- | --- |
| a command called from the Vue app or the API | a thread of a web worker (Granian WSGI with Django) | ten seconds before the answer begins |
| the same command from the command line or the shell | the command line's process, announced to its Steward | ten seconds, 600 with `long` |
| a `queued` command, a task with items | a job in the worker process, in a job process or in threads of the item pool | the command's `time_limit` in minutes, else none |
| a schedule's run | the clock loop queues it as a job | as a job |
| a call to MCP over the network (block `external-access`) | MCP's Granian | as a call |

The same use case runs in each of them, so it may rely on none of them: no request object, no terminal, no worker that
lives long.

## 2. The life of a request

1. The web's Steward takes the whole body (at most 8 MiB, else 413; without a length 411 from the worker), gives it a
   new request ID (`X-Request-Id`) and the caller's address, and sends it to the worker with the fewest short requests
   open. While no worker has a place it holds the request, for up to 60 seconds.
2. The worker's thread runs it. A request that may change data (`POST`, `PUT`, `PATCH`, `DELETE`) runs in one
   transaction with its answer: the answer is stored in the commit of the change (`platform/once.py`).
3. If the worker ends, answers 503 (a commit that lost against another writer, a restore), or has not begun the
   request after two seconds, the Steward sends it again with the same ID to a worker. A change that was committed
   finds its stored answer and is not made twice.
4. A request that ended a worker twice is a poison request: 500 with the request ID, never sent again.

What follows for module code:

- **A `GET` may run twice, even at the same time** (sent again after two seconds while the first still runs). It must
  change nothing; anything it changes is a command with `changes_data`, which the catalog makes a `POST`.
- **An effect outside the databases cannot be rolled back**: a file under `/data`, a call to another service, a
  notification. It comes after the commit (`transaction.on_commit()` in the adapter) or in a job, and where it is
  sent, the receiver gets a key that makes a second delivery harmless (`idempotency_key`; `aquarium-data` §7,
  `aquarium-backend` guide-outside).
- **A commit that lost is not an error of the module.** The platform answers 503 with `Retry-After: 0`, and the Steward
  sends it again; never catch the database's busy error to retry in the module (DAT-11).

## 3. Ten seconds

The Watcher marks every request; one that has not begun its answer after ten seconds gets its stacks written to the log
(`watcher_request_stuck`) and its worker ended, and the Steward sends it again, where it hangs again and becomes a
poison request. A command line call has the same ten seconds, a `long` command 600. So:

| Work | Way |
| --- | --- |
| more than a few seconds, or more than 10 MiB to or from a service | `queued`: the API answers 202 with the job; the app polls it (`aquarium-backend`, guide-jobs) |
| a heavy read the interface needs at once | make it cheap: an index, a page (`dir` pages), a value a job computed beforehand; `long` helps only the command line |
| waiting for another service | inside a request only a call the service answers within a few seconds: there `outgoing` gives a call 3 s to connect and 8 s in all, tries included, and then ends it with `outgoing_request_too_long`, so that the request answers before the watcher ends it; anything slower is a job; a transfer above 10 MiB inside a request is refused (`outgoing_stream_in_request`) |
| an external program | the tool runner with `tools.timeout_seconds` (600), inside a job unless it is quick |
| sleeping, polling, waiting for a lock | never in a request; a job with items, or the clock loop |

A job has no ten seconds: its executor keeps the command's `time_limit` and stops it like `stop job` when it runs out
(`job_time_limit`).

## 4. Answers that flow

An answer that has begun may flow for days; the Steward passes it on and the Watcher no longer counts its time. When
its worker ends in the middle, the Steward continues it on another worker, which works only when the answer allows it:

- **A download** answers `Range` requests with `If-Match` on a strong `ETag` of exactly those bytes.
- **A stream of events** numbers each event and continues after `Last-Event-ID`; one event holds at most 1 MiB.
- **Anything else**, such as an export computed while it is sent, is a job that writes a file, which is then
  downloaded (DAT-06).

`tests/structure/test_streams.py` checks every answer that flows. Live updates of the interface are polling with
`after` and an ETag, never a stream (UI-02).

## 5. Threads and processes

A web worker has up to 32 threads, the Regulator runs between two and one worker per core, jobs run in their own
processes, and the command line is a process of its own. Every one of them may run the same code at the same moment.

- **No module-level state that changes.** A dict, a list, a counter or a "last value" at module level is per process
  and per moment: another worker never sees it, a renewed worker loses it, two threads change it at once. State lives
  in the database; a copy for speed lives in Halo (`aquarium-data`).
- **Check, then act, is a race.** "Does it exist? Then create it", "read the count, write count + 1", "is the status
  `open`? then close it" break with two requests at once. Use a unique constraint and handle its refusal, an update
  with the condition in its `WHERE` (`UPDATE … SET n = n + 1`), or a version (`versioned`, If-Match).
- **A lock in memory protects one process only.** A `threading.Lock` is right for a structure of the process itself,
  never for data other processes write.
- **Lazy setup at the first call** happens in 32 threads at once: build it at the start in the module's wiring (`src/app/wiring.py`), or guard it.
- **Threads** in `src/` are `ProgramThread` (`kernel/threads.py`), so that their database connections are closed; a
  module starts none for its work, it uses a job with items, whose pool the program sizes.
- **A process pool** of a job logs through a queue to its parent (`platform/parallel.py`, LOG-07); a module never
  starts one of its own.

## 6. Memory

What counts is what the container cannot give back: the processes' own memory, the tmpfs `/run/aquarium` (Halo 2,
sockets, marks, state files), `/dev/shm` (the databases' shared files) and `/tmp`. The memory regulator aims at 75–80%
of the limit and takes from the caches first.

| Cause | What it does | Instead |
| --- | --- | --- |
| a list of every record, a file read whole | grows with the input until the kernel ends the process | stream: iterate rows, read in pieces, write as you go (DAT-08) |
| a module-level dict as cache | grows per request, never freed, outside every budget | Halo, with its kind in `PROJECT_CACHES` of `tests/support/project_stores.py` (DAT-18) |
| a list a job collects to sort or join | the whole input in memory | a temporary SQLite database through `ScratchDatabases` (`aquarium-data`), or the data's own table with an index |
| `/tmp` used for a large file | `/tmp` is 128 MiB in memory | small and short-lived only; intermediate data through `ScratchDatabases`, which moves on to `/config/work/` or `/data/.work/`; the upkeep removes what an ended process left there |
| a worker that holds references by accident (listeners, closures, a growing list in a long-lived object) | the worker's memory grows | find it with `tracemalloc` (guide-performance); the Regulator renews a worker above 768 MiB and Granian's own net at 1 GiB, which hides a leak but does not fix it |

When the memory still runs out, the emergency mode steps in (CTR-16) and, past it, the kernel ends a process: the
Steward sends its requests again, and an end by the OOM killer counts toward no poison request; after three such ends
a request gets 503.

## 7. Waits outside the program

A request whose thread waits for another service holds a place of its worker without using the CPU. The gateways to
the outside (the relational database gateway, `outgoing`) report such waits on the worker's waiting board
(`platform/waiting_board.py`); the Steward then gives that worker further requests instead of the Regulator starting
workers only to wait. A module gets this by calling out only through the gateways; a client of its own (a bare
`httpx`, `requests`, `urllib`, a driver) bypasses the board, the timeouts, the allowed addresses and the log
(`aquarium-security`).

## 8. Start and stop

- **Start:** a short child migrates the databases and makes the one-time setup code; then the Watcher, the Stewards,
  the Scribe, two web workers and the worker process start. While `serve` starts, `health` is unhealthy; Docker's start
  period covers it.
- **Stop:** `docker stop` gives 60 seconds (`stop_grace_period`). The Stewards stop taking requests first, the workers
  finish theirs, running jobs get `jobs.shutdown_grace` (45 seconds) to end their item and save their state, then they
  are stopped and marked interrupted; a `repeatable` command is queued again at the next start (DAT-10). A job's item
  must therefore be small enough to end within that time, or save its progress as it goes.
- **Restore:** `serve` switches the files while no process has them open; the Watcher ends every registered process
  still there after five seconds, and new calls wait (503) until the switch is over (BAK-04). Nothing of a module may
  keep a database file open outside the platform's connections.

## 9. Granian in this program

Granian is the HTTP server of every way in, started by `serve` with fixed options (`entrypoints/web/serve.py`):

| Process | Interface | Options that matter |
| --- | --- | --- |
| web worker | WSGI with Django, factory | one worker per Granian, its own Unix socket (`--uds`, mode of `/config`'s group), 32 blocking threads, backpressure 32, `--respawn-failed-workers`, `--workers-max-rss 1024` as a last net, no WebSockets, no access log, warnings only, `granian_log`'s configuration |
| MCP (block `external-access`) | ASGI, factory | one worker on its own Unix socket, `--respawn-failed-workers`, `--workers-max-rss 1024`, no WebSockets, no access log |
| a Steward | ASGI, factory | `0.0.0.0` and the published port, one worker, backpressure by the requests it may hold |

Why they are what they are:

- **One Granian worker per process**, because `serve` and the Regulator decide how many web workers run and drain each
  one; Granian's own `--workers` would hide them from the Steward.
- **WSGI with threads**, because Django's ORM and the program's code are synchronous here; `async` code or
  `asyncio.run` in a request still holds its thread for the whole wait and only adds a loop per request.
- **No access log of Granian:** the program logs `web_request` without query strings (LOG-10). **No Granian metrics:**
  `/metrics` is the program's own (LOG-13). **No TLS, no HTTP/2 in Granian:** HTTPS ends at the user's reverse proxy
  (SEC-07). **No `--reload`:** the program runs as built; the interface has its own dev server.
- **No `net.ipv4.tcp_migrate_req`:** the Steward holds requests while a worker goes, and the setting stops the
  container on kernels older than 5.14.

A program's agent does not change these options. After an update of Granian, its release notes are read for renamed or
changed options (Granian has renamed some before: `--threads` became `--runtime-threads`, `--log-access` became
`--access-log`), and the end-to-end and load tests of the image gates check that `serve` still starts and answers.
