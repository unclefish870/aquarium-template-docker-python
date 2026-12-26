---
name: aquarium-operations
description: "How an Aquarium program runs and is watched: serve and its processes (Stewards, Watcher, Granian web workers, worker process), limits for module code (10 s per request, many threads and processes, bounded memory, resumable streams), logging (event enum, levels, fields, error IDs), the event table, /metrics, status, health, reading a running program, measuring first, the Regulator (two caps, emergency mode), scripts/doctor. Use when: writing a log call or adding an event; something is slow, times out, grows in memory, freezes or restarts; reading status, health, dir event, type error, dir metric or the container log; explaining a 503, 500 or 413 or a memory_stage warning; questions about workers, cores, memory limits, WEB_MAX_WORKERS or JOBS_MAX_PARALLEL; checking a host. Not for: image, Compose and deployment files (aquarium-container), commands, jobs, outside calls (aquarium-backend), caches and tables (aquarium-data), a reproducible bug (aquarium-debugging), gates and test depth (aquarium-testing)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-operations

How the program runs, is watched and stays within the machine. Three things matter most:

1. **The supervision is built; module code only has to fit into it.** `serve`, the Stewards, the Watcher, the
   Regulator and Granian's settings are part of the template and are not changed for a program. A module fits when a
   request answers within ten seconds, nothing in memory is shared between threads or processes, nothing grows without
   a bound, and every answer that streams can be continued (CTR-15). Code that does not fit is ended by the Watcher,
   and the caller only sees it as slow.
2. **Every log line is an event of the enum with fields.** The user reads messages, the operator reads events, and
   neither ever sees a secret (LOG-01, LOG-06, LOG-11). A new event is one member in `kernel/events.py` and one row in
   `docs/operations.md`.
3. **Measure first, then change.** The program fits itself to the machine every second; there is nothing to tune but
   Docker's limits and two optional caps (CTR-16). A speed or memory problem is found in `/metrics`, `status` and a
   profile, never guessed, and a fix is measured again with the same input.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. How a command, a job or a call to another service is written is in
`aquarium-backend`; caches and where data lives in `aquarium-data`; the image and the run settings in
`aquarium-container`.

## 1. When a change touches operations

| The change | Where | Section |
| --- | --- | --- |
| something worth an operator's attention happens in a module | a log call with an event; a new member in `kernel/events.py`, a row in `docs/operations.md` | §4, [guide-logging.md](references/guide-logging.md) |
| an error the program cannot handle | raise from the error hierarchy (ARC-09); the entry point logs it with its error ID | §4 |
| work that may take longer than a request | `queued` (a job) or, for the command line only, `long` (`aquarium-backend`) | §3 |
| an answer that streams (a download, a feed) | `Range` with a strong `ETag`, or `Last-Event-ID`; otherwise a job that writes a file | §3, [guide-runtime.md](references/guide-runtime.md) §4 |
| a slow page, command or job | `/metrics` by route, `status`, a profile, then the fix | §7, [guide-performance.md](references/guide-performance.md) |
| memory that grows, a worker renewed often, `memory_stage` | `status`, `/metrics` `memory_*`, the module's collections and caches | §7, §8 |
| a program that hangs, restarts or answers 503/500 | `dir event`, `type error`, the Watcher's and the Stewards' events | §6, [guide-diagnosis.md](references/guide-diagnosis.md) |
| a question about workers, cores, memory or limits | Docker's `cpus:`/`mem_limit:`, `WEB_MAX_WORKERS`, `JOBS_MAX_PARALLEL` | §8 |
| a host before its first start | `scripts/doctor` on the host | §9 |

## 2. The processes

`serve` is PID 1 and supervises everything; nothing else starts a process, a thread pool, a server or a port.

| Process | What module code meets there |
| --- | --- |
| web worker (`web-1`, `web-2` …), Granian WSGI with Django, 32 threads, its own Unix socket | every request of the Vue app and the API; ten seconds before the answer begins |
| worker process | the clock loop and the job runner; jobs run in it or in job processes (DAT-10) |
| job process | a queued command or task with items; its command's `time_limit`, no ten seconds |
| command line (`docker compose exec app <program> …`) | a call announced to the command line's Steward; ten seconds, `long` commands 600 |
| the web's Steward (port 8080), MCP's Steward | hold and send every request again; never open a database |
| the Watcher | measures, watches every process with a database, runs the Regulator; opens no database |
| the Scribe | the one writer of the documents (DAT-07) | <!-- aquarium:variant reef -->

