# ADR 0008: Caches and jobs without servers of their own

Status: accepted · Decided by: owner · Related: DAT-18, DAT-10, STK-07

## Context

A program needs caches shared by its processes and a queue for background work. The usual answers are a cache server
such as Redis and a task system such as Celery, each a further service to run, watch and back up.

## Decision

The caches are Aquarium Halo: Halo 1, the blade cache, in each process (cachetools), and Halo 2, the rack cache,
shared by every process in files on a tmpfs (diskcache). A cache is never the only copy: records go to the database
at once, version counters in the database keep every copy current, and every cache has a budget the Regulator sets.
The jobs are one queue in the database, each job in a process of its own, resumable after a restart.

## Why

For one container on one machine, files on a tmpfs do what a cache server does, and a queue in the database does what
a task system does, without another service. Jobs that continue after a restart matter on machines that reboot for
updates.

## Rejected alternatives

- Redis as cache and channel: a second service for what the tmpfs gives.
- Celery or Huey: a second system next to the jobs and the database.
- Jobs as threads of the web server: one stuck job slows every request.
- Pickled values in Halo 2: data read back would run as code; Halo 2 takes plain JSON and numbers only.

## Consequences

The caches and the queue scale with the container, not across machines. Each kind of data has exactly one cache,
fixed in the code.
