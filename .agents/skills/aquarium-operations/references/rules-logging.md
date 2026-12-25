# Logging (LOG)

What the user sees and what the program records travel on separate channels. In the container the log goes to stderr,
so that `docker logs` and the NAS log views show it. Load this file throughout the build.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## LOG-01 Three channels: messages, progress, log

**Rule.**

| Channel | Purpose | Where |
| --- | --- | --- |
| Messages | what the user should read | CLI: stderr through the output module, texts from i18n; web: the page |
| Progress | what the program is doing: phase, "2,314 of 80,000", remaining time | CLI: one updating line on a terminal, otherwise single lines at fixed intervals; Vue app: job status by polling the API (UI-02); no extra package |
| Log | tracing and troubleshooting | stderr (container log), optionally files (LOG-08) |

The log is never a data source for program logic. Job status and the undo log live in the database.

**Why.** Users need short, translated messages; troubleshooting needs complete, structured records. Mixing them makes
both worse.

**Rejected alternatives.** "Log messages are the user output": untranslatable, too detailed, and they change with
every log tweak.

---

## LOG-02 Standard library logging, configured once

**Rule.** The standard library `logging`, one `logging.getLogger(__name__)` per module, configured once in
`bootstrap.py` from `logging.yaml` (`dictConfig`). Errors follow the error hierarchy (ARC-09): no bare `except:`, no
silent `pass`.

**Why.** The standard library is enough and is what every library already logs to.

**Rejected alternatives.** "structlog or loguru": a dependency for what a formatter and a filter do.

---

## LOG-03 logfmt

**Rule.** Every log event is one logfmt line with fixed key-value pairs, for example:

```text
ts=2026-10-19T14:30:05.123+00:00 level=error event=tool_failed tool=exiftool file=IMG_0042.jpg ms=45 error_id=E-3F9A
```

Every event has a fixed name and context fields instead of composed sentences. Timestamps are ISO 8601 with UTC offset
and milliseconds; encoding UTF-8. Console and files use the same format, configured in `logging.yaml`.

**Why.** logfmt is readable by people and filterable by machines (`grep`, Loki, the NAS log view) without a JSON
viewer.

**Rejected alternatives.** "JSON logs": hard to read in `docker logs` and in NAS log views. "Free text": cannot be
filtered reliably.

---

## LOG-04 Fixed meaning of levels

**Rule.**

| Level | For |
| --- | --- |
| DEBUG | details per item and tool call (arguments, duration); off by default |
| INFO | run started and finished, phase changes, progress checkpoints at fixed intervals, migrations |
| WARNING | recoverable: item skipped, unknown XML key |
| ERROR | item or operation failed; the run continues |
| CRITICAL | the program aborts |

Console verbosity for CLI commands: default WARNING, `-v` INFO, `-vv` DEBUG, `-q` errors only. Long-running services
(`serve`, `mcp`) log at the level set in the settings, INFO by default.

**Why.** Fixed meanings let users filter by level and know what they will see.

**Rejected alternatives.** "INFO for everything noteworthy": the log becomes noise, and real problems drown.

---

## LOG-05 Error IDs

**Rule.** Every ERROR and CRITICAL event gets a short error ID (for example `E-3F9A`). It appears in the log line, in
the message to the user and on the status page; with file logging also in `error.log` together with the full
traceback; `type error <ID>` shows the event with its masked traceback from the event table (LOG-09).

Errors of the Vue app that no view caught take the same way: Vue's `errorHandler`, the page's `error` event and
`unhandledrejection` report them with message, stack trace and path (`POST /api/v1/errors`, any account), the server
logs each as `browser_error` with an error ID, and the app shows the ID in a message. A call the server refused is no
such error, it is logged already. The amount is limited twice: the browser reports the same error once per page and at
most 20 per page, and each process logs at most 60 a minute (then one `browser_errors_dropped`). Addresses lose their
query strings (LOG-10); the error still shows in the browser's console.

**Why.** The ID connects what the user saw with the full record, without showing a traceback to the user.

**Rejected alternatives.** "Timestamps as reference": several errors per second are common in batch runs. "An error
service such as Sentry for the browser": the errors would leave the program, and logs stay local (LOG-11).

---

## LOG-06 Mandatory events and the event enum

**Rule.** All event names are members of one `Enum`, documented in `docs/operations.md` and checked by the doc drift
test. Mandatory events:

- `run_started`: version, architecture, Python version, configuration sources, arguments without secrets,
- `run_finished`: duration, counts done/skipped/failed, exit code,
- `tool_failed`: tool, return code, shortened stderr, item,
- `mcp_call` (MCP-04), `migration_applied` (DAT-04), `backup_created` and `backup_restored` (BAK),
- `proxy_not_trusted`: a request named a client in `X-Forwarded-For` from an address outside `web.trusted_proxies`,
  once per process and address (SEC-07),
- with the block `external-access`: `access_created` (`reason=consent` for an MCP connection the user allowed),
  `access_first_used`, `access_revoked`, `access_refused` (a missing, wrong, expired or revoked token, a call outside
  its role, a token for the other door, a registration while it is off) and `access_without_https` (a call from
  another machine without HTTPS, once per process and access, with `via` `direct` or `proxy`; SEC-07), each with the
  user and the access's name, never the token (UI-18, SEC-09); `mcp_client_registered` (MCP-05) with the client's
  address and its own name,
- `job_waiting` (the job, its command and the text of its question, never the values) and `job_decided` (`approved`,
  `rejected` or `expired`; never what the person entered; DAT-10),
- with the block `user-secrets`: `vault_entry_changed` and `vault_entry_unreadable`, each with the user and the entry's
  name, never the login name or the secret (SEC-05).

**Why.** Fixed event names make logs searchable across versions and programs.

**Rejected alternatives.** "Free event names": the same event gets three names in three modules.

---

## LOG-07 Multiple processes log through a queue

**Rule.** With `ProcessPoolExecutor` all processes log through a `QueueHandler` to a listener in the main process.

**Why.** Several processes writing to one stream or file interleave lines and break rotation.

**Rejected alternatives.** "Each process writes its own file": logs of one run would be scattered.

**Applies when.** A job's pool uses processes (DAT-11).

---

## LOG-08 Container logging: stderr, optional files on `/config/logs`

**Rule.** By default the program logs only to stderr, which `docker logs` and the log views of Unraid, TrueNAS and
Portainer show. Error messages name the error ID and `docker logs`. Log files are optional, switched on by a setting:
`app.log` (every event from the set level, one logfmt line each) and `error.log` (WARNING and above, with the full
traceback as a readable block), both with size-based rotation (size and count from YAML) on `/config/logs`. Every
process of `serve` writes the same files; a lock file next to each makes rotating and writing one step for all of
them.

**Why.** Containers are expected to log to stderr; the platform collects and rotates. Files help when the platform's
log view is too short-lived, so they are available but not forced.

**Rejected alternatives.** "Always write files": duplicates the platform's log and fills the config volume. "Never
files": some NAS log views keep only a few hundred lines. "The standard rotating handler": each process rotates on its
own count, and the others keep writing into the renamed file.

---

## LOG-09 Event table for the status page

**Rule.** Events of level WARNING and above, and job events, are also written to the event table in `core.sqlite`
with a running ID; the status page and the Vue app read them through the API by polling (`after=<id>`, UI-02).
Retention is set in YAML. Events pass through the same secret filter as the log (LOG-11) before they are stored; an
error keeps its masked traceback, at a bounded length. The catalog commands `dir event` (by level and above, event,
error ID and time) and `type error` read the table for `operate` and `admin`, through CLI, API and MCP alike. The
log itself stays the log (LOG-08); an in-memory ring buffer is not used for the interface.

Each process writes its events in batches from a queue of at most 2 000 entries, so that a flood, during a restore
for instance, loses its newest rather than filling the memory. The processes that open no database (`serve` itself,
the Stewards, the Watcher) append their events as JSON lines to a spool of their own on the tmpfs `/run/aquarium`, and
the worker process of `serve` stores them every second. A spool holds at most 2 MiB: a full one keeps what it holds,
which shows how it began, drops the newer entries, and once it has room again says how many with one entry
`event_spool_dropped` (DAT-17). The events a webhook may get (UI-20) take the same way, at any level, into the table
`webhook_event`: no log call waits for the database, and none fails because of it.

**Why.** With several processes (UI-02) an in-memory buffer would show each worker's own events only, and a restart
would empty it; the table is shared by every process and survives restarts. A process that never opens a database
still has its warnings in the table, and the bounds keep a long outage from filling the memory.

**Rejected alternatives.** "Read the log files": they may be off (LOG-08). "A ring buffer per process": every reload
could land on a different worker with different events.
---

## LOG-10 Web request logging

**Rule.** Per request: method, path, status and duration, without query strings. `/health` is not logged.

**Why.** Query strings can carry personal data or tokens; health checks every few seconds would drown everything else.

**Rejected alternatives.** "Full access logs": a privacy and secret risk, and the reverse proxy already has them.

