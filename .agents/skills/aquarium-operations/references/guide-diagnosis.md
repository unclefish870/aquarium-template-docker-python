# Reading a running program

How the agent finds out what a running program did and why, from the signals it already keeps, before anything is
changed. The user's own view of the same is `docs/operations.md` (Diagnosis) and `docs/troubleshooting.md`; this file
adds what the agent reads behind each signal and what it does about it. Finding the cause of a reproducible bug step by
step is `aquarium-debugging`.

## 1. Before reading

- **Ask for what the user saw:** the error ID (`E-3F9A`), the request ID of a 500 or 503, the time, the page or the
  command. One ID saves an hour of searching.
- **Read, do not act.** Reading the status, the events and the log is harmless. Restarting the container, changing a
  setting, a limit or a volume, deleting a file, and `docker compose down` need the user's yes; `down -v` deletes the
  data and is never the way to "start fresh".
- **In the running container**, never in a second one: `docker compose exec app <program> …` (CTR-10). A command of
  the program needs the role it asks for: `status` and `health` `read`, `dir event` and `type error` `operate`,
  `dir metric` and `dir audit` `admin`; on the command line the terminal has every role.

## 2. The order

1. **`status`** (`--json` for the fields): version and image, the tools and whether each is ready, the web server
   (cores, quota, workers now and their range, the Regulator's state and last step), memory against the limit with
   pressure, the caches against their budgets, the emergency stage, the Stewards, the Watcher (processes watched,
   unclean ends), the Scribe (waiting and failed changes), and the last 24 hours (memory at most, highest stage, most
   jobs at once, requests).
2. **`health`**: which check fails (`config_volume`, `data_volume`, `settings`, `program_database`, `processes`,
   `web`, `start` when the program could not even start); an `external:<name>` check is shown but never makes it
   unhealthy.
3. **`dir event --level warning --since 12h`**, narrowed with `--event`, `--error-id`, `--since`/`--until`; then
   **`type error <ID>`** for the record with its masked traceback.
4. **The container's log** for what the event table does not hold (debug and info, Granian's own lines, the stacks
   the Watcher wrote): `docker compose logs --since 2h app | grep 'event=watcher_request_stuck' -A 40`; with log files,
   `/config/logs/error.log`.
5. **`dir metric`** or `/metrics`: requests by route with their longest and total time, write transactions and lost
   tries per database, job runs per command, waits of the rack cache, web vitals.
6. **`dir job`**, `type job <n>` for a job; **`dir audit`** for who changed what, and when.

## 3. From the signal to the cause

| Signal | What it means | What the agent does |
| --- | --- | --- |
| `watcher_request_stuck` with stacks in a module's code, `halted` false | a request or call ran past its ten seconds (or a `long` command's 600) | read the stacks: the line they stand on is the slow part; make it cheap or a job (guide-runtime §3); measure (guide-performance) |
| `watcher_request_stuck` with `halted` true, `watcher_frozen`, `watcher_recovered` | the process or the database froze; not the request's fault | look at the memory pressure and the disk of `/config` at that time (`status`, `docker stats`); repeated freezes with `watcher_failed` end `serve` |
| `watcher_probe_late` | the database answered late, or not at all this once with `memory_pressure`, but did not freeze: `detail` names the disk or the processor, `memory_pressure` the memory | during a first start on a slow disk nothing; when it stays, the disk of `/config` and the load at that time, and with `memory_pressure` the memory: §4 |
| `steward_poison_request` | the same request ended a worker twice: a crash, not a slow answer | the stacks and `process_restarted` of both ends; a crash in a native library, a recursion, memory taken at once by one request |
| `steward_gave_up` `why=deadline` | no worker answered within a minute | workers busy or restarting: `capacity_limited`, `process_restarted`, `watcher_*` around that time |
| `steward_gave_up` `why=memory`, `watcher_process_ended` with `memory` | the kernel's OOM killer ended workers | the memory: §4; never a fault of the request |
| `steward_answer_broken` | a worker ended in the middle of an answer that could not be continued | the answer lacks `Range` with a strong `ETag`, or `Last-Event-ID`, or its file changed: make it resumable or a job (guide-runtime §4) |
| `steward_complained`, `watcher_complaint` | a request waited five seconds in a Steward | all places busy: requests too slow, or the CPU full; `requests_seconds_*` by route |
| `capacity_limited` `status=cpu_full` | the load wants more workers, the CPU has none to give | CPU-bound code (a profile), or Docker's `cpus:` is the limit the user set |
| `capacity_limited` `status=most` | already one worker per core, or the emergency mode's cap, or `WEB_MAX_WORKERS` | measure where the time goes before anything else |
| `capacity_step` `change=renew` `reason=memory` often | a worker grows past 768 MiB again and again | a leak or an unbounded collection in a request's path (guide-performance §5) |
| `memory_budget` with `exhausted` true, `memory_stage` | every cache holds its least and memory is still short | first look for growth in the code (§4); if the load is real, the container needs more memory |
| `sqlite_retries_*` high for one database | writers lose against each other | long write transactions, a write inside a loop, a call out inside a transaction (`aquarium-data`) |
| `job_time_limit` | a job ran past its command's `time_limit` | a slow item (profile it with `scripts/benchmark`) or a limit too small for the data it works on |
| `job_process_failed`, `job_interrupted` with an `exit_code` | a job's process crashed or was ended | `type job <n>`; the item it was on; memory at that time |
| `process_restarted` repeating, `process_failed` | a child of `serve` ends again and again; after too many `serve` stops | the child named and the events just before its first end |
| `tool_unusable`, a job waits for a tool | an external program is missing or of another version | `status` names it; the image (`aquarium-container`) |
| `event_spool_dropped`, `data_capped` | a flood of events or rows | the event that floods: say it once with a count (guide-logging §4) |
| `audit_failed`, `audit_lost` | audit entries could not be written | the database's state at that time; `audit_lost` puts the entries into the log whole |
| `outgoing_failed`, `outgoing_too_slow`, a connection "not reachable" | the other service | `type connection <name>`; the service, not the program |

