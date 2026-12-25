# ADR 0003: Database first

Status: accepted · Decided by: owner · Related: DAT-15, PRI-14, DAT-09, PRI-06

## Context

Programs built with agents tend to grow lists, mappings and tables of facts in the code: a few entries "for now", then
copied, then hard to move. In a container with many processes, a fact in the code is also a fact that changes only
with a release and cannot be joined with the data.

## Decision

The most important ground rule of Aquarium: every piece of information the code needs while it runs lives in the
program's databases. The code holds the logic; lookup tables, mappings, states, setting values, texts and the allowed
moves of a state machine are rows. What is reviewed with the code, such as reference data, texts and the command
catalog, keeps its source in Git and is loaded into the database at the start.

What stays code is logic only: a limit the domain checks, the states the code branches on, a protocol value, a
technical constant of the platform.

There are two exceptions and no third (DAT-15): a technical one, where the database cannot work or is measured to be out
of proportion, and the user's own instruction for one named thing in a module of their own. Accounts, rights, sessions,
settings, schedules, jobs, events, the audit and whatever several processes write stay in the databases in any case. An
exception is recorded: in a program, as a deviation with its ADR (PRI-06); in Aquarium Core, in [ADR 0004](0004-exceptions-of-aquarium-core-to-database-first.md).

## Why

A row can be queried, joined, shown, exported and changed without a release; every process sees the same rows at the
same moment; a fact kept in one table cannot drift from a copy. A person who knows the subject but not the code can
read a table and say what is wrong with it.

## Rejected alternatives

- Constants in the code: every change is a release, and lookups cannot be joined with the data.
- Small tables are fine in the code: they grow and are copied.
- The database as the only source: shipped data would bypass review and the history of Git.
- No exceptions at all: some information must exist before any database does, and some must never change without a
  review; a rule that forbids every reason would be broken quietly instead of openly.
- An exception for any good reason: a good reason is found for every list. Two ways with fixed conditions leave nothing
  to argue about.

## Consequences

Every module ships its facts as seeds or tables and reads them through its store. A structural test finds every
collection at module level and every function that reads a file of data, and `config/build/facts_in_code.toml` gives the
reason of each; what the test cannot see, facts in a class or a function, the review looks for. An exception is visible:
it has a record with its reason, and an entry in the register.