The Steward makes a worker that ends invisible to the caller: it sends the request again with the same request ID,
and a request that changes data runs exactly once because its answer is stored in the commit of its change
(`platform/once.py`). The Watcher ends a process whose request runs past its limit, logs its stacks, and `serve`
starts it again. All of it in [rules-processes.md](references/rules-processes.md) (CTR-15, CTR-16) and, as the
user reads it, in `docs/operations.md`.

## 3. Code that runs well under `serve`

| Limit | Holds for | What to do |
| --- | --- | --- |
| **ten seconds** before the answer begins | every request of the web and the API, every plain command line call | longer work is `queued`; `long` gives only the command line 600 seconds, the web still ten |
| **32 threads per worker, several workers and processes** | all module code | no module-level state that changes; state lives in the database or in Halo (`aquarium-data`); `ProgramThread` for a thread, never a bare one (`kernel/threads.py`) |
| **8 MiB per request body** | uploads, imports | the program's chunked upload (UI-19); a larger body gets 413 |
| **an answer may flow for days** | downloads, feeds | it must be resumable: `Range` + `If-Match` on a strong `ETag`, or `Last-Event-ID` (`tests/structure/test_streams.py`) |
| **memory the Regulator budgets** | caches, lists, files read whole | every collection has a bound; data that grows with the input is streamed (DAT-08); caches only through Halo (DAT-18) |
| **`/tmp` is 128 MiB in memory** | tools' temporary files | small, short-lived files only; it counts toward the container's memory |
| **a worker renewed after a day or 768 MiB** | anything kept in a worker's memory | never rely on a worker living long; nothing kept there is lost when it goes |
| **every wait outside the program** | other services, an external database, tools | through the platform's gateways (`outgoing`, the external database), which report the wait on the waiting board, and `outgoing`'s timeouts; a tool through the tool runner and its timeout |

Request IDs make sending again harmless only where the program can see it: a request that changes data must be a
`POST`, `PUT`, `PATCH` or `DELETE` through the catalog (`changes_data`), never a change behind a `GET`. Details and
the reasons: [guide-runtime.md](references/guide-runtime.md).

## 4. Logging

```python
import logging
from app.kernel.events import Event

logger = logging.getLogger(__name__)

# IMPORT_ROW_SKIPPED: a member the module added to Event
logger.warning(Event.IMPORT_ROW_SKIPPED, extra={"file": name, "row": number, "reason": "date_invalid"})
```

- **One logger per module** with `__name__`; configured once in `bootstrap.py` from `config/backend/logging.yaml`
  (LOG-02). Never `print`, never `basicConfig`, never a handler of the module's own.
- **The message is a member of `Event`**, the context goes into `extra` as fields with short, fixed names. A text
  message is a library's (`external_message`). Never an f-string, never a sentence.
- **The level by LOG-04:** `debug` per item and tool call, `info` for starts, ends, phases and changes, `warning` for
  something skipped that the run survives, `error` for an operation that failed, `critical` when the program aborts.
- **An error that ends the command is raised, not logged:** the entry point logs `command_failed` or
  `unexpected_error` with the error ID and shows the ID to the user (LOG-05). Log an error yourself only when the run
  goes on, or when the failure is an event of its own that notifies (`backup_failed`); `error` gets its ID by itself.
- **No secret, no personal data beyond what the event needs, no query string, an address with scheme, host and port
  only** (LOG-10, LOG-11). The secret filter masks what it knows; what it does not know must never be passed.
- **A new event:** a member in `kernel/events.py` (between block markers when it belongs to a block), a row in the
  table "Log events" of `docs/operations.md` with level and fields (`test_every_log_event_is_documented`), a `caplog`
  test (LOG-12), and, if the user should hear of it, an entry offered for `notifications.events` (UI-16).
- **Progress is not logged per item:** the job reports items done, the CLI shows the bar (`Output.progress`), the app
  the job's progress (LOG-01).
- **Changes are audited by the catalog** (`changes_data`, `deletes_data`); a use case adds before and after through
  `audit_changes()` (LOG-14), never a log line instead.

