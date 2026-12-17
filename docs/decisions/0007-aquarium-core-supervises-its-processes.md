# ADR 0007: Aquarium Core supervises its own processes

Status: accepted · Decided by: owner · Related: CTR-15, UI-02, DAT-10

## Context

Processes end: an update restarts the container, the kernel ends a worker that uses too much memory, a job crashes
or hangs. A fixed number of workers is wrong for a small NAS and for a server alike. Another stack hands this to a
process manager, a proxy in front of the workers and settings someone has to tune.

## Decision

`serve` is the first process of the container and starts every other one again when it ends. The Steward takes every
request, gives it an ID, holds it while no worker is free and sends it again when a worker dies mid-request; a change
stores its response in the same transaction, so nothing runs twice. The Watcher notices within seconds when a process
ends or hangs. The Regulator fits web workers, jobs and caches to the cores and the memory every second, with one
Granian per web worker so that one can be added, drained or renewed alone. Jobs run in processes of their own.

## Why

One small supervisor that knows every process keeps the web interface available when a job crashes, and makes the end
of a process invisible to the caller, who only waits longer. Measuring all the time fits the program to the machine
without a setting to get wrong.

## Rejected alternatives

- A process manager such as supervisord or s6: a further program for what a small, tested supervisor does.
- One Granian with several workers: it cannot change their number while it runs.
- Threads instead of processes: a crash or a stuck job would take the web interface with it.
- A number of workers measured once at the start: wrong for the same host under another load.

## Consequences

These parts are Aquarium's own code, under the names Steward, Watcher and Regulator, each with tests of its own and
the load test of the full gate. Docker's own limits and two optional caps are all a user sets.
