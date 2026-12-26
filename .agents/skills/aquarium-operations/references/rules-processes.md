# Processes at run time (CTR)

How the program runs: `serve` supervises the processes with the Steward and the Watcher, and the Regulator fits web workers, jobs and memory to the machine. Load this file whenever the processes, their limits or their supervision are planned or changed, and when the program runs slowly or out of memory.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## CTR-15 `serve` supervises the processes; the Steward and the Watcher

**Rule.** `myprog serve` is PID 1. It holds the instance lock (`flock` on `/config/.instance.lock`), so that a second
`serve` on the same config volume does not start; it starts the Watcher first and runs a short-lived child, which
brings the databases up to date and makes the one-time setup code, so that PID 1 never loads Django (an error there
ends `serve` with the child's exit code). Then it supervises its children:

| Child | Does |
| --- | --- |
| the Watcher | watches every process with a database and runs the regulators (CTR-16); opens no database |
| the command line's Steward | announces the calls of the command lines, the lines of the shell, the jobs and the runs of schedules, on a Unix socket |
| the Scribe | the one writer of the documents (DAT-07) | <!-- aquarium:variant reef -->
| `web-1`, `web-2` … | one Granian with Django per web worker, WSGI, each on a Unix socket of its own (UI-02) |
| the worker process | the clock loop and the job runner (DAT-10) |
| MCP, with the block `external-access` | a Granian with MCP over the network on its socket (ASGI), and MCP's Steward on port 8081 (MCP-05) |
| the web's Steward | the one listener on the published port 8080 |

`serve`:

- passes SIGTERM and SIGINT on, from its first moment, also during the migrations of its start, which roll back: the
  Stewards on the ports first, so that they take no more requests while the workers finish theirs, the Watcher, the
  document writer, where it is a process of its own, and the command line's Steward last; the worker process gives
  running jobs `jobs.shutdown_grace` (45 s, below the `stop_grace_period` of 60 s of the deployment files) before they
  are stopped and marked interrupted,
- collects every child that ended, orphans too (it is PID 1; no `tini`),
- restarts a crashed child with a growing pause, and ends after five restarts within ten minutes, so that Docker's
  restart policy takes over; a child the Watcher ended starts again at once and counts as no crash,
- starts and drains the web workers as the capacity regulator decides (CTR-16, UI-02), and switches the files of a
  restore while no process has them open (BAK-04),
- writes a state file into the run folder in memory, for `health`, `status`, `/metrics`, the job slots, the Stewards
  and the Watcher; the children find the program's paths in an environment variable that the program itself never
  reads. The run folder (the sockets, the marks, the spools, the state files) lies on the tmpfs `/run/aquarium` with
  the rights of `/config`'s group (folders `0770`, sockets `0660`), so that a command of another user ID of the group
  reaches the Stewards and no other user does.

While `serve` does not run, as with `docker compose run --rm app <command>`, the command line's parent starts a
deputy for the length of the command: the command line's Steward, the Watcher and the document writer, where it is
a process of its own. Several commands share one deputy; the last that ends stops it.

**The Steward.** One per way in, a Granian with one worker: the web's on the published port, sending to the web
workers, MCP's on its port, sending to MCP's Granian. It never opens a database: its counts go to a file for
`/metrics` (label `door`), its warnings and errors to a spool (LOG-09). For every request it:

- takes the whole body first, at most 8 MiB in memory; a larger one gets 413 at once and never half. An upload comes
  in pieces of at most 8 MiB (UI-19), and the worker refuses a body without a length (`chunked`) with 411 (SEC-08),
- gives it a new request ID (`X-Request-Id`, a random number of 63 bits, as 16 hexadecimal digits, so that the rows of
  requests at the same time land on different pages) and the caller's address; the caller can set neither,
- sends it to the worker with the fewest short requests open, and holds it while no worker has a place, for example
  while one restarts. A worker gets at most four short requests, whose answers do not flow yet, and at most one fewer
  than its threads in all, so that the Watcher's `/health` always gets through; answers that flow take the other
  places, and short requests never wait behind them. A place that frees goes to the request that waited longest, and
  the first ones in line are woken at once. A drained worker gets nothing new,
- counts a request whose thread waits outside the program, at a gateway, not as a short one: every gateway to the
  outside, the relational database gateway, `outgoing` and every one that comes, reports its waits on the worker's
  waiting board (`platform/waiting_board.py`), so that a worker whose requests wait for another service takes further
  ones instead of the regulator starting workers only to wait,
- passes on only an answer the program marked as its own that is not 503. Any other end, a worker that ended or a 503
  of a worker (a commit that lost, a restore), is sent again with the same ID, and so is a request the program has
  not begun after two seconds, once per request (it may only be late, and its copies would add to the load); a worker
  never runs a request twice itself,
- gives up after 60 seconds without the beginning of an answer with 503, `Retry-After` and the request ID; a request
  that ended a worker twice, a poison request, gets 500 with the request ID and is not sent again. Its own errors are
  problem details (RFC 9457) of the types `urn:aquarium:recovering` (503), `urn:aquarium:poison-request` (500) and
  `urn:aquarium:too-large` (413), which the Vue app recognizes. A worker the Watcher ended because it froze, answered
  no more or was frozen meanwhile (`halted`) does not count toward a poison request, nor does an end by the kernel's
  OOM killer; after three of those the Steward answers 503 with `Retry-After`. When the connection to a worker breaks
  while it still seems to run, the Steward looks for up to a second whether it ends, so that the Watcher's judgment
  counts,
- streams an answer that has begun to the caller as it comes, without a limit of its length: a program may send for
  days. When the worker ends in the middle, the Steward continues a download with `Range` and `If-Match` on its strong
  `ETag`, and a stream of events with `Last-Event-ID`, on another worker; every answer that flows must allow one of the
  two (`test_streams.py`), and what cannot, such as an export made while it is sent, is a job that writes a file,
  which is then downloaded (DAT-06). The Steward holds at most 1 MiB of one event: a stream with a longer one is
  passed on as it comes and no longer continued.

The Steward holds as many requests at once as their bodies fit into a share of the container's memory: the web's
10%, between 32 and 256, MCP's 2.5%, between 8 and 64, the most of each without a limit; the memory regulator keeps
that much free (CTR-16), and further requests wait in the kernel.

**Exactly once.** Every request that may change data (`POST`, `PUT`, `PATCH`, `DELETE`) and every tool call of MCP over
the network runs as one transaction with its answer: the answer, with every header and cookie, is stored under its ID
in the commit of its change, in its main database (the program database when it wrote there, else the core
database), and what it writes into the other one follows the commit (`platform/once.py`, DAT-03). A request that comes
again finds its answer and gets it as it was, without running again; an answer of 500 or more rolls everything back
and stores nothing; a commit that lost answers 503 with `Retry-After: 0`, and the Steward sends it again. Such a
request runs on the thread's second connections (DAT-14). The answers are kept for an hour (DAT-17).

The command line works the same way. Its parent announces each command to the command line's Steward, gets a request
ID and runs the command as its child in the same terminal; jobs and the runs of schedules are announced too. A command
that changes data stores its exit code and its result in the commit of its change. When the child ends in the middle,
killed by a signal, the parent starts it again with the same ID, and a change made already shows its stored answer.
It is not started again when what went out cannot be taken back: a command that reads the standard input or a secret
from a pipe, an export without `--json` that wrote its file to the standard output, or a call that ended its process
twice. While `serve` switches the files of a restore, a new call waits (503) until the switch is over. A command line
that is PID 1 itself, as in `docker run --rm`, handles SIGTERM, which the kernel would otherwise ignore for PID 1. Without
announcement run only `--help`, `--version`, `health`, `serve`, and `restore` while `serve` is stopped.

**The Watcher.** Every process with a database registers itself before it opens one (`platform/watched.py`), with its
start time, so that a process ID used again is never taken for it. The Watcher watches each four ways:

1. a `pidfd`: the kernel tells it at once that a registered process ended (CTR-10);
2. every tenth of a second it looks whether each still runs, a second net;
3. a heartbeat every two seconds: a probe process reads the databases within a second, and every web worker's Granian
   answers `/health` over its own socket within two seconds; a worker whose answers delivered bytes since the last
   heartbeat counts as answering, as its `/health` may wait behind a worker the Steward keeps full;
4. the request watch: every request and every call has its mark; one that runs longer than ten seconds, or a call
   longer than its limit, has its stacks written to the log, and exactly its process is ended hard. A process that
   froze, stopped by a signal or writing no stacks when asked, ran nothing of the request meanwhile (`halted`); once
   a process ended as frozen, the other overdue requests get five seconds more, as they may wait behind the write
   lock it held.

A hard end has its stacks logged and the database probed at once; a probe that gets no answer means a frozen database,
and the Watcher ends every registered process (the commits of a dead process are finished or dropped by the next one)
for their owners to start again. A slow answer is no freeze: while the kernel shows that the probe waits for a core, or
that it or a registered process waits for the disk, the Watcher waits on, 15 seconds at most; a stopped process excuses
nothing, as it may hold a lock for ever. A web worker whose Granian answers no more is ended, but never one that has not
answered once since its start, nor one `serve` drains. As a last net it ends a web worker that ran for 25 hours, also
while its answers flow: the regulator renews workers after a day, but only while the load lets it. The marks of a
process that ended stay 30 seconds, so that the Steward reads which requests it ran. Five freezes within ten minutes end
`serve` (`failed`), so that Docker's restart policy takes over. While a restore switches the files, the Watcher probes
nothing and ends every registered process that is still there after five seconds (`restoring`, BAK-04).

**Why.** One supervisor that knows every process keeps the web interface available when a job crashes, and the
instance lock prevents two schedulers from running the same schedule twice. With every process writing the databases
at once (DAT-11), a process may end or freeze in the middle of a request; the Steward makes that invisible to the
caller, the request IDs make sending again harmless, and the Watcher notices a process that hangs within seconds
instead of never. The caller only waits longer.

**Rejected alternatives.** "A process manager such as supervisord or s6": a further program in the image for what a
small, tested supervisor does. "Threads instead of processes": a crash or a stuck job would take the web interface with
it. "Granian alone on the port": a worker that ends takes its requests with it, and the caller gets an error for a
fault that is not the caller's. "A limit on how long an answer may flow": a program may send for days; the workers are
protected instead (the 25 hours, the heartbeat). "Send a request again without its ID": a change would be made twice.

---

## CTR-16 The Regulator: web workers, jobs and memory fitted to the machine

**Rule.** The Watcher measures once a second what the container has and uses, and runs the Regulator on it: the
capacity regulator (`platform/regulator.py`) and inside it the memory regulator (`platform/memory_regulator.py`,
DAT-18) and the emergency mode. Both are pure code without clock or files, tested with readings alone. The Watcher
writes what they decided into its state file; `serve` starts and drains the web workers by it, the job slots read the
cores it leaves them (DAT-10), and every process applies the budgets of its caches itself.

**What it reads.** The usable cores are the CPU affinity and the cgroup quota, the smaller value, rounded up; a
hyperthread counts as a core. The memory used is what the container cannot give back, `anon` and `shmem` of its
cgroup (the tmpfs and `/dev/shm` count in full, the page cache of files does not); the limit is the container's, and
without one what the container uses and what the host has available, so that the other services of the host come
first. The pressure of CPU, memory and I/O comes from the container's cgroup, else from `/proc/pressure`. On hosts with
cgroup v1 (older NAS systems) it reads the v1 files (`memory.limit_in_bytes`, `cpu.cfs_quota_us`); only without them
does it work with the machine's memory and cores.

**The web workers** run between two and one per usable core, each with 32 threads (UI-02); the program starts with
two:

- **Up**, one worker at a time, for one of two reasons. The places: requests waited for a free worker longer than two
  seconds, or more than 80% of the places are busy, of the short ones (four per worker, CTR-15) or of all of them
  (its threads less one), either way at most as many as the Steward holds. Or the CPU, slow to rise: the web workers
  used 0.9 cores each for 30 seconds, and the next step for the CPU waits a minute. Either way only while the CPU has
  room and the memory stays below 70% with one more worker. Then it waits until the new worker answers and ten seconds
  more; only the first step after the start needs no such pause.
- **A full CPU** gets no further worker: less than one core free for 15 seconds, the quota throttling more than 10%
  of the time, or, as an emergency brake, a pressure on the CPU above 60%.
- **Down**, one worker at a time and quickly: when the load fits into one worker fewer by every measure (half of the
  others' places of each kind, none waiting, the CPU of the web below 0.6 cores per worker on one fewer) for
  15 seconds, and 15 seconds after the last step. The oldest worker is drained: the Steward sends it nothing new,
  `serve` ends it once its requests are done, and the answers that flow continue on another worker (CTR-15).
- **Renewal:** a worker that ran a day, or whose memory grew beyond 768 MiB, is replaced, a new one first and the old
  one drained once the new one answers, five minutes apart; the Watcher's 25 hours are the net behind it (CTR-15).
- **The web first:** the jobs get the cores the web does not use now, and none beside those that run while the web
  wants more workers and the CPU is full.

**Optional caps.** Two variables of the deployment, empty by default, lower a limit and change nothing else:
`WEB_MAX_WORKERS` (`web.max_workers`) the most web workers, never below two, and `JOBS_MAX_PARALLEL`
(`jobs.max_parallel`) the most jobs at a time, never below one; a value above what the program measured changes
nothing, and the regulator goes on up and down within the cap. The first choice for a smaller share of the host stays
Docker's own limit (`cpus:`, `mem_limit:`), which the program measures. The deployment files of every target carry
both as optional fields, empty (CTR-12).

**The memory regulator** gives every cache its budget (DAT-18): the aim lies between 75% and 80% of the limit, less
what the Stewards may hold at once (CTR-15). Above it, or while tasks wait for memory, it frees at once what lies above
the aim, from the caches in their order (Halo 1, the documents' caches, SQLite's page cache, Halo 2), each down to its
least, and steps again only after five seconds, by when the processes applied it. Below 75% it grows the caches that
are full, by at most 1% of the limit every ten seconds, shared by their hits per byte. What the caches hold above
their least counts as room for one more web worker or job, since they give it back.

**The emergency mode** follows only when every cache holds its least and the memory is still short: above 85% of the
limit, or 10% of the time tasks waited for memory, for a minute:

| Stage | Measure |
| --- | --- |
| normal | workers and jobs as above |
| 1 | new jobs start only one at a time; running jobs go on |
| 2 | one web worker fewer than run now, and one fewer with each further step, never fewer than two; the drained worker finishes its requests |
| 3 | no new jobs start; a clear warning |

It changes one stage at a time and at most once every ten minutes, and returns only after ten minutes of relief (below
70%); while only two web workers run, stage 2 has none to take, and stage 1 steps down to 3 at once. It never stops
running jobs itself; if memory still runs out, the kernel ends a process and `serve` or Granian starts it again
(CTR-15), whose requests the Steward sends again. Every change is an event, a log entry, visible on the status page and
in `/metrics`, and a notification when the event is among `notifications.events` (UI-16).

Thresholds and waiting times are constants in the code, backed by the load test and the measurements (QUA-14), never
settings beyond the two caps.

**Why.** Small NAS devices run many containers with little memory; large servers have cores to spare. A fixed number of
workers is wrong for both, and for the same host at another hour. Measuring every second fits the program to what the
machine gives now: caches give back memory first, workers come and go by the load, and only when nothing is left to
give does the program step down in a controlled way instead of being ended by the kernel at an arbitrary moment.

**Rejected alternatives.** "A fixed number of workers, or one measured at start": wrong for every host but one, and for
the same host under another load. "Settings for the thresholds": values that are hard to choose and easy to get wrong;
the measurements back the constants. "Only a warning": the program would still be ended by the kernel. "Hand open
connections over with `net.ipv4.tcp_migrate_req`": the Steward holds the requests instead, and the setting stops the
container from starting on kernels older than 5.14. "A cap that also raises the limit": a value above the machine only
makes workers wait for the CPU.
