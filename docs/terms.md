# Terms

## Overview

For maintainers, contributors and their agents: every name Aquarium gives a thing, with its exact meaning. Use each
word only in this meaning, in code, logs, documents, issues and pull requests; a new name comes with its entry here,
in the same pull request. Why the things exist is in [why.md](why.md).

## Aquarium and its family

| Term | Meaning |
| --- | --- |
| **Aquarium** | the family and the template it comes from: Aquarium Core, the rule set for agents, and the tools to build, check, update and release a program on it |
| **variant** | one member of the family: Aquarium Cove, Aquarium Reef or Aquarium Atoll, each for another size of program, all of equal rank. A program is made from exactly one, chosen in the setup. Beside each other in a sentence, Cove, Reef and Atoll are enough. Not to be confused with an Aquarium Edition, which is a package |
| **Aquarium Reef** | the middle variant and the one the template offers today: one container with many processes |
| **Aquarium Cove** | the light variant, in development: for small programs, with fewer functions and the same security and quality |
| **Aquarium Atoll** | the large variant, planned: several containers, with room for more load and for a GPU |
| **program** | what a user builds with Aquarium, in a repository made with "Use this template"; it carries its own name everywhere |
| **Aquarium Edition** | a package with Aquarium's own code around it that closes a gap for this kind of program, tested together; the package is as its authors publish it, unless [build.md](build.md#self-provided-packages) lists a change |

## Aquarium Core and its parts

| Term | Meaning |
| --- | --- |
| **Aquarium Core** | the base every Aquarium program runs on, in every variant, one package under one name: the parts below, the platform code and the modules every program has |
| **serve** | the first process of the container (PID 1): holds the instance lock, starts every other process and starts it again when it ends |
| **the Steward** | takes every request, gives it an ID, hands it to a free worker and holds it while none is free; sends it again when a worker dies mid-request. The web and the command line each have one |
| **the Watcher** | watches every process, notices within seconds when one ends or hangs, logs its stack traces and ends it; runs the Regulator and the emergency modes |
| **the Regulator** | fits web workers, jobs and caches to the cores and the memory the container has, every second |
| **the Scribe** | the sole writer of the program's documents; bundles the changes of all processes into one safe write per file |
| **Aquarium Halo** | the caches, never the only copy of anything: **Halo 1, the blade cache,** in each process; **Halo 2, the rack cache,** shared by every process on a tmpfs. Version counters in the database keep every copy current |
| **the worker process** | runs the jobs, the clock of the schedules and the upkeep; starts one process per job |
| **emergency mode** | how the program keeps running with less when memory runs short, in stages from `0` (normal) to `3` (no new job starts), and says so; it never loses data for it |
| **exactly once** | a request that changes data stores its response in the same transaction as its change; sent again, it returns the stored response instead of running twice |

## Data

| Term | Meaning |
| --- | --- |
| **the Glass Wall** | the line between internal and external data; it follows what the data is for, not whose it is, and nothing crosses it except through a gateway |
| **internal data** | what the program needs to run: its state, accounts, settings, jobs, caches, sessions and locks; bounded, inside the container |
| **external data**, **working data** | what the program works on: what users enter, upload or load and what the program produces; on `/data`, an external folder or an external database, never touched by the cleanup |
| **the Sanctum** | where the internal data lives: `/config` and memory |
| **world of data** | one kind of store with its one tool, such as the internal databases with Django's ORM, or `/data` with the file gateway |
| **the Aquarium Gateways** | the only ways to external data: the **file gateway** for files and folders, local and on WebDAV or SFTP servers, and the **relational database gateway** for an external database |
| **the way out** | the one client for calls to other services, with time limits and checks of the address |
| **`core.sqlite`**, **`program.sqlite`** | the internal databases: the first for the base and its building blocks, the second for the program's own modules |
| **documents** | information without a fixed structure, read often and written seldom, kept in TinyDB on `/config/documents/` and written only by the Scribe |
| **reference database** | the shipped lookup data that never changes while the program runs, built from seeds in Git |
| **seed** | a file in Git that holds shipped rows, the source of the reference database |
| **bound** | the stated limit of every internal table and folder, in days, entries or both; the cleanup enforces it every ten minutes |
| **database first** | the ground rule that every fact the program needs while it runs lives in its databases; two exceptions and no third, each with a record, and a test with a register of what stays in the code (DAT-15) |
| **companion service** | a container of another vendor that runs beside the program and offers a service through its API, such as a PDF converter |

