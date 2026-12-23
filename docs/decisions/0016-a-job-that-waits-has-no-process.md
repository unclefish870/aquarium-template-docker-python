# ADR 0016: A job that waits for a person has no process

Status: accepted · Decided by: agent · Related: DAT-10, UI-18, CLI-04, ADR 0008

## Context

Some work needs a person before it goes on: a payment needs the code of a bank, a file goes only after a second look.
Until now the rule described a pattern, and every program built it again: a table, a random ID, an expiry, one
conditional update, a page. Most of these programs had one question of one job.

## Decision

Aquarium Core owns the waiting of one job. A queued command marked `approval` asks by raising `ApprovalNeededError`; the
job stores the question, becomes `waiting`, and its process ends. `approve job` puts it back into the queue, and the
command runs again from its start with the approval; `reject job` and the end of its time stop it. Requests that are
themselves data of a program (several approvers, lists, weeks of waiting) keep their own table, after the example
module's `PendingApproval`.

In version 1 of the API a waiting job keeps the state `queued` and has the new field `approval` filled. The command
line and the web app call the state `waiting`.

## Why

A job without a process holds no slot and no memory, and survives a restart or an update. Running again from the start
is what every job must stand anyway, so nothing new has to be stored but the question. The parts that are easy to get
wrong (the random ID, the late approval, two approvals at once, the sealed input) exist once and are tested once.

## Rejected alternatives

- Leave it a pattern: every program writes and tests the same code, and a mistake in it approves work twice.
- A process that waits for the answer: it holds a slot for hours and is gone after a restart.
- Store where the command stopped and go on there: the stored state would have to fit the next version of the program.
- A new value `waiting` of `state` in the API: clients of version 1 may know only its six values, so it would need a
  version 2.
- Let whoever started the job from outside approve it: an AI agent would confirm its own work.

## Consequences

A command that asks must find what its first run did outside again, by a key or a record. An approval counts for one
run: after a crash the person is asked again. A task with items cannot ask.