How to name events and fields, the levels with examples, the event table, tests and reading the log:
[guide-logging.md](references/guide-logging.md).

## 5. Metrics, status and health

Measured without a line of module code: every request by route, method and status; every write transaction and lost
try per database; every job run per command; the Stewards, the Watcher, the Regulator, memory and caches, the
web vitals (LOG-13). `status` shows the machine, the Regulator, memory, caches and the last 24 hours; `health`
runs the checks of the Docker health check. A module adds nothing to them in the normal case:

- **A slow command is visible as its route** (`requests_*` with `route`), a slow job as its command (`job_run*`).
- **A new series is platform code** (`Meter.add` with a name and fixed labels, written by the `Flusher`, rendered in
  `entrypoints/web/metrics.py`, a row in `docs/operations.md` "Measurements"). Labels take only values from a small
  fixed set, never a user, a path, an ID or a free text; no metrics library.
- **A module's external dependency** shows on the status page through its connection need (`aquarium-backend`); it
  never makes `health` fail.
- **`health` is not extended for a module's wish.** It answers "can the container serve"; a check that fails marks the
  whole container unhealthy, and some systems restart it then.

## 6. Reading a running program

In this order, from the cheapest; every command also works through the API and, with the block `external-access`,
through MCP:

1. **`status`** (`--json`): version, Regulator, memory and caches, Watcher, tools, the last 24 hours.
2. **`dir event --level warning --since 12h`**, then **`type error <ID>`** for an error ID the user saw.
3. **The container's log:** `docker compose logs --since 1h app | grep 'event=watcher_'` (logfmt, one line per
   event); with `log.files` on, `/config/logs/error.log` has the tracebacks.
4. **`dir metric`** or `/metrics` for the numbers; **`dir job`**, `type job <n>` for a job; **`dir audit`** for who
   changed what.

What each Watcher, Steward and Regulator event means and what the agent does about it:
[guide-diagnosis.md](references/guide-diagnosis.md). A reproducible bug is then found in `aquarium-debugging`.

## 7. Performance and memory

1. **State the workload:** how many items, how large, how many users at once (`data_amount` and the users of the
   plan). A finding that never meets that scale is a note, not a fix.
2. **Measure where the time goes:** `requests_seconds_*` by route, `sqlite_retries_*`, `job_run_seconds_*`;
   `cProfile` for a command, `scripts/benchmark` for a job, the load test for many users (QUA-08, QUA-14).
3. **Find the cause in the code:** a query per item, a scan inside a loop, a file read whole, a collection without a
   bound, a resource not released, a wait without a timeout, two threads changing one value.
4. **Fix the measured cause, the smallest change first;** a change the user would notice (a page size, a result
   shape, a schema) only with the user's yes.
5. **Measure again with the same input** and keep the numbers in the step's report; a fix that measures no better is
   reverted.

The checklists for hot paths, memory, leaks, concurrency and outside calls, the tools and the report:
[guide-performance.md](references/guide-performance.md).

## 8. Capacity, memory limits and the emergency mode

The program measures cores, quota, memory and pressure every second and fits itself (CTR-16): web workers between two
and one per core, jobs on the cores the web leaves, caches within budgets aimed at 75–80% of the limit, and only then
the emergency mode (stage 1: jobs one at a time; 2: one web worker fewer per step; 3: no new jobs). What the user
can set, and the agent may suggest:

| Wish | Answer |
| --- | --- |
| a smaller share of the host | Docker's `cpus:` and `mem_limit:`; the program measures and fits everything to them |
| fewer web workers or fewer jobs at once | `WEB_MAX_WORKERS` (never below 2), `JOBS_MAX_PARALLEL` (never below 1); empty by default, a value above the measured one changes nothing |
| more speed | measure first (§7); more workers only help while requests wait for one (`steward_*` waits) |
| a memory limit | the peak `docker stats` shows under normal use plus half of it; a limit too low keeps the program in stage 3 |
| `memory_stage` warnings | every cache already holds its least: give the container more memory |

Thresholds, waiting times and the worker range are constants backed by the load test, never settings. A program's
agent does not change them; a measured defect in them goes into `records/standards-feedback.md`, sent to Aquarium
only with the user's consent (`aquarium-main`).

## 9. The host check

