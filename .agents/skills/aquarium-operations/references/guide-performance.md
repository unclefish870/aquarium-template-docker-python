# Performance and memory: measure, find, fix, measure again

How the agent makes a program faster or leaner without guessing. The rule behind it is QUA-08 (measure before
optimizing, `aquarium-code-quality`); the numbers come from what the program already measures (LOG-13) and from the
tools of the dev container.

## 1. The way

1. **The question and the workload.** What is slow or large, for whom, since when? Which amount of data and how many
   users at once: `data_amount` and the users of the plan, or what the user names. A pattern that never meets a
   meaningful scale is a note, not a finding.
2. **A baseline** with a fixed input: the same files, the same command, the same machine, the same number of runs.
3. **The cause**, found in the measurement first and then in the code (§3–§8). One cause at a time.
4. **The smallest fix that removes it** (§9). Behavior the user notices changes only with the user's yes.
5. **The same measurement again.** A fix that measures no better is reverted, however clean it looks. The tests of the
   changed code run once (`scripts/gates check`).
6. **The numbers in the step's report**; a lasting choice (an executor, an index, a different structure) in an ADR
   with its table (`aquarium-documentation`).

## 2. Where the time and the memory go

| Question | Tool | Reads |
| --- | --- | --- |
| which page or API call is slow in use | `/metrics` `requests_seconds_*` by `route`, `method`, `status`; `dir metric` | count, total and longest: the mean is total / count, the longest shows the outliers |
| which job is slow | `job_run_seconds_*` by `command`; `type job <n>` | per run, and the items done, skipped and failed |
| do writers wait for each other | `sqlite_commits_*`, `sqlite_retries_*` by `database` | lost tries and the time they cost |
| does the rack cache wait | `cache_waits_*`, `cache_refused_*` | locked shards, entries refused |
| is the interface slow for the user | `web_vitals_*` (LCP, INP, CLS, FCP, TTFB) by rating | from real browsers; the frontend's own work is `aquarium-frontend` |
| where a command spends its time | `scripts/dev python -m cProfile -s cumtime -m app <command>` | the functions with the most time, children included |
| a job: threads or processes, time and peak memory | `scripts/dev scripts/benchmark --files 2000 --size 200000 -- run <task> {folder} --yes` | a table per executor, the median of `--repeat` runs |
| the program under many users | the load test of `scripts/gates verify` and `full` against the image | p95 per kind of request, correctness under load |
| memory of a process now | `status`, `docker stats`, `/metrics` `memory_*` | in use against the limit, per cache against its budget |
| which code holds memory | `tracemalloc` in a test or a short script in the dev container (§5) | the lines that allocated what is still alive |

A run of the image gates takes minutes; name its time before starting it (QUA-14). A load test of the program's own
heavy route beyond the shipped one is a further check the agent recommends with its time and the user decides.

## 3. Hot paths and complexity

For each frequent path (the pages users open most, the job that processes the most items) state the workload, then
look for:

- a loop inside a loop over inputs that grow, or a search in a list inside a loop (`x in big_list`, `.index()`,
  a filter per item): a `set` or `dict` built once;
- the same work done again per item: parsing, a regular expression compiled, a file opened, a setting read, a value
  computed that does not change within the loop;
- everything built before anything is used: a list of all rows to take the first ten, a whole file to read a header;
- formatting, sorting or serializing more than the answer shows: a page of 50 sorts 50, not the table.

Name the scale at which each finding hurts ("above 10 000 rows per import"); below it, it stays as it is.

## 4. The database

- **A query per item** (a loop that reads a related row each time): one query for all of them, `select_related` or
  `prefetch_related` in the Django adapter, or `IN (…)` in pages. Count the queries in a test of the adapter before and
  after.
- **A filter or an order on a column without an index:** an index in the table's migration (`aquarium-data`), checked
  with `EXPLAIN QUERY PLAN` on realistic data.
- **No bound:** every list is a page (`dir` pages); a job takes its items one by one.
- **Long write transactions:** work, calls out and file access before the transaction, the transaction itself only the
  writes; every write transaction holds the database's write lock for others (DAT-11), and `sqlite_retries_*` shows
  what it costs.
- **Reading the same rarely changing rows on every request:** Halo, for a kind of data that has its row in the cache
  directory (DAT-18), never a module-level dict.

## 5. Memory and unbounded growth

