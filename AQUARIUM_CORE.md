# What is Aquarium Core?

Aquarium Core is the base every Aquarium program runs on. In the [README](README.md#aquarium-core), it appears as
one package under one name, the way a job queue or a cache server appears in another stack. This page opens it up. Every
variant of [the family](README.md#which-one-suits-you) has this core; where they will differ, the page shows it as
Aquarium Reef has it.

It goes into detail on purpose. Do not let that put you off: a finished package is no less complex inside; you just
rarely open it. And you do not have to run, configure or tune any of this. It works underneath, and your agent builds
on it through fixed interfaces.

## The tank and its parts

A tank has to be watertight, the pump has to keep running, someone has to watch the temperature, and the filter has
to take out what builds up. In a container, the same jobs exist, and in Aquarium each of them has a name, a place in
the code and tests of its own. Together these parts are Aquarium Core.

<p align="center">
  <img src=".github/readme/aquarium-tank.png" alt="A tank with its parts, each labeled with the part of Aquarium it stands for: the light is Aquarium Halo, the pump is serve and the Watcher, the filter is the bounds and the cleanup, the glass is the Glass Wall, the hatch is the Steward, the thermostat is the Regulator, the pipes are the Aquarium Gateways, and the fish are your program" width="100%">
</p>

## How the parts sit in the container

```mermaid
flowchart TB
    caller["browser, API client, AI agent"]
    terminal["terminal: docker exec … aquarium &lt;command&gt;"]
    subgraph container["one container"]
        serve["serve (PID 1): starts and restarts every process"]
        watcher["Watcher: watches every process, runs the Regulator"]
        steward["Steward: takes every request, sends it again if a worker ends"]
        web["web workers: Granian with Django, from two up to one per core"]
        worker["worker process: jobs, schedules, upkeep"]
        jobs["job processes, one per job"]
        scribe["Scribe: the sole writer of the documents"]
        db[("core.sqlite and program.sqlite, many writers at once")]
        documents[("documents in TinyDB")]
    end
    caller --> steward
    steward --> web
    terminal <--> db
    serve --> watcher
    serve --> steward
    serve --> web
    serve --> worker
    serve --> scribe
    worker --> jobs
    web <--> db
    worker <--> db
    jobs <--> db
    scribe --> documents
    watcher -. watches .-> web
    watcher -. watches .-> worker
    watcher -. watches .-> jobs
```

| Part | What it takes care of | Built on | How it is checked |
| --- | --- | --- | --- |
| **The Steward** | takes every request, hands it to a free worker and holds it while none is free; sends it again if a worker dies mid-request | Granian | [`test_steward.py`](tests/unit/entrypoints/web/test_steward.py), [`test_once.py`](tests/unit/entrypoints/web/test_once.py), the load test |
| **The Watcher** | notices within seconds when a process ends or hangs, writes its stack traces to the log and ends it, and `serve` starts it again | Linux `pidfd`, a heartbeat, a watch on every request | [`test_watcher.py`](tests/unit/entrypoints/test_watcher.py), the end-to-end run of `serve` |
| **The Regulator** | fits web workers, jobs and caches to the cores and the memory the container currently has | the container's own cgroup | [`test_regulator.py`](variants/reef/tests/unit/platform/test_regulator.py), [`test_memory_regulator.py`](tests/unit/platform/test_memory_regulator.py) |
| **The Scribe** | the sole writer of the program's documents; bundles the changes of all processes into one safe write per file | TinyDB | [`test_document_writer.py`](variants/reef/tests/unit/platform/test_document_writer.py) |
| **Aquarium Halo** | two cache levels that are never the only copy: Halo 1 in each process, Halo 2 for the whole container; version counters in the database keep every copy current; nothing is ever pickled | cachetools, diskcache on a tmpfs with a `Disk` class of its own | [`test_cache.py`](tests/structure/test_cache.py), [`test_cache_disk.py`](tests/unit/platform/test_cache_disk.py) |
| **The Glass Wall** | internal data (what the program needs to run) stays inside; external data (what the program works on) passes only through the Aquarium Gateways. The line follows what the data is for, not whose it is | Django's ORM inside, SQLAlchemy and fsspec outside | [`test_data_worlds.py`](tests/structure/test_data_worlds.py), the contract tests of each gateway |
| **Bounds and cleanup** | keeps every internal table and folder within a stated bound of days or entries; external data is never touched | scheduled cleanup every ten minutes | [`test_internal_stores.py`](tests/structure/test_internal_stores.py), [`test_housekeeping.py`](tests/unit/platform/test_housekeeping.py) |

## Five things worth a closer look

### Many writers, one SQLite file

The internal data lives in SQLite, and every process writes at the same time: the web workers, the jobs and the
command line. That works through [sqlite-multiwriter](https://github.com/sqliteai/sqlite-multiwriter), an extension
for SQLite. Each transaction works on a snapshot of its own. If two of them touch the same page, the one that commits
later fails and simply runs again as a whole.

The extension itself is used as its authors publish it, but for [one small patch](docs/build.md#self-provided-packages):
with it, every process gives back the disk space of the extension's old log files, a reader cannot take one of these
files for another, the extension works with SQLite 3.55.0, a small change no longer writes hundreds of kilobytes to the
disk, and a database opens again after a process was killed at the wrong moment. Every other limit or problem it had for
this kind of program I solved with code of my own around it and tested the result: a database backend that runs a whole
transaction again after a conflict, a version check on every startup, and the Steward and the Watcher around it. I have
done the same for the other packages. Where a package falls short, Aquarium's own code around it closes the gap, with
tests. That is what the label Aquarium Edition in the tech stack stands for. Only where that is not enough do I change
the package itself, if its license allows it.

SQLite with several writers in continuous operation is a fair thing to doubt, so the verify and full gates run a load
test against the finished image: 16 users on two web workers, with reads, writes and backups mixed, for 10 seconds with
the test package `standard` and 30 seconds with `heavy` and `complete`. It fails on any server error, on a job that ran
twice and on a lost event.

| Architecture | Requests per second | 95th percentile of the slowest kind of request |
| --- | --- | --- |
| x86-64 | 201 | 0.38 s |
| ARM64 | 227 | 0.43 s |

These figures come from my machines, and yours will differ. Take them as a description of the method, not as a promise.
The method and its limits are in [docs/operations.md](docs/operations.md#load-test). There is no fallback to plain
SQLite: the image builds the extension for its own SQLite version, and on every startup, the program checks that the
pair is the tested one.

### Every change exactly once

Processes end. An update restarts the container, the kernel ends a worker that uses too much memory, a NAS reboots.
The Steward gives every request an ID, and a request that changes data stores its response in the same transaction as
its change. If a worker dies mid-request, the Steward sends the request to another worker. If the change was
already made, the caller gets the stored response and nothing runs twice. The caller only waits a little longer.

The command line works the same way: a command that is killed halfway is started again by its parent process with the
same ID and shows the result it already stored.

### The cache never uses pickle

Many Python caches store their entries with pickle, and diskcache does so for everything that is not plain text, bytes
or a number. Reading a pickle can run code, so whoever can write into the cache's files could run code in the program.

Aquarium uses diskcache without that part. Halo 2 stores through a class of its own, `SafeJSONDisk`, which replaces all
four methods in which diskcache pickles and unpickles: entries are JSON or raw numbers, nothing else. An entry of any
other kind is refused before anything in it is loaded, then removed and counted. Halo 1 inside each process keeps bytes
and does without pickle too. Tests read the installed diskcache itself, so an update that unpickles in a new place
stops the gates, and no other code may use diskcache past this class.

### It fits itself to your machine

A small NAS shares little memory among many containers, a server has cores to spare, and the same machine is busy
one hour and idle the next. A fixed number of workers is wrong for all of them. So the Regulator measures every
second: it runs from two web workers up to one per core as the load asks for them, gives the jobs the cores the web
workers do not need, and gives every cache a budget so that memory use stays between 75% and 80% of the limit.

If memory still runs short, the program steps down in three stages instead of being killed by the kernel at some
arbitrary moment. Without a memory limit, it yields to the other services on the host first. There is nothing to
tune. Docker's own limits and two optional caps are all there is.

### Nothing grows unchecked

Every internal table and folder has a stated bound: a number of days, a number of entries, or both. A cleanup every
ten minutes enforces it, and a structural test refuses a new table that has none. External data, the data your
program works on, is never touched by it. The idea is simple: after a year, the program should run as it did on its
first day.

More on all of this: [docs/architecture.md](docs/architecture.md), [docs/data.md](docs/data.md) and
[docs/operations.md](docs/operations.md). When a part refuses to start, the message names why, and
[docs/troubleshooting.md](docs/troubleshooting.md) names what helps.

Back to the [README](README.md).