`scripts/doctor` runs on the host before the first build and start, not in a container. It reports `ok`, `note`,
`warning` or `failed` per check (system, Git and Docker, kernel 5.3 for the Watcher, architecture, at least 1 GiB of
memory, the clock, free space, under WSL2 the Windows drive, the limit of Docker's build cache) with the fix for that
system; it exits `1` only on a failure. The agent runs it when the user sets up a computer or a start fails for no
visible reason, reads every warning to the user, and changes the host only with the user's yes (`aquarium-container`
§6). A build cache without a limit grows until the disk is full and, under WSL, stops WSL in the middle of a run: the
agent shows the user the `daemon.json` entry doctor names, which needs `sudo` or Docker's settings, and checks it
afterward with doctor. Everything of the project in Docker has an expiry date (CTR-17): pinned images while
`targets.toml` pins them, the project's own images and Compose objects while current, a test run's leftovers
(`aquarium-e2e-*`) for 7 days, older pins and builds at once. doctor names each expired item with its command, and
under WSL2 a virtual disk far larger than what it holds; the agent reads them to the user, removes only after the
user's yes, and never touches Docker objects of other programs. These limits hold on Linux and macOS as well, not only
under WSL: the build cache needs its limit everywhere, and the disk file of a Mac's Docker VM does not shrink by
itself either. `scripts/doctor --space` is the part `scripts/gates` runs before heavy runs. The table of checks is in
`docs/installation.md` "Checking a computer", the limit and how to give room back in "Disk space and Docker's build
cache", the classes in "Leftovers in Docker".

## 10. Commands

| Command | Does |
| --- | --- |
| `docker compose exec app <program> status`, `status --json` | the program now and its last 24 hours |
| `docker compose exec app <program> health` | the health check's checks; exit `0` or `1` |
| `… dir event --level error --since 12h`, `… export event` | warnings, errors and job events from the event table |
| `… type error E-3F9A` | one error with its fields and masked traceback |
| `… dir metric`, `/metrics` (administrators) | the counted series; everything measured |
| `… dir job`, `… type job <n>`, `… dir audit` | jobs; the audit log |
| `docker compose logs -f app`, `docker stats` | the log of every process; the container's CPU and memory |
| `scripts/dev python -m cProfile -s cumtime -m app <command>` | where a command spends its time |
| `scripts/dev scripts/benchmark -- run <task> {folder} --yes` | a job's time and peak memory per executor |
| `scripts/gates verify`, `full` | among the image gates, the load test against the image, except with the test package `light` (QUA-14) |
| `scripts/doctor` | checks the host |

## 11. Rules of this area

| Rule | In one sentence |
| --- | --- |
| LOG-01 | Three channels: messages for the user, progress, the log for tracing; the log is never a data source |
| LOG-02 | The standard library's `logging`, one logger per module, configured once from `logging.yaml` |
| LOG-03 | Every event is one logfmt line with fixed keys, ISO 8601 time with offset and milliseconds |
| LOG-04 | Fixed meaning of the levels; `-v`, `-vv`, `-q` for commands, `log.level` for `serve` |
| LOG-05 | Every error and critical event has an error ID, shown to the user; browser errors take the same way |
| LOG-06 | Every event name is a member of one enum, documented and checked; the mandatory events |
| LOG-07 | Processes of a pool log through a queue to the main process |
| LOG-08 | stderr by default; optional rotating files on `/config/logs`, shared by every process |
| LOG-09 | Warnings, errors and job events also in the event table, bounded, read by polling and `dir event` |
| LOG-10 | Per request method, path, status and duration, without query strings; `/health` not logged |
| LOG-11 | No secret in any log; addresses with scheme, host and port only; logs stay local |
| LOG-12 | Tests check the mandatory events, the error ID and the absence of secrets with `caplog` |
| LOG-13 | `/metrics` in Prometheus' text format, custom code, summed over every process; web vitals |
| LOG-14 | Every change recorded in the audit table: who, when, what, which way, before and after, never lost in silence |
| CTR-15 | `serve` supervises every process; the Stewards hold and resend requests; exactly once; the Watcher |
| CTR-16 | The Regulator fits web workers, jobs and memory to the machine; two optional caps; the emergency mode |