| Look for | Growth driver | Ends in |
| --- | --- | --- |
| a collection at module level or in a long-lived object that gets an entry per request, user, job or item | requests, users, days | a worker renewed again and again (`capacity_step renew memory`), the emergency mode |
| a cache without a bound or a way to empty it | distinct keys | as above; outside every budget of the memory regulator |
| a queue, a buffer or a list of retries without a maximum | a slow consumer, an outage | OOM at the worst moment |
| a file or an answer read whole to use a part | the input's size | a job's process ended by the kernel |
| listeners, callbacks, closures that keep a large object alive | each registration | slow growth that only a long run shows |

Finding which lines hold memory, in the dev container:

```python
import tracemalloc

tracemalloc.start(25)
before = tracemalloc.take_snapshot()
for _ in range(200):
    run_the_suspected_action()
after = tracemalloc.take_snapshot()
for stat in after.compare_to(before, "traceback")[:10]:
    print(stat)
    print("\n".join(stat.traceback.format()))
```

Memory that grows with the number of runs is held somewhere; memory that grows once and stays is a cache or a pool,
which is fine when it has a bound. A test that checks a bound uses the same tool (`get_traced_memory()` for the peak),
as the tests of `outgoing` do.

## 6. Resources and leaks

Every resource that is acquired is released on every way out: success, an error, a stop, a timeout, an early
`return`.

- **Files, sockets, cursors, subprocesses, temporary files:** a `with` block; a temporary file in a
  `tempfile.TemporaryDirectory()`; a subprocess only through the tool runner, which waits for it and kills it at its
  timeout.
- **Database connections** are the platform's: threads are `ProgramThread`, so their connections close; a module opens
  none of its own.
- **A temporary result of a job that fails** (a half-written file, a staging table) is removed or overwritten by the
  next run; a `repeatable` job starts again cleanly.
- **Timers, listeners and subscriptions in the Vue app** end with their component (`aquarium-frontend`).

For each acquisition whose release the code cannot show, name how it runs out (file descriptors, connections, disk of
`/config`) and what drives it.

## 7. Concurrency

Every piece of state that two requests, threads or processes may change at the same time is a candidate. For each,
write the two actors' steps side by side and find the order that breaks it:

```text
A: reads stock = 1           B: reads stock = 1
A: writes stock = 0          B: writes stock = 0     → two sold, one in stock
```

The fixes are in the database, not in memory: a unique constraint and its refusal handled, a conditional update
(`UPDATE … SET stock = stock - 1 WHERE stock > 0` and the count of rows changed), or a version the caller read
(`versioned`, `If-Match`, 412). A lock in memory protects one process; the program runs many (guide-runtime §5). A
category the runtime rules out (one job run twice at once: the queue starts each job once) is named and skipped.

## 8. Calls outside the program

| Call | Timeout | Tries | Bound | When it fails |
| --- | --- | --- | --- | --- |
| another service through `outgoing` | 5 s to connect, 30 s to read per try (at most 600, for a companion service that computes minutes); inside a web or MCP request 3 s to connect and 8 s in all, tries included (`outgoing_request_too_long`) | safe methods and keyed ones, with a growing pause | a transfer above 10 MiB not inside a request | `OutgoingError`; the module's error names the connection |
| an external program through the tool runner | `tools.timeout_seconds` (600) or the call's own | as given to the call | one process per call, waited for | `ToolExecutionError`, `tool_failed` |
| the external database (block `external-db`) | the gateway's | none in the module | the gateway's pool | the commands that need it fail, the program runs on |

A module's own client, `time.sleep` in a retry, a retry without a bound, or a call without a timeout is a finding
whatever it measures. A call inside a request must finish well within the ten seconds (guide-runtime §3).

## 9. Fixes and who decides

| Fix | Who |
| --- | --- |
| an index with its migration; a query per item made one; work hoisted out of a loop; a stream instead of a whole read; a bound on a collection; a resource closed on every path; a timeout added | the agent, in the step, with the measurement before and after |
| a page size, a result shape, a field less or more, a command becoming `queued` (202 instead of 200), a new limit the user can hit | the user: it changes what callers see; a change of the API's shape follows its version rules (`aquarium-backend`) |
| a new kind of cache, a new dependency, a different executor for a job | the user, with the measurement; the decision in `records/decisions.md` and an ADR |
| a constant of the Regulator, the Stewards or Granian | nobody in the program: standards feedback (guide-diagnosis §5) |
| a memory or CPU limit of the container | the user (CTR-12) |

Never remove a function or weaken a check to gain speed, and never change a test to make a fix pass.

## 10. The report

```text
Performance: <what was slow or large>, <workload: amount, users>
Measured with: <command or route, input, runs, machine>
Before: <numbers>          After: <numbers>
Cause: <file:line, what it did>
Fix: <what changed>         Decided by: <agent | user, with the date>
Not fixed: <finding, scale at which it matters, why left>
```