---

## LOG-11 No secrets in logs

**Rule.** Logs never contain passwords, tokens, secret keys or the contents of secret files. A logging filter masks
known secret values and fields. An error of an external database names only its kind (the driver's error class or
its SQLSTATE) with host and database, never the account, the password, the statement or the values (DAT-13). An
address the user gives, such as a webhook's, appears in the log and the audit with its scheme, host and port only:
its path often holds a secret. Logs stay local; the program never transmits them.

**Why.** Logs are copied into bug reports, forums and support chats. A secret in a log is a published secret.

**Rejected alternatives.** "Be careful when logging": one careless argument dump is enough.

---

## LOG-12 Log tests

**Rule.** Tests check with `caplog`: the mandatory events, the error ID in log and message, and the absence of
secrets.

**Why.** Logging breaks silently; only a test notices that an event went missing or a secret got in.

**Rejected alternatives.** "Logging is not worth testing": it is the only record when something goes wrong at a user's
site.

---

## LOG-13 Metrics at `/metrics`

**Rule.** `/metrics` (behind the login, administrators only) returns plain text in the format Prometheus reads: requests
and duration per URL pattern, method and status, length of the queue, run times of jobs, the commits and the lost tries
of SQLite (`sqlite_commit`, `sqlite_retry`, DAT-11), measured cores and quota, workers and threads, the decisions of the
Regulator, the caches by their level (label `halo`) and the budgets of the memory regulator, and the stage of the memory
emergency mode (CTR-16). Each process counts in its memory and adds its counts to a table of the core database every few
seconds, so that the numbers are the sum over all processes (ARC-01); the last seconds of a killed process may be lost.
What the processes without a database count, `serve`, the Stewards by their way in (label `door`: what they held, sent
again, continued, gave up), the Watcher (what it ended and why) and the Scribe, comes from their state and count files
(CTR-15). It is custom code, without a metrics library. The load test (QUA-14) reads it and checks that it counted every
request. The Vue app measures its Core Web Vitals with `web-vitals` and reports them when its page hides (`POST
/api/v1/vitals`, any account, fixed names and ratings, so that no client adds series); they count like the requests.
`dir metric` lists the counted series, and the metrics view of the administration shows them.

**Why.** Limits and constants are backed by measurements, not guesses; the same numbers help users when the program
feels slow.

**Rejected alternatives.** "A Prometheus client library": a dependency for a few counters, and its multi-process
mode needs a shared folder of files. "No metrics": tuning and the emergency mode would rest on assumptions. "A write
per request": every request would write the same rows of the metrics, and the writers would conflict on them (DAT-11).

---

## LOG-14 Audit log

**Rule.** Every command with `changes_data` or `deletes_data` is recorded in the audit table in `core.sqlite`: who,
when, which command with which arguments (secret arguments masked), through which way (CLI, Vue app, API, MCP, schedule)
and with which result. A call through an access from outside (block `external-access`, UI-18) records its user as who
and the name of the access beside it, so that every change of a script or an agent traces back to the access that made
it and the user it belongs to. A dry run is not recorded, nor a call that only reads (without the arguments of
`reads_without`, such as `set <key>`): a call that only reads writes nothing. A command whose result names the values it
changed (`audit_changes()`: `set`, `import setting`, the schedule commands) adds each with its value before and after,
so that "who changed this, from what to what?" has an answer. `dir audit` lists the entries, filtered by command,
account, access and way; administrators see them in the audit view of the administration, short values word by word and
long ones in the diff view. Retention is set in YAML. An entry the core database refuses is never dropped in silence:
in the transaction of a change of the core database it is part of the change, which then fails and rolls back. The
entry of a change of the program database (DAT-03) goes into that change's transaction, in the table `program_audit`,
and moves into `audit` after the commit; a process that ends in between leaves it there, and the next one that writes
the audit log moves it. Every other entry (the CLI, a job, a call that failed, whose entry stays when its request rolls
back, a change outside both databases such as a document) is kept by the process, at most 1 000, and written again
every few seconds (`audit_failed`); an entry it still holds as it ends, one beyond that bound, or one the database
refuses for itself (a constraint it breaks: it would be refused every time) goes whole to the container's log
(`audit_lost`); both notify by default.

**Why.** With several users and agents, "who changed this?" must have an answer that does not depend on reading logs.

**Rejected alternatives.** "The log is enough": logs rotate, may be off and are hard to search per user. "Audit only
in the web interface": changes through the CLI, MCP or schedules would be missing. "The change stands, the entry is
lost with a warning": a gap in the trail that nobody notices.