`docs/operations.md` "Log events" names every field of each event; read the row before reading too much into a value.

## 4. Memory, step by step

1. **How much and of what:** `status` shows the memory in use against the limit, the pressure, each cache against its
   budget, the tmpfs and `/dev/shm`; `docker stats` the container's total. `memory_*` on `/metrics` per cache.
2. **Caches at their least and still short?** Then something outside the caches holds the memory: a worker
   (`capacity_step renew memory`), a job (its process in `docker stats`, `job_run` around the peak), the tmpfs.
3. **Grows with time, or with one action?** Growth with time over many requests is a leak (guide-performance §5);
   a jump with one import or export is data read whole (DAT-08).
4. **The limit itself:** without a limit the program yields to the host; a limit below the normal peak keeps it in
   the emergency mode. The user decides the limit (CTR-12); the agent shows the peak and suggests it plus half.

## 5. A problem in the template itself

The Stewards, the Watcher, the Regulator and Granian's options are the template's. When the signals point there (a
freeze with nothing in the program's code, a worker range that does not fit a measured load, a renewed worker that
loses answers), the agent collects the events, the measurements and the version, tells the user, and writes it into
`records/standards-feedback.md`, sent to Aquarium only with the user's consent (`aquarium-main`), instead of changing
those parts in the program.

## 6. The host check

`scripts/doctor` runs on the host. Each line is `ok`, `note`, `warning` or `failed`, with the fix for that system
below; it exits `1` only on a failure.

| Result | The agent |
| --- | --- |
| `failed` (WSL1, no Docker, Podman, an engine that does not answer, a kernel before 5.3, an architecture other than x86-64 or ARM64, less than 1 GiB of memory, less than 15 GiB free for the engine or on the Windows drive under WSL2) | stops: the program cannot run there; explains the fix the line names and helps with it only on the user's yes |
| `warning` (emulated images, a clock more than 5 seconds off, little free space, a build cache without a limit or above 100 GiB, WSL's virtual disk more than 50 GiB larger than what it holds, an expired item of the project in Docker, rootless Docker, a project on a Windows drive under WSL) | tells the user what it costs (speed, wrong times in logs and schedules, a build that fails late, a disk that fills until WSL stops, files with another owner, no file watching) and the fix |
| `note` (Docker Desktop's or OrbStack's license, SELinux, the disk of a Mac's Docker VM that does not shrink by itself) | says it once; the user decides |

The checks and their thresholds are in `docs/installation.md` "Checking a computer"; setting up Docker on each host is
`aquarium-container` (guide-dev).