All in [rules-logging.md](references/rules-logging.md) and [rules-processes.md](references/rules-processes.md). Close
by: ARC-09, ARC-10 (in `aquarium-architecture`); DAT-03, DAT-07, DAT-08, DAT-11, DAT-17, DAT-18 (in `aquarium-data`);
DAT-10, UI-02, UI-16, UI-19, UI-20 (in `aquarium-backend`); QUA-08 (in `aquarium-code-quality`); QUA-14 (in
`aquarium-testing`); SEC-07, SEC-08 (in `aquarium-security`); CTR-10, CTR-12 (in `aquarium-container`).

## 12. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `print()` or `logger.info(f"Imported {n} rows from {path}")` | `logger.info(Event.…, extra={"rows": n, "file": name})` |
| `logger.exception(...)` and then `raise` | raise; the entry point logs it once with its error ID |
| `except Exception: logger.error(...)` and carry on | catch what the module can handle; the rest reaches the entry point |
| `extra={"name": …}`, `extra={"msg": …}` | names `LogRecord` keeps raise `KeyError`; a field name of its own (`user`, `file`) |
| structlog, loguru, JSON logs | the standard library and logfmt (LOG-02, LOG-03) |
| Sentry or another error service, sending logs out | logs stay local; the error ID connects the user's message to the record (LOG-05, LOG-11) |
| `prometheus_client`, a counter per user or per path | custom counters with a few fixed label values (LOG-13) |
| Granian's `--workers`, `--workers-lifetime`, `--access-log`, `--metrics`, TLS options | `serve` starts Granian with fixed options; the Regulator, the Watcher, `web_request` and `/metrics` do that work |
| `gunicorn -w $((2*CPU+1))`, `WEB_CONCURRENCY` | the Regulator, between two and one worker per core |
| a view that waits 30 seconds for a service, `time.sleep` in a request | a job; inside a request only a call the service answers within seconds, through `outgoing` |
| `threading.Thread(...)`, a `ThreadPoolExecutor` of a module's own | a job with items; a platform thread is a `ProgramThread` |
| a module-level dict as cache, `functools.lru_cache` over data | Halo (`aquarium-data`), whose budget the memory regulator controls |
| `StreamingHttpResponse` that cannot continue | `Range` and a strong `ETag`, or `Last-Event-ID`; otherwise a job that writes a file |
| a `mem_limit` and `cpus` added "to be safe" | the user's choice, asked with both sides (CTR-12); without a limit the program yields to the host |
| a worker count or a threshold made a setting | constants backed by the load test; only the two caps exist |
| "optimize" without numbers | measure, fix, measure again with the same input |
| `docker restart` when it hangs | read `status` and `dir event` first; the Watcher restarts what hangs by itself |

## 13. Never

- A log line with a secret, a token, a password, a query string, a path of an address, or a whole record.
- A text instead of an `Event`; an event missing from `docs/operations.md`.
- The log as a source of data for the program; a ring buffer in memory for the interface.
- A request that works longer than ten seconds before its answer; a change behind a `GET`.
- Module state in memory that the next request, thread, worker or process relies on.
- A collection, queue or cache without a bound; a file read whole when it grows with the input.
- A wait outside the program without a timeout; a retry without a bound and a pause.
- A process, thread, server or port started by a module; a change of Granian's options, the Stewards, the Watcher or
  the Regulator's constants in a program.
- A performance change without a measurement before and after.
- Restarting, pruning or limiting the user's container without the user's yes.

## 14. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-logging.md](references/guide-logging.md) | writing a log call; adding an event; levels and fields; error IDs; the event table and the audit; log tests; reading the log |
| [references/guide-runtime.md](references/guide-runtime.md) | code that runs in the web workers, the worker process or a job; time limits, threads, processes, memory, streams, waits; what Granian does here and what it must not be told |
| [references/guide-diagnosis.md](references/guide-diagnosis.md) | a program that is slow, hangs, restarts, answers 503, 500 or 413, or warns of memory; reading status, events, errors and metrics; the host check |
| [references/guide-performance.md](references/guide-performance.md) | measuring and improving speed or memory; checking hot paths, growth, leaks, concurrency and outside calls; the load test |
| [references/rules-logging.md](references/rules-logging.md) | the binding rules of messages, progress, logging, error IDs, events, the event table, metrics and the audit log (LOG) |
| [references/rules-processes.md](references/rules-processes.md) | the binding rules of `serve`, the Stewards, exactly once, the Watcher and the Regulator (CTR-15, CTR-16) |
