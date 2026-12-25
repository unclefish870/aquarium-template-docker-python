# ADR 0004: The exceptions of Aquarium Core to database first

Status: accepted · Decided by: owner · Related: DAT-15, CLI-04, CLI-10, LOG-06, LOG-11, SEC-08, ADR 0003

## Context

[ADR 0003](0003-database-first.md) makes database first the ground rule and allows technical exceptions. The code
of Aquarium Core is not rebuilt for the rule; instead, the places where it keeps facts in code are recorded here, each
with its reason. A program built with Aquarium does not copy them: they are reasons of Aquarium Core, not patterns for
the program's own modules.

## Decision

These are the exceptions:

| What | Where | Why it stays code |
| --- | --- | --- |
| The command catalog | `src/app/catalog/commands.py` | Each entry names its handler and the types of its arguments, which the type checker checks; the CLI, the HTTP API, the MCP tools, the OpenAPI document and the command reference are generated from it; the commands that make or repair the databases (`migrate`, `restore`) must exist before the tables do. It is mirrored into the tables `command` and `command_argument` at the start, for lookups and references such as the audit and the schedules, but commands run through the catalog in Python |
| The verbs of the Aquarium CLI | `src/app/catalog/verbs.py` | They are part of the rules (CLI-04, CLI-10), checked when the catalog is loaded, and a test keeps them equal to the rule texts; they change only with a new version of the rules |
| The names of the log events and the exit codes | `src/app/kernel/events.py`, `src/app/kernel/exit_codes.py` | They are a contract with the outside, read by scripts, monitoring and agents, and documented in [operations.md](../operations.md#log-events) with a test for each; logging has to work when the database cannot be reached |
| The moves of a job | `src/app/modules/jobs/domain/job.py` | The moves are the mechanics of the worker, which the code of each move carries out (a job that runs can only finish, fail or stop), not a policy anyone changes; a row could allow a move the code cannot perform. A module of the program keeps the transitions of its own states in a table, as the example's requests show (`approval_move`, DAT-15) |
| The mechanics of retries and deliveries | `RETRY_PAUSES` in `src/app/modules/jobs/domain/job.py`, `DELIVERY_PLAN` in `src/app/modules/connections/domain/webhook.py` | The pauses belong to how the worker retries and how a webhook is delivered, tested with them; they are not settings a person tunes |
| Facts needed before the databases or by the backup itself | the network file systems on which SQLite's locks are not reliable and the FUSE file systems that are local (`NETWORK`, `LOCAL_FUSE` in `src/app/platform/volumes.py`), the files a backup never holds or replaces (`ALWAYS_EXCLUDED` in `src/app/modules/backup/adapters/local_data.py`) | The volumes are checked before a database is opened; the backup leaves out the lock files and its own folders while it copies and replaces the databases |
| Security values | the content security policy and the security headers (`src/app/entrypoints/web/protection.py`, `src/app/entrypoints/web/settings.py`), the addresses anyone may open (`src/app/entrypoints/web/middleware.py`), the addresses open from outside (`src/app/entrypoints/web/outside/door.py`), the field names whose values the log masks (`src/app/platform/log.py`), the events the event table keeps and the one it never keeps, the one-time code of the first setup (`KEPT_EVENTS`, `LEFT_OUT_EVENTS` in `src/app/platform/event_table.py`) | A value that weakens the protection must never change without a review and a release; in the database, a mistake or an attacker with access to it could open what the code keeps closed |

Not exceptions, because DAT-15 counts them as logic: the states of a job and of the example's approval requests
(the states the code branches on), the names of the design tokens the stylesheet is built with, the drivers of the
supported external databases, and the settings of the frameworks. Nor are the places DAT-15 intends for reading a file:
the definition files needed before a database is open, the sources in Git that are loaded into a database, and the
messages between running processes in the run folder. `config/build/facts_in_code.toml` names every one of them, and
every exception of this record that the test can find.

## Why

Each exception keeps a property the database cannot give there: a fact that must exist before the database, a
contract with the outside, a rule of the rule set itself, or a protection that must not be changeable at runtime.

## Rejected alternatives

- Rebuild Aquarium Core for the rule: a large change of tested code for no gain to any program.
- Leave the exceptions unrecorded: an agent would take them for a pattern, or try to "fix" them in a program.

## Consequences

Aquarium Core gets no new exceptions: a new fact goes into a database. A row here only follows when the code it names
moves, and `config/build/facts_in_code.toml` follows with it. A row that loses its reason, for example because the catalog no longer needs its handlers in code, is removed by moving
the facts into the database.