## Commands and ways in

| Term | Meaning |
| --- | --- |
| **the command catalog** | the one list of every command of the program with its arguments, rights and handler; the CLI, the HTTP API, the MCP tools, the OpenAPI document and the command reference are generated from it |
| **the Aquarium CLI** | the command line of every Aquarium program, under the program's own name, with `--json` and `--dry-run` |
| **verb** | the first word of a command, from a closed set where each verb has one meaning and no alias |
| **job** | work that runs in the background in a process of its own, with a state, progress and a history; it survives a restart |
| **waiting for approval** | the state of a job that asked a person a question: it has no process and goes on once somebody approves it, or stops when it is rejected or its time is over |
| **schedule** | a job that starts at fixed times |
| **access data** | the login name and the password, token or key with which the program signs in at another service for one user, who stores it for themselves | <!-- aquarium:block user-secrets -->
| **the door** | the second door of the API: below `/api/v1/` and for the OpenAPI document, a request from outside is judged by its access token alone; every other address keeps the session |

## Building and checking

| Term | Meaning |
| --- | --- |
| **the base** | everything the template ships that is always present |
| **building block** | a part that is shipped and tested and removed with all of its files when the program does not use it; it is **asked** for in planning, kept **by need**, or a **reference** that the setup step removes |
| **the setup step** | `scripts/setup apply`, which turns a copy of the template into a program of its own: it removes the building blocks the plan does not keep and what belongs to the template only, names the program and writes its README, documents, `AGENTS.md` and records |
| **the closing step** | the last milestone of a program's plan: the final check before done, with the cleanup of what the program does not use (`scripts/finish`) |
| **gates** | `scripts/gates` in five levels, `fast`, `check`, `verify`, `full` and `mutation`, the same locally and in the CI |
| **test package** | how much the gates test: `light`, `standard`, `heavy` or `complete`, chosen by the user in `config/build/gates.toml` |
| **the image** | the container image of the program; it holds everything, and the running container never downloads anything |

## Rules and releases

| Term | Meaning |
| --- | --- |
| **the rule set** | the rules for building a program with Aquarium, as skills in `.agents/skills/`; each rule has a **rule ID**, such as `DAT-15` |
| **deviation** | a rule a user loosened in their own program, recorded with an ADR and listed in its `AGENTS.md` |
| **standards release** | a version of Aquarium, `vX.Y.Z`, with its rule set, its toolchain and its changes to Aquarium Core |
| **standards update** | how a program takes a new version: `scripts/update_standards` replaces the rule set and the files the template owns, never the program's code; changes to Aquarium Core come as steps under `Code changes` |
| **ADR** | an architecture decision record: one decision with its context, rule, reasons, rejected alternatives and consequences. A program keeps its own beside its documents; Aquarium keeps its own in [decisions/](decisions/README.md) |

## Developing Aquarium

| Term | Meaning |
| --- | --- |
| **developing Aquarium** | changing the template itself, in its own repository or a fork; the rule set is then source code, not instructions |
| **contributor** | anyone without write access; works in a fork and opens pull requests |
| **maintainer** | an account with write access; reviews and merges pull requests and works on branches of the repository |
| **owner** | the owner of the repository; confirms every release, sets release tags and changes repository settings |
| **part** | a function or an adapter not every variant has, such as the rack cache; `config/build/blocks.toml` names its variants, its files and its lines, and it comes with the variant, never by choice. An entry of `variants/parts.toml` is one of the other kind: what every variant has in files of its own, such as the access to the database |
| **piece of work** | one issue, one branch, one commit and one pull request |

## See also

- [why.md](why.md): why Aquarium exists and the ideas it is built on.
- [decisions/](decisions/README.md): the architecture decision records of Aquarium itself.
- [architecture.md](architecture.md): the parts of Aquarium Core in their place.
- [README.md](README.md): every document with one sentence.
