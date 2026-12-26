# Why Aquarium

## Overview

For maintainers, contributors and anyone who wants to understand Aquarium before changing it: why it exists, the
ideas it is built on, and why it looks the way it does. What its words mean exactly is in [terms.md](terms.md); the
decisions behind it, each with its context and the ways that were rejected, are in
[decisions/](decisions/README.md).

## The problem it solves

Getting a program to run once is the easy part. Keeping it running for years, in one container on a home server or a
NAS, around the clock, is the part that takes engineering: processes crash or hang, memory and disk fill up slowly,
temporary files pile up, a fixed number of workers fits no machine, an update has to be undone, and the build has to
come out the same a year later.

AI agents now write most of the code of such programs. They write good code, but they build what they are asked for.
In a feature, a gap shows at once and is fixed. In the foundation of a long-running container, it shows weeks later,
and by then every session of every agent has built on it a little differently.

Aquarium answers both at once. It brings the foundation, built and tested once for exactly this kind of program, and
a rule set that tells an agent how to build on it, the same way in every session. The time and the tokens of a
project go into its program, not into its plumbing.

## The tank

A Docker app is a bit like an aquarium: a fixed tank that is arranged inside as one likes, with the fish one chooses.
The tank has to do its job first: stay watertight, keep the pump running, keep the water moving and the temperature
stable. That part is Aquarium Core, finished and tested. What lives in it is the program, and the program belongs to
whoever builds it.

Every job of the tank has a name, a place in the code and tests of its own: the Steward, the Watcher, the Regulator,
the Scribe, Aquarium Halo, the Glass Wall and the Aquarium Gateways ([terms.md](terms.md#aquarium-core-and-its-parts)).
A part with a name can be found, tested, documented and talked about; a part without one is reinvented by the next
session.

## How Aquarium is built

Five habits run through all of it, in the code as much as in the way it is maintained:

| Habit | What it means here |
| --- | --- |
| **Clean cuts** | layers, modules, ports and adapters with boundaries a test checks; one commit and one pull request per piece of work |
| **Clear agreements** | fixed interfaces between the parts, one catalog of commands behind the CLI, the API and MCP, a rule ID for every rule, decisions recorded where they are made |
| **Good tests** | every promise rests on a test, a gate or a measurement, down to mutation testing that tests the tests |
| **Clear responsibilities** | one tool per purpose, one writer per store, one owner for every file of the repository |
| **Clear building blocks** | the base is always there; every building block is shipped, tested and removed with all of its files when a program does not need it |

## Database first

The most important ground rule of Aquarium is that everything the program needs while it runs lives in its
databases: settings, states, lists, mappings, texts, rights, everything. Never an array in the code, never a list in a
file a module reads for itself. The code holds the logic; the facts it works with are rows (DAT-15, PRI-14).

The reasons are practical. A row can be queried, joined, shown, exported and changed without a release. Every process
of the container sees the same rows at the same moment. A fact kept in two places drifts apart; a fact kept in a
table has one place. And a person who knows the subject but not the code can read a table and say what is wrong
with it.

What is reviewed with the code, such as the shipped reference data, the texts and the command catalog, keeps its source
in Git and is loaded into the database at the start, so that review and history stay where they belong.

There are two exceptions and no third: a technical one, where the database cannot work or is measured to be out of
proportion, and the user's own instruction for one thing in a module of their own. Accounts, rights, settings, jobs,
events and whatever several processes write stay in the databases in any case. Each exception is recorded with its ADR,
and an independent review confirms a technical one. A test finds the lists and the file readers in the code, and
[`facts_in_code.toml`](../config/build/facts_in_code.toml) says of each why it is there. Aquarium Core has a few exceptions of its own, each
with its reason, in [ADR 0004](decisions/0004-exceptions-of-aquarium-core-to-database-first.md).

## Packages before custom code

Aquarium does not try to be clever where others already were. How a tool is chosen follows four steps:

1. **Proven first.** Where a finished, maintained package solves the problem, it is used, by its rule of use.
   Popularity alone is never the reason; what counts is stability, reliability, how much of the machine it needs, and
   speed, for a program that has to run for years.
2. **Fit it instead of rebuilding it.** Where a package has a limit or a bug for this kind of program, Aquarium's
   own code around it closes the gap, with tests. That is what the label **Aquarium Edition** stands for. Where that
   does not work, would cost far more, or is impossible, the package itself is changed, if its license allows it, and
   comes with Aquarium's own release.
3. **A fair chance.** A young or imperfect package that does the right thing gets its chance, together with the code
   and the tests that make it safe.
4. **A clear point for custom code.** Only where no package fits, or where fitting one would cost more than writing
   the part, Aquarium writes its own; and then that part carries a name and is tested like everything else.

The same steps hold for the programs built with Aquarium (STK-08), with one addition there: every tool beyond the
package is recorded with its reason.

## The principles

Eight principles explain most of the choices in the code: **The Glass Wall**, **One way**, **Build on what is there**,
**Proven before new**, **Nothing grows unchecked**, **Everything in the image**, **Data is not code** and **Shown, not
claimed**. Each is stated with what follows from it and how it is checked in
[architecture.md](architecture.md#the-aquarium-principles) and in ARC-15.

## The stack and its objections

Every larger choice of the stack has met an objection, and every one has an answer. The short form; the longer answers
are in the [FAQ](faq.md#the-stack) and in the [decision records](decisions/README.md):

| Objection | Answer |
| --- | --- |
| "Why not FastAPI?" | Django brings accounts, sessions and security middleware that are mature and well known; the business logic lives outside it, in use cases the CLI, the API and the jobs share |
| "A database server is the safer choice inside." | inside, SQLite with many writers needs no second container to run, back up and keep in step; a database server is welcome outside, for working data |
| "SQLite cannot take many writers." | with sqlite-multiwriter every transaction works on a snapshot of its own; the verify and full gates run a load test against exactly this |
| "Where is Redis, where is Celery?" | for one container on one machine, files on a tmpfs do what the cache needs and a queue in the database does what the jobs need |
| "Why polling instead of WebSockets?" | live connections across several processes need a shared channel, which would be another service; a poll with an ETag costs almost nothing while nothing changes |
| "Two ORMs are one too many." | the Glass Wall: Django's ORM for the internal data, SQLAlchemy for an external database, each made for its side, and no code crosses |
| "Infrastructure of its own is a risk." | it lives in one place under one name, Aquarium Core, built only where no finished package did the job, with tests for every part |

## One template, a family

No single stack suits every size of program, so Aquarium is a family of three variants. **Aquarium Reef** is the middle
one and the one the template offers today. **Aquarium Cove**, in development, is the light one, for small programs that
need fewer functions, with the same security and quality. **Aquarium Atoll**, planned, is the large one, with several
containers and room for more load and for a GPU. All of them follow the same principles and the same rules; what changes
is how much of the machine a program may assume. How they live side by side in one repository is in
[ADR 0020](decisions/0020-three-variants-side-by-side.md).

## See also

- [terms.md](terms.md): every name of Aquarium with its exact meaning.
- [decisions/](decisions/README.md): the architecture decision records of Aquarium itself.
- [architecture.md](architecture.md): how the program is built, with the principles.
- [faq.md](faq.md): the questions readers ask, each with a short answer.
- [README.md](README.md): every document with one sentence.
