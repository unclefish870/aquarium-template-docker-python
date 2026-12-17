# ADR 0005: Internal data in SQLite, with many writers

Status: accepted · Decided by: owner · Related: DAT-03, DAT-11, ARC-14

## Context

The internal data of a program (accounts, sessions, settings, the queue, schedules, events, audit) is written by
every process of the container at once: the web workers and their threads, the worker process and its jobs, the
command line. It is bounded and belongs to the container.

## Decision

The internal data lives in two SQLite files, `core.sqlite` for the base and its building blocks and `program.sqlite`
for the program's modules, opened through sqlite-multiwriter (Aquarium Edition). Every transaction works on a snapshot
of its own; a commit that lost against another on the same page runs again as a whole. There is no fallback to plain
SQLite: the image builds the extension for its own SQLite, and every start checks that the pair is the tested one.

## Why

SQLite needs no second container to run, back up and keep in step, and it moves with every backup and update. A lock
for one writer would make the whole container write at the speed of its slowest process, and a process that froze
while holding it would stop all. With many writers, a conflict costs one more try of a short transaction. The full gate
runs a load test against exactly this.

## Rejected alternatives

- One writer at a time: the container writes at the speed of one process.
- Plain SQLite when the extension is missing: the program would run with other guarantees than it was tested with.
- A database server inside: a second container for data that belongs to this one; a server is welcome outside, for
  working data.
- Running a single statement again after a conflict: only the whole transaction keeps what it read and wrote together.

## Consequences

The internal data needs a local disk, and one container works with the data of one installation. The extension is
built in the image, with its version checked at every start.
